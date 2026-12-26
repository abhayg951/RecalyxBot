# RecalyxBot

A personal Telegram AI assistant and save-and-search bot built in Python.

The project's goal is to let you forward links (YouTube Shorts, Instagram Reels, articles), documents, and notes to Telegram, transcribe audio/video locally, index everything in ChromaDB, and search your saved items later in plain language. Right now, the repository implements the **Telegram bot with streaming LLM replies**, **URL/message routing**, and **tested YouTube/Instagram media extractors**. The RAG pipeline (Whisper transcription, embeddings, ChromaDB indexing, and retrieval) is planned next.

For the full design plan and phase checklist, see [Telegram Save & Search Bot — Implementation Doc.md](./Telegram%20Save%20%26%20Search%20Bot%20%E2%80%94%20Implementation%20Doc.md).

---

## Status

### Implemented

- **Telegram Bot (`bot.py`)**: Long-polling bot via `python-telegram-bot` with a `/start` command, user allow-list decorator (`permissions`), and streaming message updates.
- **Streaming AI Chat (`ai_chat_model.py`, `bot.py`)**:
  - Streams replies from NVIDIA's OpenAI-compatible API (`https://integrate.api.nvidia.com/v1`, model `nvidia/nemotron-3-ultra-550b-a55b` with `enable_thinking: True`).
  - Throttles Telegram edits (`0.8s` interval), handles `RetryAfter` / `BadRequest`, splits messages past `3900` characters to stay under Telegram's 4096-character limit, and converts Markdown to Telegram-safe HTML (`markdown_to_telegram_html`) with plain-text fallback.
  - Includes an async helper for local Ollama inference (`chat_with_ollama`, defaulting to `qwen2.5vl:7b` at `http://localhost:11434`).
- **Message Router (`message_router.py`)**: Extracts HTTP(S) URLs and classifies incoming text as `text_message`, `multiple_urls`, `youtube`, `instagram`, `generic`, or `not_url`.
- **Media Extractors (`extractors/`)**: Shared `yt-dlp` extraction layer (`extractors/media.py`) with dedicated wrappers for YouTube (`extractors/youtube.py`) and Instagram (`extractors/instagram.py`):
  - Metadata extraction without downloading (`skip_download=True`, `noplaylist=True`).
  - Audio download and conversion to 128 kbps MP3 via FFmpeg (`downloads/youtube/` and `downloads/instagram/` by default).
  - Strict HTTP(S) host/subdomain validation and unified domain exceptions (`extractors/exceptions.py`).
- **Unit Tests (`tests/test_extractors.py`)**: 9 mocked `unittest` cases covering URL validation, metadata fields, error mapping, download paths, and post-download file checks.

### Planned (Not Yet Implemented)

- Connecting `extractors/` into `bot.py` (URL messages currently reply with the detected link type instead of downloading/saving).
- Telegram document downloads (`< 20 MB`) and generic article text extraction.
- Audio transcription with `faster-whisper`.
- Text chunking, embeddings, and persistent vector storage in `chromadb`.
- Query vs. save routing and RAG answers with source citations.
- Background async ingestion with status follow-up messages.
- Commands such as `/search`, `/recent`, `/delete`, `/stats`, plus inline buttons and tagging.

> Note: `chromadb`, `faster-whisper`, and `langchain` are already listed in `pyproject.toml` for these upcoming phases, though they are not yet imported by the runtime code.

---

## Project Structure

```text
RecalyxBot/
├── bot.py                                            # Telegram bot entry point, streaming & HTML formatting
├── ai_chat_model.py                                  # NVIDIA OpenAI-compatible & Ollama chat helpers
├── message_router.py                                 # URL extraction and message classification
├── extractors/
│   ├── __init__.py                                   # Public exports for extractors and exceptions
│   ├── exceptions.py                                 # Extractor exception hierarchy
│   ├── media.py                                      # Shared yt-dlp metadata & MP3 download logic
│   ├── youtube.py                                    # YouTube wrapper functions
│   └── instagram.py                                  # Instagram wrapper functions
├── tests/
│   └── test_extractors.py                            # Unit tests for extractors (mocked yt-dlp)
├── pyproject.toml                                    # Project metadata and dependencies
├── uv.lock                                           # Locked dependency versions
├── .python-version                                   # Python 3.13
└── Telegram Save & Search Bot — Implementation Doc.md
```

---

## Prerequisites

