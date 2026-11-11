import re
import logging
from typing import AsyncGenerator
import httpx

from app.config import settings

logger = logging.getLogger("app.services.voice")

# Regex to split on sentence boundaries (. ! ? ; : and newlines)
SENTENCE_SPLIT_REGEX = re.compile(r"([.!?;:\n]+)")


class VoiceServiceClient:
    """Non-blocking HTTP client for the voice-service microservice."""

    def __init__(self, base_url: str | None = None, timeout: float | None = None):
        self.base_url = (base_url or getattr(settings, "voice_service_url", "http://localhost:8086")).rstrip("/")
        self.timeout = timeout or getattr(settings, "voice_service_timeout", 60.0)
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.timeout, connect=5.0),
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=50),
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def check_health(self) -> dict:
        """Check voice service health and model status."""
        client = await self._get_client()
        try:
            resp = await client.get("/health")
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.warning(f"Voice service health check failed at {self.base_url}: {e}")
            return {"status": "unavailable", "error": str(e)}

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        language: str = "vi",
        prompt: str | None = None,
    ) -> str:
        """Send audio to STT service and return transcribed text."""
        client = await self._get_client()
        files = {"file": (filename, audio_bytes, "audio/wav")}
        data = {"language": language, "response_format": "json"}
        if prompt:
            data["prompt"] = prompt

        resp = await client.post("/v1/audio/transcriptions", files=files, data=data)
        resp.raise_for_status()
        payload = resp.json()
        return payload.get("text", "")

    async def synthesize(
        self,
        text: str,
        voice: str = "default",
        language: str = "vie",
        speed: float = 1.0,
    ) -> bytes:
        """Send text to OmniVoice TTS service and return audio WAV bytes."""
        client = await self._get_client()
        resp = await client.post(
            "/v1/audio/speech",
            json={
                "input": text,
                "voice": voice,
                "language": language,
                "speed": speed,
            },
        )
        resp.raise_for_status()
        return resp.content

    @staticmethod
    def split_into_sentences(text: str) -> list[str]:
        """Split text into sentences for sentence-level TTS synthesis."""
        parts = SENTENCE_SPLIT_REGEX.split(text)
        sentences = []
        for i in range(0, len(parts) - 1, 2):
            sentence = (parts[i] + parts[i + 1]).strip()
            if sentence:
                sentences.append(sentence)
        if len(parts) % 2 == 1 and parts[-1].strip():
            sentences.append(parts[-1].strip())
        return sentences

    @staticmethod
    async def stream_sentence_chunks(
        token_stream: AsyncGenerator[str, None],
    ) -> AsyncGenerator[str, None]:
        """Buffer incoming LLM tokens and yield full sentences as soon as complete."""
        buffer = ""
        async for token in token_stream:
            buffer += token
            parts = SENTENCE_SPLIT_REGEX.split(buffer)
            if len(parts) > 2:
                sentence = parts[0] + parts[1]
                buffer = "".join(parts[2:])
                if sentence.strip():
                    yield sentence.strip()
        if buffer.strip():
            yield buffer.strip()


voice_client = VoiceServiceClient()
