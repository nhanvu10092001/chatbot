import io
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

from app.main import app
from app.auth.dependencies import get_current_user
from app.services.voice_service_client import VoiceServiceClient, voice_client


@pytest.fixture
def client():
    with TestClient(app) as tc:
        yield tc


def test_split_into_sentences():
    vc = VoiceServiceClient()
    text = "Xin chào các bạn! Tôi là trợ lý ảo. Bạn có khỏe không? Hôm nay trời đẹp."
    sentences = vc.split_into_sentences(text)
    assert len(sentences) == 4
    assert sentences[0] == "Xin chào các bạn!"
    assert sentences[1] == "Tôi là trợ lý ảo."
    assert sentences[2] == "Bạn có khỏe không?"
    assert sentences[3] == "Hôm nay trời đẹp."


def test_stream_sentence_chunks():
    async def token_gen():
        tokens = ["Xin ", "chào! ", "Hôm ", "nay ", "thế ", "nào? ", "Tốt ", "lắm."]
        for t in tokens:
            yield t

    async def collect():
        chunks = []
        async for chunk in VoiceServiceClient.stream_sentence_chunks(token_gen()):
            chunks.append(chunk)
        return chunks

    result = asyncio.run(collect())
    assert len(result) == 3
    assert result[0] == "Xin chào!"
    assert result[1] == "Hôm nay thế nào?"
    assert result[2] == "Tốt lắm."


def test_voice_client_transcribe():
    vc = VoiceServiceClient(base_url="http://test-voice:8086")
    with patch.object(vc, "_get_client") as mock_get_client:
        mock_http = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"text": "Xin chào thế giới"}
        mock_resp.raise_for_status.return_value = None
        mock_http.post.return_value = mock_resp
        mock_get_client.return_value = mock_http

        text = asyncio.run(vc.transcribe(b"fake wav bytes", language="vi"))
        assert text == "Xin chào thế giới"
        mock_http.post.assert_called_once()


def test_voice_client_synthesize():
    vc = VoiceServiceClient(base_url="http://test-voice:8086")
    with patch.object(vc, "_get_client") as mock_get_client:
        mock_http = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.content = b"RIFF....WAVEfmt ...."
        mock_resp.raise_for_status.return_value = None
        mock_http.post.return_value = mock_resp
        mock_get_client.return_value = mock_http

        audio = asyncio.run(vc.synthesize("Văn bản cần đọc", language="vie"))
        assert audio.startswith(b"RIFF")
        mock_http.post.assert_called_once()


def test_voice_endpoints_unauthenticated(client):
    resp = client.get("/api/voice/health")
    assert resp.status_code == 401

    resp = client.post("/api/voice/synthesize", json={"text": "hello"})
    assert resp.status_code == 401


def test_voice_endpoints_authenticated(client):
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "0193132e-5000-7000-8000-000000000001",
        "username": "testuser",
        "role": "user",
    }
    try:
        # 1. Health
        with patch.object(voice_client, "check_health", new_callable=AsyncMock) as mock_health:
            mock_health.return_value = {"status": "ok"}
            resp = client.get("/api/voice/health")
            assert resp.status_code == 200
            assert resp.json() == {"status": "ok"}

        # 2. Transcribe
        with patch.object(voice_client, "transcribe", new_callable=AsyncMock) as mock_trans:
            mock_trans.return_value = "Xin chào từ micro"
            audio_file = io.BytesIO(b"dummy wav data")
            resp = client.post(
                "/api/voice/transcribe",
                files={"file": ("mic.wav", audio_file, "audio/wav")},
                data={"language": "vi"},
            )
            assert resp.status_code == 200
            assert resp.json() == {"text": "Xin chào từ micro"}

        # 3. Synthesize
        with patch.object(voice_client, "synthesize", new_callable=AsyncMock) as mock_synth:
            dummy_wav = b"RIFF....WAVEfmt ...."
            mock_synth.return_value = dummy_wav
            resp = client.post(
                "/api/voice/synthesize",
                json={"text": "Xin chào bạn", "language": "vie", "speed": 1.0},
            )
            assert resp.status_code == 200
            assert resp.content == dummy_wav
            assert resp.headers["content-type"] == "audio/wav"

    finally:
        app.dependency_overrides.pop(get_current_user, None)
