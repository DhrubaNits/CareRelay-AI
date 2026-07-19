from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.main import app
from app.services.openai_service import ExplanationService, get_explanation_service

client = TestClient(app)


@pytest.fixture(autouse=True)
def use_deterministic_explanation_service() -> None:
    app.dependency_overrides[get_explanation_service] = lambda: ExplanationService(
        settings=Settings(openai_api_key=None)
    )
    yield
    app.dependency_overrides.clear()


def stroke_payload(**overrides: str) -> dict[str, str]:
    data = {
        "caseId": "CR-2026-001",
        "currentHospitalId": "HOSP-001",
        "requiredSpecialty": "neurology",
        "requiredProcedure": "mechanical-thrombectomy",
        "requiredBedType": "neurological-icu",
        "urgency": "critical",
    }
    data.update(overrides)
    return data


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_recommend_transfer_api_response() -> None:
    response = client.post("/api/transfers/recommend", json=stroke_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["caseId"] == "CR-2026-001"
    assert body["recommendedHospital"]["hospitalId"] == "HOSP-003"
    assert body["recommendedHospital"]["acceptingTransfers"] is True
    assert "neuro-interventional-suite" in body["recommendedHospital"]["capabilitySummary"]
    assert [hospital["hospitalId"] for hospital in body["eligibleHospitals"]] == [
        "HOSP-003",
        "HOSP-005",
    ]
    assert body["humanApprovalRequired"] is True
    assert "synthetic" in body["dataDisclaimer"].lower()
    assert body["generatedByAI"] is False
    assert body["aiStatus"] == "not_configured"
    assert body["explanation"]["generatedByAI"] is False
    assert "Deterministic fallback" in body["explanationSource"]
    assert body["evidence"]["requiredProcedure"] == "mechanical-thrombectomy"
    assert body["evidence"]["mcpProtocolBoundaryUsed"] is True
    assert any(
        rejected["hospitalId"] == "HOSP-002"
        and "required procedure 'mechanical-thrombectomy' is unsupported" in rejected["reasons"]
        for rejected in body["rejectedHospitals"]
    )


def test_cors_allows_vite_frontend_origin() -> None:
    response = client.options(
        "/api/transfers/recommend",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_invalid_current_hospital_id_returns_404() -> None:
    response = client.post(
        "/api/transfers/recommend",
        json=stroke_payload(currentHospitalId="HOSP-999"),
    )

    assert response.status_code == 404
    assert "HOSP-999" in response.json()["detail"]


def test_unsupported_request_returns_422() -> None:
    response = client.post(
        "/api/transfers/recommend",
        json=stroke_payload(requiredProcedure="unsupported-procedure"),
    )

    assert response.status_code == 422
    assert "unsupported-procedure" in response.json()["detail"]
