import inspect
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import app
from app.models.agent import TransferCoordinationAgentResult
from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import get_hospital_service, get_transfer_repository
from app.services.ranking_service import recommend_hospitals
from app.services.transfer_agent_service import (
    TransferAgentService,
    get_transfer_agent_service,
    search_receiving_hospitals,
)


def request() -> TransferRecommendationRequest:
    return TransferRecommendationRequest.model_validate({
        "caseId": "CR-AGENT-001", "currentHospitalId": "HOSP-SENDING",
        "requiredSpecialty": "neurology", "requiredProcedure": "mechanical-thrombectomy",
        "requiredBedType": "neurological-icu", "urgency": "critical",
    })


def deterministic():
    get_transfer_repository().reset_demo()
    return recommend_hospitals(request(), get_hospital_service().list_hospitals())


def valid_output(**updates):
    data = {
        "agent_run_id": "agent-test-001", "recommended_hospital_id": "HOSP-GMCH",
        "recommended_hospital_name": "Gauhati Medical College and Hospital",
        "summary": "GMCH is the rank-1 eligible receiving hospital for human review.",
        "rationale": "GMCH meets the required configured criteria and ranks first.",
        "evidence_reviewed": ["capability", "capacity", "ETA", "transfer status"],
        "excluded_hospitals": ["Apollo Hospitals, Guwahati"],
        "required_human_approval": True, "proposed_next_action": "human_review",
        "warnings": [], "tool_calls_completed": 1,
    }
    data.update(updates)
    return TransferCoordinationAgentResult.model_validate(data)


class FakeRunner:
    output = valid_output()
    error: Exception | None = None

    @classmethod
    def run_sync(cls, _agent, input, *, context, **_kwargs):
        if cls.error:
            raise cls.error
        context.called("evaluate_and_rank_hospitals")
        return SimpleNamespace(final_output=cls.output)


def test_typed_output_enforces_human_review_boundary() -> None:
    assert valid_output().required_human_approval is True
    with pytest.raises(ValidationError):
        valid_output(required_human_approval=False)
    with pytest.raises(ValidationError):
        valid_output(proposed_next_action="reservation")
    with pytest.raises(ValidationError):
        valid_output(rationale="Reserve capacity now.")


def test_agent_cannot_override_deterministic_rank_one() -> None:
    with pytest.raises(ValueError, match="rank 1"):
        TransferAgentService.validate(
            valid_output(recommended_hospital_id="HOSP-HEALTH-CITY",
                         recommended_hospital_name="Health City Hospital Guwahati"),
            deterministic(), ["evaluate_and_rank_hospitals"],
        )


def test_valid_mocked_agents_sdk_run() -> None:
    FakeRunner.error = None
    result, mode = TransferAgentService(
        settings=Settings(openai_api_key="test", openai_agent_model="mock-model"), runner=FakeRunner,
    ).coordinate(request(), deterministic())
    assert mode == "openai_agent"
    assert result and result.recommended_hospital_id == "HOSP-GMCH"
    assert result.tool_calls_completed == 1


@pytest.mark.parametrize("error", [RuntimeError("model unavailable"), RuntimeError("quota exceeded")])
def test_agent_execution_failures_use_safe_fallback(error: Exception) -> None:
    FakeRunner.error = error
    result, mode = TransferAgentService(
        settings=Settings(openai_api_key="test", openai_agent_model="mock-model"), runner=FakeRunner,
    ).coordinate(request(), deterministic())
    assert result is None
    assert mode == "deterministic_fallback"
    FakeRunner.error = None


def test_agent_tools_delegate_to_mcp_protocol() -> None:
    service_source = inspect.getsource(__import__("app.services.transfer_agent_service", fromlist=["x"]))
    assert "mcp.call_tool" in service_source
    assert "app.mcp.tools" not in service_source


def test_coordinate_api_hides_errors_and_persists_agent_summary() -> None:
    class StubService:
        def coordinate(self, _request, _deterministic):
            return None, "deterministic_fallback"

    app.dependency_overrides[get_transfer_agent_service] = lambda: StubService()
    client = TestClient(app)
    response = client.post("/api/agent/coordinate", json=request().model_dump())
    app.dependency_overrides.clear()
    assert response.status_code == 200
    body = response.json()
    assert body["coordinationMode"] == "deterministic_fallback"
    assert body["recommendation"]["recommendedHospital"]["hospitalId"] == "HOSP-GMCH"
    assert body["requiresHumanApproval"] is True
    assert "error" not in str(body).lower()
    repository = get_transfer_repository()
    stored = repository.get_session(body["transferSessionId"])
    assert stored is not None
    assert any(event["event_type"] == "agent_coordination_completed" for event in stored["events"])
    with repository.connect() as connection:
        row = connection.execute("SELECT coordination_mode FROM agent_runs WHERE agent_run_id=?", (body["agentRunId"],)).fetchone()
    assert row and row["coordination_mode"] == "deterministic_fallback"


def test_agent_session_still_rejects_actions_before_approval() -> None:
    class StubService:
        def coordinate(self, _request, _deterministic):
            return None, "deterministic_fallback"
    app.dependency_overrides[get_transfer_agent_service] = lambda: StubService()
    client = TestClient(app)
    body = client.post("/api/agent/coordinate", json=request().model_dump()).json()
    session_id = body["transferSessionId"]
    assert client.post(f"/api/transfers/{session_id}/reserve").status_code == 409
    assert client.post(f"/api/transfers/{session_id}/notify").status_code == 409
    app.dependency_overrides.clear()
