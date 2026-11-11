import pytest
from config import (
    VoiceSettings,
    resolve_torch_device,
    resolve_whisper_device,
    resolve_whisper_compute_type,
)


def test_device_resolvers():
    # Whisper device resolution
    assert resolve_whisper_device("cuda") == "cuda"
    assert resolve_whisper_device("cpu") == "cpu"
    auto_dev = resolve_whisper_device("auto")
    assert auto_dev in ("cuda", "cpu")

    # Compute type resolution
    assert resolve_whisper_compute_type("cuda", "auto") == "float16"
    assert resolve_whisper_compute_type("cpu", "auto") == "int8"
    assert resolve_whisper_compute_type("cpu", "float32") == "float32"

    # PyTorch device resolution
    assert resolve_torch_device("cpu") == "cpu"
    torch_dev = resolve_torch_device("auto")
    assert torch_dev in ("cuda", "mps", "cpu")


def test_voice_settings_defaults():
    s = VoiceSettings()
    assert s.PORT == 8086
    assert s.WHISPER_MODEL == "medium"
    assert s.OMNIVOICE_MODEL_ID == "k2-fsa/OmniVoice"
    assert s.resolved_whisper_device in ("cuda", "cpu")
    assert s.resolved_whisper_compute_type in ("float16", "int8")
    assert s.resolved_omnivoice_device in ("cuda", "mps", "cpu")
