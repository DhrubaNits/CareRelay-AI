from app.models.hospital import Hospital
from app.models.transfer import (
    EligibleHospital,
    RejectedHospital,
    ScoreBreakdown,
    TransferRecommendationRequest,
    TransferRecommendationResponse,
)

DATA_DISCLAIMER = (
    "Real hospital names and publicly available geographic locations are used for demonstration context only. "
    "All patient identities, staff identities, hospital capabilities, bed capacity, availability, acceptance status, "
    "travel estimates, reservations, notifications, and transfer events are synthetic. CareRelay AI is not affiliated "
    "with the hospitals displayed."
)


class RecommendationUnsupportedError(ValueError):
    pass


def recommend_hospitals(
    request: TransferRecommendationRequest,
    hospitals: list[Hospital],
) -> TransferRecommendationResponse:
    _validate_supported_request(request, hospitals)

    eligible: list[EligibleHospital] = []
    rejected: list[RejectedHospital] = []

    for hospital in hospitals:
        reasons = _rejection_reasons(request, hospital)
        if reasons:
            rejected.append(
                RejectedHospital(
                    hospitalId=hospital.id,
                    name=hospital.name,
                    address=hospital.address,
                    latitude=hospital.latitude,
                    longitude=hospital.longitude,
                    etaMinutes=hospital.eta_minutes,
                    reasons=reasons,
                )
            )
            continue

        eligible.append(_score_hospital(request, hospital))

    eligible.sort(key=lambda item: (-item.score, item.eta_minutes or 9999, item.name))

    return TransferRecommendationResponse(
        caseId=request.case_id,
        eligibleHospitals=eligible,
        recommendedHospital=eligible[0] if eligible else None,
        rejectedHospitals=rejected,
        humanApprovalRequired=True,
        dataDisclaimer=DATA_DISCLAIMER,
    )


def _validate_supported_request(
    request: TransferRecommendationRequest,
    hospitals: list[Hospital],
) -> None:
    specialties = {specialty for hospital in hospitals for specialty in hospital.specialties}
    procedures = {
        procedure for hospital in hospitals for procedure in hospital.supported_procedures
    }
    bed_types = {bed_type for hospital in hospitals for bed_type in hospital.bed_availability}

    unsupported: list[str] = []
    if request.required_specialty not in specialties:
        unsupported.append(f"specialty '{request.required_specialty}'")
    if request.required_procedure not in procedures:
        unsupported.append(f"procedure '{request.required_procedure}'")
    if request.required_bed_type not in bed_types:
        unsupported.append(f"bed type '{request.required_bed_type}'")

    if unsupported:
        raise RecommendationUnsupportedError(
            "Unsupported transfer request for synthetic dataset: " + ", ".join(unsupported)
        )


def _rejection_reasons(
    request: TransferRecommendationRequest,
    hospital: Hospital,
) -> list[str]:
    reasons: list[str] = []

    if hospital.id == request.current_hospital_id:
        reasons.append("sending hospital is excluded from candidate list")
    if not hospital.active:
        reasons.append("hospital is not active")
    if not hospital.accepting_transfers:
        reasons.append("hospital is not accepting transfers")
    if request.required_specialty not in hospital.specialties:
        reasons.append(f"required specialty '{request.required_specialty}' is unavailable")
    if request.required_procedure not in hospital.supported_procedures:
        reasons.append("Mechanical thrombectomy is not available.")
    if hospital.bed_availability.get(request.required_bed_type, 0) <= 0:
        reasons.append("No Neurological ICU bed is currently available.")

    return reasons


def _score_hospital(
    request: TransferRecommendationRequest,
    hospital: Hospital,
) -> EligibleHospital:
    required_beds = hospital.bed_availability[request.required_bed_type]
    bed_score = min(required_beds, 3) / 3 * 15
    eta_score = _eta_score(hospital.eta_minutes)

    breakdown = ScoreBreakdown(
        specialtyMatch=40,
        procedureMatch=25,
        bedAvailability=round(bed_score, 2),
        acceptingTransfers=10,
        eta=eta_score,
    )
    total_score = (
        breakdown.specialty_match
        + breakdown.procedure_match
        + breakdown.bed_availability
        + breakdown.accepting_transfers
        + breakdown.eta
    )

    return EligibleHospital(
        hospitalId=hospital.id,
        name=hospital.name,
        address=hospital.address,
        latitude=hospital.latitude,
        longitude=hospital.longitude,
        etaMinutes=hospital.eta_minutes,
        score=round(total_score, 2),
        scoreBreakdown=breakdown,
        availableRequiredBeds=required_beds,
        acceptingTransfers=hospital.accepting_transfers,
        capabilitySummary=hospital.capabilities,
    )


def _eta_score(eta_minutes: int | None) -> float:
    if eta_minutes is None:
        return 0
    return round(max(0, 10 * (1 - eta_minutes / 60)), 2)
