import asyncio

from app.mcp.client import McpHospitalIntelligenceClient


def test_mcp_protocol_lists_and_calls_tool() -> None:
    asyncio.run(_run_protocol_check())


async def _run_protocol_check() -> None:
    client = McpHospitalIntelligenceClient()

    tools = await client.list_tools()
    evidence = await client.call_tool(
        "get_hospital_capabilities",
        {"hospitalId": "HOSP-003"},
    )

    assert "get_hospital_capabilities" in tools
    assert evidence["hospitalId"] == "HOSP-003"
    assert "mechanical-thrombectomy" in evidence["supportedProcedures"]
