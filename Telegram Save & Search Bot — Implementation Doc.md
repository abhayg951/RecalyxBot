# Telegram Save & Search Bot — Implementation Document

**Goal:** A personal Telegram chatbot where you forward links, Instagram reels, YouTube Shorts, and documents to save them — then later ask questions in plain language to find them again.

**Core constraints:**

- Built in Python
- Zero paid services — fully free stack
- Transcribes audio/video from reels/shorts so you can search what's *said*, not just the caption
- Kept as a separate codebase from the existing offline document-RAG pipeline (for now)

**Plan change:** Originally designed for WhatsApp. Switched to Telegram after the Meta developer account was locked. Telegram turns out to be an easier and better fit (see Section 2).

---

## 1. Tech Stack

| Layer | Tool | Why | Cost |
| --- | --- | --- | --- |
| Messaging channel | Telegram Bot API (via @BotFather) | Official, free, no business verification, no phone number needed for the bot | Free |
| Bot framework | `python-telegram-bot` (async, v20+) or `aiogram` | Handles polling, commands, file downloads | Free |
| Receiving messages | Long polling (start here) | Bot pulls updates itself — no public URL or tunnel needed | Free |
| Web server (optional) | FastAPI + uvicorn | Only needed later if you switch to webhook mode or add a small dashboard/API | Free |
| Video/audio download | yt-dlp | Pulls audio from YouTube Shorts (Instagram is flakier — see Risks) | Free |
| Transcription | faster-whisper or openai-whisper (local) | Converts reel/short audio to searchable text | Free, local compute |
| Embeddings | Ollama (e.g. `nomic-embed-text`) | Local embeddings, no API cost | Free |
| Vector store | Chroma | Local vector DB, persists to disk | Free |
| LLM for answers | Ollama (e.g. `llama3` or `mistral`) | Local inference for the answer step | Free |
| Orchestration | LangChain | Loaders, splitters, chains (already used in your document RAG project) | Free |
| Hosting (optional, 24/7) | Render / Railway free tier, or your own always-on machine | Keeps the bot live when your laptop is off | Free tier |

---

## 2. Why Telegram Is a Better Fit Than WhatsApp Here

- **Setup takes minutes, not days.** Message @BotFather, run `/newbot`, get a token. No Meta developer account, no business verification, no dedicated phone number.
- **No tunnel needed.** With long polling, your bot reaches out to Telegram, so it works behind your home router with no ngrok or public URL. That removes a whole step from the original plan.
- **No 24-hour messaging window or per-message billing rules.** Bots can message you any time, free.
- **Native sharing works.** Instagram and YouTube share sheets list Telegram directly, so forwarding a reel to your bot is two taps.
- **Good bot UX.** Commands (`/search`, `/recent`, `/delete`), inline buttons, and message editing are built in — useful for the polish phase.
- **Easy to lock down.** You can make the bot ignore everyone except your own Telegram user ID.

**Trade-offs to know about:**

- Bots can only download files up to **20 MB** through the standard Bot API (links are unaffected, since yt-dlp fetches those). A self-hosted local Bot API server raises this limit if you ever need it.
- Bot chats are cloud chats, **not end-to-end encrypted**. Fine for saved reels and articles, but avoid sending anything truly sensitive.
- FastAPI is **optional** now. python-telegram-bot's polling loop is enough for the whole core build; FastAPI becomes useful if you later move to webhook mode or expose a search dashboard. It's still a good skill to practice, so add it whenever you're ready.

---

## 3. Architecture Overview

```
Telegram message → Telegram servers ← (long polling) ← Your Python bot
                                                          │
                                              ┌───────────┴───────────┐
                                        Is it a save?            Is it a query?
                                              │                         │
                                  ┌───────────┴───────────┐             │
                            Link (YT/IG)            Document/text        │
                                  │                       │              │
                          yt-dlp download          Direct text extract   │
                                  │                       │              │
                        Whisper transcription             │              │
                                  │                       │              │
                                  └───────────┬───────────┘              │
                                      Combine text + metadata             │
                                              │                           │
                                 Chunk → Embed (Ollama) → Chroma          │
                                                                          │
                                                     Retrieve top chunks ◄┘
                                                              │
                                                  Ollama LLM generates answer
                                                              │
                                              Reply on Telegram (with source links)
```

---

## 4. Build Phases & Checklist

### Phase 0 — Prerequisites

- [x] Python environment set up (venv or conda)
- [x] Ollama installed locally, with an embedding model and a chat model pulled
- [x] `python-telegram-bot`, `yt-dlp`, `faster-whisper`, `chromadb`, `langchain` installed
- [x] ffmpeg installed (needed by yt-dlp and Whisper for audio handling)

### Phase 1 — Telegram Bot Skeleton

- [x] Create the bot via @BotFather and copy the token
- [x] Store the token in an environment variable or `.env` file (never in code or git)
- [x] Write a minimal bot with long polling that echoes your messages
- [x] Find your own Telegram user ID and make the bot ignore all other users
- [x] Confirm round trip: send a message → see it logged → get a reply

