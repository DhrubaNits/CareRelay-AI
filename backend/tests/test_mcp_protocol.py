import asyncio
import sys

from app.mcp.client import McpHospitalIntelligenceClient


def test_mcp_protocol_lists_and_calls_tool() -> None:
    asyncio.run(_run_protocol_check())


async def _run_protocol_check() -> None:
    client = McpHospitalIntelligenceClient()

    tools = await client.list_tools()
    evidence = await client.call_tool(
        "get_hospital_capabilities",
        {"hospitalId": "HOSP-GMCH"},
    )

    assert "get_hospital_capabilities" in tools
    assert evidence["hospitalId"] == "HOSP-GMCH"
    assert "mechanical-thrombectomy" in evidence["supportedProcedures"]


def test_mcp_uses_current_python_module_invocation() -> None:
    client = McpHospitalIntelligenceClient()
    context = client._session()
    assert context._params.command == sys.executable
    assert context._params.args == ["-B", "-m", "app.mcp.server"]
