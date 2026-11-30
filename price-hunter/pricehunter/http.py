import requests

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}
MAX_BYTES = 2_500_000


def fetch(url, timeout=12):
    """Return (status_code, html). Raises requests exceptions on network failure."""
    r = requests.get(url, headers=HEADERS, timeout=timeout, stream=True)
    chunks, size = [], 0
    for c in r.iter_content(65536):
        chunks.append(c)
        size += len(c)
        if size > MAX_BYTES:
            break
    enc = r.encoding or "utf-8"
    return r.status_code, b"".join(chunks).decode(enc, errors="replace")
