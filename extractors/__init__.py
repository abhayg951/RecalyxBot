"""
Extractor modules for RecalyxBot.
"""

from .exceptions import (
    ExtractorError,
    InvalidURLError,
    ContentUnavailableError,
    ExtractionFailedError,
    RateLimitError,
)
from .media import download_media_audio, extract_media_metadata
from .instagram import extract_instagram_metadata, download_instagram_audio
from .youtube import download_youtube_audio, extract_youtube_metadata

__all__ = [
    "ExtractorError",
    "InvalidURLError",
    "ContentUnavailableError",
    "ExtractionFailedError",
    "RateLimitError",
    "extract_media_metadata",
    "download_media_audio",
    "extract_instagram_metadata",
    "download_instagram_audio",
    "download_youtube_audio",
    "extract_youtube_metadata",
]
