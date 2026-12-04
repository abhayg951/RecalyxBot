"""
Common exceptions for all extractors.
"""


class ExtractorError(Exception):
    """Base exception for extractor errors."""
    pass


class InvalidURLError(ExtractorError):
    """Raised when the URL is invalid or not supported."""
    pass


class ContentUnavailableError(ExtractorError):
    """Raised when content is private, deleted, or geo-restricted."""
    pass


class ExtractionFailedError(ExtractorError):
    """Raised when metadata extraction fails."""
    pass


class RateLimitError(ExtractorError):
    """Raised when rate limited by the platform."""
    pass