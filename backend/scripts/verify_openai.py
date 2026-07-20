import json
import sys
from pathlib import Path

from openai import OpenAI
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_settings
from app.mcp.client import McpHospitalIntelligenceClient
from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import get_hospital_service
from app.services.openai_service import (
    ExplanationService,
    classify_openai_exception,
    sanitize_error_message,
)
from app.services.ranking_service import recommend_hospitals


class DiagnosticResponse(BaseModel):
    status: str
    note: str


def main() -> int:
    settings = load_settings()
    print(f"OPENAI_API_KEY present: {settings.has_openai_api_key}")
    print(f"OPENAI_MODEL: {settings.openai_model}")

    if not settings.has_openai_api_key:
        print("FAIL configuration: OPENAI_API_KEY is not configured.")
        return 1

    try:
        client = OpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.ai_request_timeout_seconds,
        )
        print("PASS client creation")
    except Exception as exc:
        print_failure("client_creation", exc)
        return 1

    required_stages = [
        ("model_access_check", lambda: client.models.retrieve(settings.openai_model)),
        (
            "basic_response_generation",
            lambda: client.responses.create(
                model=settings.openai_model,
                input=[
                    {
                        "role": "user",
                        "content": "Reply with a concise operational confirmation: OK.",
                    }
                ],
            ),
        ),
        (
            "structured-output_generation",
            lambda: client.responses.parse(
                model=settings.openai_model,
                input=[
                    {
                        "role": "user",
                        "content": (
                            "Return status='ok' and a short note confirming structured output."
                        ),
                    }
                ],
                text_format=DiagnosticResponse,
            ),
        ),
        ("carerelay_explanation", lambda: run_carerelay_explanation(settings)),
    ]

    for stage, operation in required_stages:
        try:
            result = operation()
            if stage == "structured-output_generation":
                parsed = getattr(result, "output_parsed", None)
                if parsed is None:
                    raise RuntimeError("Structured diagnostic response had no output_parsed.")
            if stage == "carerelay_explanation" and not result.generatedByAI:
                raise RuntimeError(
                    f"CareRelay explanation returned fallback aiStatus={result.aiStatus}."
                )
            print(f"PASS {stage}")
        except Exception as exc:
            print_failure(stage, exc)
            return 1

    return 0


def run_carerelay_explanation(settings):
    request = TransferRecommendationRequest.model_validate(
        {
            "caseId": "CR-2026-001",
            "currentHospitalId": "HOSP-SENDING",
            "requiredSpecialty": "neurology",
            "requiredProcedure": "mechanical-thrombectomy",
            "requiredBedType": "neurological-icu",
            "urgency": "critical",
        }
    )
    deterministic = recommend_hospitals(
        request,
        get_hospital_service().list_hospitals(),
    )
    service = ExplanationService(
        settings=settings,
        mcp_client=McpHospitalIntelligenceClient(settings=settings),
    )
    return service.explain(request, deterministic)


def print_failure(stage: str, exc: Exception) -> None:
    diagnostic = classify_openai_exception(exc, stage=stage)
    print(f"FAIL {stage}")
    print(
        json.dumps(
            {
                "exceptionType": diagnostic.exception_class or exc.__class__.__name__,
                "status": diagnostic.http_status,
                "errorType": diagnostic.error_type,
                "errorCode": diagnostic.error_code,
                "requestId": diagnostic.request_id,
                "aiStatus": diagnostic.ai_status,
                "message": sanitize_error_message(str(exc)),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
