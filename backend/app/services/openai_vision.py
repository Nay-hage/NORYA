"""Optional OpenAI Responses API adapter for NORYA visual questions."""

from __future__ import annotations

import base64
from copy import deepcopy
import json
import logging
import re
from time import perf_counter

from backend.app.core.config import (
    OPENAI_API_KEY,
    OPENAI_VISION_IMAGE_DETAIL,
    OPENAI_VISION_MAX_OUTPUT_TOKENS,
    OPENAI_VISION_MODEL,
    OPENAI_VISION_TIMEOUT_SECONDS,
)
from backend.app.services.vision_language import (
    VISION_ANSWER_SCHEMA,
    VisionAnswer,
    VisionProviderAuthenticationError,
    VisionProviderMetrics,
    VisionProviderRateLimited,
    VisionProviderResponseError,
    VisionProviderTimeout,
    VisionProviderUnavailable,
    _grounding_prompts,
)


logger = logging.getLogger("norya.openai_vision")


def _openai_compatible_answer_schema():
    """Return the shared answer contract using OpenAI-supported keywords only."""
    schema = deepcopy(VISION_ANSWER_SCHEMA)
    properties = schema["properties"]
    properties["supported_image_indices"].pop("uniqueItems", None)
    visible_objects = properties["visible_objects"]
    visible_objects.pop("uniqueItems", None)
    visible_objects["items"].pop("minLength", None)
    return schema


OPENAI_VISION_ANSWER_SCHEMA = _openai_compatible_answer_schema()


def _value(source, name, default=None):
    if isinstance(source, dict):
        return source.get(name, default)
    return getattr(source, name, default)


def _has_refusal(response):
    for item in _value(response, "output", ()) or ():
        for content in _value(item, "content", ()) or ():
            if _value(content, "type") == "refusal":
                return True
    return False


def _usage_count(usage, name):
    value = _value(usage, name)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _sanitized_diagnostic_value(value, *, maximum_length=128):
    if not isinstance(value, str) or not value:
        return None
    return re.sub(r"[^A-Za-z0-9_.\[\]-]", "_", value[:maximum_length])


def _log_upstream_error(error):
    status_code = getattr(error, "status_code", None)
    if isinstance(status_code, bool) or not isinstance(status_code, int):
        status_code = None
    code = _sanitized_diagnostic_value(getattr(error, "code", None))
    parameter = _sanitized_diagnostic_value(getattr(error, "param", None))
    request_id = _sanitized_diagnostic_value(
        getattr(error, "request_id", None)
    )
    if (
        status_code is None
        and code is None
        and parameter is None
        and request_id is None
    ):
        return
    logger.warning(
        "openai_vision_upstream_error status=%s code=%s parameter=%s request_id=%s",
        status_code,
        code,
        parameter,
        request_id,
    )


def _validate_answer(payload, image_count):
    if not isinstance(payload, dict):
        raise VisionProviderResponseError(
            "OpenAI returned an invalid structured response."
        )
    answer = payload.get("answer")
    uncertain = payload.get("uncertain")
    supported = payload.get("supported_image_indices")
    visible = payload.get("visible_objects")
    quality = payload.get("evidence_quality")
    assumption = payload.get("question_assumption_used_as_evidence")
    if (
        not isinstance(answer, str)
        or not isinstance(uncertain, bool)
        or not isinstance(supported, list)
        or not isinstance(visible, list)
        or quality not in {"clear", "ambiguous", "insufficient"}
        or not isinstance(assumption, bool)
    ):
        raise VisionProviderResponseError(
            "OpenAI returned an invalid structured response."
        )
    if (
        any(isinstance(index, bool) or not isinstance(index, int) for index in supported)
        or len(set(supported)) != len(supported)
        or any(index < 1 or index > image_count for index in supported)
    ):
        raise VisionProviderResponseError(
            "OpenAI returned invalid supporting image references."
        )
    if (
        any(not isinstance(item, str) or not item.strip() for item in visible)
        or len({item.strip().casefold() for item in visible}) != len(visible)
        or len(visible) > 4
        or any(len(item.strip()) > 100 for item in visible)
    ):
        raise VisionProviderResponseError(
            "OpenAI returned invalid visible objects."
        )
    clean_answer = answer.strip()
    if not clean_answer or len(clean_answer) > 1200:
        raise VisionProviderResponseError(
            "OpenAI returned an invalid answer length."
        )
    return clean_answer, uncertain, tuple(supported), tuple(
        item.strip() for item in visible
    ), quality, assumption


