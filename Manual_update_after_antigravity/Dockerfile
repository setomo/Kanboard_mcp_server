
# Start with the official MCPO image (which includes Python)
FROM ghcr.io/open-webui/mcpo:main

# Install your dependencies
RUN /app/.venv/bin/python -m ensurepip --upgrade \
 && /app/.venv/bin/python -m pip install --upgrade pip \
 && /app/.venv/bin/python -m pip install --no-cache-dir \
      mcp fastmcp uvicorn httpx requests


# Copy your script into the container
COPY server.py /app/server.py

# Copy the config
COPY config.json /app/config.json

#Copy shell script 
COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

EXPOSE 8000
EXPOSE 8002

# Tell mcpo to run using this config
#CMD ["sh","-c","python","/app/server.py","&&","mcpo", "--config", "/app/config.json", "--port", "8000", "--host", "0.0.0.0"] 
#CMD ["mcpo", "--port", "8000", "--host", "0.0.0.0"] 
#CMD ["/app/entrypoint.sh"]

CMD ["sh", "-c", "echo 'Set a command to run (see examples)' && sleep 3600"]
