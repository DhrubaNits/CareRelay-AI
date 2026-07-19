import json
import logging
from collections.abc import Callable
from dataclasses import dataclass

from openai import (
    APIConnectionError,
    APIStatusError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
)
from pydantic import BaseModel

from app.config import DEFAULT_OPENAI_MODEL, Settings, load_settings
from app.mcp.client import (
    McpHospitalIntelligenceClient,
    get_mcp_hospital_intelligence_client,
)
from app.models.transfer import (
    RecommendationEvidence,
    RecommendationExplanation,
    TransferRecommendationRequest,
    TransferRecommendationResponse,
)
from app.services.ranking_service import DATA_DISCLAIMER

FALLBACK_SOURCE = (
    "Deterministic fallback - configure OPENAI_API_KEY for GPT-5.6 explanation."
)

logger = logging.getLogger(__name__)


class AiStatus:
    SUCCESS = "success"
    NOT_CONFIGURED = "not_configured"
    AUTHENTICATION_FAILED = "authentication_failed"
    MODEL_UNAVAILABLE = "model_unavailable"
    BILLING_OR_QUOTA_ERROR = "billing_or_quota_error"
    RATE_LIMITED = "rate_limited"
    INVALID_REQUEST = "invalid_request"
    CONNECTION_FAILED = "connection_failed"
    STRUCTURED_OUTPUT_FAILED = "structured_output_failed"
    UNKNOWN_ERROR = "unknown_error"


