FROM python:3.11-slim

# Install uv binary
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential gcc g++ libpq-dev \
    tesseract-ocr tesseract-ocr-vie tesseract-ocr-eng \
    poppler-utils netcat-openbsd curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 1. Install BE requirements (workers reuse the same RAG pipeline)
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
COPY BE/requirements.txt /app/BE/requirements.txt
RUN uv pip install --system --index-url ${TORCH_INDEX_URL} torch torchvision \
    && uv pip install --system -r /app/BE/requirements.txt

# 2. Install mq_packages
COPY mq_packages /app/mq_packages
RUN uv pip install --system -e /app/mq_packages

# 3. Install worker requirements
COPY workers/requirements.txt /app/workers/requirements.txt
RUN uv pip install --system -r /app/workers/requirements.txt

# 4. Install RAG_package workspace member packages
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

# 5. Copy application code
COPY BE /app/BE
COPY workers /app/workers

WORKDIR /app

# Entrypoint with health checks
COPY workers/docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh
ENTRYPOINT ["/app/docker-entrypoint.sh"]

# Default: index worker (override via docker-compose command)
CMD ["python", "-m", "workers.index_worker"]
