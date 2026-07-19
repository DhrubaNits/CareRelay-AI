from fastapi import APIRouter, Depends, HTTPException, status

from app.config import load_settings
from app.mcp.client import McpHospitalIntelligenceClient, get_mcp_hospital_intelligence_client
from app.models.transfer import (ApprovalRequest, SimulatedNotificationResponse, TransferHandoffResponse, TransferRecommendationRequest, TransferRecommendationResponse, TransferSessionResponse)
from app.services.hospital_service import HospitalService, get_hospital_service, get_transfer_repository
from app.services.openai_service import ExplanationService, get_explanation_service
from app.services.ranking_service import DATA_DISCLAIMER, RecommendationUnsupportedError, recommend_hospitals

router = APIRouter(prefix="/api/transfers", tags=["transfers"])
SUPPORTED_ROLES = {"transfer-coordinator", "clinician", "supervisor"}


def _session_response(data: dict) -> TransferSessionResponse:
    return TransferSessionResponse(transferSessionId=data["id"], caseId=data["case_id"], currentHospitalId=data["current_hospital_id"], recommendedHospitalId=data["recommended_hospital_id"], selectedHospitalId=data["selected_hospital_id"], status=data["status"], createdAt=data["created_at"], updatedAt=data["updated_at"], approvedAt=data["approved_at"], reservedAt=data["reserved_at"], reservationReference=data["reservation_reference"], notificationStatus=data["notification_status"], recommendation=TransferRecommendationResponse.model_validate(data["recommendation"]), timeline=[{"eventType": event["event_type"], "message": event["message"], "source": event["source"], "timestamp": event["created_at"]} for event in data["events"]])


@router.post("/recommend", response_model=TransferRecommendationResponse)
def recommend_transfer(transfer_request: TransferRecommendationRequest, hospital_service: HospitalService = Depends(get_hospital_service), explanation_service: ExplanationService = Depends(get_explanation_service)) -> TransferRecommendationResponse:
    hospitals = hospital_service.list_hospitals()
    if hospital_service.get_hospital(transfer_request.current_hospital_id) is None:
        raise HTTPException(status_code=404, detail=f"Current hospital ID '{transfer_request.current_hospital_id}' was not found.")
    try:
        response = explanation_service.explain(transfer_request, recommend_hospitals(transfer_request, hospitals))
    except RecommendationUnsupportedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session_id = get_transfer_repository().create_session(transfer_request.model_dump(), response.model_dump())
    return response.model_copy(update={"transferSessionId": session_id})


@router.get("/{transfer_session_id}", response_model=TransferSessionResponse)
def get_transfer(transfer_session_id: str) -> TransferSessionResponse:
    data = get_transfer_repository().get_session(transfer_session_id)
    if not data: raise HTTPException(status_code=404, detail="Transfer session was not found.")
    return _session_response(data)


@router.post("/{transfer_session_id}/approve", response_model=TransferSessionResponse)
def approve_transfer(transfer_session_id: str, approval: ApprovalRequest) -> TransferSessionResponse:
    if not approval.acknowledgementAccepted: raise HTTPException(status_code=422, detail="Human-review acknowledgement must be accepted before approval.")
    if approval.approvedByRole not in SUPPORTED_ROLES: raise HTTPException(status_code=422, detail="approvedByRole must be transfer-coordinator, clinician, or supervisor.")
    existing = get_transfer_repository().get_session(transfer_session_id)
    if not existing: raise HTTPException(status_code=404, detail="Transfer session was not found.")
    eligible = existing["recommendation"]["eligibleHospitals"]
    selected = next((item for item in eligible if item["hospitalId"] == approval.selectedHospitalId), None)
    if not selected: raise HTTPException(status_code=422, detail="Selected hospital is not in the deterministic eligible-hospital list and cannot be approved.")
    if approval.selectedHospitalId != existing["recommended_hospital_id"] and not (approval.operationalReason or "").strip(): raise HTTPException(status_code=422, detail="An operationalReason is required when approving an eligible hospital other than rank 1.")
    try: return _session_response(get_transfer_repository().approve(transfer_session_id, approval.selectedHospitalId))
    except ValueError as exc: raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{transfer_session_id}/reserve", response_model=TransferSessionResponse)
