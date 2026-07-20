from types import SimpleNamespace

import pytest
from openai import AuthenticationError, BadRequestError, NotFoundError, RateLimitError
from httpx import Request, Response

from app.config import Settings
from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import get_hospital_service
from app.services.openai_service import (
    AiStatus,
    ExplanationService,
    GptRecommendationExplanation,
    classify_openai_exception,
)
from app.services.ranking_service import recommend_hospitals


def stroke_request() -> TransferRecommendationRequest:
    return TransferRecommendationRequest.model_validate(
        {
            "caseId": "CR-2026-001",
            "currentHospitalId": "HOSP-SENDING",
            "requiredSpecialty": "neurology",
            "requiredProcedure": "mechanical-thrombectomy",
            "requiredBedType": "neurological-icu",
            "urgency": "critical",
        }
    )


def deterministic_response():
    return recommend_hospitals(stroke_request(), get_hospital_service().list_hospitals())


def test_deterministic_fallback_without_api_key() -> None:
    service = ExplanationService(settings=Settings(openai_api_key=None, openai_model="gpt-5.6"))

    response = service.explain(stroke_request(), deterministic_response())

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-GMCH"
    assert response.generatedByAI is False
    assert response.explanation is not None
    assert response.explanation.generatedByAI is False
    assert response.aiStatus == AiStatus.NOT_CONFIGURED
    assert "Deterministic fallback" in response.explanation.source


def test_successful_mocked_gpt_structured_response() -> None:
    parsed = GptRecommendationExplanation(
        recommendationSummary="Gauhati Medical College and Hospital is selected from eligible synthetic hospitals.",
        selectionReasons=["It supports the required specialty, procedure, bed, and acceptance evidence."],
        rejectedHospitalSummary=["Apollo Hospitals, Guwahati lacks thrombectomy support."],
        operationalTradeoffs=["Health City Hospital Guwahati is eligible but farther away."],
        coordinatorBriefing="Brief the coordinator using the deterministic recommendation.",
        humanReviewStatement="Qualified human review is required.",
        dataDisclaimer="All hospital and capacity data is synthetic.",
    )

    class Responses:
        def parse(self, **kwargs):
            assert kwargs["model"] == "gpt-5.6"
            return SimpleNamespace(output_parsed=parsed)

    class Models:
        def retrieve(self, model: str):
            assert model == "gpt-5.6"
            return SimpleNamespace(id=model)

    class MockClient:
        def __init__(self, api_key: str, **kwargs):
            assert api_key == "test-key"
            self.models = Models()
            self.responses = Responses()

    service = ExplanationService(
        settings=Settings(openai_api_key="test-key", openai_model="gpt-5.6"),
        client_factory=MockClient,
    )

    response = service.explain(stroke_request(), deterministic_response())

    assert response.generatedByAI is True
    assert response.explanation is not None
    assert response.explanation.generatedByAI is True
    assert response.explanationModel == "gpt-5.6"
    assert response.aiStatus == AiStatus.SUCCESS


def test_openai_failure_falls_back_safely() -> None:
    class Responses:
        def parse(self, **kwargs):
            raise RuntimeError("simulated API failure")

    class Models:
        def retrieve(self, model: str):
            return SimpleNamespace(id=model)

    class MockClient:
        def __init__(self, api_key: str, **kwargs):
            self.models = Models()
            self.responses = Responses()

    service = ExplanationService(
        settings=Settings(openai_api_key="test-key", openai_model="gpt-5.6"),
        client_factory=MockClient,
    )

    response = service.explain(stroke_request(), deterministic_response())

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-GMCH"
    assert response.generatedByAI is False
    assert response.aiStatus == AiStatus.STRUCTURED_OUTPUT_FAILED
    assert "fallback" in response.explanationSource.lower()


def test_gpt_output_cannot_alter_deterministic_recommendation() -> None:
    parsed = GptRecommendationExplanation(
        recommendationSummary="Apollo Hospitals, Guwahati should be selected.",
        selectionReasons=["This text is ignored for deterministic selection."],
        rejectedHospitalSummary=[],
        operationalTradeoffs=[],
        coordinatorBriefing="Do not use this to change deterministic fields.",
        humanReviewStatement="Qualified human review is required.",
        dataDisclaimer="All hospital and capacity data is synthetic.",
    )

    class Responses:
        def parse(self, **kwargs):
            return SimpleNamespace(output_parsed=parsed)

    class Models:
        def retrieve(self, model: str):
            return SimpleNamespace(id=model)

    class MockClient:
        def __init__(self, api_key: str, **kwargs):
            self.models = Models()
            self.responses = Responses()

    service = ExplanationService(
        settings=Settings(openai_api_key="test-key", openai_model="gpt-5.6"),
        client_factory=MockClient,
    )

    response = service.explain(stroke_request(), deterministic_response())

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-GMCH"
    assert [hospital.hospital_id for hospital in response.eligible_hospitals] == [
        "HOSP-GMCH",
        "HOSP-HEALTH-CITY",
    ]


def _api_exception(exc_type, status_code: int, code: str | None = None):
    request = Request("POST", "https://api.openai.com/v1/responses")
    response = Response(status_code, request=request)
    if exc_type is RateLimitError:
        return exc_type(
            "rate limit",
            response=response,
            body={"code": code},
        )
    return exc_type("failure", response=response, body={"code": code})


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (_api_exception(AuthenticationError, 401), AiStatus.AUTHENTICATION_FAILED),
        (_api_exception(NotFoundError, 404), AiStatus.MODEL_UNAVAILABLE),
        (_api_exception(RateLimitError, 429, "insufficient_quota"), AiStatus.BILLING_OR_QUOTA_ERROR),
        (_api_exception(RateLimitError, 429), AiStatus.RATE_LIMITED),
        (_api_exception(BadRequestError, 400), AiStatus.INVALID_REQUEST),
    ],
)
def test_openai_failure_classification(exc: Exception, expected: str) -> None:
    diagnostic = classify_openai_exception(exc, stage="model_access_check")

    assert diagnostic.ai_status == expected


def test_structured_parsing_failure_classification() -> None:
    exc = RuntimeError("missing parsed output")

    diagnostic = classify_openai_exception(exc, stage="parsed-output_extraction")

    assert diagnostic.ai_status == AiStatus.STRUCTURED_OUTPUT_FAILED
