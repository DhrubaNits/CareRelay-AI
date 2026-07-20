from app.services.hospital_service import get_transfer_repository


def _hospital(hospital_id: str, name: str, eta: int, beds: int) -> dict:
    return {"hospitalId": hospital_id, "name": name, "etaMinutes": eta, "score": 90,
            "scoreBreakdown": {"specialtyMatch": 40, "procedureMatch": 25, "bedAvailability": 10, "acceptingTransfers": 10, "eta": 5},
            "availableRequiredBeds": beds, "acceptingTransfers": True, "capabilitySummary": ["Mechanical thrombectomy"]}


def _snapshot() -> dict:
    gmch = _hospital("HOSP-GMCH", "Gauhati Medical College and Hospital", 14, 2)
    health_city = _hospital("HOSP-HEALTH-CITY", "Health City Hospital Guwahati", 23, 1)
    return {"caseId": "CR-TEST-001", "eligibleHospitals": [gmch, health_city], "recommendedHospital": gmch,
            "rejectedHospitals": [], "humanApprovalRequired": True, "dataDisclaimer": "synthetic", "generatedByAI": False, "aiStatus": "not_configured"}


def _request() -> dict:
    return {"caseId": "CR-TEST-001", "currentHospitalId": "HOSP-SENDING", "requiredSpecialty": "neurology",
            "requiredProcedure": "mechanical-thrombectomy", "requiredBedType": "neurological-icu", "urgency": "critical"}


def test_session_persists_approval_and_idempotent_reservation() -> None:
    repository = get_transfer_repository(); repository.reset_demo()
    session_id = repository.create_session(_request(), _snapshot())
    created = repository.get_session(session_id)
    assert created and created["status"] == "recommendation_ready"
    approved = repository.approve(session_id, "HOSP-GMCH")
    assert approved["status"] == "approved"
    reserved, repeated = repository.reserve(session_id, "HOSP-GMCH", "neurological-icu")
    again, idempotent = repository.reserve(session_id, "HOSP-GMCH", "neurological-icu")
    assert not repeated and idempotent and reserved["reservation_reference"] == again["reservation_reference"]
    assert repository.capacities_for("HOSP-GMCH")["neurological-icu"] == 1
    notified, _ = repository.notify(session_id)
    repeat_notification, idempotent_notification = repository.notify(session_id)
    assert notified["notification_status"] == "simulated-delivered"
    assert idempotent_notification and repeat_notification["status"] == "notified"
    assert [event["event_type"] for event in repeat_notification["events"]][-1] == "notification_delivered"
    repository.reset_demo()
