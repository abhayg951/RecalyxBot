import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yt_dlp.utils import (
    DownloadError,
    ExtractorError as YtdlpExtractorError,
    GeoRestrictedError,
    MaxDownloadsReached,
    PostProcessingError,
    UnsupportedError,
)

from extractors import (
    ContentUnavailableError,
    ExtractionFailedError,
    InvalidURLError,
    RateLimitError,
    download_instagram_audio,
    download_media_audio,
    download_youtube_audio,
    extract_instagram_metadata,
    extract_media_metadata,
    extract_youtube_metadata,
)


def _mock_ydl_factory(
    *,
    info=None,
    side_effect=None,
    prepared_filename: str | None = None,
    create_mp3_on_download: bool = False,
):
    """Build a context-manager mock for yt_dlp.YoutubeDL."""
    captured_options = {}

    class _FakeYoutubeDL:
        def __init__(self, options):
            captured_options.update(options)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            if side_effect is not None:
                raise side_effect
            if download and create_mp3_on_download and info and info.get("id"):
                out_dir = Path(captured_options["outtmpl"]).parent
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / f"{info['id']}.mp3").write_bytes(b"fake-mp3")
            return info

        def prepare_filename(self, item):
            if prepared_filename is not None:
                return prepared_filename
            out_dir = Path(captured_options.get("outtmpl", ".")).parent
            return str(out_dir / f"{item['id']}.webm")

    return _FakeYoutubeDL, captured_options


class TestURLAndSourceValidation(unittest.TestCase):
    def test_rejects_empty_and_non_string_urls(self):
        for bad in ("", "   ", None, 123):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidURLError):
                    extract_instagram_metadata(bad)  # type: ignore[arg-type]
                with self.assertRaises(InvalidURLError):
                    extract_youtube_metadata(bad)  # type: ignore[arg-type]

    def test_rejects_spoofed_substring_and_non_http_urls(self):
        spoofed_instagram = [
            "https://evil.com/?next=instagram.com",
            "https://notinstagram.com/reel/abc/",
            "ftp://instagram.com/reel/abc/",
        ]
        for url in spoofed_instagram:
            with self.subTest(url=url):
                with self.assertRaises(InvalidURLError):
                    extract_instagram_metadata(url)
                with self.assertRaises(InvalidURLError):
                    download_instagram_audio(url)

        spoofed_youtube = [
            "https://evil.com/?v=youtube.com",
            "https://notyoutube.com/watch?v=123",
            "javascript://youtu.be/abc",
        ]
        for url in spoofed_youtube:
            with self.subTest(url=url):
                with self.assertRaises(InvalidURLError):
                    extract_youtube_metadata(url)
                with self.assertRaises(InvalidURLError):
                    download_youtube_audio(url)

    def test_rejects_unsupported_source_type(self):
        with self.assertRaises(ValueError):
            extract_media_metadata("https://example.com", "tiktok")
        with self.assertRaises(ValueError):
            download_media_audio("https://example.com", "tiktok")


class TestMetadataExtraction(unittest.TestCase):
    def test_instagram_metadata_extraction_preserves_platform_fields(self):
        sample_info = {
            "id": "ig123",
            "webpage_url": "https://www.instagram.com/reel/ig123/",
            "title": "Sample Reel",
            "description": "Reel caption",
            "uploader": "creator",
            "channel": "ignored_for_ig",
            "duration": 15,
            "view_count": 1000,
            "like_count": 50,
            "comment_count": 5,
            "upload_date": "20261201",
        }
        fake_ydl, options = _mock_ydl_factory(info=sample_info)

        with patch("extractors.media.YoutubeDL", fake_ydl):
            result = extract_instagram_metadata(
                " https://www.instagram.com/reel/ig123/ "
            )

        self.assertTrue(options["noplaylist"])
        self.assertTrue(options["skip_download"])
        self.assertEqual(result["source_type"], "instagram")
        self.assertEqual(result["url"], "https://www.instagram.com/reel/ig123/")
        self.assertEqual(result["title"], "Sample Reel")
        self.assertEqual(result["content"], "Reel caption")
        self.assertEqual(
            set(result["metadata"].keys()),
            {
                "id",
                "uploader",
                "duration",
                "view_count",
                "like_count",
                "comment_count",
                "upload_date",
            },
        )
        self.assertEqual(result["metadata"]["id"], "ig123")
        self.assertEqual(result["metadata"]["like_count"], 50)

    def test_youtube_metadata_extraction_preserves_platform_fields(self):
        sample_info = {
            "id": "yt123",
            "webpage_url": "https://www.youtube.com/watch?v=yt123",
            "title": "Sample Video",
            "description": "",
            "uploader": "Channel Name",
            "channel": "Channel Name",
            "duration": 120,
            "view_count": 5000,
            "like_count": 999,
            "upload_date": "20261201",
        }
        fake_ydl, options = _mock_ydl_factory(info=sample_info)

        with patch("extractors.media.YoutubeDL", fake_ydl):
            result = extract_youtube_metadata("https://youtu.be/yt123")

        self.assertTrue(options["noplaylist"])
        self.assertTrue(options["no_warnings"])
        self.assertEqual(result["source_type"], "youtube")
        self.assertEqual(
            set(result["metadata"].keys()),
            {"uploader", "channel", "duration", "view_count", "upload_date"},
        )
        self.assertEqual(result["metadata"]["channel"], "Channel Name")


