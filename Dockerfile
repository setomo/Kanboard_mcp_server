FROM python:3.11-slim

WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy server code
COPY server.py .

# Environment variables should be passed at runtime, but we can set defaults
ENV KANBOARD_URL="http://host.docker.internal:8002/jsonrpc.php"
# KANBOARD_API_TOKEN must be provided at runtime

# Expose port if using HTTP transport (FastMCP defaults to SSE/HTTP on 8000/8080 if configured, but we use stdio by default for MCPO)
# If using stdio, no EXPOSE needed, but good practice to document if mode changes.

# Entrypoint
CMD ["python", "server.py"]
