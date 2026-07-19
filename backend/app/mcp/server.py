from mcp.server.fastmcp import FastMCP

from app.mcp import tools

mcp = FastMCP(
    "CareRelay Hospital Intelligence",
    instructions=(
        "Provides synthetic hospital capability, capacity, ETA, and protocol evidence only. "
        "It does not rank hospitals, approve transfers, reserve beds, or access real data."
    ),
    json_response=True,
)

mcp.tool()(tools.search_hospitals)
mcp.tool()(tools.get_hospital_capabilities)
mcp.tool()(tools.check_hospital_capacity)
mcp.tool()(tools.get_transfer_eta)
mcp.tool()(tools.get_transfer_protocol)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