class TestExceptionHandling(unittest.TestCase):
    def test_ytdlp_exceptions_are_mapped_consistently(self):
        cases = [
            (YtdlpExtractorError("This video is private"), ContentUnavailableError),
            (YtdlpExtractorError("Login required to view"), ContentUnavailableError),
            (YtdlpExtractorError("HTTP Error 429: Too Many Requests"), RateLimitError),
            (YtdlpExtractorError("HTTP Error 404: Not Found"), ContentUnavailableError),
            (YtdlpExtractorError("Some unknown parser failure"), ExtractionFailedError),
            (DownloadError("rate limit exceeded"), RateLimitError),
            (DownloadError("404 not found"), ContentUnavailableError),
            (DownloadError("network reset"), ExtractionFailedError),
            (UnsupportedError("unsupported"), InvalidURLError),
            (GeoRestrictedError("blocked in your country"), ContentUnavailableError),
            (MaxDownloadsReached("limit"), RateLimitError),
            (PostProcessingError("ffmpeg missing"), ExtractionFailedError),
        ]

        for err, expected_exc in cases:
            with self.subTest(err=repr(err), expected=expected_exc.__name__):
                fake_ydl, _ = _mock_ydl_factory(side_effect=err)
                with patch("extractors.media.YoutubeDL", fake_ydl):
                    with self.assertRaises(expected_exc):
                        extract_youtube_metadata("https://www.youtube.com/watch?v=abc")
                    with self.assertRaises(expected_exc):
                        extract_instagram_metadata("https://www.instagram.com/reel/abc/")

    def test_missing_info_or_id_raises_extraction_failed(self):
        for info in (None, {}, {"title": "No ID"}):
            with self.subTest(info=info):
                fake_ydl, _ = _mock_ydl_factory(info=info)
                with patch("extractors.media.YoutubeDL", fake_ydl):
                    with self.assertRaises(ExtractionFailedError):
                        extract_instagram_metadata("https://www.instagram.com/reel/abc/")


class TestAudioDownloadsAndDirectories(unittest.TestCase):
    def test_separate_default_download_directories(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            prev_cwd = Path.cwd()
            try:
                os.chdir(tmpdir)
                fake_yt_ydl, yt_opts = _mock_ydl_factory(
                    info={
                        "id": "yt_dir_test",
                        "title": "YT Audio",
                        "duration": 90,
                        "webpage_url": "https://www.youtube.com/watch?v=yt_dir_test",
                    },
                    create_mp3_on_download=True,
                )
                with patch("extractors.media.YoutubeDL", fake_yt_ydl):
                    yt_result = download_youtube_audio(
                        "https://www.youtube.com/watch?v=yt_dir_test"
                    )

                fake_ig_ydl, ig_opts = _mock_ydl_factory(
                    info={
                        "id": "ig_dir_test",
                        "title": "IG Audio",
                        "duration": 15,
                        "webpage_url": "https://www.instagram.com/reel/ig_dir_test/",
                    },
                    create_mp3_on_download=True,
                )
                with patch("extractors.media.YoutubeDL", fake_ig_ydl):
                    ig_result = download_instagram_audio(
                        "https://www.instagram.com/reel/ig_dir_test/"
                    )

                expected_yt_path = (Path(tmpdir) / "downloads" / "youtube" / "yt_dir_test.mp3").resolve()
                expected_ig_path = (Path(tmpdir) / "downloads" / "instagram" / "ig_dir_test.mp3").resolve()

                self.assertEqual(Path(yt_opts["outtmpl"]).parent, Path("downloads/youtube"))
                self.assertEqual(Path(ig_opts["outtmpl"]).parent, Path("downloads/instagram"))
                self.assertEqual(yt_result["audio_path"], str(expected_yt_path))
                self.assertEqual(ig_result["audio_path"], str(expected_ig_path))
                self.assertEqual(set(yt_result.keys()), set(ig_result.keys()))
            finally:
                os.chdir(prev_cwd)

    def test_download_raises_if_mp3_missing_after_extract(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = Path(tmpdir)
            fake_ydl, _ = _mock_ydl_factory(
                info={"id": "missing1", "title": "Missing"},
                prepared_filename=str(out_dir / "missing1.webm"),
            )
            with patch("extractors.media.YoutubeDL", fake_ydl):
                with self.assertRaises(ExtractionFailedError):
                    download_instagram_audio(
                        "https://www.instagram.com/reel/missing1/",
                        output_dir=out_dir,
                    )


if __name__ == "__main__":
    unittest.main()
