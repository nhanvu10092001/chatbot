import os
import torch
from pydantic_settings import BaseSettings, SettingsConfigDict


def resolve_torch_device(device_str: str = "auto") -> str:
    """Resolve PyTorch device: cuda > mps > cpu."""
    if device_str != "auto":
        return device_str
    if torch.cuda.is_available():
        return "cuda"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def resolve_whisper_device(device_str: str = "auto") -> str:
    """Resolve CTranslate2/Whisper device: cuda > cpu (CTranslate2 doesn't support mps)."""
    if device_str != "auto":
        return device_str
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


def resolve_whisper_compute_type(device: str, compute_type_str: str = "auto") -> str:
    """Resolve Whisper compute type based on device."""
    if compute_type_str != "auto":
        return compute_type_str
    if device == "cuda":
        return "float16"
    return "int8"


class VoiceSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Service Configuration
    HOST: str = "0.0.0.0"
    PORT: int = 8086
    LOG_LEVEL: str = "INFO"

    # STT Settings (faster-whisper)
    WHISPER_MODEL: str = "medium"
    WHISPER_DEVICE: str = "auto"
    WHISPER_COMPUTE_TYPE: str = "auto"
    WHISPER_DOWNLOAD_ROOT: str | None = None
    WHISPER_BEAM_SIZE: int = 5
    DEFAULT_STT_LANGUAGE: str = "vi"

    # TTS Settings (OmniVoice)
    OMNIVOICE_MODEL_ID: str = "k2-fsa/OmniVoice"
    OMNIVOICE_DEVICE: str = "auto"
    DEFAULT_TTS_LANGUAGE: str = "vie"
    DEFAULT_SPEAKER_VOICE: str = "default"

    @property
    def resolved_whisper_device(self) -> str:
        return resolve_whisper_device(self.WHISPER_DEVICE)

    @property
    def resolved_whisper_compute_type(self) -> str:
        return resolve_whisper_compute_type(self.resolved_whisper_device, self.WHISPER_COMPUTE_TYPE)

    @property
    def resolved_omnivoice_device(self) -> str:
        return resolve_torch_device(self.OMNIVOICE_DEVICE)


settings = VoiceSettings()