def reserve_transfer(transfer_session_id: str, mcp_client: McpHospitalIntelligenceClient = Depends(get_mcp_hospital_intelligence_client)) -> TransferSessionResponse:
    repository = get_transfer_repository(); existing = repository.get_session(transfer_session_id)
    if not existing: raise HTTPException(status_code=404, detail="Transfer session was not found.")
    if existing["status"] not in {"approved", "reserved", "handoff_ready", "notified"}: raise HTTPException(status_code=409, detail="A simulated reservation is permitted only after human approval.")
    if existing["status"] == "approved":
        evidence = mcp_client.check_capacity(existing["selected_hospital_id"], existing["request"]["requiredBedType"])
        if evidence["availableBeds"] <= 0:
            result, _ = repository.reserve(transfer_session_id, existing["selected_hospital_id"], existing["request"]["requiredBedType"])
            return _session_response(result)
    try: data, _ = repository.reserve(transfer_session_id, existing["selected_hospital_id"], existing["request"]["requiredBedType"]); return _session_response(data)
    except ValueError as exc: raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/{transfer_session_id}/handoff", response_model=TransferHandoffResponse)
def get_handoff(transfer_session_id: str) -> TransferHandoffResponse:
    data = get_transfer_repository().get_session(transfer_session_id)
    if not data: raise HTTPException(status_code=404, detail="Transfer session was not found.")
    if data["status"] not in {"reserved", "handoff_ready", "notified"}: raise HTTPException(status_code=409, detail="Structured handoff is available after a successful simulated reservation.")
    request, recommendation = data["request"], data["recommendation"]; hospital = next(item for item in recommendation["eligibleHospitals"] if item["hospitalId"] == data["selected_hospital_id"])
    sections = [("Situation", f"Synthetic transfer case {data['case_id']} requires the clinician-confirmed {request['urgency']} transfer workflow."), ("Background", f"Sending facility: {data['current_hospital_id']}. This record contains synthetic operational data only."), ("Assessment Context", "CareRelay does not independently diagnose the patient or recommend treatment; required capability was clinician-confirmed."), ("Receiving-Facility Rationale", f"{hospital['name']} was selected through human approval from the deterministic eligible list."), ("Required Capability", f"{request['requiredSpecialty']}; {request['requiredProcedure']}; {request['requiredBedType']}."), ("Capacity Confirmation", f"Simulated capacity was rechecked through MCP before reservation. Reference: {data['reservation_reference']}."), ("Transfer Logistics", f"Synthetic ETA: {hospital['etaMinutes']} minutes. Coordinate using local operational processes."), ("Human Approval Record", f"Human review approved {hospital['name']} at {data['approved_at']}."), ("Data Disclaimer", DATA_DISCLAIMER)]
    return TransferHandoffResponse(transferSessionId=transfer_session_id, sections=[{"title": title, "content": content} for title, content in sections], dataDisclaimer=DATA_DISCLAIMER)


@router.post("/{transfer_session_id}/notify", response_model=SimulatedNotificationResponse)
def notify_transfer(transfer_session_id: str) -> SimulatedNotificationResponse:
    repository = get_transfer_repository()
    try: data, _ = repository.notify(transfer_session_id)
    except KeyError: raise HTTPException(status_code=404, detail="Transfer session was not found.")
    except ValueError as exc: raise HTTPException(status_code=409, detail=str(exc)) from exc
    hospital = next(item for item in data["recommendation"]["eligibleHospitals"] if item["hospitalId"] == data["selected_hospital_id"])
    return SimulatedNotificationResponse(transferSessionId=transfer_session_id, receivingHospital=hospital["name"], reservationReference=data["reservation_reference"], caseId=data["case_id"], requiredCapability=data["request"]["requiredProcedure"], etaMinutes=hospital["etaMinutes"], notificationTimestamp=data["updated_at"])


@router.post("/demo/reset", status_code=204)
def reset_demo() -> None:
    if load_settings().environment not in {"development", "test"}: raise HTTPException(status_code=404, detail="Demo reset is unavailable.")
    get_transfer_repository().reset_demo()
