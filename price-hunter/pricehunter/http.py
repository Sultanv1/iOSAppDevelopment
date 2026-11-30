import requests

from . import cache

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-US,en;q=0.9",
}
MAX_BYTES = 2_500_000
PAGE_TTL = 2 * 3600


def _fetch(url, timeout):
    """Uses curl_cffi (real-browser TLS fingerprint) when installed: gets past many 403 blocks."""
    try:
        from curl_cffi import requests as cr
        r = cr.get(url, impersonate="chrome", timeout=timeout)
        return r.status_code, r.text[:MAX_BYTES]
    except ImportError:
        pass
    r = requests.get(url, headers=HEADERS, timeout=timeout, stream=True)
    chunks, size = [], 0
    for c in r.iter_content(65536):
        chunks.append(c)
        size += len(c)
        if size > MAX_BYTES:
            break
    return r.status_code, b"".join(chunks).decode(r.encoding or "utf-8", errors="replace")


def fetch(url, timeout=12, ttl=PAGE_TTL):
    """Return (status_code, html); successful pages are cached for `ttl` seconds."""
    hit = cache.get("page:" + url, ttl)
    if hit:
        return hit[0], hit[1]
    status, html = _fetch(url, timeout)
    if status < 400:
        cache.set("page:" + url, [status, html])
    return status, html