### Phase 2 — Message Routing

- [x] Handle incoming message types: text, link, document, forwarded message
- [x] Classify: is this a **save** (link/doc/text to store) or a **query** (question to answer)?
- [x] Detect link type: YouTube vs Instagram vs generic URL

### Phase 3 — Content Extraction

- [ ] YouTube Shorts: download audio via yt-dlp
- [ ] Instagram Reels: download audio via yt-dlp (expect more friction — see Risks)
- [ ] Documents: download from Telegram (under 20 MB) and extract text; reuse logic from your document-RAG project where useful
- [ ] Plain links (articles etc.): fetch and extract readable text

### Phase 4 — Transcription

- [ ] Choose a Whisper model size — not decided yet. Rule of thumb: `tiny`/`base` are fastest and fine for clear speech (most reels/shorts); `small`/`medium` trade speed for accuracy on noisy audio or accents. Benchmark 2-3 sizes on a handful of your own saved videos before committing.
- [ ] Run downloaded audio through local Whisper
- [ ] Combine transcript + caption/title/uploader metadata into one text blob per item
- [ ] Store original link + source type + date saved alongside the text

### Phase 5 — Embedding & Storage

- [ ] Chunk the combined text (reuse your existing splitter settings as a starting point)
- [ ] Generate embeddings via Ollama
- [ ] Store in a **dedicated Chroma collection** for this bot (separate from the document-RAG project)
- [ ] Persist Chroma to disk so the index survives restarts

### Phase 6 — Query Path

- [ ] On an incoming query, run similarity search against the Chroma collection
- [ ] Pass top chunks + question to the local LLM with a prompt that instructs it to cite sources
- [ ] Reply with the answer plus the original link(s) so you can jump straight back to the content

### Phase 7 — Async Handling

- [ ] Acknowledge receipt immediately ("Saved, indexing now...") — don't make the chat wait on download + transcription
- [ ] Run download/transcription/embedding in the background (async tasks or a worker thread)
- [ ] Send a follow-up message once indexing finishes (or fails)

### Phase 8 — Polish (optional)

- [ ] Commands: `/search`, `/recent`, `/delete`, `/stats`
- [ ] Inline buttons on results (open link, delete, re-index)
- [ ] Auto-categorization/tagging of saved items (recipe, tutorial, travel, etc.)
- [ ] Periodic "recap" nudge about saved items you never revisited
- [ ] Graceful errors for broken links, private/deleted content, oversized files

---

## 5. Known Risks & Things to Watch

- **Instagram downloading is fragile.** Instagram actively limits scraping; expect occasional failures or rate limiting with yt-dlp even though YouTube works smoothly. Fallback: let the bot store just the link + caption you paste when download fails.
- **yt-dlp breaks when platforms change.** Update it regularly (`pip install -U yt-dlp`).
- **Whisper transcription speed.** CPU-only machines are noticeably slower than GPU; start with `base`/`small`.
- **20 MB file limit** on documents sent through the standard Bot API. Large PDFs may need a different path (see Section 6).
- **Token security.** Anyone with your bot token controls your bot. Keep it out of code, screenshots, and git history; regenerate it via @BotFather if it ever leaks.
- **Not end-to-end encrypted.** Treat the chat like any cloud service.

---

## 6. Making It Long-Term / Daily-Use Ready

| Area | Learning-project version | Long-term version |
| --- | --- | --- |
| Hosting | Runs on your laptop while you work | Deploy on a free-tier host (Render/Railway) or an always-on machine so it survives your laptop being off. Note: local Ollama + Whisper need real compute, so a free tier may be too small — check this early |
| Receiving messages | Long polling | Polling still works fine long-term; move to webhook mode (FastAPI) only if your host needs it |
| Reliability | Script you run by hand | Auto-restart on crash (`systemd`, Docker restart policy, or the host's built-in policy) |
| Storage | Local Chroma DB | Back up the Chroma directory regularly (or sync to cloud storage) — losing it means losing everything you've saved |
| Large files | 20 MB limit accepted | Optionally run a local Telegram Bot API server to raise the limit |
| Error handling | Fails loudly, you debug by hand | Retry queue + a way to see which saves failed |
| Search quality | "Works well enough" chunk settings | Tune chunk size, overlap, and top-k using real queries you actually ask |
| Security | Only your user ID allowed | Keep the allow-list, rotate the token if exposed, avoid logging message contents |
| Observability | Print statements | Basic logging of saves/queries/failures so silent ingestion failures get noticed |

None of this is needed now — treat it as "Phase 9" once the core loop (Phases 0–7) has worked for you for a couple of weeks.

---

## 7. Status Tracker

| Date | What was done | Next up |
| --- | --- | --- |
| 09-10-2026 | Phase 0 done | Started Phase 1 |
| 28-10-2026 | Phase 1 done | Started Phase 2 |
| 06-11-2026 | Phase 2 done | Adding Message streaming in bot chating |
| 06-11-2026 | Streaming messages is done | Phase 3 |

*(Update this as you go — it doubles as a changelog you can use in interviews to explain your build process.)*