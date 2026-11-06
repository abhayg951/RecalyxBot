import os
import asyncio
import html
import re
import time
from functools import wraps
from dotenv import load_dotenv
from message_router import extract_urls, route_message
from ai_chat_model import stream_chat_with_nvidia

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, RetryAfter
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ALLOWED_USER_ID = int(os.getenv("TELEGRAM_ALLOWED_USER_ID", default=0))

def markdown_to_telegram_html(text: str) -> str:
    """
    Converts standard Markdown to Telegram-compatible HTML.
    Telegram HTML is significantly more reliable than Telegram Markdown,
    avoiding entity parsing crashes on unescaped symbols.
    """
    # 1. Protect code blocks
    code_blocks = []
    def save_code_block(match):
        lang = match.group(1) or ""
        code = match.group(2)
        idx = len(code_blocks)
        escaped_code = html.escape(code.strip("\n"))
        if lang:
            tag = f'<pre><code class="language-{html.escape(lang)}">{escaped_code}</code></pre>'
        else:
            tag = f'<pre>{escaped_code}</pre>'
        code_blocks.append(tag)
        return f"\x00CB{idx}\x00"

    text = re.sub(r"```([a-zA-Z0-9_\-\+]*)\n?(.*?)```", save_code_block, text, flags=re.DOTALL)

    # 2. Protect inline code
    inline_codes = []
    def save_inline_code(match):
        code = match.group(1)
        idx = len(inline_codes)
        inline_codes.append(f"<code>{html.escape(code)}</code>")
        return f"\x00IC{idx}\x00"

    text = re.sub(r"`([^`\n]+)`", save_inline_code, text)

    # 3. HTML escape remaining text
    text = html.escape(text)

    # 4. Convert headers: e.g. ## Header -> <b>Header</b>
    text = re.sub(r"^(#{1,6})\s+(.+)$", r"<b>\2</b>", text, flags=re.MULTILINE)

    # 5. Convert bold: **text** or __text__
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)

    # 6. Convert italic: *text* or _text_
    text = re.sub(r"(?<!\w)\*([^\*\n]+?)\*(?!\w)", r"<i>\1</i>", text)
    text = re.sub(r"(?<!\w)_([^_\n]+?)_(?!\w)", r"<i>\1</i>", text)

    # 7. Convert strikethrough: ~~text~~
    text = re.sub(r"~~(.+?)~~", r"<s>\1</s>", text)

    # 8. Convert links: [text](url)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^\s\)]+)\)", r'<a href="\2">\1</a>', text)

    # 9. Clean up redundant nested <b> tags from things like ### **Title**
    text = re.sub(r"<b>\s*<b>", "<b>", text)
    text = re.sub(r"</b>\s*</b>", "</b>", text)

    # 10. Convert bullet lists at line start (* or -) to clean unicode bullets
    text = re.sub(r"^\s*[\*\-]\s+", "• ", text, flags=re.MULTILINE)

    # 11. Restore code blocks & inline code
    for idx, tag in enumerate(inline_codes):
        text = text.replace(f"\x00IC{idx}\x00", tag)
    for idx, tag in enumerate(code_blocks):
        text = text.replace(f"\x00CB{idx}\x00", tag)

    return text

def permissions(func):
    @wraps(func)
    async def wrapped(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != ALLOWED_USER_ID:
            return
        await func(update, context)

    return wrapped

@permissions
async def start(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
) -> None:

    await update.message.reply_text(
        "Hello! I'm RecalyxBot. Send me a message to get started."
    )

async def stream_text_response(update: Update, prompt: str) -> None:
    placeholder = await update.message.reply_text("Thinking...")
    accumulated_text = ""
    last_edited_text = ""
    last_update_time = time.time()
    UPDATE_INTERVAL = 0.8  # Throttle edits to respect Telegram rate limits

    async def safe_edit(message, text: str, parse_mode: str | None = None) -> bool:
        try:
            await message.edit_text(text, parse_mode=parse_mode)
            return True
        except BadRequest as e:
            if "Message is not modified" in str(e):
                return True
            if parse_mode is not None:
                # Fallback to plain text if HTML/formatting parsing fails
                try:
                    await message.edit_text(text)
                    return True
                except BadRequest as inner_e:
                    if "Message is not modified" in str(inner_e):
                        return True
            return False
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after)
            return False

    try:
        async for chunk in stream_chat_with_nvidia(prompt):
            accumulated_text += chunk
            current_time = time.time()

            # Split message if approaching Telegram's 4096 character limit
            if len(accumulated_text) > 3900:
                formatted_html = markdown_to_telegram_html(accumulated_text)
                await safe_edit(placeholder, formatted_html, parse_mode=ParseMode.HTML)
                placeholder = await update.message.reply_text("...")
                accumulated_text = ""
                last_edited_text = ""
                last_update_time = current_time
                continue

            if current_time - last_update_time >= UPDATE_INTERVAL and accumulated_text != last_edited_text:
                success = await safe_edit(placeholder, accumulated_text)
                if success:
                    last_edited_text = accumulated_text
                    last_update_time = current_time

        final_text = accumulated_text if accumulated_text.strip() else "No response generated."
        if final_text != last_edited_text:
            formatted_html = markdown_to_telegram_html(final_text)
            await safe_edit(placeholder, formatted_html, parse_mode=ParseMode.HTML)

    except Exception as e:
        await safe_edit(placeholder, f"Error generating response: {e}")


# @permissions
async def echo(
        update: Update,
        context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.message or not update.message.text:
        return
    
    print("user message: ", update.message.text)
    message_type = route_message(update.message.text)

    if message_type == "text_message":
        await stream_text_response(update, update.message.text)
        return

    result = ""

    if message_type == "multiple_urls":
        urls = extract_urls(update.message.text)
        result = "Multiple URLs detected: " + ", ".join(urls)

    elif message_type in {"youtube", "instagram", "generic"}:
        result = "URL detected: " + message_type
    
    else: 
        result = "Unable to detect message"

    await update.message.reply_text(result)


def main() -> None:
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is not set.")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, echo)
    )

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()