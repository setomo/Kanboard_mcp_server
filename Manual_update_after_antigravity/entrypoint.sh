#!/bin/sh
set -e
/app/.venv/bin/python /app/server.py &
exec mcpo --config /app/config.json --port 8000 --host 0.0.0.0
