docker run --name kanboard-mcpo --network openwebui-net --rm  --entrypoint /app/.venv/bin/python  -p 9999:8002  -e KANBOARD_URL="http://host.docker.internal:8080/jsonrpc.php" -e DEBUG="true" -e MODE=http -e KANBOARD_API_USER="jsonrpc" -e KANBOARD_API_TOKEN="bffb4631bd9aa9554c4bd6eb5c28cd02fb6c8a596dc40999fa4d69f788c4"  -e MCP_TRANSPORT="http"  kanboard-mcpo   /app/server.py


REM jsonrpc: bffb4631bd9aa9554c4bd6eb5c28cd02fb6c8a596dc40999fa4d69f788c4
 
REM curl -u "jsonrpc:4f540bac5458bde598d6d9ee1811117edaee552b9e0dab82434828a54bb2" -d '{"jsonrpc": "2.0", "method": "getAllProjects", "id": 1}' http://host.docker.internal:8080/jsonrpc.php

REM curl -u "tomo:d9e2fe8724f3e28730814eabe756f7803c51a88283003a0c44ef4cdcf606" -d '{"jsonrpc": "2.0", "method": "getAllProjects", "id": 1}' http://host.docker.internal:8080/jsonrpc.php


REM curl -u "admin:4f540bac5458bde598d6d9ee1811117edaee552b9e0dab82434828a54bb2" -d '{"jsonrpc": "2.0", "method": "getAllProjects", "id": 1}' http://host.docker.internal:8080/jsonrpc.php


REM into server.py, add and implement all function createProject, getProjectById, getProjectByName, getProjectByIdentifier , getProjectByEmail, getAllProjects,updateProject, removeProject,enableProject, disableProject,enableProjectPublicAccess,disableProjectPublicAccess, getProjectActivity, and getProjectActivities described in https://docs.kanboard.org/v1/api/project_procedures/