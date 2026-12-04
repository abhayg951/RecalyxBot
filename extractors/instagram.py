"""
Instagram metadata and audio extractors.
"""

from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from extractors.media import download_media_audio, extract_media_metadata
else:
    from .media import download_media_audio, extract_media_metadata


def extract_instagram_metadata(url: str) -> dict[str, Any]:
    """Extract metadata from an Instagram Reel/Post URL."""
    return extract_media_metadata(url, "instagram")


def download_instagram_audio(
    url: str,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Download audio from an Instagram Reel/Post URL as MP3."""
    return download_media_audio(url, "instagram", output_dir=output_dir)


if __name__ == "__main__":
    test_url = "https://www.instagram.com/reel/DgevnGFh1-0/?hvrq=d3ZrdGJiYWpnd2Jp"
    try:
        metadata = extract_instagram_metadata(test_url)
        print("Extracted Metadata:", metadata)
    except Exception as e:
        print("Error extracting metadata:", e)

    try:
        audio_info = download_instagram_audio(test_url, output_dir=Path("downloads/instagram"))
        print("Downloaded Audio Info:", audio_info)
    except Exception as e:
        print("Error downloading audio:", e)
