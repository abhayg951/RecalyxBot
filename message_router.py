import re
from urllib.parse import urlparse
from ai_chat_model import chat_with_nvidia

def extract_urls(text: str) -> list[str]:
    pattern = r"https?://[^\s<>]+"
    matches = re.findall(pattern, text)

    return [url.rstrip(".,!?;:)") for url in matches]

def classify_url(url: str) -> str:


    parsed_url = urlparse(url.strip())
    host = str(parsed_url.hostname or "").lower()

    if host in ["youtube.com", "www.youtube.com", "youtu.be"] or host.endswith("youtube.com"):
        return "youtube"

    if host in ["instagram.com", "www.instagram.com"] or host.endswith(".instagram.com"):
        return "instagram"

    if parsed_url.scheme in ["http", "https"] and host:
        print(host)
        return "generic"

    return "not_url"


def route_message(text: str) -> str:
    
    urls = extract_urls(text)

    if not urls:
        return "text_message"

    if len(urls) > 1:
        return "multiple_urls"

    return classify_url(urls[0])


if __name__ == "__main__":
    test_urls = [
        "https://youtube.com/shorts/abc123",
        "https://youtu.be/abc123",
        "https://www.instagram.com/reel/abc123/",
        "https://example.com/article",
        "hello world",
    ]

    # for url in test_urls:
    #     print(url, "->", classify_url(url))

    text = "Save this https://youtube.com/shorts/abc123!"

    print(extract_urls(text))