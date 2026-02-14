#!/usr/bin/env python3
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("simple-mcp-test")


@mcp.tool()
def add_numbers(a: int, b: int) -> int:
    """Add two integers and return the exact sum."""
    return a + b


@mcp.tool()
def ping() -> str:
    """Health check tool for MCP connectivity tests."""
    return "pong"


if __name__ == "__main__":
    mcp.run(transport="stdio")
