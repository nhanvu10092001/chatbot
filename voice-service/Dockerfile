FROM python:3.11-slim

# Install uv binary from official image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libsndfile1 \
    ffmpeg \
    git \
    && rm -rf /var/lib/apt/lists/*

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cpu
ENV UV_HTTP_TIMEOUT=120

COPY requirements.txt .
RUN uv pip install --system --index-url ${TORCH_INDEX_URL} torch>=2.4.0 torchaudio>=2.4.0 \
    && uv pip install --system -r requirements.txt

# Add NVIDIA library path for ctranslate2 (faster-whisper) when running on CUDA
ENV LD_LIBRARY_PATH="/usr/local/lib/python3.11/site-packages/nvidia/cublas/lib:/usr/local/lib/python3.11/site-packages/nvidia/cudnn/lib:${LD_LIBRARY_PATH}"

# Copy application files
COPY config.py .
COPY stt_engine.py .
COPY tts_engine.py .
COPY main.py .

EXPOSE 8086

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8086", "--workers", "1"]
