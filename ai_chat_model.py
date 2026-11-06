import os
from typing import AsyncGenerator
from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from openai import AsyncOpenAI

load_dotenv()

client = AsyncOpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=os.getenv("NVIDIA_API_KEY"),
)

chat = ChatOllama(model="qwen2.5vl:7b", base_url="http://localhost:11434")

SYSTEM_PROMPT = (
    "You are a helpful, concise AI assistant for a Telegram bot.\n"
    "Follow these formatting and style rules:\n"
    "1. Keep answers short, direct, and concise. Avoid unnecessary preamble, lengthy introductions, and filler.\n"
    "2. Avoid large walls of text or long paragraphs; use concise bullet points for readability.\n"
    "3. Do NOT use markdown tables (|---|) because Telegram cannot render them. Present comparisons or tabular data as clean bullet lists.\n"
    "4. Do NOT use '#' or '##' headers. Use bold text for titles and section headings.\n"
    "5. Use standard formatting: *italic*, **bold**, `code`, and ```code blocks```."
)

async def chat_with_ollama(prompt: str) -> str:
    response = await chat.ainvoke(prompt)
    return response.content

async def stream_chat_with_nvidia(prompt: str) -> AsyncGenerator[str, None]:
    response = await client.chat.completions.create(
        model="nvidia/nemotron-3-ultra-550b-a55b",
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0.6,
        top_p=0.95,
        max_tokens=4096,
        extra_body={"chat_template_kwargs": {"enable_thinking": True}},
        stream=True,
    )

    async for chunk in response:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        if delta.content:
            yield delta.content

async def chat_with_nvidia(prompt: str) -> str:
    chunks = []
    async for chunk in stream_chat_with_nvidia(prompt):
        chunks.append(chunk)
    return "".join(chunks)

