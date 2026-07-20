import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import uuid4

from agents import Agent, RunConfig, RunContextWrapper, Runner, function_tool

from app.config import Settings, load_settings
from app.mcp.client import McpHospitalIntelligenceClient, get_mcp_hospital_intelligence_client
from app.models.agent import TransferCoordinationAgentResult
from app.models.transfer import TransferRecommendationRequest, TransferRecommendationResponse
from app.services.hospital_service import HospitalService, get_hospital_service
from app.services.ranking_service import recommend_hospitals

logger = logging.getLogger(__name__)

AGENT_NAME = "CareRelay Transfer Coordination Agent"
FALLBACK_RATIONALE = (
    "The receiving-hospital recommendation was prepared from the configured capability, "
    "capacity, transfer-status, ETA, and eligibility evidence for qualified human review."
)


class AgentRunner(Protocol):
    @staticmethod
    def run_sync(*args: Any, **kwargs: Any) -> Any: ...


@dataclass
class AgentToolContext:
    request: TransferRecommendationRequest
    deterministic: TransferRecommendationResponse
    mcp: McpHospitalIntelligenceClient
    hospitals: HospitalService
    tool_calls: list[str] = field(default_factory=list)

    def called(self, name: str) -> None:
        self.tool_calls.append(name)


@function_tool
def search_receiving_hospitals(ctx: RunContextWrapper[AgentToolContext]) -> str:
    """Search receiving hospitals for the submitted requirements, excluding the sending hospital."""
    ctx.context.called("search_receiving_hospitals")
    r = ctx.context.request
    return json.dumps(ctx.context.mcp.call_tool("search_hospitals", {
        "currentHospitalId": r.current_hospital_id, "requiredSpecialty": r.required_specialty,
        "requiredProcedure": r.required_procedure, "requiredBedType": r.required_bed_type,
    }))


@function_tool
def get_hospital_capabilities(ctx: RunContextWrapper[AgentToolContext], hospital_id: str) -> str:
    """Get authoritative configured specialties, procedures, and transfer-acceptance status."""
    ctx.context.called("get_hospital_capabilities")
    return json.dumps(ctx.context.mcp.call_tool("get_hospital_capabilities", {"hospitalId": hospital_id}))


@function_tool
def get_hospital_capacity(ctx: RunContextWrapper[AgentToolContext], hospital_id: str) -> str:
    """Get configured synthetic bed capacity for the required bed type."""
    ctx.context.called("get_hospital_capacity")
    return json.dumps(ctx.context.mcp.call_tool("check_hospital_capacity", {
        "hospitalId": hospital_id, "requiredBedType": ctx.context.request.required_bed_type,
    }))


@function_tool
def get_hospital_eta(ctx: RunContextWrapper[AgentToolContext], hospital_id: str) -> str:
    """Get configured synthetic ETA and public geographic context for a receiving hospital."""
    ctx.context.called("get_hospital_eta")
    return json.dumps(ctx.context.mcp.call_tool("get_transfer_eta", {
        "currentHospitalId": ctx.context.request.current_hospital_id, "receivingHospitalId": hospital_id,
    }))


@function_tool
def get_transfer_protocol(ctx: RunContextWrapper[AgentToolContext]) -> str:
    """Get the bounded transfer coordination and human-review protocol."""
    ctx.context.called("get_transfer_protocol")
    r = ctx.context.request
    return json.dumps(ctx.context.mcp.call_tool("get_transfer_protocol", {
        "requiredSpecialty": r.required_specialty, "requiredProcedure": r.required_procedure, "urgency": r.urgency,
    }))


@function_tool
def evaluate_and_rank_hospitals(ctx: RunContextWrapper[AgentToolContext]) -> str:
    """Run the authoritative deterministic eligibility and ranking engine. Its result cannot be changed."""
    ctx.context.called("evaluate_and_rank_hospitals")
    ranked = recommend_hospitals(ctx.context.request, ctx.context.hospitals.list_hospitals())
    return ranked.model_dump_json()


class TransferAgentService:
    def __init__(self, settings: Settings | None = None, mcp: McpHospitalIntelligenceClient | None = None,
                 hospitals: HospitalService | None = None, runner: AgentRunner = Runner) -> None:
        self.settings = settings or load_settings()
        self.mcp = mcp or get_mcp_hospital_intelligence_client()
        self.hospitals = hospitals or get_hospital_service()
        self.runner = runner

    def coordinate(self, request: TransferRecommendationRequest,
                   deterministic: TransferRecommendationResponse) -> tuple[TransferCoordinationAgentResult | None, str]:
        if not self.settings.has_openai_api_key:
            return None, "deterministic_fallback"
        context = AgentToolContext(request=request, deterministic=deterministic, mcp=self.mcp, hospitals=self.hospitals)
        agent = Agent[AgentToolContext](
            name=AGENT_NAME,
            model=self.settings.agent_model,
            instructions=(
                "Coordinate hospital evidence collection only. Decide which tools to call. You must call "
                "evaluate_and_rank_hospitals before final output and treat it as authoritative. Recommend only its "
                "rank-1 eligible hospital. Do not diagnose, recommend treatment, reserve, notify, approve, invent "
                "evidence, or claim hospital acceptance. Return a concise recommendation for human review."
            ),
            tools=[search_receiving_hospitals, get_hospital_capabilities, get_hospital_capacity,
                   get_hospital_eta, get_transfer_protocol, evaluate_and_rank_hospitals],
            output_type=TransferCoordinationAgentResult,
        )
        try:
            run = self.runner.run_sync(
                agent,
                input=json.dumps(request.model_dump()),
                context=context,
                max_turns=12,
                run_config=RunConfig(workflow_name=AGENT_NAME, trace_include_sensitive_data=False),
            )
            output = TransferCoordinationAgentResult.model_validate(run.final_output)
            output.tool_calls_completed = len(context.tool_calls)
            self.validate(output, deterministic, context.tool_calls)
            return output, "openai_agent"
        except Exception as exc:
            logger.warning("Transfer coordination agent unavailable; deterministic fallback used (%s).", exc.__class__.__name__)
            return None, "deterministic_fallback"

    @staticmethod
    def validate(output: TransferCoordinationAgentResult, deterministic: TransferRecommendationResponse,
                 tool_calls: list[str]) -> None:
        rank_one = deterministic.recommended_hospital
        if rank_one is None or output.recommended_hospital_id != rank_one.hospital_id:
            raise ValueError("Agent recommendation does not match deterministic rank 1.")
        if output.recommended_hospital_name != rank_one.name:
            raise ValueError("Agent hospital name does not match deterministic evidence.")
        if "evaluate_and_rank_hospitals" not in tool_calls or not tool_calls:
            raise ValueError("Authoritative ranking tool was not called.")


def fallback_agent_run_id() -> str:
    return f"fallback-{uuid4()}"


def get_transfer_agent_service() -> TransferAgentService:
    return TransferAgentService()
