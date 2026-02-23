"""
BBox Mapper Backend Factory for creating BBox Mapper instances
Based on KIE Factory pattern
"""
from typing import Any, Callable, Dict, List

from .bbox_mapper_backend import BBoxMapperBackend
from .exhaustive_mapper_backend import ExhaustiveMapperBackend


class BBoxMapperFactory:
    """Factory for creating BBox Mapper backend instances."""

    _providers = {}

    @classmethod
    def register_provider(cls, name: str, factory_func: Callable):
        """Register a new BBox Mapper provider factory function."""
        cls._providers[name.lower()] = factory_func

    @classmethod
    def list_available_backends(cls) -> List[str]:
        """List all registered BBox Mapper backends"""
        cls._try_register_common_providers()
        return list(cls._providers.keys())

    @classmethod
    def create_backend(
        cls,
        backend_name: str,
        config: Dict[str, Any] = None,
        **kwargs: Any,
    ) -> BBoxMapperBackend:
        """
        Create a BBox Mapper backend instance based on configuration.

        Args:
            backend_name: Name of the backend to create
            config: Backend-specific configuration
            **kwargs: Additional arguments

        Returns:
            Initialized BBox Mapper backend instance
        """
        backend_name = backend_name.lower()
        config = config or {}

        if backend_name not in cls._providers:
            cls._try_register_common_providers()

        if backend_name not in cls._providers:
            available = list(cls._providers.keys())
            raise ValueError(f"Unsupported BBox Mapper backend: {backend_name}. Available: {available}")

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
        """Register ExhaustiveMapper provider."""
        if "exhaustive" not in cls._providers:
            def create_exhaustive(config: Dict[str, Any] = None) -> BBoxMapperBackend:
                return ExhaustiveMapperBackend(config or {})

            cls.register_provider("exhaustive", create_exhaustive)
