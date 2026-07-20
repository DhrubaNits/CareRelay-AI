import pytest

from app.mcp.tools import (
    check_hospital_capacity,
    get_hospital_capabilities,
    get_transfer_eta,
    search_hospitals,
)


def test_mcp_hospital_search_excludes_sending_hospital() -> None:
    candidates = search_hospitals(
        currentHospitalId="HOSP-SENDING",
        requiredSpecialty="neurology",
        requiredProcedure="mechanical-thrombectomy",
        requiredBedType="neurological-icu",
    )

    assert all(candidate.hospitalId != "HOSP-SENDING" for candidate in candidates)
    assert any(candidate.hospitalId == "HOSP-GMCH" for candidate in candidates)


def test_mcp_capability_lookup_returns_hospital_evidence() -> None:
    evidence = get_hospital_capabilities("HOSP-GMCH")

    assert evidence.name == "Gauhati Medical College and Hospital"
    assert "neurology" in evidence.specialties
    assert "mechanical-thrombectomy" in evidence.supportedProcedures
    assert evidence.bedAvailability["neurological-icu"] == 2


def test_mcp_capacity_lookup_returns_synthetic_capacity_status() -> None:
    evidence = check_hospital_capacity("HOSP-NEMCARE", "neurological-icu")

    assert evidence.availableBeds == 0
    assert evidence.capacityStatus == "unavailable"
    assert evidence.synthetic is True


def test_mcp_eta_lookup_returns_receiving_hospital_eta() -> None:
    evidence = get_transfer_eta("HOSP-SENDING", "HOSP-HEALTH-CITY")

    assert evidence.currentHospitalId == "HOSP-SENDING"
    assert evidence.receivingHospitalId == "HOSP-HEALTH-CITY"
    assert evidence.etaMinutes == 23


def test_mcp_invalid_hospital_id_returns_useful_error() -> None:
    with pytest.raises(ValueError, match="HOSP-999"):
        get_hospital_capabilities("HOSP-999")
