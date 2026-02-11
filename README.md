# Kanboard MCP Server

A Model Context Protocol (MCP) server for Kanboard.

## Troubleshooting Tool Calls

If the LLM says it's calling a tool but the server logs only show `list_tools`, it usually means the client (LLM UI/Platform) failed to construct a valid tool call request.

1.  **Check Client Logs**: Look at the client-side logs (OpenWebUI, etc.) if possible.
    *   The client might be filtering the tool call due to parameter validation errors.
    *   Example: Passing a string "123" when an integer `123` is expected.
2.  **Restart Context**: Sometimes the LLM context gets stale. Clear the chat or restart the session.
3.  **System Prompt**: Ensure the system prompt matches the server's tool definitions exactly.
    *   We recently updated `update_task` -> `update_task_title`, `update_task_description`, etc. Ensure your client is using the latest system prompt.

## Development

*   **Logs**: Check `debug.log` inside the container.
*   **Restart**: `docker restart kanboard-mcpo` after code changes.
