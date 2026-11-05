#!/bin/bash
set -e

echo "=== Dedicated MCP Tool Server Container (mcp-server) Initializing ==="

export IS_MCP_SERVER=1
export PYTHONPATH="/app/mcp-server:/app/BE:${PYTHONPATH}"

# Wait for PostgreSQL
if [ -n "$PG_HOST" ]; then
    echo "Waiting for PostgreSQL ($PG_HOST:${PG_PORT:-5432})..."
    until nc -z -v -w5 "$PG_HOST" "${PG_PORT:-5432}" 2>/dev/null; do
        echo "PostgreSQL unavailable - sleeping 2s"
        sleep 2
    done
    echo "PostgreSQL is up!"
fi

# Wait for MinIO
if [ -n "$MINIO_ENDPOINT" ]; then
    MINIO_HOST=$(echo "$MINIO_ENDPOINT" | cut -d: -f1)
    MINIO_PORT=$(echo "$MINIO_ENDPOINT" | cut -d: -f2)
    echo "Waiting for MinIO ($MINIO_HOST:$MINIO_PORT)..."
    until nc -z -v -w5 "$MINIO_HOST" "$MINIO_PORT" 2>/dev/null; do
        echo "MinIO unavailable - sleeping 2s"
        sleep 2
    done
    echo "MinIO is up!"
fi

echo "Starting Dedicated MCP Tool Server on ${MCP_SERVER_HOST:-0.0.0.0}:${MCP_SERVER_PORT:-8003}..."
exec uvicorn main:app \
    --host "${MCP_SERVER_HOST:-0.0.0.0}" \
    --port "${MCP_SERVER_PORT:-8003}" \
    --reload \
    --reload-dir /app/mcp-server \
    --reload-dir /app/RAG_package/packages
