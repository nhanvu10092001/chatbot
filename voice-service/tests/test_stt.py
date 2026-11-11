import sys
import asyncio
from unittest.mock import MagicMock, patch
import pytest

from stt_engine import STTEngine, TranscriptionResult, TranscriptionSegment


class DummySegment:
    def __init__(self, seg_id: int, start: float, end: float, text: str):
        self.id = seg_id
        self.start = start
        self.end = end
        self.text = text


class DummyInfo:
    def __init__(self, language: str, duration: float):
        self.language = language
        self.duration = duration


@pytest.fixture
def mock_whisper():
    mock_faster_whisper = MagicMock()
    mock_model_instance = MagicMock()
    mock_faster_whisper.WhisperModel.return_value = mock_model_instance

    dummy_segments = [
        DummySegment(0, 0.0, 1.5, "Xin chào"),
        DummySegment(1, 1.5, 3.0, "tôi là trợ lý ảo"),
    ]
    dummy_info = DummyInfo("vi", 3.0)
    mock_model_instance.transcribe.return_value = (iter(dummy_segments), dummy_info)

    with patch.dict(sys.modules, {"faster_whisper": mock_faster_whisper}):
        yield mock_model_instance


def test_stt_engine_init():
    engine = STTEngine(model_size="base", device="cpu", compute_type="int8")
    assert engine.model_size == "base"
    assert engine.device == "cpu"
    assert engine.compute_type == "int8"
    assert engine.is_loaded is False


def test_stt_engine_transcribe_sync(mock_whisper):
    engine = STTEngine(model_size="medium", device="cpu", compute_type="int8")
    dummy_wav = b"RIFF....WAVEfmt ...."

    result = engine.transcribe_sync(dummy_wav, language="vi")

    assert engine.is_loaded is True
    assert isinstance(result, TranscriptionResult)
    assert result.text == "Xin chào tôi là trợ lý ảo"
    assert result.language == "vi"
    assert result.duration == 3.0
    assert len(result.segments) == 2
    assert result.segments[0].text == "Xin chào"
    assert result.segments[1].text == "tôi là trợ lý ảo"


def test_stt_engine_transcribe_async(mock_whisper):
    engine = STTEngine(model_size="medium", device="cpu", compute_type="int8")
    dummy_wav = b"RIFF....WAVEfmt ...."

    result = asyncio.run(engine.transcribe(dummy_wav, language="vi"))

    assert isinstance(result, TranscriptionResult)
    assert result.text == "Xin chào tôi là trợ lý ảo"
    assert len(result.segments) == 2
