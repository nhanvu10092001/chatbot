"""
OCR Backend Factory for creating OCR instances
Based on test/ocr_factory.py pattern - PaddleOCR only
"""
from typing import Any, Callable, Dict, List

from .ocr_backend import OCRBackend
from .paddleocr_backend import PaddleOCRBackend
from .Tesseract_backend import TesseractBackend
from .Surya_backend import SuryaBackend
from .EasyOCR_backend import EasyOCRBackend
from .DocTRTrOCR_backend import DocTRTrOCRBackend


class OCRFactory:
    """Factory for creating OCR backend instances."""

    _providers = {}

    @classmethod
    def register_provider(cls, name: str, factory_func: Callable):
        """Register a new OCR provider factory function."""
        cls._providers[name.lower()] = factory_func

    @classmethod
    def list_available_backends(cls) -> List[str]:
        """List all registered OCR backends"""
        cls._try_register_common_providers()
        return list(cls._providers.keys())

    @classmethod
    def create_backend(
        cls,
        backend_name: str,
        config: Dict[str, Any] = None,
        **kwargs: Any,
    ) -> OCRBackend:
        """
        Create an OCR backend instance based on configuration.

        Args:
            backend_name: Name of the backend to create
            config: Backend-specific configuration
            **kwargs: Additional arguments

        Returns:
            Initialized OCR backend instance
        """
        backend_name = backend_name.lower()
        config = config or {}

        if backend_name not in cls._providers:
            cls._try_register_common_providers()

        if backend_name not in cls._providers:
            available = list(cls._providers.keys())
            raise ValueError(f"Unsupported OCR backend: {backend_name}. Available: {available}")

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
        """Register all available OCR providers."""
        if "paddleocr" not in cls._providers:
            def create_paddleocr(config: Dict[str, Any] = None, **kwargs) -> OCRBackend:
                return PaddleOCRBackend(config or {})

            cls.register_provider("paddleocr", create_paddleocr)

        if "tesseract" not in cls._providers:
            def create_tesseract(config: Dict[str, Any] = None, **kwargs) -> OCRBackend:
                return TesseractBackend(config or {})

            cls.register_provider("tesseract", create_tesseract)

        if "surya" not in cls._providers:
            def create_surya(config: Dict[str, Any] = None, **kwargs) -> OCRBackend:
                return SuryaBackend(config or {})

            cls.register_provider("surya", create_surya)

        if "easyocr" not in cls._providers:
            def create_easyocr(config: Dict[str, Any] = None, **kwargs) -> OCRBackend:
                return EasyOCRBackend(config or {})

            cls.register_provider("easyocr", create_easyocr)

        if "doctr_trocr" not in cls._providers:
            def create_doctr_trocr(config: Dict[str, Any] = None, **kwargs) -> OCRBackend:
                return DocTRTrOCRBackend(config or {})

            cls.register_provider("doctr_trocr", create_doctr_trocr)
