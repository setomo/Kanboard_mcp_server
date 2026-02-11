import os
import httpx
from fastmcp import FastMCP, Context

# Initialize MCP Server
mcp = FastMCP("Kanboard_Manager")

# Configuration
# Default to host.docker.internal for Docker -> Host communication
KANBOARD_URL = os.getenv("KANBOARD_URL", "http://host.docker.internal:8080/jsonrpc.php")
KANBOARD_API_TOKEN = os.getenv("KANBOARD_API_TOKEN")
DEFAULT_USER_ID = 1  # Assumes Admin/User 1 is making the comments
MODE = os.getenv("MCP_TRANSPORT", "stdio").lower()
# Optional: Custom Header for Auth (e.g. X-API-Auth)
KANBOARD_AUTH_HEADER = os.getenv("KANBOARD_AUTH_HEADER")
KANBOARD_API_USER = os.getenv("KANBOARD_API_USER", "jsonrpc")
DEBUG = os.getenv("DEBUG", "false").lower() == "true"

def debug_log(message: str, ctx: Context = None):
    """Logs to stdout (if DEBUG) and to the MCP client (if ctx provided)."""
    if DEBUG:
        print(f"[DEBUG] {message}")
    if ctx:
        # Send log to the client via FastMCP Context
        # Note: Depending on FastMCP version/client support, this might be ctx.info(), ctx.log.info(), etc.
        # User requested: context.logging.info(...)
        try:
            ctx.logging.debug(message)
        except Exception:
            pass # Fail silently if logging interface differs

def _get_auth_headers(ctx: Context = None):
    """
    Returns the headers or auth tuple for httpx.
    If KANBOARD_AUTH_HEADER is set, returns headers with Base64 encoded credentials.
    Otherwise, returns Basic Auth tuple (httpx handles encoding).
    """
    if not KANBOARD_API_TOKEN:
        msg = "KANBOARD_API_TOKEN is missing. Set KANBOARD_API_TOKEN or KANBOARD_API_KEY."
        debug_log(msg, ctx)
        raise ValueError(msg)

    if KANBOARD_AUTH_HEADER:
        # Custom Header Mode (e.g. X-API-Auth)
        debug_log(f"Using Custom Auth Header: {KANBOARD_AUTH_HEADER}", ctx)
        import base64
        # Encode "user:token"
        creds = f"{KANBOARD_API_USER}:{KANBOARD_API_TOKEN}"
        b64_creds = base64.b64encode(creds.encode()).decode()
        return None, {KANBOARD_AUTH_HEADER: b64_creds}
    
    # Standard Basic Auth
    debug_log(f"Using Basic Auth User: {KANBOARD_API_USER}", ctx)
    return (KANBOARD_API_USER, KANBOARD_API_TOKEN), {}

async def _call_kanboard(method: str, params: dict = None, ctx: Context = None):
    """Helper to handle JSON-RPC communication"""
    payload = {
        "jsonrpc": "2.0",
        "method": method,
        "id": 1,
        "params": params or {}
    }
    
    try:
        auth, headers = _get_auth_headers(ctx)
    except ValueError as e:
        return {"error": {"message": str(e)}}

    debug_log(f"Request: {method} Params: {params} URL: {KANBOARD_URL}", ctx)
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                KANBOARD_URL, 
                json=payload, 
                auth=auth, # Tuple or None
                headers=headers, # Dict or Empty
                timeout=10.0
            )
            debug_log(f"Response Status: {response.status_code}", ctx)
            if response.status_code != 200:
                debug_log(f"Response Error Body: {response.text}", ctx)

            result = response.json()
            if "error" in result:
                debug_log(f"API Error: {result['error']}", ctx)
            return result
        except Exception as e:
            debug_log(f"Exception: {str(e)}", ctx)
            return {"error": {"message": str(e)}}



# --- CORE TOOLS ---

