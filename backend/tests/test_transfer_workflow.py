from app.services.hospital_service import get_transfer_repository


def _snapshot() -> dict:
    return {"caseId": "CR-TEST-001", "eligibleHospitals": [{"hospitalId": "HOSP-003", "name": "Metro Neuro Centre", "etaMinutes": 24, "score": 91, "scoreBreakdown": {"specialtyMatch": 40, "procedureMatch": 25, "bedAvailability": 10, "acceptingTransfers": 10, "eta": 6}, "availableRequiredBeds": 2, "acceptingTransfers": True, "capabilitySummary": ["neuro-interventional-suite"]}, {"hospitalId": "HOSP-005", "name": "Regional Advanced Care Hospital", "etaMinutes": 42, "score": 80, "scoreBreakdown": {"specialtyMatch": 40, "procedureMatch": 25, "bedAvailability": 5, "acceptingTransfers": 10, "eta": 3}, "availableRequiredBeds": 1, "acceptingTransfers": True, "capabilitySummary": []}], "recommendedHospital": {"hospitalId": "HOSP-003", "name": "Metro Neuro Centre", "etaMinutes": 24, "score": 91, "scoreBreakdown": {"specialtyMatch": 40, "procedureMatch": 25, "bedAvailability": 10, "acceptingTransfers": 10, "eta": 6}, "availableRequiredBeds": 2, "acceptingTransfers": True, "capabilitySummary": []}, "rejectedHospitals": [], "humanApprovalRequired": True, "dataDisclaimer": "synthetic", "generatedByAI": False, "aiStatus": "not_configured"}


def _request() -> dict:
    return {"caseId": "CR-TEST-001", "currentHospitalId": "HOSP-001", "requiredSpecialty": "neurology", "requiredProcedure": "mechanical-thrombectomy", "requiredBedType": "neurological-icu", "urgency": "critical"}


def test_session_persists_approval_and_idempotent_reservation() -> None:
    repository = get_transfer_repository(); repository.reset_demo()
    session_id = repository.create_session(_request(), _snapshot())
    created = repository.get_session(session_id)
    assert created and created["status"] == "recommendation_ready"
    approved = repository.approve(session_id, "HOSP-003")
    assert approved["status"] == "approved"
    reserved, repeated = repository.reserve(session_id, "HOSP-003", "neurological-icu")
    again, idempotent = repository.reserve(session_id, "HOSP-003", "neurological-icu")
    assert not repeated and idempotent and reserved["reservation_reference"] == again["reservation_reference"]
    assert repository.capacities_for("HOSP-003")["neurological-icu"] == 1
    notified, _ = repository.notify(session_id)
    repeat_notification, idempotent_notification = repository.notify(session_id)
    assert notified["notification_status"] == "simulated-delivered"
    assert idempotent_notification and repeat_notification["status"] == "notified"
    assert [event["event_type"] for event in repeat_notification["events"]][-1] == "notification_delivered"
    repository.reset_demo()
