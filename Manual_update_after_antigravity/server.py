import os
import httpx
from fastmcp import FastMCP

# Initialize MCP Server
mcp = FastMCP("Kanboard_Manager")

# Configuration
# Default to host.docker.internal for Docker -> Host communication
KANBOARD_URL = os.getenv("KANBOARD_URL", "http://host.docker.internal:8080/jsonrpc.php")

# Validates and standardizes the API Token
# Validates and standardizes the API Token
token_val = os.getenv("KANBOARD_API_TOKEN") or os.getenv("KANBOARD_API_KEY") or os.getenv("kanboard_API_KEY")
KANBOARD_API_TOKEN = token_val.strip() if token_val else None

# Configurable API User (default to 'jsonrpc' for global API token, use 'admin' or others for user-specific tokens)
KANBOARD_API_USER = os.getenv("KANBOARD_API_USER", "jsonrpc").strip()
# Optional: Custom Header for Auth (e.g. X-API-Auth)
header_val = os.getenv("KANBOARD_AUTH_HEADER")
KANBOARD_AUTH_HEADER = header_val.strip() if header_val else None
MODE = os.getenv("MODE")
# Debug Mode
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
DEFAULT_USER_ID = 2  # Assumes Admin/User tomo 2 is making the comments
LOG_FILE = "debug.log"

def debug_log(message: str):
    """Logs to a file (if DEBUG)."""
    if DEBUG:
        import datetime
        timestamp = datetime.datetime.now().isoformat()
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"[{timestamp}] [DEBUG] {message}\n")
        except Exception:
            pass

def _get_auth_headers():
    """
    Returns the headers or auth tuple for httpx.
    """
    if not KANBOARD_API_TOKEN:
        msg = "KANBOARD_API_TOKEN is missing. Set KANBOARD_API_TOKEN or KANBOARD_API_KEY."
        debug_log(msg)
        raise ValueError(msg)

        # Custom Header Mode (e.g. X-API-Auth)
        debug_log(f"Using Custom Auth Header: {KANBOARD_AUTH_HEADER}")
        import base64
        # Encode "user:token"
        creds = f"{KANBOARD_API_USER}:{KANBOARD_API_TOKEN}"
        b64_creds = base64.b64encode(creds.encode()).decode()
        return None, {KANBOARD_AUTH_HEADER: b64_creds}
    
    # Standard Basic Auth
    # Manually construct Authorization header to ensure correct encoding
    import base64
    creds = f"{KANBOARD_API_USER}:{KANBOARD_API_TOKEN}"
    b64_creds = base64.b64encode(creds.encode()).decode()
    auth_header_val = f"Basic {b64_creds}"
    
    debug_log(f"Using Basic Auth User: {KANBOARD_API_USER}")
    # return None for auth, and pass header directly
    return None, {"Authorization": auth_header_val}

async def _call_kanboard(method: str, params: dict = None):
    """Helper to handle JSON-RPC communication"""
    payload = {
        "jsonrpc": "2.0",
        "method": method,
        "id": 1,
        "params": params or {}
    }
    
    try:
        auth, headers = _get_auth_headers()
    except ValueError as e:
        return {"error": {"message": str(e)}}

    debug_log(f"Request: {method} Params: {params} URL: {KANBOARD_URL}")
    
    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                KANBOARD_URL, 
                json=payload, 
                auth=auth, # Tuple or None
                headers=headers, # Dict or Empty
                timeout=10.0
            )
            debug_log(f"Response Status: {response.status_code}")
            if response.status_code != 200:
                debug_log(f"Response Error Body: {response.text}")

            result = response.json()
            if "error" in result:
                debug_log(f"API Error: {result['error']}")
            return result
        except Exception as e:
            debug_log(f"Exception: {str(e)}")
            return {"error": {"message": str(e)}}


# --- CORE TOOLS ---

