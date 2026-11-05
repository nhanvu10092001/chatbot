FROM python:3.11-slim

# Install uv binary from official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    libpq-dev \
    tesseract-ocr \
    tesseract-ocr-vie \
    tesseract-ocr-eng \
    poppler-utils \
    netcat-openbsd \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 1. Reuse BE base requirements layer for instant Docker build caching
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
COPY BE/requirements.txt /app/BE/requirements.txt
RUN uv pip install --system --index-url ${TORCH_INDEX_URL} torch torchvision \
    && uv pip install --system -r /app/BE/requirements.txt

# 2. Install RAG_package workspace member packages in editable mode
COPY RAG_package /app/RAG_package
RUN uv pip install --system \
    -e /app/RAG_package/packages/llm-utils-core \
    -e /app/RAG_package/packages/llm-utils-llm \
    -e /app/RAG_package/packages/llm-utils-vector \
    -e /app/RAG_package/packages/llm-utils-parser \
    -e /app/RAG_package/packages/llm-utils-reranker \
    -e /app/RAG_package/packages/llm-utils-rag \
    -e /app/RAG_package/packages/llm-utils-subagent \
    -e /app/RAG_package/packages/llm-utils-mcp \
    -e /app/RAG_package/packages/llm-utils-graph-rag \
    -e /app/RAG_package/packages/agent_tool_packages

# 3. Install mcp-server specific requirements
COPY mcp-server/requirements.txt /app/mcp-server/requirements.txt
RUN uv pip install --system -r /app/mcp-server/requirements.txt

# 4. Copy shared DB/Storage models and standalone MCP Server code
COPY BE /app/BE
COPY mcp-server /app/mcp-server

ENV PYTHONPATH="/app/mcp-server:/app/BE"
ENV IS_MCP_SERVER="1"

WORKDIR /app/mcp-server

EXPOSE 8003

RUN chmod +x /app/mcp-server/docker-entrypoint.sh

ENTRYPOINT ["/app/mcp-server/docker-entrypoint.sh"]
