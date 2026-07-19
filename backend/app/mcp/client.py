import asyncio
import json
import os
from contextlib import suppress
from datetime import timedelta
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import BaseModel

from app.config import Settings, load_settings
from app.models.transfer import (
    RecommendationEvidence,
    TransferRecommendationRequest,
    TransferRecommendationResponse,
)


class McpEvidenceResult(BaseModel):
    evidence: RecommendationEvidence
    protocolBoundaryUsed: bool


class McpHospitalIntelligenceClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or load_settings()
        self._backend_dir = Path(__file__).resolve().parents[2]
        self._python_path = Path(__file__).resolve().parents[3] / ".venv" / "Scripts" / "python.exe"

    def collect_recommendation_evidence(
        self,
        request: TransferRecommendationRequest,
        deterministic_response: TransferRecommendationResponse,
    ) -> McpEvidenceResult:
        return asyncio.run(
            self._collect_recommendation_evidence(request, deterministic_response)
        )

    def check_capacity(self, hospital_id: str, required_bed_type: str) -> dict[str, Any]:
        return asyncio.run(self.call_tool("check_hospital_capacity", {"hospitalId": hospital_id, "requiredBedType": required_bed_type}))

    async def list_tools(self) -> list[str]:
        async with self._session() as session:
            tools = await session.list_tools()
            return [tool.name for tool in tools.tools]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any] | list[Any]:
        async with self._session() as session:
            return await self._call_tool(session, name, arguments)

    async def _collect_recommendation_evidence(
        self,
        request: TransferRecommendationRequest,
        deterministic_response: TransferRecommendationResponse,
    ) -> McpEvidenceResult:
        async with self._session() as session:
            protocol = await self._call_tool(
                session,
                "get_transfer_protocol",
                {
                    "requiredSpecialty": request.required_specialty,
                    "requiredProcedure": request.required_procedure,
                    "urgency": request.urgency,
                },
            )
            await self._call_tool(
                session,
                "search_hospitals",
                {
                    "currentHospitalId": request.current_hospital_id,
                    "requiredSpecialty": request.required_specialty,
                    "requiredProcedure": request.required_procedure,
                    "requiredBedType": request.required_bed_type,
                },
            )

            recommended = deterministic_response.recommendedHospital
            capability_status: str | None = None
            available_beds: int | None = None
            transfer_acceptance: bool | None = None
            eta_minutes: int | None = None

            if recommended is not None:
                capability = await self._call_tool(
                    session,
                    "get_hospital_capabilities",
                    {"hospitalId": recommended.hospitalId},
                )
                capacity = await self._call_tool(
                    session,
                    "check_hospital_capacity",
                    {
                        "hospitalId": recommended.hospitalId,
                        "requiredBedType": request.required_bed_type,
                    },
                )
                eta = await self._call_tool(
                    session,
                    "get_transfer_eta",
                    {
                        "currentHospitalId": request.current_hospital_id,
                        "receivingHospitalId": recommended.hospitalId,
                    },
                )
                capability_status = (
                    "active, accepting transfers, specialty and procedure supported"
                    if capability["active"]
                    and capability["acceptingTransfers"]
                    and request.required_specialty in capability["specialties"]
                    and request.required_procedure in capability["supportedProcedures"]
                    else "capability mismatch"
                )
                available_beds = capacity["availableBeds"]
                transfer_acceptance = capability["acceptingTransfers"]
                eta_minutes = eta["etaMinutes"]

            return McpEvidenceResult(
                protocolBoundaryUsed=True,
                evidence=RecommendationEvidence(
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
                    syntheticTransferProtocol=protocol["protocol"],
                    mcpToolsUsed=[
                        "search_hospitals",
                        "get_hospital_capabilities",
                        "check_hospital_capacity",
                        "get_transfer_eta",
                        "get_transfer_protocol",
                    ],
                    mcpProtocolBoundaryUsed=True,
                ),
            )

    def _session(self):
        params = StdioServerParameters(
            command=str(self._python_path),
            args=["-B", "-m", "app.mcp.server"],
            cwd=str(self._backend_dir),
        )
        return _McpSessionContext(params, self._settings.mcp_request_timeout_seconds)

    async def _call_tool(
        self,
        session: ClientSession,
        name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any] | list[Any]:
        result = await session.call_tool(
            name,
            arguments,
            read_timeout_seconds=timedelta(seconds=self._settings.mcp_request_timeout_seconds),
        )
        if result.isError:
            message = result.content[0].text if result.content else f"MCP tool '{name}' failed."
            raise RuntimeError(message)
        if result.structuredContent is not None:
            return result.structuredContent
        if result.content and hasattr(result.content[0], "text"):
            return json.loads(result.content[0].text)
        raise RuntimeError(f"MCP tool '{name}' returned no structured evidence.")


class _McpSessionContext:
    def __init__(self, params: StdioServerParameters, timeout_seconds: float) -> None:
        self._params = params
        self._timeout_seconds = timeout_seconds
        self._stdio_context = None
        self._session_context = None
        self._session: ClientSession | None = None
        self._errlog = None

    async def __aenter__(self) -> ClientSession:
        self._errlog = open(os.devnull, "w", encoding="utf-8")
        self._stdio_context = stdio_client(self._params, errlog=self._errlog)
        read, write = await asyncio.wait_for(
            self._stdio_context.__aenter__(),
            timeout=self._timeout_seconds,
        )
        self._session_context = ClientSession(read, write)
        self._session = await asyncio.wait_for(
            self._session_context.__aenter__(),
            timeout=self._timeout_seconds,
        )
        await asyncio.wait_for(self._session.initialize(), timeout=self._timeout_seconds)
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        if self._session_context is not None:
            with suppress(Exception):
                await self._session_context.__aexit__(exc_type, exc, tb)
        if self._stdio_context is not None:
            with suppress(Exception):
                await self._stdio_context.__aexit__(exc_type, exc, tb)
        if self._errlog is not None:
            with suppress(Exception):
                self._errlog.close()


def get_mcp_hospital_intelligence_client() -> McpHospitalIntelligenceClient:
    return McpHospitalIntelligenceClient()