- **Python**: `>= 3.13` (see `.python-version`)
- **[uv](https://docs.astral.sh/uv/)**: Recommended package/environment manager (lockfile included)
- **FFmpeg**: Required on `PATH` for `yt-dlp`'s `FFmpegExtractAudio` MP3 conversion
- **Telegram Bot Token**: Created via [@BotFather](https://t.me/BotFather)
- **NVIDIA API Key**: Used by `stream_chat_with_nvidia` via `https://integrate.api.nvidia.com/v1`
- **Ollama** *(optional)*: Only needed if you call `chat_with_ollama` (configured for `qwen2.5vl:7b` at `http://localhost:11434`)

---

## Setup

1. **Install dependencies**

   ```bash
   uv sync
   ```

2. **Configure environment variables**

   Create a `.env` file in the repository root (already listed in `.gitignore` — do not commit secrets):

   ```env
   TELEGRAM_BOT_TOKEN=your_bot_token_here
   TELEGRAM_ALLOWED_USER_ID=your_numeric_telegram_user_id
   NVIDIA_API_KEY=your_nvidia_api_key_here
   ```

   | Variable | Required | Description |
   | --- | --- | --- |
   | `TELEGRAM_BOT_TOKEN` | Yes | Bot token from `@BotFather`. `bot.py` raises `RuntimeError` if missing. |
   | `TELEGRAM_ALLOWED_USER_ID` | Recommended | Numeric Telegram user ID allowed by `@permissions` (defaults to `0`). |
   | `NVIDIA_API_KEY` | Yes (for chat) | API key for `https://integrate.api.nvidia.com/v1` used in `ai_chat_model.py`. |

---

## Usage

### Run the Telegram Bot

```bash
uv run python bot.py
```

Current behavior:

- `/start` — Replies with a greeting (restricted to `TELEGRAM_ALLOWED_USER_ID`).
- Plain text messages — Streams a response from `stream_chat_with_nvidia` with live message edits and final Telegram HTML formatting.
- Single URL — Replies with `URL detected: youtube`, `URL detected: instagram`, or `URL detected: generic`.
- Multiple URLs — Replies with `Multiple URLs detected: <urls>`.

> **Security note:** In `bot.py`, `@permissions` is currently applied to `start` but commented out on `echo`. Uncomment `@permissions` above `echo` before running the bot if you want text messages restricted to `TELEGRAM_ALLOWED_USER_ID`.

### Use the Extractors Directly

```python
from pathlib import Path
from extractors import (
    download_instagram_audio,
    download_youtube_audio,
    extract_instagram_metadata,
    extract_youtube_metadata,
    ExtractorError,
)

try:
    yt_meta = extract_youtube_metadata("https://youtu.be/VIDEO_ID")
    yt_audio = download_youtube_audio("https://youtu.be/VIDEO_ID")
    # Optional custom directory (defaults to downloads/instagram):
    ig_audio = download_instagram_audio(
        "https://www.instagram.com/reel/REEL_ID/",
        output_dir=Path("downloads/instagram"),
    )
except ExtractorError as exc:
    print(f"Extraction failed: {exc}")
```

**Return shapes:**

- `extract_*_metadata(url)` returns:
  `{"source_type", "url", "title", "content", "metadata"}`
  - YouTube `metadata` keys: `uploader`, `channel`, `duration`, `view_count`, `upload_date`
  - Instagram `metadata` keys: `id`, `uploader`, `duration`, `view_count`, `like_count`, `comment_count`, `upload_date`
- `download_*_audio(url, output_dir=None)` returns:
  `{"source_type", "video_id", "title", "audio_path", "duration", "url"}`

**Exception hierarchy (`extractors/exceptions.py`):**

- `ExtractorError` (base)
  - `InvalidURLError` — Empty, non-HTTP(S), wrong host, or unsupported URL format
  - `ContentUnavailableError` — Private, login-required, deleted, 404, or geo-restricted content
  - `RateLimitError` — HTTP 429, rate limiting, or max downloads reached
  - `ExtractionFailedError` — Missing metadata/ID, FFmpeg post-processing failure, or unexpected `yt-dlp` error

---

## Running Tests

Run the unit test suite (mocks `yt_dlp.YoutubeDL`, so no network access or FFmpeg binary is required):

```bash
uv run python -m unittest discover -s tests -v
```

---

## Known Limitations

- **Instagram reliability**: Instagram frequently restricts or rate-limits scraping through `yt-dlp`. Keep `yt-dlp` updated when extractors break:

  ```bash
  uv lock --upgrade-package yt-dlp
  uv sync
  ```

- **Telegram file size & privacy**: Standard Telegram Bot API downloads are capped at 20 MB per file (URLs fetched via `yt-dlp` are unaffected), and bot chats are not end-to-end encrypted.
- **No persistence yet**: Chat history and extracted media are not yet saved to ChromaDB or transcribed.
