import io
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from config import (
    settings,
    resolve_whisper_device,
    resolve_whisper_compute_type,
)

logger = logging.getLogger("voice_service.stt")


@dataclass
class TranscriptionSegment:
    id: int
    start: float
    end: float
    text: str


@dataclass
class TranscriptionResult:
    text: str
    language: str
    duration: float
    segments: list[TranscriptionSegment] = field(default_factory=list)


class STTEngine:
    """Wrapper around faster-whisper WhisperModel with async non-blocking execution."""

    def __init__(
        self,
        model_size: str | None = None,
        device: str | None = None,
        compute_type: str | None = None,
        download_root: str | None = None,
        beam_size: int | None = None,
    ):
        self.model_size = model_size or settings.WHISPER_MODEL
        raw_device = device or settings.WHISPER_DEVICE
        self.device = resolve_whisper_device(raw_device)
        raw_compute = compute_type or settings.WHISPER_COMPUTE_TYPE
        self.compute_type = resolve_whisper_compute_type(self.device, raw_compute)
        self.download_root = download_root or settings.WHISPER_DOWNLOAD_ROOT
        self.beam_size = beam_size or settings.WHISPER_BEAM_SIZE
        self._model: Any = None
        self._lock = asyncio.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _ensure_model_loaded(self):
        if self._model is None:
            logger.info(
                f"Loading faster-whisper model '{self.model_size}' "
                f"on device='{self.device}', compute_type='{self.compute_type}'..."
            )
            from faster_whisper import WhisperModel

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                download_root=self.download_root,
            )
            logger.info(f"faster-whisper model '{self.model_size}' loaded successfully.")

    def transcribe_sync(
        self,
        audio_data: bytes | io.BytesIO | str,
        language: str | None = None,
        beam_size: int | None = None,
        prompt: str | None = None,
    ) -> TranscriptionResult:
        """Synchronously transcribe audio data using faster-whisper."""
        self._ensure_model_loaded()

        if isinstance(audio_data, bytes):
            audio_source: Any = io.BytesIO(audio_data)
        else:
            audio_source = audio_data

        target_lang = language or settings.DEFAULT_STT_LANGUAGE
        target_beam = beam_size or self.beam_size

        segments_iter, info = self._model.transcribe(
            audio_source,
            language=target_lang if target_lang != "auto" else None,
            beam_size=target_beam,
            initial_prompt=prompt,
        )

        segments: list[TranscriptionSegment] = []
        text_parts: list[str] = []

        for seg in segments_iter:
            clean_text = seg.text.strip()
            if clean_text:
                segments.append(
                    TranscriptionSegment(
                        id=seg.id,
                        start=float(seg.start),
                        end=float(seg.end),
                        text=clean_text,
                    )
                )
                text_parts.append(clean_text)

        full_text = " ".join(text_parts).strip()
        detected_lang = getattr(info, "language", target_lang)
        duration = float(getattr(info, "duration", 0.0))

        return TranscriptionResult(
            text=full_text,
            language=detected_lang,
            duration=duration,
            segments=segments,
        )

    async def transcribe(
        self,
        audio_data: bytes | io.BytesIO | str,
        language: str | None = None,
        beam_size: int | None = None,
        prompt: str | None = None,
    ) -> TranscriptionResult:
        """Asynchronously transcribe audio by offloading CPU/GPU computation to thread pool."""
        return await asyncio.to_thread(
            self.transcribe_sync,
            audio_data,
            language=language,
            beam_size=beam_size,
            prompt=prompt,
        )


stt_engine = STTEngine()