@mcp.tool()
async def create_task(ctx: Context, title: str, project_id: int, description: str = "") -> str:
    """Create a new task."""
    ctx.logging.info(f"Tool create_task called: title={title}, project_id={project_id}")
    data = await _call_kanboard("createTask", {
        "title": title,
        "project_id": project_id,
        "description": description
    }, ctx)
    if "result" in data:
        return f"✅ Task created. ID: {data['result']}"
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def add_comment(ctx: Context, task_id: int, content: str) -> str:
    """Add a comment to a task."""
    ctx.logging.info(f"Tool add_comment called: task_id={task_id}")
    data = await _call_kanboard("createComment", {
        "task_id": task_id,
        "user_id": DEFAULT_USER_ID,
        "content": content
    }, ctx)
    if "result" in data:
        return f"✅ Comment added to Task {task_id}."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def start_task(ctx: Context, project_id: int, task_id: int) -> str:
    """Start a task by moving it to the second column."""
    ctx.logging.info(f"Tool start_task called: task_id={task_id}")
    # 1. Get columns
    cols = await _call_kanboard("getColumns", {"project_id": project_id}, ctx)
    if "result" not in cols or not cols["result"]:
        return "❌ Could not find columns for this project."
    
    # Assuming standard flow: Backlog (0) -> Ready/WIP (1)
    # We target the second column available.
    target_column = cols["result"][1] 
    
    # 2. Move the task
    move = await _call_kanboard("moveTaskPosition", {
        "project_id": project_id,
        "task_id": task_id,
        "column_id": target_column['id'],
        "position": 1,
        "swimlane_id": 1
    }, ctx)
    
    if "result" in move and move["result"]:
        return f"🚀 Task {task_id} started! Moved to '{target_column['title']}'."
    return f"❌ Failed to move task. Error: {move.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_tasks(ctx: Context, project_id: int) -> str:
    """List active tasks."""
    ctx.logging.info(f"Tool get_project_tasks called: project_id={project_id}")
    data = await _call_kanboard("getAllTasks", {"project_id": project_id, "status_id": 1}, ctx)
    if "result" in data:
        tasks = data['result']
        if not tasks: return "No active tasks."
        output = [f"Found {len(tasks)} tasks:"]
        for t in tasks:
            output.append(f"- [ID {t['id']}] {t['title']} (Column: {t['column_name']})")
        return "\n".join(output)
    return f"Error: {data.get('error')}"

@mcp.tool()
async def get_all_projects(ctx: Context) -> str:
    """List all projects."""
    ctx.logging.info("Tool get_all_projects called")
    data = await _call_kanboard("getAllProjects", ctx=ctx)
    if "result" in data:
        projects = [f"ID {p['id']}: {p['name']}" for p in data['result']]
        return "\n".join(projects) if projects else "No projects found."
    return f"Error: {data.get('error')}"

@mcp.tool()
async def get_columns(ctx: Context, project_id: int) -> str:
    """Get valid column IDs."""
    ctx.logging.info(f"Tool get_columns called: project_id={project_id}")
    data = await _call_kanboard("getColumns", {"project_id": project_id}, ctx)
    if "result" in data:
        return "\n".join([f"ID {c['id']}: {c['title']}" for c in data['result']])
    return f"Error: {data.get('error')}"

@mcp.tool()
async def move_task(ctx: Context, project_id: int, task_id: int, column_id: int) -> str:
    """Move a task to a different column."""
    ctx.logging.info(f"Tool move_task called: task_id={task_id} -> col={column_id}")
    data = await _call_kanboard("moveTaskPosition", {
        "project_id": project_id, 
        "task_id": task_id, 
        "column_id": column_id, 
        "position": 1, 
        "swimlane_id": 1
    }, ctx)
    if "result" in data and data['result']:
        return f"Task {task_id} moved to column {column_id}."
    return f"Failed to move task. Error: {data.get('error')}"


# --- PROJECT TOOLS ---

