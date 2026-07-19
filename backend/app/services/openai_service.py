import json
import logging
import os
from collections.abc import Callable

from openai import OpenAI
from pydantic import BaseModel

from app.mcp.tools import (
    check_hospital_capacity,
    get_hospital_capabilities,
    get_transfer_eta,
    get_transfer_protocol,
    search_hospitals,
)
from app.models.transfer import (
    RecommendationEvidence,
    RecommendationExplanation,
    TransferRecommendationRequest,
    TransferRecommendationResponse,
)
from app.services.ranking_service import DATA_DISCLAIMER

DEFAULT_OPENAI_MODEL = "gpt-5.6"
FALLBACK_SOURCE = (
    "Deterministic fallback - configure OPENAI_API_KEY for GPT-5.6 explanation."
)

logger = logging.getLogger(__name__)


class GptRecommendationExplanation(BaseModel):
    recommendationSummary: str
    selectionReasons: list[str]
    rejectedHospitalSummary: list[str]
    operationalTradeoffs: list[str]
    coordinatorBriefing: str
    humanReviewStatement: str
    dataDisclaimer: str


class ExplanationService:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        client_factory: Callable[..., OpenAI] = OpenAI,
    ) -> None:
        self._api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
        self._client_factory = client_factory

    def explain(
        self,
        request: TransferRecommendationRequest,
        deterministic_response: TransferRecommendationResponse,
    ) -> TransferRecommendationResponse:
        evidence = build_recommendation_evidence(request, deterministic_response)

        if not self._api_key:
            explanation = build_deterministic_fallback(
                deterministic_response=deterministic_response,
                evidence=evidence,
                source=FALLBACK_SOURCE,
                model_name=self.model,
            )
            return _attach_explanation(deterministic_response, explanation, evidence)

        try:
            explanation = self._generate_gpt_explanation(
                request=request,
                deterministic_response=deterministic_response,
                evidence=evidence,
            )
            return _attach_explanation(deterministic_response, explanation, evidence)
        except Exception as exc:
            logger.warning("OpenAI explanation failed; using deterministic fallback: %s", exc)
            explanation = build_deterministic_fallback(
                deterministic_response=deterministic_response,
                evidence=evidence,
                source="Deterministic fallback - GPT-5.6 explanation unavailable.",
                model_name=self.model,
            )
            return _attach_explanation(deterministic_response, explanation, evidence)

    def _generate_gpt_explanation(
        self,
        request: TransferRecommendationRequest,
        deterministic_response: TransferRecommendationResponse,
        evidence: RecommendationEvidence,
    ) -> RecommendationExplanation:
        client = self._client_factory(api_key=self._api_key)
        payload = {
            "syntheticTransferRequest": request.model_dump(),
            "deterministicRecommendation": deterministic_response.recommendedHospital.model_dump()
            if deterministic_response.recommendedHospital
            else None,
            "deterministicEligibleHospitals": [
                hospital.model_dump() for hospital in deterministic_response.eligibleHospitals
            ],
            "deterministicRejectedHospitals": [
                hospital.model_dump() for hospital in deterministic_response.rejectedHospitals
            ],
            "evidence": evidence.model_dump(),
            "constraints": [
                "Do not diagnose.",
                "Do not give treatment instructions.",
                "Do not alter the deterministic recommendation.",
                "Do not introduce hospital facts not present in the supplied evidence.",
                "Mention that the result requires qualified human review.",
                "State that all hospital and capacity data is synthetic.",
                "Use clear operational language.",
            ],
        }
        parsed_response = client.responses.parse(
            model=self.model,
            instructions=(
                "You explain deterministic synthetic hospital transfer coordination results. "
                "You never diagnose, prescribe treatment, approve transfers, reserve beds, "
                "or override deterministic eligibility, scoring, ranking, or rejection rules."
            ),
            input=json.dumps(payload, indent=2),
            text_format=GptRecommendationExplanation,
        )
        parsed = getattr(parsed_response, "output_parsed", None)
        if parsed is None:
            raise RuntimeError("OpenAI response did not include parsed structured output.")

        return RecommendationExplanation(
            **parsed.model_dump(),
            generatedByAI=True,
            source=f"GPT-5.6 structured explanation via OpenAI Responses API ({self.model}).",
            modelName=self.model,
        )


def get_explanation_service() -> ExplanationService:
    return ExplanationService()


