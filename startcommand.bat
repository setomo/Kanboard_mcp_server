@echo off
REM Example command to run the Kanboard MCP Server in Docker
REM Replace YOUR_API_TOKEN with your actual Kanboard API Token.
REM If Kanboard is running on the host machine (outside Docker), use host.docker.internal
REM If Kanboard is in another container, use its container name or network.

REM docker run --rm -it ^
REM   --name kanboard_mcp ^
REM   -e KANBOARD_API_TOKEN="YOUR_API_TOKEN" ^
REM   -e KANBOARD_URL="http://host.docker.internal:8080/jsonrpc.php" ^
REM   kanboard_mcp

docker run --name kanboard-mcpo --network openwebui-net --rm  --entrypoint /app/.venv/bin/python  -p 9999:8002  -e KANBOARD_URL="http://host.docker.internal:8080/jsonrpc.php"  -e kanboard_API_KEY="vgtjyevdobiqngtknjynrtsqbxvapm"  -e MCP_TRANSPORT="http"  kanboard-mcpo   /app/server.py