@mcp.tool()
async def create_task(title: str, project_id: int, description: str = "") -> str:
    """Create a new task."""
    debug_log(f"Tool create_task called: title={title}, project_id={project_id}")
    data = await _call_kanboard("createTask", {
        "title": title,
        "project_id": project_id,
        "description": description
    })
    if "result" in data:
        return f"✅ Task created. ID: {data['result']}"
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def add_comment(task_id: int, content: str) -> str:
    """Add a comment to a task."""
    debug_log(f"Tool add_comment called: task_id={task_id}")
    data = await _call_kanboard("createComment", {
        "task_id": task_id,
        "user_id": DEFAULT_USER_ID,
        "content": content
    })
    if "result" in data:
        return f"✅ Comment added to Task {task_id}."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def start_task(project_id: int, task_id: int) -> str:
    """Start a task by moving it to the second column."""
    debug_log(f"Tool start_task called: task_id={task_id}")
    # 1. Get columns
    cols = await _call_kanboard("getColumns", {"project_id": project_id})
    if "result" not in cols or not cols["result"]:
        return "❌ Could not find columns for this project."
    
    target_column = cols["result"][1] 
    
    # 2. Move the task
    move = await _call_kanboard("moveTaskPosition", {
        "project_id": project_id,
        "task_id": task_id,
        "column_id": target_column['id'],
        "position": 1,
        "swimlane_id": 1
    })
    
    if "result" in move and move["result"]:
        return f"🚀 Task {task_id} started! Moved to '{target_column['title']}'."
    return f"❌ Failed to move task. Error: {move.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_tasks(project_id: int) -> str:
    """List active tasks."""
    debug_log(f"Tool get_project_tasks called: project_id={project_id}")
    data = await _call_kanboard("getAllTasks", {"project_id": project_id, "status_id": 1})
    if "result" in data:
        tasks = data['result']
        if not tasks: return "No active tasks."
        output = [f"Found {len(tasks)} tasks:"]
        for t in tasks:
            col_name = t.get('column_name', 'Unknown')
            # If column_name isn't in top level, check if we can infer it or just use ID
            if col_name == 'Unknown' and 'column_id' in t:
                 col_name = f"Col {t['column_id']}"
            output.append(f"- [ID {t['id']}] {t['title']} (Column: {col_name})")
        return "\n".join(output)
    return f"Error: {data.get('error')}"

@mcp.tool()
async def get_all_projects() -> str:
    """List all projects."""
    debug_log("Tool get_all_projects called")
    data = await _call_kanboard("getAllProjects")
    if "result" in data:
        projects = [f"ID {p['id']}: {p['name']}" for p in data['result']]
        return "\n".join(projects) if projects else "No projects found."
    return f"Error: {data.get('error')}"

@mcp.tool()
async def get_columns(project_id: int) -> str:
    """Get valid column IDs."""
    debug_log(f"Tool get_columns called: project_id={project_id}")
    data = await _call_kanboard("getColumns", {"project_id": project_id})
    if "result" in data:
        return "\n".join([f"ID {c['id']}: {c['title']}" for c in data['result']])
    return f"Error: {data.get('error')}"

@mcp.tool()
async def move_task(project_id: int, task_id: int, column_id: int) -> str:
    """Move a task to a different column."""
    debug_log(f"Tool move_task called: task_id={task_id} -> col={column_id}")
    data = await _call_kanboard("moveTaskPosition", {
        "project_id": project_id, 
        "task_id": task_id, 
        "column_id": column_id, 
        "position": 1, 
        "swimlane_id": 1
    })
    if "result" in data and data['result']:
        return f"Task {task_id} moved to column {column_id}."
    return f"Failed to move task. Error: {data.get('error')}"



# --- SUBTASK TOOLS ---

@mcp.tool()
async def create_subtask(task_id: int, title: str, user_id: int = None, time_estimated: int = None, time_spent: int = None, status: int = None) -> str:
    """Create a new subtask."""
    debug_log(f"Tool create_subtask called: task_id={task_id}")
    params = {"task_id": task_id, "title": title}
    if user_id: params["user_id"] = user_id
    if time_estimated: params["time_estimated"] = time_estimated
    if time_spent: params["time_spent"] = time_spent
    if status is not None: params["status"] = status
    
    data = await _call_kanboard("createSubtask", params)
    if "result" in data and data["result"]:
         return f"✅ Subtask created. ID: {data['result']}"
    return f"❌ Error: {data.get('error', {}).get('message') or 'Failed'}"

@mcp.tool()
async def get_subtask(subtask_id: int) -> str:
    """Get subtask information."""
    debug_log(f"Tool get_subtask called: subtask_id={subtask_id}")
    data = await _call_kanboard("getSubtask", {"subtask_id": subtask_id})
    if "result" in data:
         return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_all_subtasks(task_id: int) -> str:
    """Get all available subtasks for a task."""
    debug_log(f"Tool get_all_subtasks called: task_id={task_id}")
    data = await _call_kanboard("getAllSubtasks", {"task_id": task_id})
    if "result" in data:
         subtasks = data['result']
         if not subtasks: return "No subtasks found."
         # Formatting for better readability
         output = [f"Subtasks for Task {task_id}:"]
         for s in subtasks:
             # Try to get status name if valid
             st_name = s.get('status_name', s.get('status'))
             output.append(f"- [ID {s['id']}] {s['title']} ({st_name})")
         return "\n".join(output)
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def update_subtask(id: int, task_id: int, title: str = None, user_id: int = None, time_estimated: int = None, time_spent: int = None, status: int = None) -> str:
    """Update a subtask."""
    debug_log(f"Tool update_subtask called: id={id}, task_id={task_id}")
    params = {"id": id, "task_id": task_id}
    if title: params["title"] = title
    if user_id: params["user_id"] = user_id
    if time_estimated is not None: params["time_estimated"] = time_estimated
    if time_spent is not None: params["time_spent"] = time_spent
    if status is not None: params["status"] = status
    
    data = await _call_kanboard("updateSubtask", params)
    if "result" in data and data['result']:
         return f"✅ Subtask {id} updated."
    return f"❌ Error or Failed: {data.get('error', {}).get('message') or 'False returned'}"

