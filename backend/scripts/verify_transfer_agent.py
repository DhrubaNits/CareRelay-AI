"""Run one real CareRelay Transfer Coordination Agent request."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import load_settings
from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import get_hospital_service
from app.services.ranking_service import recommend_hospitals
from app.services.transfer_agent_service import TransferAgentService


def main() -> int:
    settings = load_settings()
    if not settings.has_openai_api_key:
        print("FAIL: OPENAI_API_KEY is not configured; real agent verification was not run.")
        return 1
    print(f"Configured model: {settings.agent_model}")
    request = TransferRecommendationRequest.model_validate({
        "caseId": "CR-REAL-AGENT-VERIFY", "currentHospitalId": "HOSP-SENDING",
        "requiredSpecialty": "neurology", "requiredProcedure": "mechanical-thrombectomy",
        "requiredBedType": "neurological-icu", "urgency": "critical",
    })
    deterministic = recommend_hospitals(request, get_hospital_service().list_hospitals())
    result, mode = TransferAgentService(settings=settings).coordinate(request, deterministic)
    if mode != "openai_agent" or result is None:
        print("FAIL: real OpenAI agent did not execute successfully (check authentication, quota, and model access).")
        return 2
    rank_one = deterministic.recommended_hospital
    if result.tool_calls_completed < 1 or not rank_one or result.recommended_hospital_id != rank_one.hospital_id:
        print("FAIL: agent verification guardrails were not satisfied.")
        return 3
    if result.required_human_approval is not True:
        print("FAIL: agent did not preserve the human-approval boundary.")
        return 4
    print("PASS: real OpenAI agent executed")
    print(f"model used: {settings.agent_model}")
    print(f"number of tool calls: {result.tool_calls_completed}")
    print(f"recommended hospital: {result.recommended_hospital_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
