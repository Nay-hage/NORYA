"""Runtime-selectable provider preserving the shared NORYA Q&A pipeline."""

from dataclasses import replace

from backend.app.core.config import CLOUD_VISION_CONSENT_VERSION
from backend.app.services.cloud_image_privacy import (
    CloudImagePrivacyError,
    prepare_cloud_images,
)
from backend.app.services.cloud_vision_usage import (
    CloudVisionBudgetExceeded,
    cloud_vision_budget,
)
from backend.app.services.openai_vision import OpenAIVisionLanguageProvider
from backend.app.services.vision_language import (
    OllamaVisionLanguageProvider,
    VisionProviderAuthenticationError,
    VisionProviderConsentRequired,
    VisionProviderPrivacyError,
    VisionProviderSpendingLimit,
)
from backend.app.services.vision_provider_selection import (
    openai_is_configured,
    read_runtime_vision_configuration,
)


class RuntimeVisionLanguageProvider:
    def __init__(
        self,
        *,
        ollama_provider=None,
        openai_provider=None,
        budget=cloud_vision_budget,
        configuration_reader=read_runtime_vision_configuration,
        cloud_image_preparer=prepare_cloud_images,
    ):
        self.ollama_provider = ollama_provider or OllamaVisionLanguageProvider()
        self.openai_provider = openai_provider
        self.budget = budget
        self.configuration_reader = configuration_reader
        self.cloud_image_preparer = cloud_image_preparer

    def _openai(self):
        if self.openai_provider is None:
            self.openai_provider = OpenAIVisionLanguageProvider()
        return self.openai_provider

    @staticmethod
    def _cloud_allowed(configuration):
        return (
            configuration.get("vision_provider") == "openai"
            and configuration.get("cloud_vision_consent") is True
            and configuration.get("cloud_vision_consent_version")
            == CLOUD_VISION_CONSENT_VERSION
        )

    def answer(
        self,
        question,
        language,
        images,
        *,
        evidence_context="historical",
    ):
        configuration = self.configuration_reader()
        provider = configuration.get("vision_provider", "ollama")
        if provider == "ollama":
            return self.ollama_provider.answer(
                question,
                language,
                images,
                evidence_context=evidence_context,
            )
        if provider != "openai" or not self._cloud_allowed(configuration):
            raise VisionProviderConsentRequired(
                "Cloud vision consent is required."
            )
        if not openai_is_configured() and self.openai_provider is None:
            raise VisionProviderAuthenticationError(
                "OpenAI is not configured on this backend."
            )

        try:
            protected_images = self.cloud_image_preparer(
                images,
                face_blurring_enabled=configuration.get(
                    "face_blurring_enabled", True
                ),
            )
        except CloudImagePrivacyError as error:
            raise VisionProviderPrivacyError(
                "Cloud evidence privacy processing failed."
            ) from error

        # Consent and provider selection are re-read after global queue
        # admission and privacy processing, immediately before outbound use.
        current = self.configuration_reader()
        if (
            not self._cloud_allowed(current)
            or current.get("face_blurring_enabled", True)
            != configuration.get("face_blurring_enabled", True)
        ):
            raise VisionProviderConsentRequired(
                "Cloud vision authorization changed before transmission."
            )

        openai_provider = self._openai()
        try:
            reservation = self.budget.reserve(openai_provider.model_name)
        except CloudVisionBudgetExceeded as error:
            raise VisionProviderSpendingLimit(error.reason) from error
        try:
            result = openai_provider.answer(
                question,
                language,
                protected_images,
                evidence_context=evidence_context,
            )
        except BaseException:
            try:
                self.budget.fail(reservation)
            except Exception:
                # Preserve the provider failure. A stale reservation is
                # conservatively reclaimed by the next budget admission.
                pass
            raise

        metrics = result.provider_metrics
        charged = self.budget.complete(
            reservation,
            input_tokens=metrics.input_tokens if metrics else None,
            output_tokens=metrics.output_tokens if metrics else None,
        )
        if metrics is not None:
            result = replace(
                result,
                provider_metrics=replace(
                    metrics,
                    estimated_cost_microusd=charged,
                ),
            )
        return result
