import io
import os
import wave
import asyncio
import logging
import tempfile
from typing import Any, AsyncGenerator
import numpy as np

from config import settings, resolve_torch_device

logger = logging.getLogger("voice_service.tts")


def array_to_wav_bytes(audio_array: np.ndarray, sample_rate: int = 24000) -> bytes:
    """Convert numpy float audio array [-1.0, 1.0] to WAV bytes."""
    # Try soundfile first if available
    try:
        import soundfile as sf
        buffer = io.BytesIO()
        sf.write(buffer, audio_array, sample_rate, format="WAV", subtype="PCM_16")
        return buffer.getvalue()
    except (ImportError, Exception):
        pass

    # Fallback to standard library wave module
    clamped = np.clip(audio_array, -1.0, 1.0)
    int16_data = (clamped * 32767).astype(np.int16)

    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)  # Mono
        wav_file.setsampwidth(2)  # 16-bit
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(int16_data.tobytes())

    return buffer.getvalue()


class TTSEngine:
    """Wrapper around k2-fsa/OmniVoice TTS with async non-blocking execution."""

    def __init__(
        self,
        model_id: str | None = None,
        device: str | None = None,
        sample_rate: int = 24000,
    ):
        self.model_id = model_id or settings.OMNIVOICE_MODEL_ID
        raw_device = device or settings.OMNIVOICE_DEVICE
        self.device = resolve_torch_device(raw_device)
        self.sample_rate = sample_rate
        self._model: Any = None
        self._lock = asyncio.Lock()

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _ensure_model_loaded(self):
        if self._model is None:
            logger.info(
                f"Loading OmniVoice model '{self.model_id}' on device='{self.device}'..."
            )
            try:
                import torch
                from omnivoice import OmniVoice

                target_device = self.device
                target_dtype = torch.float16 if target_device == "cuda" else torch.float32

                self._model = OmniVoice.from_pretrained(
                    self.model_id,
                    device_map=target_device,
                    dtype=target_dtype,
                )
                logger.info(f"OmniVoice model '{self.model_id}' loaded successfully.")
            except Exception as e:
                logger.error(f"Failed to load OmniVoice model: {e}")
                raise RuntimeError(
                    f"Could not load OmniVoice model '{self.model_id}': {e}. "
                    "Ensure 'omnivoice' and required model weights are accessible."
                ) from e

    def synthesize_sync(
        self,
        text: str,
        ref_audio: bytes | str | None = None,
        language: str | None = None,
        speed: float = 1.0,
    ) -> bytes:
        """Synchronously synthesize text to WAV audio bytes."""
        text = text.strip()
        if not text:
            return b""

        self._ensure_model_loaded()
        target_lang = language or settings.DEFAULT_TTS_LANGUAGE
        if target_lang == "vie":
            target_lang = "vi"

        temp_audio_path: str | None = None
        ref_audio_input: Any = None

        if ref_audio is not None:
            if isinstance(ref_audio, str):
                ref_audio_input = ref_audio
            elif isinstance(ref_audio, bytes):
                tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
                tmp.write(ref_audio)
                tmp.close()
                temp_audio_path = tmp.name
                ref_audio_input = temp_audio_path

        try:
            if hasattr(self._model, "generate"):
                audio_out = self._model.generate(
                    text=text,
                    language=target_lang,
                    ref_audio=ref_audio_input,
                    speed=speed,
                )
            elif callable(self._model):
                audio_out = self._model(
                    text,
                    language=target_lang,
                    ref_audio=ref_audio_input,
                )
            else:
                raise AttributeError("Loaded OmniVoice model has neither 'generate' nor '__call__'.")

            # Extract numpy audio array
            if isinstance(audio_out, (list, tuple)) and len(audio_out) > 0:
                audio_np = audio_out[0]
            elif hasattr(audio_out, "cpu"):
                audio_np = audio_out.cpu().numpy()
            elif isinstance(audio_out, np.ndarray):
                audio_np = audio_out
            else:
                audio_np = np.array(audio_out)

            if hasattr(audio_np, "cpu"):
                audio_np = audio_np.cpu().numpy()

            if audio_np.ndim > 1:
                audio_np = audio_np.squeeze()

            return array_to_wav_bytes(audio_np, sample_rate=self.sample_rate)
        finally:
            if temp_audio_path and os.path.exists(temp_audio_path):
                try:
                    os.unlink(temp_audio_path)
                except OSError:
                    pass

    async def synthesize(
        self,
        text: str,
        ref_audio: bytes | str | None = None,
        language: str | None = None,
        speed: float = 1.0,
    ) -> bytes:
        """Asynchronously synthesize text to WAV audio without blocking the event loop."""
        return await asyncio.to_thread(
            self.synthesize_sync,
            text,
            ref_audio=ref_audio,
            language=language,
            speed=speed,
        )

    async def synthesize_stream(
        self,
        sentence_stream: AsyncGenerator[str, None],
        ref_audio: bytes | str | None = None,
        language: str | None = None,
        speed: float = 1.0,
    ) -> AsyncGenerator[bytes, None]:
        """Stream synthesized audio chunks sentence by sentence for low-latency TTFA."""
        async for sentence in sentence_stream:
            clean_s = sentence.strip()
            if not clean_s:
                continue
            chunk_bytes = await self.synthesize(
                clean_s,
                ref_audio=ref_audio,
                language=language,
                speed=speed,
            )
            if chunk_bytes:
                yield chunk_bytes


tts_engine = TTSEngine()