def _translate_sdk_error(error):
    name = type(error).__name__
    status_code = getattr(error, "status_code", None)
    if name == "AuthenticationError" or status_code in {401, 403}:
        return VisionProviderAuthenticationError(
            "OpenAI authentication was rejected."
        )
    if name == "RateLimitError" or status_code == 429:
        return VisionProviderRateLimited("OpenAI rate limit was reached.")
    if name in {"APITimeoutError", "TimeoutException"}:
        return VisionProviderTimeout("OpenAI request timed out.")
    if name in {
        "APIConnectionError",
        "InternalServerError",
        "ServiceUnavailableError",
    } or (isinstance(status_code, int) and status_code >= 500):
        return VisionProviderUnavailable("OpenAI is unavailable.")
    return VisionProviderResponseError("OpenAI rejected the vision request.")


class OpenAIVisionLanguageProvider:
    def __init__(
        self,
        *,
        api_key=OPENAI_API_KEY,
        model_name=OPENAI_VISION_MODEL,
        timeout_seconds=OPENAI_VISION_TIMEOUT_SECONDS,
        max_output_tokens=OPENAI_VISION_MAX_OUTPUT_TOKENS,
        image_detail=OPENAI_VISION_IMAGE_DETAIL,
        client=None,
    ):
        self.api_key = api_key
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.image_detail = image_detail
        self._client = client

    def _get_client(self):
        if self._client is None:
            if not self.api_key:
                raise VisionProviderAuthenticationError(
                    "OpenAI is not configured on this backend."
                )
            try:
                from openai import OpenAI
            except ImportError as error:
                raise VisionProviderUnavailable(
                    "The optional OpenAI SDK is unavailable."
                ) from error
            # Disable SDK retries so one admitted NORYA request cannot silently
            # become multiple billable visual requests.
            self._client = OpenAI(
                api_key=self.api_key,
                timeout=self.timeout_seconds,
                max_retries=0,
            )
        return self._client

    def answer(
        self,
        question,
        language,
        images,
        *,
        evidence_context="historical",
    ):
        system_prompt, user_prompt = _grounding_prompts(
            question,
            language,
            images,
            evidence_context=evidence_context,
        )
        content = [{"type": "input_text", "text": user_prompt}]
        for image in images:
            encoded = base64.b64encode(image.content).decode("ascii")
            content.append(
                {
                    "type": "input_image",
                    "image_url": f"data:image/jpeg;base64,{encoded}",
                    "detail": self.image_detail,
                }
            )

        started = perf_counter()
        try:
            response = self._get_client().responses.create(
                model=self.model_name,
                instructions=system_prompt,
                input=[{"role": "user", "content": content}],
                reasoning={"effort": "none"},
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "norya_vision_answer",
                        "strict": True,
                        "schema": OPENAI_VISION_ANSWER_SCHEMA,
                    },
                    "verbosity": "low",
                },
                max_output_tokens=self.max_output_tokens,
                store=False,
            )
        except (
            VisionProviderAuthenticationError,
            VisionProviderRateLimited,
            VisionProviderTimeout,
            VisionProviderUnavailable,
        ):
            raise
        except Exception as error:
            _log_upstream_error(error)
            raise _translate_sdk_error(error) from error
        total_ms = (perf_counter() - started) * 1000.0

        status = _value(response, "status")
        if status == "incomplete":
            raise VisionProviderResponseError(
                "OpenAI returned an incomplete response."
            )
        if _has_refusal(response):
            raise VisionProviderResponseError("OpenAI refused the request.")
        output_text = _value(response, "output_text")
        if not isinstance(output_text, str) or not output_text.strip():
            raise VisionProviderResponseError(
                "OpenAI returned an empty response."
            )
        try:
            generated = json.loads(output_text)
        except json.JSONDecodeError as error:
            raise VisionProviderResponseError(
                "OpenAI returned malformed structured output."
            ) from error
        answer, uncertain, supported, visible, quality, assumption = (
            _validate_answer(generated, len(images))
        )
        usage = _value(response, "usage")
        input_tokens = _usage_count(usage, "input_tokens")
        output_tokens = _usage_count(usage, "output_tokens")
        response_model = _value(response, "model")
        return VisionAnswer(
            answer=answer,
            uncertain=uncertain,
            supported_image_indices=supported,
            visible_objects=visible,
            evidence_quality=quality,
            question_assumption_used_as_evidence=assumption,
            provider_metrics=VisionProviderMetrics(
                model_identifier=(
                    response_model
                    if isinstance(response_model, str) and response_model
                    else self.model_name
                ),
                provider_name="openai",
                provider_total_ms=total_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            ),
        )
