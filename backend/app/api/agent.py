from fastapi import APIRouter, Depends, HTTPException

from app.models.agent import AgentCoordinationResponse
from app.models.transfer import TransferRecommendationRequest
from app.services.hospital_service import HospitalService, get_hospital_service, get_transfer_repository
from app.services.ranking_service import RecommendationUnsupportedError, recommend_hospitals
from app.services.transfer_agent_service import (
    FALLBACK_RATIONALE,
    TransferAgentService,
    fallback_agent_run_id,
    get_transfer_agent_service,
)

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/coordinate", response_model=AgentCoordinationResponse)
def coordinate_transfer(
    request: TransferRecommendationRequest,
    hospitals: HospitalService = Depends(get_hospital_service),
    agent_service: TransferAgentService = Depends(get_transfer_agent_service),
) -> AgentCoordinationResponse:
    if hospitals.get_hospital(request.current_hospital_id) is None:
        raise HTTPException(status_code=404, detail="The sending hospital was not found.")
    try:
        deterministic = recommend_hospitals(request, hospitals.list_hospitals())
    except RecommendationUnsupportedError as exc:
        raise HTTPException(status_code=422, detail="The submitted transfer requirements are not supported.") from exc

    result, mode = agent_service.coordinate(request, deterministic)
    rank_one = deterministic.recommended_hospital
    run_id = result.agent_run_id if result else fallback_agent_run_id()
    rationale = result.rationale if result else FALLBACK_RATIONALE
    evidence = result.evidence_reviewed if result else [
        "Receiving facilities reviewed", "Required capabilities verified",
        "Capacity and transfer status checked", "Eligibility criteria applied",
    ]
    excluded = result.excluded_hospitals if result else [h.name for h in deterministic.rejected_hospitals]
    tool_count = result.tool_calls_completed if result else 0

    repository = get_transfer_repository()
    session_id = repository.create_session(request.model_dump(), deterministic.model_dump())
    repository.record_agent_run(session_id, run_id, mode, rank_one.hospital_id if rank_one else None,
                                rationale, tool_count)
    recommendation = deterministic.model_copy(update={"transferSessionId": session_id})
    return AgentCoordinationResponse(
        transferSessionId=session_id, agentRunId=run_id, coordinationMode=mode,
        recommendation=recommendation, rationale=rationale, evidenceReviewed=evidence,
        excludedHospitals=excluded, toolCallsCompleted=tool_count,
    )
