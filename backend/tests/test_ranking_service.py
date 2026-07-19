import pytest

from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import get_hospital_service
from app.services.ranking_service import RecommendationUnsupportedError, recommend_hospitals


def stroke_request(**overrides: str) -> TransferRecommendationRequest:
    data = {
        "caseId": "CR-2026-001",
        "currentHospitalId": "HOSP-001",
        "requiredSpecialty": "neurology",
        "requiredProcedure": "mechanical-thrombectomy",
        "requiredBedType": "neurological-icu",
        "urgency": "critical",
    }
    data.update(overrides)
    return TransferRecommendationRequest.model_validate(data)


def test_recommends_metro_neuro_centre_for_stroke_scenario() -> None:
    hospitals = get_hospital_service().list_hospitals()

    response = recommend_hospitals(stroke_request(), hospitals)

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-003"
    assert response.recommended_hospital.name == "Metro Neuro Centre"
    assert response.human_approval_required is True
    assert "synthetic" in response.data_disclaimer.lower()


def test_eligibility_rejections_include_explicit_reasons() -> None:
    hospitals = get_hospital_service().list_hospitals()

    response = recommend_hospitals(stroke_request(), hospitals)
    rejected_by_id = {
        rejected.hospital_id: rejected.reasons for rejected in response.rejected_hospitals
    }

    assert "sending hospital is excluded from candidate list" in rejected_by_id["HOSP-001"]
    assert "required procedure 'mechanical-thrombectomy' is unsupported" in rejected_by_id["HOSP-002"]
    assert "required bed type 'neurological-icu' is unavailable" in rejected_by_id["HOSP-004"]


def test_ranking_orders_eligible_hospitals_by_score() -> None:
    hospitals = get_hospital_service().list_hospitals()

    response = recommend_hospitals(stroke_request(), hospitals)

    assert [hospital.hospital_id for hospital in response.eligible_hospitals] == [
        "HOSP-003",
        "HOSP-005",
    ]
    assert response.eligible_hospitals[0].score > response.eligible_hospitals[1].score


def test_unsupported_request_raises_useful_error() -> None:
    hospitals = get_hospital_service().list_hospitals()

    with pytest.raises(RecommendationUnsupportedError, match="procedure 'unsupported-procedure'"):
        recommend_hospitals(
            stroke_request(requiredProcedure="unsupported-procedure"),
            hospitals,
        )