@dataclass(frozen=True)
class OpenAIDiagnostic:
    stage: str
    ai_status: str
    exception_class: str | None = None
    http_status: int | None = None
    error_type: str | None = None
    error_code: str | None = None
    request_id: str | None = None
    message: str | None = None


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
        settings: Settings | None = None,
        client_factory: Callable[..., OpenAI] = OpenAI,
        mcp_client: McpHospitalIntelligenceClient | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        self.model = self.settings.openai_model or DEFAULT_OPENAI_MODEL
        self._client_factory = client_factory
        self._mcp_client = mcp_client or get_mcp_hospital_intelligence_client()

    def explain(
        self,
        request: TransferRecommendationRequest,
        deterministic_response: TransferRecommendationResponse,
    ) -> TransferRecommendationResponse:
        evidence = self._collect_evidence(request, deterministic_response)

        if not self.settings.has_openai_api_key:
            explanation = build_deterministic_fallback(
                deterministic_response=deterministic_response,
                evidence=evidence,
                source=FALLBACK_SOURCE,
                model_name=self.model,
                ai_status=AiStatus.NOT_CONFIGURED,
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
            diagnostic = classify_openai_exception(exc, stage=_stage_from_exception(exc))
            log_openai_diagnostic(diagnostic, self.model, self.settings.has_openai_api_key)
            explanation = build_deterministic_fallback(
                deterministic_response=deterministic_response,
                evidence=evidence,
                source="Deterministic fallback - GPT-5.6 explanation unavailable.",
                model_name=self.model,
                ai_status=diagnostic.ai_status,
            )
            return _attach_explanation(deterministic_response, explanation, evidence)

    def _collect_evidence(
        self,
        request: TransferRecommendationRequest,
        deterministic_response: TransferRecommendationResponse,
    ) -> RecommendationEvidence:
        try:
            return self._mcp_client.collect_recommendation_evidence(
                request,
                deterministic_response,
            ).evidence
        except Exception as exc:
            logger.warning(
                "MCP evidence collection failed; using deterministic response evidence only: %s",
                exc.__class__.__name__,
            )
            return build_minimal_deterministic_evidence(request, deterministic_response)

    def _create_client(self) -> OpenAI:
        try:
            return self._client_factory(
                api_key=self.settings.openai_api_key,
                timeout=self.settings.ai_request_timeout_seconds,
            )
        except TypeError:
            return self._client_factory(api_key=self.settings.openai_api_key)
        except Exception as exc:
            setattr(exc, "_carerelay_stage", "client_creation")
            raise

    def _generate_gpt_explanation(
        self,
        request: TransferRecommendationRequest,
        deterministic_response: TransferRecommendationResponse,
        evidence: RecommendationEvidence,
    ) -> RecommendationExplanation:
        client = self._create_client()
        try:
            client.models.retrieve(self.model)
        except Exception as exc:
            setattr(exc, "_carerelay_stage", "model_access_check")
            raise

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
        try:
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
        except Exception as exc:
            setattr(exc, "_carerelay_stage", "structured-output_generation")
            raise

        parsed = getattr(parsed_response, "output_parsed", None)
        if parsed is None:
            exc = RuntimeError("OpenAI response did not include parsed structured output.")
            setattr(exc, "_carerelay_stage", "parsed-output_extraction")
            raise exc

        return RecommendationExplanation(
            **parsed.model_dump(),
            generatedByAI=True,
            source=f"GPT-5.6 structured explanation via OpenAI Responses API ({self.model}).",
            modelName=self.model,
            aiStatus=AiStatus.SUCCESS,
        )


def get_explanation_service() -> ExplanationService:
    return ExplanationService()


def classify_openai_exception(exc: Exception, stage: str) -> OpenAIDiagnostic:
    http_status = getattr(exc, "status_code", None)
    request_id = getattr(exc, "request_id", None)
    body = getattr(exc, "body", None)
    error_type = _body_value(body, "type") or getattr(exc, "type", None)
    error_code = _body_value(body, "code") or getattr(exc, "code", None)
    message = sanitize_error_message(str(exc))

    if isinstance(exc, AuthenticationError):
        ai_status = AiStatus.AUTHENTICATION_FAILED
    elif isinstance(exc, PermissionDeniedError) or isinstance(exc, NotFoundError):
        ai_status = AiStatus.MODEL_UNAVAILABLE
    elif isinstance(exc, RateLimitError):
        ai_status = (
            AiStatus.BILLING_OR_QUOTA_ERROR
            if error_code in {"insufficient_quota", "billing_not_active", "quota_exceeded"}
            else AiStatus.RATE_LIMITED
        )
    elif isinstance(exc, BadRequestError):
        ai_status = AiStatus.INVALID_REQUEST
    elif isinstance(exc, APIConnectionError):
        ai_status = AiStatus.CONNECTION_FAILED
    elif isinstance(exc, APIStatusError):
        if http_status in {401, 403}:
            ai_status = AiStatus.AUTHENTICATION_FAILED if http_status == 401 else AiStatus.MODEL_UNAVAILABLE
        elif http_status == 404:
            ai_status = AiStatus.MODEL_UNAVAILABLE
        elif http_status == 429:
            ai_status = AiStatus.RATE_LIMITED
        elif http_status == 400:
            ai_status = AiStatus.INVALID_REQUEST
        else:
            ai_status = AiStatus.UNKNOWN_ERROR
    elif stage in {"structured-output_generation", "parsed-output_extraction"}:
        ai_status = AiStatus.STRUCTURED_OUTPUT_FAILED
    else:
        ai_status = AiStatus.UNKNOWN_ERROR

    return OpenAIDiagnostic(
        stage=stage,
        ai_status=ai_status,
        exception_class=exc.__class__.__name__,
        http_status=http_status,
        error_type=error_type,
        error_code=error_code,
        request_id=request_id,
        message=message,
    )


def log_openai_diagnostic(
    diagnostic: OpenAIDiagnostic,
    configured_model: str,
    api_key_present: bool,
) -> None:
    logger.warning(
        "OpenAI explanation failed",
        extra={
            "openai_stage": diagnostic.stage,
            "openai_exception_class": diagnostic.exception_class,
            "openai_http_status": diagnostic.http_status,
            "openai_error_type": diagnostic.error_type,
            "openai_error_code": diagnostic.error_code,
            "openai_request_id": diagnostic.request_id,
            "openai_model": configured_model,
            "openai_api_key_present": api_key_present,
            "ai_status": diagnostic.ai_status,
        },
    )


def build_minimal_deterministic_evidence(
    request: TransferRecommendationRequest,
    deterministic_response: TransferRecommendationResponse,
) -> RecommendationEvidence:
    recommended = deterministic_response.recommendedHospital
    return RecommendationEvidence(
        requiredSpecialty=request.required_specialty,
        requiredProcedure=request.required_procedure,
        requiredBedType=request.required_bed_type,
        recommendedHospitalCapabilityStatus="deterministic recommendation evidence only"
        if recommended
        else None,
        availableRequiredBeds=recommended.availableRequiredBeds if recommended else None,
        transferAcceptance=recommended.acceptingTransfers if recommended else None,
        etaMinutes=recommended.etaMinutes if recommended else None,
        rejectedHospitalReasons={
            hospital.name: hospital.reasons
            for hospital in deterministic_response.rejectedHospitals
        },
        syntheticTransferProtocol=[
            "Confirm clinician-specified operational requirements.",
            "Review deterministic ranking and rejection evidence.",
            "Require qualified human review before any transfer action.",
        ],
        mcpToolsUsed=[],
        mcpProtocolBoundaryUsed=False,
    )


def build_deterministic_fallback(
    deterministic_response: TransferRecommendationResponse,
    evidence: RecommendationEvidence,
    source: str,
    model_name: str,
    ai_status: str,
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
        aiStatus=ai_status,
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
            "aiStatus": explanation.aiStatus,
            "explanationModel": explanation.modelName,
            "evidence": evidence,
        }
    )


def _stage_from_exception(exc: Exception) -> str:
    return getattr(exc, "_carerelay_stage", "unknown")


def _body_value(body: object, key: str) -> str | None:
    if isinstance(body, dict):
        nested_error = body.get("error")
        if isinstance(nested_error, dict) and key in nested_error:
            value = nested_error.get(key)
            return str(value) if value is not None else None
        value = body.get(key)
        return str(value) if value is not None else None
    return None


def sanitize_error_message(message: str) -> str:
    return message.replace("\n", " ")[:300]
