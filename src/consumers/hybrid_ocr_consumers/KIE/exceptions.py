"""
Custom exceptions for KIE module
"""


class KIEError(Exception):
    """Base exception for KIE module"""
    pass


class KIEInitializationError(KIEError):
    """Raised when backend initialization fails"""
    pass


class KIEExtractionError(KIEError):
    """Raised when extraction fails"""
    pass


class KIEImageEncodingError(KIEError):
    """Raised when image encoding fails"""
    pass


class KIESchemaValidationError(KIEError):
    """Raised when schema validation fails"""
    pass
