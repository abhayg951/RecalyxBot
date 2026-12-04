"""
YouTube metadata and audio extractors.
"""

from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from extractors.media import download_media_audio, extract_media_metadata
else:
    from .media import download_media_audio, extract_media_metadata


def extract_youtube_metadata(url: str) -> dict[str, Any]:
    """Extract metadata from a YouTube URL without downloading."""
    return extract_media_metadata(url, "youtube")


def download_youtube_audio(
    url: str,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Download audio from a YouTube URL as MP3."""
    return download_media_audio(url, "youtube", output_dir=output_dir)
