import pytest

from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import get_hospital_service
from app.services.ranking_service import RecommendationUnsupportedError, recommend_hospitals


def stroke_request(**overrides: str) -> TransferRecommendationRequest:
    data = {
        "caseId": "CR-2026-001",
        "currentHospitalId": "HOSP-SENDING",
        "requiredSpecialty": "neurology",
        "requiredProcedure": "mechanical-thrombectomy",
        "requiredBedType": "neurological-icu",
        "urgency": "critical",
    }
    data.update(overrides)
    return TransferRecommendationRequest.model_validate(data)


def test_recommends_gmch_for_stroke_scenario() -> None:
    hospitals = get_hospital_service().list_hospitals()

    response = recommend_hospitals(stroke_request(), hospitals)

    assert response.recommended_hospital is not None
    assert response.recommended_hospital.hospital_id == "HOSP-GMCH"
    assert response.recommended_hospital.name == "Gauhati Medical College and Hospital"
    assert response.human_approval_required is True
    assert "synthetic" in response.data_disclaimer.lower()


def test_eligibility_rejections_include_explicit_reasons() -> None:
    hospitals = get_hospital_service().list_hospitals()

    response = recommend_hospitals(stroke_request(), hospitals)
    rejected_by_id = {
        rejected.hospital_id: rejected.reasons for rejected in response.rejected_hospitals
    }

    assert "sending hospital is excluded from candidate list" in rejected_by_id["HOSP-SENDING"]
    assert "Mechanical thrombectomy is not available." in rejected_by_id["HOSP-APOLLO"]
    assert "No Neurological ICU bed is currently available." in rejected_by_id["HOSP-NEMCARE"]


def test_ranking_orders_eligible_hospitals_by_score() -> None:
    hospitals = get_hospital_service().list_hospitals()

    response = recommend_hospitals(stroke_request(), hospitals)

    assert [hospital.hospital_id for hospital in response.eligible_hospitals] == [
        "HOSP-GMCH",
        "HOSP-HEALTH-CITY",
    ]
    assert response.eligible_hospitals[0].score > response.eligible_hospitals[1].score


def test_unsupported_request_raises_useful_error() -> None:
    hospitals = get_hospital_service().list_hospitals()

    with pytest.raises(RecommendationUnsupportedError, match="procedure 'unsupported-procedure'"):
        recommend_hospitals(
            stroke_request(requiredProcedure="unsupported-procedure"),
            hospitals,
        )
