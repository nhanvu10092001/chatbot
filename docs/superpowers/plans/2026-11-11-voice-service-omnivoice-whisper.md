# Voice Service (faster-whisper-medium + OmniVoice) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Triển khai microservice `voice-service/` self-hosted độc lập tích hợp **Speech-to-Text (faster-whisper-medium)** và **Text-to-Speech (k2-fsa/OmniVoice)**, đồng thời kết nối vào FastAPI Backend (`BE/`) và Docker Compose của hệ thống.

**Architecture:** 
Xây dựng microservice `voice-service/` (cổng 8086) theo chuẩn REST & WebSocket API (tương thích OpenAI Audio format `/v1/audio/transcriptions` & `/v1/audio/speech`), sử dụng kiến trúc không chặn (non-blocking threadpool offloading) cho model inference. Backend `BE/` kết nối qua `VoiceServiceClient` với bộ tách câu trực tiếp (Sentence Boundary Chunking) để truyền text stream sang voice synthesis với độ trễ thấp.

**Tech Stack:** 
- Python 3.11+, FastAPI, Uvicorn, Pydantic v2
- `faster-whisper` (`medium` model, CTranslate2 backend)
- `k2-fsa/OmniVoice` (0.6B Multilingual Zero-Shot TTS, PyTorch / Safetensors)
- SoundFile, Librosa, WebSockets, Pytest, Docker Compose

---

## Global Constraints
- Port microservice: `8086` (tránh xung đột với FastAPI BE: 8000, MCP: 8003, Nango MCP: 8005, CLIP: 8084, FE: 3000).
- Device detection: Tự động phát hiện CUDA -> MPS (Apple Silicon) -> CPU fallback linh hoạt với float16/int8/float32.
- OpenAI-compatible endpoints: Giúp frontend hoặc các client có sẵn dễ dàng gọi trực tiếp.
- Giữ vững quy tắc trong CLAUDE.md: Non-blocking async trong FastAPI, typing đầy đủ, kiểm thử với pytest.

---

## File Structure

```
voice-service/
├── Dockerfile                  # Container build cho voice-service
├── requirements.txt            # Dependencies (torch, faster-whisper, soundfile, etc.)
├── config.py                   # Pydantic Settings & Device configuration
├── stt_engine.py               # Wrapper faster-whisper-medium với thread offloading
├── tts_engine.py               # Wrapper k2-fsa/OmniVoice với synthesize & streaming
├── main.py                     # FastAPI entrypoint (/health, /transcriptions, /speech, /stream)
└── tests/
    ├── conftest.py             # Pytest fixtures & mocks
    ├── test_stt.py             # Unit tests cho STTEngine
    ├── test_tts.py             # Unit tests cho TTSEngine
    └── test_api.py             # Integration tests cho FastAPI endpoints

BE/app/
├── services/
│   └── voice_service_client.py # Client kết nối backend tới voice-service
└── routers/
    └── voice_router.py         # Router /api/voice/transcribe và /api/voice/synthesize
```

---

## Tasks

### Task 1: Scaffolding `voice-service/` & Cấu hình Settings
**Files:**
- Create: `voice-service/requirements.txt`
- Create: `voice-service/config.py`
- Create: `voice-service/tests/conftest.py`
- Create: `voice-service/tests/test_config.py`

**Interfaces:**
- `Settings`: `WHISPER_MODEL="medium"`, `WHISPER_DEVICE="auto"`, `WHISPER_COMPUTE_TYPE="auto"`, `OMNIVOICE_MODEL_ID="k2-fsa/OmniVoice"`, `OMNIVOICE_DEVICE="auto"`, `PORT=8086`.

- [ ] **Step 1: Viết test cho Settings và Device detection**
- [ ] **Step 2: Tạo `requirements.txt` và `config.py`**
- [ ] **Step 3: Chạy test pytest xác nhận pass**

---

### Task 2: Triển khai STT Engine (`faster-whisper-medium`)
**Files:**
- Create: `voice-service/stt_engine.py`
- Create: `voice-service/tests/test_stt.py`

**Interfaces:**
- Consumes: `Settings` từ `config.py`.
- Produces: `STTEngine.transcribe(audio_bytes: bytes, language: str = "vi") -> TranscriptionResult(text: str, language: str, segments: list)`.

- [ ] **Step 1: Viết test cho STTEngine (với mock model và test wav sample)**
- [ ] **Step 2: Triển khai `STTEngine` với lazy loading và `asyncio.to_thread`**
- [ ] **Step 3: Chạy test pytest xác nhận pass**

---

### Task 3: Triển khai TTS Engine (`k2-fsa/OmniVoice`)
**Files:**
- Create: `voice-service/tts_engine.py`
- Create: `voice-service/tests/test_tts.py`

**Interfaces:**
- Consumes: `Settings` từ `config.py`.
- Produces: `TTSEngine.synthesize(text: str, ref_audio_bytes: bytes | None, language: str = "vie", speed: float = 1.0) -> bytes` (WAV/PCM bytes).

- [ ] **Step 1: Viết unit test cho TTSEngine**
- [ ] **Step 2: Triển khai `TTSEngine` với OmniVoice model loader và lazy loading**
- [ ] **Step 3: Chạy test pytest xác nhận pass**

---

### Task 4: Triển khai FastAPI API Server cho `voice-service/`
**Files:**
- Create: `voice-service/main.py`
- Create: `voice-service/tests/test_api.py`

**Endpoints:**
- `GET /health`: Trạng thái service và model loaded
- `POST /v1/audio/transcriptions`: Nhận multipart audio file -> Trả về JSON transcript
- `POST /v1/audio/speech`: Nhận JSON `{ input, voice, response_format, speed }` -> Trả về audio stream
- `WebSocket /v1/voice/ws`: Kết nối 2 chiều

- [ ] **Step 1: Viết test cho các REST endpoints**
- [ ] **Step 2: Triển khai `main.py` với FastAPI, lifespan handlers, CORS, và endpoints**
- [ ] **Step 3: Chạy test pytest xác nhận pass**

---

### Task 5: Dockerfile và Tích hợp Docker Compose
**Files:**
- Create: `voice-service/Dockerfile`
- Modify: `docker-compose.mac.yml`
- Modify: `docker-compose.yml`

- [ ] **Step 1: Viết `voice-service/Dockerfile` tối ưu với `uv`**
- [ ] **Step 2: Thêm `voice-service` container và volume cache vào `docker-compose.mac.yml` và `docker-compose.yml`**
- [ ] **Step 3: Verify cú pháp compose bằng `docker compose config`**

---

### Task 6: Tích hợp vào FastAPI Backend (`BE/`)
**Files:**
- Create: `BE/app/services/voice_service_client.py`
- Create: `BE/app/routers/voice_router.py`
- Modify: `BE/app/main.py` (đăng ký router mới)
- Create: `BE/tests/test_voice_service.py`

- [ ] **Step 1: Viết test cho `VoiceServiceClient` và `voice_router`**
- [ ] **Step 2: Triển khai `VoiceServiceClient` với HTTP connection pool non-blocking**
- [ ] **Step 3: Triển khai `voice_router.py` và gắn vào `BE/app/main.py`**
- [ ] **Step 4: Chạy test pytest phía backend**

---

### Task 7: Cập nhật Tài liệu `CLAUDE.md` & Hoàn tất
**Files:**
- Modify: `CLAUDE.md`

- [ ] **Step 1: Cập nhật tài liệu kiến trúc, ports, microservices và biến môi trường trong `CLAUDE.md`**
- [ ] **Step 2: Báo cáo kết quả và hướng dẫn sử dụng cho người dùng**
