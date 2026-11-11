import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import (
    FastAPI,
    File,
    Form,
    UploadFile,
    HTTPException,
    Response,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from config import settings
from stt_engine import stt_engine, TranscriptionResult
from tts_engine import tts_engine

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("voice_service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        f"Starting Voice Service on {settings.HOST}:{settings.PORT} | "
        f"Whisper Model: {settings.WHISPER_MODEL} ({stt_engine.device}) | "
        f"OmniVoice Model: {settings.OMNIVOICE_MODEL_ID} ({tts_engine.device})"
    )
    yield
    logger.info("Shutting down Voice Service...")


app = FastAPI(
    title="Voice Service (faster-whisper + OmniVoice)",
    description="Unified Speech-to-Text and Text-to-Speech microservice.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    allow_private_network=True,
)


# ---------------------------------------------------------
# Schemas
# ---------------------------------------------------------
class HealthResponse(BaseModel):
    status: str = "ok"
    whisper: dict
    omnivoice: dict


class SpeechRequest(BaseModel):
    model: str = Field(default=settings.OMNIVOICE_MODEL_ID)
    input: str = Field(..., description="Text to synthesize")
    voice: str = Field(default="default")
    response_format: str = Field(default="wav")
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    language: str = Field(default=settings.DEFAULT_TTS_LANGUAGE)


# ---------------------------------------------------------
# Endpoints
# ---------------------------------------------------------
@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        status="ok",
        whisper={
            "model": settings.WHISPER_MODEL,
            "device": stt_engine.device,
            "compute_type": stt_engine.compute_type,
            "loaded": stt_engine.is_loaded,
        },
        omnivoice={
            "model": settings.OMNIVOICE_MODEL_ID,
            "device": tts_engine.device,
            "sample_rate": tts_engine.sample_rate,
            "loaded": tts_engine.is_loaded,
        },
    )


@app.post("/v1/audio/transcriptions")
async def create_transcription(
    file: Annotated[UploadFile, File(...)],
    model: Annotated[str, Form()] = settings.WHISPER_MODEL,
    language: Annotated[str, Form()] = settings.DEFAULT_STT_LANGUAGE,
    prompt: Annotated[str | None, Form()] = None,
    response_format: Annotated[str, Form()] = "json",
):
    """
    OpenAI-compatible Speech-to-Text endpoint powered by faster-whisper.
    """
    try:
        audio_bytes = await file.read()
        if not audio_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty.",
            )

        result: TranscriptionResult = await stt_engine.transcribe(
            audio_bytes,
            language=language,
            prompt=prompt,
        )

        if response_format == "text":
            return Response(content=result.text, media_type="text/plain")
        elif response_format == "verbose_json":
            return {
                "text": result.text,
                "language": result.language,
                "duration": result.duration,
                "segments": [
                    {
                        "id": s.id,
                        "start": s.start,
                        "end": s.end,
                        "text": s.text,
                    }
                    for s in result.segments
                ],
            }
        else:
            return {"text": result.text}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error during transcription: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Transcription failed: {str(e)}",
        )


@app.post("/v1/audio/speech")
async def create_speech(req: SpeechRequest):
    """
    OpenAI-compatible Text-to-Speech endpoint powered by k2-fsa/OmniVoice.
    """
    if not req.input.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Field 'input' cannot be empty.",
        )

    try:
        wav_bytes = await tts_engine.synthesize(
            text=req.input,
            language=req.language,
            speed=req.speed,
        )
        return Response(content=wav_bytes, media_type="audio/wav")
    except Exception as e:
        logger.error(f"Error during speech synthesis: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Speech synthesis failed: {str(e)}",
        )


@app.post("/v1/audio/speech/clone")
async def create_speech_with_clone(
    text: Annotated[str, Form(...)],
    ref_audio: Annotated[UploadFile, File(...)],
    language: Annotated[str, Form()] = settings.DEFAULT_TTS_LANGUAGE,
    speed: Annotated[float, Form()] = 1.0,
):
    """
    Zero-shot voice cloning endpoint powered by k2-fsa/OmniVoice using a reference audio file.
    """
    if not text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Field 'text' cannot be empty.",
        )

    ref_audio_bytes = await ref_audio.read()
    if not ref_audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reference audio is empty.",
        )

    try:
        wav_bytes = await tts_engine.synthesize(
            text=text,
            ref_audio=ref_audio_bytes,
            language=language,
            speed=speed,
        )
        return Response(content=wav_bytes, media_type="audio/wav")
    except Exception as e:
        logger.error(f"Error during voice cloning speech synthesis: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Speech cloning failed: {str(e)}",
        )
