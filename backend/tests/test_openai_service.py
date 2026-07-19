from types import SimpleNamespace

from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import get_hospital_service
from app.services.openai_service import (
    ExplanationService,
    GptRecommendationExplanation,
)
from app.services.ranking_service import recommend_hospitals


def stroke_request() -> TransferRecommendationRequest:
    return TransferRecommendationRequest.model_validate(
        {
            "caseId": "CR-2026-001",
            "currentHospitalId": "HOSP-001",
            "requiredSpecialty": "neurology",
            "requiredProcedure": "mechanical-thrombectomy",
            "requiredBedType": "neurological-icu",
            "urgency": "critical",
        }
    )


def deterministic_response():
    return recommend_hospitals(stroke_request(), get_hospital_service().list_hospitals())


def test_deterministic_fallback_without_api_key() -> None:
    service = ExplanationService(api_key="", model="gpt-5.6")

    response = service.explain(stroke_request(), deterministic_response())

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-003"
    assert response.generatedByAI is False
    assert response.explanation is not None
    assert response.explanation.generatedByAI is False
    assert "Deterministic fallback" in response.explanation.source


def test_successful_mocked_gpt_structured_response() -> None:
    parsed = GptRecommendationExplanation(
        recommendationSummary="Metro Neuro Centre is selected from eligible synthetic hospitals.",
        selectionReasons=["It supports the required specialty, procedure, bed, and acceptance evidence."],
        rejectedHospitalSummary=["City General Hospital lacks thrombectomy support."],
        operationalTradeoffs=["Regional Advanced Care Hospital is eligible but farther away."],
        coordinatorBriefing="Brief the coordinator using the deterministic recommendation.",
        humanReviewStatement="Qualified human review is required.",
        dataDisclaimer="All hospital and capacity data is synthetic.",
    )

    class Responses:
        def parse(self, **kwargs):
            assert kwargs["model"] == "gpt-5.6"
            return SimpleNamespace(output_parsed=parsed)

    class MockClient:
        def __init__(self, api_key: str):
            assert api_key == "test-key"
            self.responses = Responses()

    service = ExplanationService(
        api_key="test-key",
        model="gpt-5.6",
        client_factory=MockClient,
    )

    response = service.explain(stroke_request(), deterministic_response())

    assert response.generatedByAI is True
    assert response.explanation is not None
    assert response.explanation.generatedByAI is True
    assert response.explanationModel == "gpt-5.6"


def test_openai_failure_falls_back_safely() -> None:
    class Responses:
        def parse(self, **kwargs):
            raise RuntimeError("simulated API failure")

    class MockClient:
        def __init__(self, api_key: str):
            self.responses = Responses()

    service = ExplanationService(
        api_key="test-key",
        model="gpt-5.6",
        client_factory=MockClient,
    )

    response = service.explain(stroke_request(), deterministic_response())

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-003"
    assert response.generatedByAI is False
    assert "fallback" in response.explanationSource.lower()


def test_gpt_output_cannot_alter_deterministic_recommendation() -> None:
    parsed = GptRecommendationExplanation(
        recommendationSummary="City General Hospital should be selected.",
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

    class MockClient:
        def __init__(self, api_key: str):
            self.responses = Responses()

    service = ExplanationService(
        api_key="test-key",
        model="gpt-5.6",
        client_factory=MockClient,
    )

    response = service.explain(stroke_request(), deterministic_response())

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-003"
    assert [hospital.hospital_id for hospital in response.eligible_hospitals] == [
        "HOSP-003",
        "HOSP-005",
    ]