@mcp.tool()
async def remove_subtask(subtask_id: int) -> str:
    """Remove a subtask."""
    debug_log(f"Tool remove_subtask called: subtask_id={subtask_id}")
    data = await _call_kanboard("removeSubtask", {"subtask_id": subtask_id})
    if "result" in data and data['result']:
         return f"✅ Subtask {subtask_id} removed."
    return f"❌ Error: {data.get('error', {}).get('message')}"


# --- PROJECT TOOLS ---

@mcp.tool()
async def create_project(name: str, description: str = None, owner_id: int = None, identifier: str = None) -> str:
    """Create a new project."""
    debug_log(f"Tool create_project called: name={name}")
    params = {"name": name}
    if description: params["description"] = description
    if owner_id: params["owner_id"] = owner_id
    if identifier: params["identifier"] = identifier
    data = await _call_kanboard("createProject", params)
    if "result" in data:
        return f"✅ Project created. ID: {data['result']}"
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_id(project_id: int) -> str:
    """Get project details by ID."""
    debug_log(f"Tool get_project_by_id called: project_id={project_id}")
    data = await _call_kanboard("getProjectById", {"project_id": project_id})
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_name(name: str) -> str:
    """Get project details by Name."""
    debug_log(f"Tool get_project_by_name called: name={name}")
    data = await _call_kanboard("getProjectByName", {"name": name})
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_identifier(identifier: str) -> str:
    """Get project details by Identifier."""
    debug_log(f"Tool get_project_by_identifier called: id={identifier}")
    data = await _call_kanboard("getProjectByIdentifier", {"identifier": identifier})
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_by_email(email: str) -> str:
    """Get project details by Email."""
    debug_log(f"Tool get_project_by_email called: email={email}")
    data = await _call_kanboard("getProjectByEmail", {"email": email})
    if "result" in data:
        return str(data['result'])
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def update_project(project_id: int, name: str = None, description: str = None, owner_id: int = None, identifier: str = None) -> str:
    """Update a project."""
    debug_log(f"Tool update_project called: project_id={project_id}")
    params = {"project_id": project_id}
    if name: params["name"] = name
    if description: params["description"] = description
    if owner_id: params["owner_id"] = owner_id
    if identifier: params["identifier"] = identifier
    
    data = await _call_kanboard("updateProject", params)
    if "result" in data and data['result']:
         return f"✅ Project {project_id} updated."
    return f"❌ Error or Failed: {data.get('error', {}).get('message') or 'False returned'}"
    
@mcp.tool()
async def remove_project(project_id: int) -> str:
    """Remove a project."""
    debug_log(f"Tool remove_project called: project_id={project_id}")
    data = await _call_kanboard("removeProject", {"project_id": project_id})
    if "result" in data and data['result']:
         return f"✅ Project {project_id} removed."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def enable_project(project_id: int) -> str:
    """Enable a project."""
    debug_log(f"Tool enable_project called: project_id={project_id}")
    data = await _call_kanboard("enableProject", {"project_id": project_id})
    if "result" in data and data['result']:
         return f"✅ Project {project_id} enabled."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def disable_project(project_id: int) -> str:
    """Disable a project."""
    debug_log(f"Tool disable_project called: project_id={project_id}")
    data = await _call_kanboard("disableProject", {"project_id": project_id})
    if "result" in data and data['result']:
         return f"✅ Project {project_id} disabled."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def enable_project_public_access(project_id: int) -> str:
    """Enable public access for a project."""
    debug_log(f"Tool enable_project_public_access called: project_id={project_id}")
    data = await _call_kanboard("enableProjectPublicAccess", {"project_id": project_id})
    if "result" in data and data['result']:
         return f"✅ Public access enabled for project {project_id}."
    return f"❌ Error: {data.get('error', {}).get('message')}"
    
@mcp.tool()
async def disable_project_public_access(project_id: int) -> str:
    """Disable public access for a project."""
    debug_log(f"Tool disable_project_public_access called: project_id={project_id}")
    data = await _call_kanboard("disableProjectPublicAccess", {"project_id": project_id})
    if "result" in data and data['result']:
         return f"✅ Public access disabled for project {project_id}."
    return f"❌ Error: {data.get('error', {}).get('message')}"

@mcp.tool()
async def get_project_activity(project_id: int) -> str:
    """Get activity stream for a project."""
    debug_log(f"Tool get_project_activity called: project_id={project_id}")
    data = await _call_kanboard("getProjectActivities", {"project_id": project_id})
    if "result" in data:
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