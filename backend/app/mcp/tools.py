from pydantic import BaseModel

from app.models.hospital import Hospital
from app.services.hospital_service import HospitalService, get_hospital_service


class CandidateHospitalEvidence(BaseModel):
    hospitalId: str
    name: str
    etaMinutes: int | None
    active: bool
    acceptingTransfers: bool
    hasRequiredSpecialty: bool
    supportsRequiredProcedure: bool
    availableRequiredBeds: int
    capabilities: list[str]


class HospitalCapabilitiesEvidence(BaseModel):
    hospitalId: str
    name: str
    active: bool
    acceptingTransfers: bool
    specialties: list[str]
    supportedProcedures: list[str]
    bedAvailability: dict[str, int]
    capabilities: list[str]


class CapacityEvidence(BaseModel):
    hospitalId: str
    hospitalName: str
    requiredBedType: str
    availableBeds: int
    capacityStatus: str
    synthetic: bool = True


class EtaEvidence(BaseModel):
    currentHospitalId: str
    receivingHospitalId: str
    etaMinutes: int | None
    receivingHospitalName: str
    address: str
    latitude: float
    longitude: float
    synthetic: bool = True


class TransferProtocolEvidence(BaseModel):
    requiredSpecialty: str
    requiredProcedure: str
    urgency: str
    protocol: list[str]
    safetyNote: str
    synthetic: bool = True


def search_hospitals(
    currentHospitalId: str,
    requiredSpecialty: str,
    requiredProcedure: str,
    requiredBedType: str,
) -> list[CandidateHospitalEvidence]:
    service = get_hospital_service()
    _require_hospital(service, currentHospitalId)

    candidates: list[CandidateHospitalEvidence] = []
    for hospital in service.list_hospitals():
        if hospital.id == currentHospitalId:
            continue
        candidates.append(
            CandidateHospitalEvidence(
                hospitalId=hospital.id,
                name=hospital.name,
                etaMinutes=hospital.eta_minutes,
                active=hospital.active,
                acceptingTransfers=hospital.accepting_transfers,
                hasRequiredSpecialty=requiredSpecialty in hospital.specialties,
                supportsRequiredProcedure=requiredProcedure in hospital.supported_procedures,
                availableRequiredBeds=hospital.bed_availability.get(requiredBedType, 0),
                capabilities=hospital.capabilities,
            )
        )
    return candidates


def get_hospital_capabilities(
    hospitalId: str,
) -> HospitalCapabilitiesEvidence:
    hospital = _require_hospital(get_hospital_service(), hospitalId)
    return _capability_evidence(hospital)


def check_hospital_capacity(
    hospitalId: str,
    requiredBedType: str,
) -> CapacityEvidence:
    hospital = _require_hospital(get_hospital_service(), hospitalId)
    available_beds = hospital.bed_availability.get(requiredBedType, 0)
    return CapacityEvidence(
        hospitalId=hospital.id,
        hospitalName=hospital.name,
        requiredBedType=requiredBedType,
        availableBeds=available_beds,
        capacityStatus="available" if available_beds > 0 else "unavailable",
    )


def get_transfer_eta(
    currentHospitalId: str,
    receivingHospitalId: str,
) -> EtaEvidence:
    service = get_hospital_service()
    _require_hospital(service, currentHospitalId)
    receiving_hospital = _require_hospital(service, receivingHospitalId)
    return EtaEvidence(
        currentHospitalId=currentHospitalId,
        receivingHospitalId=receivingHospitalId,
        etaMinutes=receiving_hospital.eta_minutes,
        receivingHospitalName=receiving_hospital.name,
        address=receiving_hospital.address,
        latitude=receiving_hospital.latitude,
        longitude=receiving_hospital.longitude,
    )


def get_transfer_protocol(
    requiredSpecialty: str,
    requiredProcedure: str,
    urgency: str,
) -> TransferProtocolEvidence:
    return TransferProtocolEvidence(
        requiredSpecialty=requiredSpecialty,
        requiredProcedure=requiredProcedure,
        urgency=urgency,
        protocol=[
            "Confirm the clinician-specified receiving specialty, procedure, bed type, and urgency.",
            "Use synthetic registry evidence to identify operationally eligible receiving hospitals.",
            "Share deterministic rejection reasons and ranked eligible options with the coordinator.",
            "Request qualified clinical and operational review before any simulated approval step.",
        ],
        safetyNote=(
            "Synthetic operational protocol only; it does not provide diagnosis, treatment, "
            "dispatch, reservation, or real-world transfer instructions."
        ),
    )


def _capability_evidence(hospital: Hospital) -> HospitalCapabilitiesEvidence:
    return HospitalCapabilitiesEvidence(
        hospitalId=hospital.id,
        name=hospital.name,
        active=hospital.active,
        acceptingTransfers=hospital.accepting_transfers,
        specialties=hospital.specialties,
        supportedProcedures=hospital.supported_procedures,
        bedAvailability=hospital.bed_availability,
        capabilities=hospital.capabilities,
    )


def _require_hospital(service: HospitalService, hospital_id: str) -> Hospital:
    hospital = service.get_hospital(hospital_id)
    if hospital is None:
        raise ValueError(f"Hospital ID '{hospital_id}' was not found in the synthetic registry.")
    return hospital