def build_recommendation_evidence(
    request: TransferRecommendationRequest,
    deterministic_response: TransferRecommendationResponse,
) -> RecommendationEvidence:
    protocol = get_transfer_protocol(
        requiredSpecialty=request.required_specialty,
        requiredProcedure=request.required_procedure,
        urgency=request.urgency,
    )
    search_hospitals(
        currentHospitalId=request.current_hospital_id,
        requiredSpecialty=request.required_specialty,
        requiredProcedure=request.required_procedure,
        requiredBedType=request.required_bed_type,
    )

    recommended = deterministic_response.recommendedHospital
    capability_status: str | None = None
    available_beds: int | None = None
    transfer_acceptance: bool | None = None
    eta_minutes: int | None = None

    if recommended is not None:
        capability = get_hospital_capabilities(hospitalId=recommended.hospitalId)
        capacity = check_hospital_capacity(
            hospitalId=recommended.hospitalId,
            requiredBedType=request.required_bed_type,
        )
        eta = get_transfer_eta(
            currentHospitalId=request.current_hospital_id,
            receivingHospitalId=recommended.hospitalId,
        )
        capability_status = (
            "active, accepting transfers, specialty and procedure supported"
            if capability.active
            and capability.acceptingTransfers
            and request.required_specialty in capability.specialties
            and request.required_procedure in capability.supportedProcedures
            else "capability mismatch"
        )
        available_beds = capacity.availableBeds
        transfer_acceptance = capability.acceptingTransfers
        eta_minutes = eta.etaMinutes

    return RecommendationEvidence(
        requiredSpecialty=request.required_specialty,
        requiredProcedure=request.required_procedure,
        requiredBedType=request.required_bed_type,
        recommendedHospitalCapabilityStatus=capability_status,
        availableRequiredBeds=available_beds,
        transferAcceptance=transfer_acceptance,
        etaMinutes=eta_minutes,
        rejectedHospitalReasons={
            hospital.name: hospital.reasons
            for hospital in deterministic_response.rejectedHospitals
        },
        syntheticTransferProtocol=protocol.protocol,
        mcpToolsUsed=[
            "search_hospitals",
            "get_hospital_capabilities",
            "check_hospital_capacity",
            "get_transfer_eta",
            "get_transfer_protocol",
        ],
    )


def build_deterministic_fallback(
    deterministic_response: TransferRecommendationResponse,
    evidence: RecommendationEvidence,
    source: str,
    model_name: str,
) -> RecommendationExplanation:
    recommended = deterministic_response.recommendedHospital
    if recommended is None:
        summary = "No eligible synthetic receiving hospital was found."
        selection_reasons = [
            "The deterministic ranking engine found no hospital meeting every required rule."
        ]
        briefing = (
            "Review the rejected hospitals and adjust only clinician-confirmed operational "
            "requirements if new synthetic information is supplied."
        )
    else:
        summary = (
            f"{recommended.name} remains the recommended receiving hospital because the "
            "deterministic ranking engine selected it from eligible synthetic hospitals."
        )
        selection_reasons = [
            f"Required specialty: {evidence.requiredSpecialty}.",
            f"Required procedure: {evidence.requiredProcedure}.",
            f"Required bed type: {evidence.requiredBedType}.",
            f"Available required beds: {evidence.availableRequiredBeds}.",
            f"Transfer acceptance: {'accepting' if evidence.transferAcceptance else 'not accepting'}.",
            f"ETA: {evidence.etaMinutes} minutes.",
        ]
        briefing = (
            f"Coordinator briefing: present {recommended.name} as the deterministic recommendation, "
            "review the rejected-hospital reasons, and obtain qualified human approval before any "
            "future simulated reservation step."
        )

    rejected_summary = [
        f"{hospital}: {'; '.join(reasons)}"
        for hospital, reasons in evidence.rejectedHospitalReasons.items()
    ]
    tradeoffs = [
        "The nearest hospital can be rejected when it lacks the required procedure or capacity.",
        "Only eligible hospitals are ranked; deterministic rules exclude ineligible options first.",
        "Longer ETA can lower rank even when capability requirements are met.",
    ]

    return RecommendationExplanation(
        recommendationSummary=summary,
        selectionReasons=selection_reasons,
        rejectedHospitalSummary=rejected_summary,
        operationalTradeoffs=tradeoffs,
        coordinatorBriefing=briefing,
        humanReviewStatement=(
            "Qualified clinical and operational review is required before any transfer action."
        ),
        dataDisclaimer=DATA_DISCLAIMER,
        generatedByAI=False,
        source=source,
        modelName=model_name,
    )


def _attach_explanation(
    response: TransferRecommendationResponse,
    explanation: RecommendationExplanation,
    evidence: RecommendationEvidence,
) -> TransferRecommendationResponse:
    return response.model_copy(
        update={
            "explanation": explanation,
            "explanationSource": explanation.source,
            "generatedByAI": explanation.generatedByAI,
            "explanationModel": explanation.modelName,
            "evidence": evidence,
        }
    )
