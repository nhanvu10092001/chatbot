import logging
from typing import Annotated, Any, Dict
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.services.voice_service_client import voice_client

logger = logging.getLogger("app.routers.voice")

router = APIRouter(prefix="/api/voice", tags=["Voice (STT & TTS)"])


class SynthesizeRequest(BaseModel):
    text: str = Field(..., min_length=1, description="Văn bản cần tổng hợp thành giọng nói")
    voice: str = Field(default="default", description="Giọng nói mẫu")
    language: str = Field(default="vie", description="Mã ngôn ngữ ISO (vie / eng)")
    speed: float = Field(default=1.0, ge=0.5, le=2.0, description="Tốc độ đọc")


@router.get("/health")
async def voice_health(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Kiểm tra tình trạng kết nối tới voice-service microservice."""
    return await voice_client.check_health()


@router.post("/transcribe")
async def transcribe_audio(
    file: Annotated[UploadFile, File(...)],
    language: Annotated[str, Form()] = "vi",
    prompt: Annotated[str | None, Form()] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Nhận file ghi âm giọng nói từ người dùng và chuyển đổi thành văn bản (STT)
    sử dụng faster-whisper-medium.
    """
    audio_bytes = await file.read()
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tập tin âm thanh tải lên rỗng.",
        )

    try:
        text = await voice_client.transcribe(
            audio_bytes=audio_bytes,
            filename=file.filename or "recording.wav",
            language=language,
            prompt=prompt,
        )
        return {"text": text}
    except Exception as e:
        logger.error(f"Lỗi khi transcribe audio: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Quá trình nhận dạng giọng nói thất bại: {str(e)}",
        )


@router.post("/synthesize")
async def synthesize_speech(
    req: SynthesizeRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """
    Nhận văn bản và tạo tệp âm thanh giọng nói (TTS) sử dụng k2-fsa/OmniVoice.
    """
    try:
        wav_bytes = await voice_client.synthesize(
            text=req.text,
            voice=req.voice,
            language=req.language,
            speed=req.speed,
        )
        return Response(content=wav_bytes, media_type="audio/wav")
    except Exception as e:
        logger.error(f"Lỗi khi tổng hợp giọng nói: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Quá trình tổng hợp giọng nói thất bại: {str(e)}",
        )
