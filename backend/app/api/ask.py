from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.ask import AskRequest, AskResponse
from backend.app.services.question_answering import answer_question
from backend.app.services.qa_history import persist_historical_answer
from backend.app.services.qwen_inference import (
    QwenInferenceBusy,
    localized_busy_response,
)
from backend.app.services.vision_language import (
    VisionLanguageProvider,
    VisionProviderResponseError,
    VisionProviderAuthenticationError,
    VisionProviderConsentRequired,
    VisionProviderPrivacyError,
    VisionProviderRateLimited,
    VisionProviderSpendingLimit,
    VisionProviderTimeout,
    VisionProviderUnavailable,
    get_vision_provider,
)

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
async def ask_question(
    request: AskRequest,
    provider: VisionLanguageProvider = Depends(get_vision_provider),
):
    asked_at = datetime.now(UTC)
    clean_question = " ".join(request.question.split())
    try:
        answer = await answer_question(
            clean_question,
            request.language,
            provider,
        )
    except VisionProviderTimeout as error:
        raise HTTPException(
            status_code=504,
            detail="The selected vision service timed out.",
        ) from error
    except QwenInferenceBusy as error:
        raise HTTPException(
            status_code=503,
            detail=localized_busy_response(request.language),
            headers={"Retry-After": "5"},
        ) from error
    except VisionProviderConsentRequired as error:
        raise HTTPException(
            status_code=409,
            detail="Cloud vision requires explicit consent and selection.",
        ) from error
    except VisionProviderSpendingLimit as error:
        raise HTTPException(
            status_code=429,
            detail="The configured cloud vision usage limit was reached.",
        ) from error
    except VisionProviderRateLimited as error:
        raise HTTPException(
            status_code=429,
            detail="The selected vision service is temporarily rate limited.",
            headers={"Retry-After": "5"},
        ) from error
    except VisionProviderAuthenticationError as error:
        raise HTTPException(
            status_code=503,
            detail="The selected vision service is not configured.",
        ) from error
    except VisionProviderPrivacyError as error:
        raise HTTPException(
            status_code=503,
            detail="Cloud privacy processing could not be completed.",
        ) from error
    except VisionProviderUnavailable as error:
        raise HTTPException(
            status_code=503,
            detail="The selected vision service is unavailable.",
        ) from error
    except VisionProviderResponseError as error:
        raise HTTPException(
            status_code=502,
            detail="The selected vision service returned an invalid response.",
        ) from error

    await persist_historical_answer(clean_question, answer, asked_at)
    return answer
