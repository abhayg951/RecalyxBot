"""
Shared media metadata extraction and audio download helpers via yt-dlp.
"""

import logging
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from yt_dlp import YoutubeDL
from yt_dlp.utils import (
    DownloadError,
    ExtractorError as YtdlpExtractorError,
    GeoRestrictedError,
    MaxDownloadsReached,
    PostProcessingError,
    UnsupportedError,
)

from .exceptions import (
    ContentUnavailableError,
    ExtractionFailedError,
    ExtractorError,
    InvalidURLError,
    RateLimitError,
)

logger = logging.getLogger(__name__)

_PRIVATE_MARKERS = ("private", "login", "authentication", "sign in")
_RATE_LIMIT_MARKERS = ("rate limit", "too many requests", "429")
_NOT_FOUND_MARKERS = ("not found", "404", "deleted", "removed")

_PLATFORM_CONFIG: dict[str, dict[str, Any]] = {
    "youtube": {
        "label": "YouTube",
        "hosts": ("youtube.com", "youtu.be"),
        "metadata_keys": (
            "uploader",
            "channel",
            "duration",
            "view_count",
            "upload_date",
        ),
    },
    "instagram": {
        "label": "Instagram",
        "hosts": ("instagram.com",),
        "metadata_keys": (
            "id",
            "uploader",
            "duration",
            "view_count",
            "like_count",
            "comment_count",
            "upload_date",
        ),
    },
}


def _get_platform_config(source_type: str) -> tuple[str, dict[str, Any]]:
    """Return normalized source_type and config or raise ValueError."""
    normalized = source_type.strip().lower() if isinstance(source_type, str) else ""
    config = _PLATFORM_CONFIG.get(normalized)
    if config is None:
        supported = ", ".join(sorted(_PLATFORM_CONFIG))
        raise ValueError(
            f"Unsupported source_type '{source_type}'. Expected one of: {supported}"
        )
    return normalized, config


def _validate_url(url: str, label: str, allowed_hosts: tuple[str, ...]) -> str:
    """Validate that a URL uses HTTP(S) and matches an allowed host or subdomain."""
    if not url or not isinstance(url, str) or not url.strip():
        raise InvalidURLError("URL must be a non-empty string")

    clean_url = url.strip()
    parsed = urlparse(clean_url)
    host = (parsed.hostname or "").lower()

    if parsed.scheme.lower() not in {"http", "https"} or not host:
        raise InvalidURLError(f"URL must be a valid {label} URL")

    if not any(host == h or host.endswith(f".{h}") for h in allowed_hosts):
        raise InvalidURLError(f"URL must be a {label} URL")

    return clean_url


def _classify_ytdlp_error(
    error: Exception,
    label: str,
    action: str,
) -> ExtractorError:
    """Translate yt-dlp extractor and download errors into domain exceptions."""
    error_msg = str(error).lower()

    if any(marker in error_msg for marker in _PRIVATE_MARKERS):
        return ContentUnavailableError("Content is private or requires login")

    if any(marker in error_msg for marker in _RATE_LIMIT_MARKERS):
        return RateLimitError(f"Rate limited by {label}. Please try again later.")

    if any(marker in error_msg for marker in _NOT_FOUND_MARKERS):
        return ContentUnavailableError("Content not found or has been deleted")

    return ExtractionFailedError(f"Failed to {action}: {error}")


