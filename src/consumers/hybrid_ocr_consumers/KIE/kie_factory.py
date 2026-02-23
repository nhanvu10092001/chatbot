"""
KIE Backend Factory for creating KIE instances
Based on OCR Factory pattern - VLM only
"""
from typing import Any, Callable, Dict, List

from .kie_backend import KIEBackend
from .vlm_backend import VLMBackend


class KIEFactory:
    """Factory for creating KIE backend instances."""

    _providers = {}

    @classmethod
    def register_provider(cls, name: str, factory_func: Callable):
        """Register a new KIE provider factory function."""
        cls._providers[name.lower()] = factory_func

    @classmethod
    def list_available_backends(cls) -> List[str]:
        """List all registered KIE backends"""
        cls._try_register_common_providers()
        return list(cls._providers.keys())

    @classmethod
    def create_backend(
        cls,
        backend_name: str,
        config: Dict[str, Any] = None,
        **kwargs: Any,
    ) -> KIEBackend:
        """
        Create a KIE backend instance based on configuration.

        Args:
            backend_name: Name of the backend to create
            config: Backend-specific configuration
            **kwargs: Additional arguments

        Returns:
            Initialized KIE backend instance
        """
        backend_name = backend_name.lower()
        config = config or {}

        if backend_name not in cls._providers:
            cls._try_register_common_providers()

        if backend_name not in cls._providers:
            available = list(cls._providers.keys())
            raise ValueError(f"Unsupported KIE backend: {backend_name}. Available: {available}")

        try:
            print(f"[INFO] Creating {backend_name} backend...")
            backend = cls._providers[backend_name](config=config, **kwargs)

            print(f"[INFO] Initializing {backend_name} backend...")
            backend.initialize()

            print(f"[INFO] {backend_name} backend ready")
            return backend

        except Exception as e:
            print(f"[ERROR] Failed to create/initialize {backend_name} backend: {e}")
            raise

    @classmethod
    def _try_register_common_providers(cls):
        """Register VLM provider."""
        if "vlm" not in cls._providers:
            def create_vlm(config: Dict[str, Any] = None) -> KIEBackend:
                return VLMBackend(config or {})

            cls.register_provider("vlm", create_vlm)
