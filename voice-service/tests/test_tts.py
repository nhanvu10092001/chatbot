import asyncio
import numpy as np
import pytest
from unittest.mock import MagicMock
from tts_engine import TTSEngine, array_to_wav_bytes


def test_array_to_wav_bytes():
    # 0.5s of sine wave at 24000Hz
    sr = 24000
    t = np.linspace(0, 0.5, int(sr * 0.5), endpoint=False)
    sine = 0.5 * np.sin(2 * np.pi * 440 * t)

    wav_bytes = array_to_wav_bytes(sine, sample_rate=sr)
    assert len(wav_bytes) > 44  # WAV header is 44 bytes
    assert wav_bytes.startswith(b"RIFF")
    assert b"WAVE" in wav_bytes[:16]


def test_tts_engine_init():
    engine = TTSEngine(model_id="k2-fsa/OmniVoice", device="cpu", sample_rate=24000)
    assert engine.model_id == "k2-fsa/OmniVoice"
    assert engine.device == "cpu"
    assert engine.sample_rate == 24000
    assert engine.is_loaded is False


def test_tts_engine_empty_text():
    engine = TTSEngine(device="cpu")
    assert engine.synthesize_sync("") == b""
    assert engine.synthesize_sync("   ") == b""


def test_tts_engine_synthesize_sync():
    engine = TTSEngine(device="cpu")
    mock_model = MagicMock()
    # Mock generate returning a 1D numpy array
    sr = 24000
    dummy_audio = np.zeros(sr, dtype=np.float32)
    mock_model.generate.return_value = dummy_audio
    engine._model = mock_model

    wav_bytes = engine.synthesize_sync("Xin chào bạn", language="vie")
    assert wav_bytes.startswith(b"RIFF")
    mock_model.generate.assert_called_once_with(
        text="Xin chào bạn",
        prompt_speech=None,
        language="vie",
        speed=1.0,
    )


def test_tts_engine_synthesize_stream():
    engine = TTSEngine(device="cpu")
    mock_model = MagicMock()
    dummy_audio = np.zeros(12000, dtype=np.float32)
    mock_model.generate.return_value = dummy_audio
    engine._model = mock_model

    async def sentence_gen():
        yield "Câu thứ nhất."
        yield "Câu thứ hai."

    async def run_stream():
        chunks = []
        async for chunk in engine.synthesize_stream(sentence_gen(), language="vie"):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(run_stream())
    assert len(chunks) == 2
    assert chunks[0].startswith(b"RIFF")
    assert chunks[1].startswith(b"RIFF")
    assert mock_model.generate.call_count == 2