def _run_ytdlp(
    url: str,
    label: str,
    options: dict[str, Any],
    *,
    download: bool,
    action: str,
) -> tuple[dict[str, Any], Path | None]:
    """Run yt-dlp extract_info with unified exception mapping and info checks."""
    try:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=download)
            prepared_path = (
                Path(ydl.prepare_filename(info)) if (download and info) else None
            )
    except UnsupportedError as e:
        logger.error("Unsupported URL format (%s): %s - %s", label, url, e)
        raise InvalidURLError(f"Unsupported {label} URL format: {url}") from e
    except GeoRestrictedError as e:
        logger.error("Geo-restricted content (%s): %s - %s", label, url, e)
        raise ContentUnavailableError(
            "Content is geo-restricted and unavailable in your region"
        ) from e
    except MaxDownloadsReached as e:
        logger.error("Max downloads reached (%s): %s - %s", label, url, e)
        raise RateLimitError(f"Rate limited by {label}. Please try again later.") from e
    except PostProcessingError as e:
        logger.error("Post-processing failed (%s): %s - %s", label, url, e)
        raise ExtractionFailedError(f"Audio conversion failed: {e}") from e
    except (YtdlpExtractorError, DownloadError) as e:
        mapped = _classify_ytdlp_error(e, label, action)
        logger.error("%s (%s): %s - %s", type(mapped).__name__, label, url, e)
        raise mapped from e
    except Exception as e:
        logger.exception("Unexpected error during %s (%s) for %s", action, label, url)
        raise ExtractionFailedError(f"Unexpected error: {e}") from e

    if not info:
        logger.error("No info extracted (%s): %s", label, url)
        raise ExtractionFailedError("No metadata could be extracted from the URL")

    if not info.get("id"):
        logger.error("No ID in extracted info (%s): %s", label, url)
        raise ExtractionFailedError("Extracted metadata is incomplete (missing ID)")

    return info, prepared_path


def extract_media_metadata(url: str, source_type: str) -> dict[str, Any]:
    """
    Extract normalized metadata from a supported media URL without downloading.

    Args:
        url: Media URL to extract metadata from.
        source_type: Platform identifier (e.g., "youtube", "instagram").

    Returns:
        Dictionary with source_type, url, title, content, and platform metadata.
    """
    normalized_source, config = _get_platform_config(source_type)
    label = config["label"]
    clean_url = _validate_url(url, label, config["hosts"])

    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }

    info, _ = _run_ytdlp(
        clean_url,
        label,
        options,
        download=False,
        action="extract metadata",
    )

    return {
        "source_type": normalized_source,
        "url": info.get("webpage_url") or clean_url,
        "title": info.get("title"),
        "content": info.get("description") or "",
        "metadata": {key: info.get(key) for key in config["metadata_keys"]},
    }


def download_media_audio(
    url: str,
    source_type: str,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """
    Download audio from a supported media URL and convert it to MP3.

    Args:
        url: Media URL to download audio from.
        source_type: Platform identifier (e.g., "youtube", "instagram").
        output_dir: Optional directory override; defaults to downloads/<source_type>.

    Returns:
        Dictionary containing video_id, title, audio_path, duration, source_type, and url.
    """
    normalized_source, config = _get_platform_config(source_type)
    label = config["label"]
    clean_url = _validate_url(url, label, config["hosts"])

    download_dir = (
        Path(output_dir)
        if output_dir is not None
        else Path("downloads") / normalized_source
    )
    download_dir.mkdir(parents=True, exist_ok=True)

    options = {
        "format": "bestaudio/best",
        "outtmpl": str(download_dir / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "no_warnings": True,
        "quiet": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "128",
            }
        ],
    }

    info, prepared_path = _run_ytdlp(
        clean_url,
        label,
        options,
        download=True,
        action="download audio",
    )

    audio_path = (
        prepared_path.with_suffix(".mp3")
        if prepared_path is not None
        else download_dir / f"{info['id']}.mp3"
    )
    if not audio_path.is_file():
        fallback_path = download_dir / f"{info['id']}.mp3"
        if fallback_path.is_file():
            audio_path = fallback_path
        else:
            logger.error("Audio file not found after download: %s", audio_path)
            raise ExtractionFailedError(
                f"Audio file not found after download: {audio_path}"
            )

    return {
        "source_type": normalized_source,
        "video_id": info["id"],
        "title": info.get("title"),
        "audio_path": str(audio_path.resolve()),
        "duration": info.get("duration"),
        "url": info.get("webpage_url") or clean_url,
    }
