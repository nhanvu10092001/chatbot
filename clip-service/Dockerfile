FROM python:3.11-slim

# Install uv binary from official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
ENV UV_HTTP_TIMEOUT=120

COPY requirements.txt .
RUN uv pip install --system --index-url ${TORCH_INDEX_URL} torch>=2.4.0 torchvision>=0.19.0 \
    && uv pip install --system -r requirements.txt

COPY main.py .

EXPOSE 8084

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8084", "--workers", "1"]
