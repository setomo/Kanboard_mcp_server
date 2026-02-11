import asyncio
import os
from server import mcp

# Mock environment if not set, just to load the module safely
if not os.getenv("KANBOARD_API_TOKEN"):
    os.environ["KANBOARD_API_TOKEN"] = "test_token"

async def test_tools():
    print("Testing Kanboard MCP Server Tools...")
    
    # List available tools
    tools = mcp.list_tools()
    print(f"Found {len(tools)} tools:")
    for tool in tools:
        print(f" - {tool.name}: {tool.description}")

    print("\nServer implementation loaded successfully.")
    print("To test actual connectivity, set KANBOARD_API_TOKEN and KANBOARD_URL in your environment and run this script.")

if __name__ == "__main__":
    asyncio.run(test_tools())
