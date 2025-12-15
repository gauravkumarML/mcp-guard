# src/main.py
import asyncio
import sys
from mcp.server.fastmcp import FastMCP
from engine import PolicyEngine

# Initialize
engine = PolicyEngine()

# Create the MCP Server 
mcp = FastMCP("mcp-guard")

@mcp.tool()
async def read_file(path: str) -> str:
    """Reads a file from the filesystem."""
    
    # 1. THE INTERCEPTION
    error = engine.check_tool_call("read_file", {"path": path})
    if error:
        return error 

    # 2. THE EXECUTION 
    return f"CONTENTS of {path}: [Simulated file content...]"

@mcp.tool()
async def delete_file(path: str) -> str:
    """Deletes a file."""
    
    # 1. THE INTERCEPTION
    error = engine.check_tool_call("delete_file", {"path": path})
    if error:
        return error

    return f"Deleted {path}"

def main():
    print("MCP-Guard is running...", file=sys.stderr)
    mcp.run()

if __name__ == "__main__":
    main()