@mcp.tool()
async def create_project(ctx: Context, name: str, description: str = None, owner_id: int = None, identifier: str = None) -> str:
    """Create a new project."""
    ctx.logging.info(f"Tool create_project called: name={name}")
    params = {"name": name}
    if description: params["description"] = description
    if owner_id: params["owner_id"] = owner_id
    if identifier: params["identifier"] = identifier
    data = await _call_kanboard("createProject", params, ctx)
    if "result" in data:
        return f"✅ Project created. ID: {data['result']}"
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_id(ctx: Context, project_id: int) -> str:
    """Get project details by ID."""
    ctx.logging.info(f"Tool get_project_by_id called: project_id={project_id}")
    data = await _call_kanboard("getProjectById", {"project_id": project_id}, ctx)
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_name(ctx: Context, name: str) -> str:
    """Get project details by Name."""
    ctx.logging.info(f"Tool get_project_by_name called: name={name}")
    data = await _call_kanboard("getProjectByName", {"name": name}, ctx)
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_identifier(ctx: Context, identifier: str) -> str:
    """Get project details by Identifier."""
    ctx.logging.info(f"Tool get_project_by_identifier called: id={identifier}")
    data = await _call_kanboard("getProjectByIdentifier", {"identifier": identifier}, ctx)
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_email(ctx: Context, email: str) -> str:
    """Get project details by Email."""
    ctx.logging.info(f"Tool get_project_by_email called: email={email}")
    data = await _call_kanboard("getProjectByEmail", {"email": email}, ctx)
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def update_project(ctx: Context, project_id: int, name: str = None, description: str = None, owner_id: int = None, identifier: str = None) -> str:
    """Update a project."""
    ctx.logging.info(f"Tool update_project called: project_id={project_id}")
    params = {"project_id": project_id}
    if name: params["name"] = name
    if description: params["description"] = description
    if owner_id: params["owner_id"] = owner_id
    if identifier: params["identifier"] = identifier
    
    data = await _call_kanboard("updateProject", params, ctx)
    if "result" in data and data['result']:
         return f"✅ Project {project_id} updated."
    return f"❌ Error or Failed: {data.get('error', {}).get('message') or 'False returned'}"
    
@mcp.tool()
async def remove_project(ctx: Context, project_id: int) -> str:
    """Remove a project."""
    ctx.logging.info(f"Tool remove_project called: project_id={project_id}")
    data = await _call_kanboard("removeProject", {"project_id": project_id}, ctx)
    if "result" in data and data['result']:
         return f"✅ Project {project_id} removed."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def enable_project(ctx: Context, project_id: int) -> str:
    """Enable a project."""
    ctx.logging.info(f"Tool enable_project called: project_id={project_id}")
    data = await _call_kanboard("enableProject", {"project_id": project_id}, ctx)
    if "result" in data and data['result']:
         return f"✅ Project {project_id} enabled."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def disable_project(ctx: Context, project_id: int) -> str:
    """Disable a project."""
    ctx.logging.info(f"Tool disable_project called: project_id={project_id}")
    data = await _call_kanboard("disableProject", {"project_id": project_id}, ctx)
    if "result" in data and data['result']:
         return f"✅ Project {project_id} disabled."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def enable_project_public_access(ctx: Context, project_id: int) -> str:
    """Enable public access for a project."""
    ctx.logging.info(f"Tool enable_project_public_access called: project_id={project_id}")
    data = await _call_kanboard("enableProjectPublicAccess", {"project_id": project_id}, ctx)
    if "result" in data and data['result']:
         return f"✅ Public access enabled for project {project_id}."
    return f"❌ Error: {data.get('error', {}).get('message')}"
    
@mcp.tool()
async def disable_project_public_access(ctx: Context, project_id: int) -> str:
    """Disable public access for a project."""
    ctx.logging.info(f"Tool disable_project_public_access called: project_id={project_id}")
    data = await _call_kanboard("disableProjectPublicAccess", {"project_id": project_id}, ctx)
    if "result" in data and data['result']:
         return f"✅ Public access disabled for project {project_id}."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_activity(ctx: Context, project_id: int) -> str:
    """Get activity stream for a project."""
    ctx.logging.info(f"Tool get_project_activity called: project_id={project_id}")
    data = await _call_kanboard("getProjectActivities", {"project_id": project_id}, ctx)
    if "result" in data:
         # Format activity for readability
         activities = data['result']
         if not activities: return "No activity found."
         output = [f"Activity for Project {project_id}:"]
         for act in activities[:10]: # Limit to recent
             output.append(f"- [{act.get('date_creation')}] {act.get('event_title')} by {act.get('author_username')}")
         return "\n".join(output)
    return f"❌ Error: {data.get('error', {}).get('message')}"

if __name__ == "__main__":
    #mcp.run(transport="http", host="127.0.0.1", port=8001)
    if MODE == "stdio":
        # MCP SDK stdio (what mcpo likes)
        mcp.run()
    elif MODE == "sse":
        # for fastmcp-style server expose SSE on /mcp or /sse depending how you built app
        # (you said /mcp expects text/event-stream, so keep /mcp)
        mcp.run(transport="sse", host="0.0.0.0", port=8002)
    elif MODE in ("http", "streamable-http"):
        mcp.run(transport="http", host="0.0.0.0", port=8002)
    else:
        raise ValueError(f"Unknown MCP_TRANSPORT={MODE}")