import io
import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient

from main import app
from stt_engine import TranscriptionResult, TranscriptionSegment


@pytest.fixture
def client():
    return TestClient(app)


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "whisper" in data
    assert "omnivoice" in data
    assert data["whisper"]["model"] == "medium"
    assert data["omnivoice"]["model"] == "k2-fsa/OmniVoice"


def test_transcription_endpoint_success(client):
    dummy_result = TranscriptionResult(
        text="Xin chào đây là bài kiểm tra",
        language="vi",
        duration=2.5,
        segments=[
            TranscriptionSegment(id=0, start=0.0, end=2.5, text="Xin chào đây là bài kiểm tra")
        ],
    )

    with patch("main.stt_engine.transcribe", new_callable=AsyncMock) as mock_transcribe:
        mock_transcribe.return_value = dummy_result

        audio_file = io.BytesIO(b"fake wav data")
        response = client.post(
            "/v1/audio/transcriptions",
            files={"file": ("test.wav", audio_file, "audio/wav")},
            data={"model": "medium", "language": "vi", "response_format": "json"},
        )

        assert response.status_code == 200
        assert response.json() == {"text": "Xin chào đây là bài kiểm tra"}


def test_transcription_endpoint_verbose_json(client):
    dummy_result = TranscriptionResult(
        text="Đoạn văn chi tiết",
        language="vi",
        duration=1.2,
        segments=[
            TranscriptionSegment(id=0, start=0.0, end=1.2, text="Đoạn văn chi tiết")
        ],
    )

    with patch("main.stt_engine.transcribe", new_callable=AsyncMock) as mock_transcribe:
        mock_transcribe.return_value = dummy_result

        audio_file = io.BytesIO(b"fake wav data")
        response = client.post(
            "/v1/audio/transcriptions",
            files={"file": ("test.wav", audio_file, "audio/wav")},
            data={"response_format": "verbose_json"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["text"] == "Đoạn văn chi tiết"
        assert len(data["segments"]) == 1
        assert data["segments"][0]["text"] == "Đoạn văn chi tiết"


def test_transcription_endpoint_empty_file(client):
    audio_file = io.BytesIO(b"")
    response = client.post(
        "/v1/audio/transcriptions",
        files={"file": ("empty.wav", audio_file, "audio/wav")},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_speech_endpoint_success(client):
    dummy_wav = b"RIFF....WAVEfmt ...."
    with patch("main.tts_engine.synthesize", new_callable=AsyncMock) as mock_synthesize:
        mock_synthesize.return_value = dummy_wav

        response = client.post(
            "/v1/audio/speech",
            json={
                "input": "Chào bạn, tôi là OmniVoice.",
                "language": "vie",
                "speed": 1.0,
            },
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert response.content == dummy_wav


def test_speech_endpoint_empty_input(client):
    response = client.post(
        "/v1/audio/speech",
        json={"input": "   "},
    )
    assert response.status_code == 400


def test_speech_clone_endpoint_success(client):
    dummy_wav = b"RIFF....WAVEfmt ...."
    with patch("main.tts_engine.synthesize", new_callable=AsyncMock) as mock_synthesize:
        mock_synthesize.return_value = dummy_wav

        ref_file = io.BytesIO(b"fake reference voice wav")
        response = client.post(
            "/v1/audio/speech/clone",
            files={"ref_audio": ("ref.wav", ref_file, "audio/wav")},
            data={"text": "Giọng nhân bản của bạn.", "language": "vie"},
        )

        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        assert response.content == dummy_wav
