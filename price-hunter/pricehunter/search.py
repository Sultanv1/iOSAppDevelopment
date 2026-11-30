"""Find candidate shop pages across regions using free DuckDuckGo search (ddgs, no key)."""
import re
from urllib.parse import urlparse

# Resale / second-hand / marketplaces: excluded because the goal is NEW items from shops.
BLOCKED = (
    "ebay.", "vestiairecollective.", "therealreal.", "poshmark.", "depop.", "vinted.",
    "mercari.", "rebag.", "fashionphile.", "2ndstreet", "yahoo.co.jp", "aliexpress.",
    "alibaba.", "temu.", "dhgate.", "wish.com", "pinterest.", "facebook.", "instagram.",
    "youtube.", "reddit.", "tiktok.", "wikipedia.", "quora.", "grailed.", "stockx.",
    "goat.com", "etsy.", "olx.", "haraj.", "carousell.",
)
REGIONS = [("us-en", "US"), ("uk-en", "UK"), ("de-de", "DE"), ("fr-fr", "FR"),
           ("it-it", "IT"), ("es-es", "ES"), ("xa-ar", "Arabia"), ("jp-jp", "JP"),
           ("hk-tzh", "HK"), ("tr-tr", "TR"), ("ch-de", "CH"), ("wt-wt", "Global")]


def domain_of(url):
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith("www.") else d


def blocked(url):
    d = domain_of(url)
    return any(b in d for b in BLOCKED)


def build_queries(product):
    base = " ".join(x for x in (product.brand, product.name) if x).strip()
    base = re.sub(r"\s+", " ", base)[:120]
    qs = []
    if product.gtin:
        qs.append(f'"{product.gtin}"')
    if product.sku:
        qs.append(f'"{product.sku}" {product.brand}'.strip())
    qs.append(f"{base} buy new")
    return qs


def find_candidates(product, regions=None, per_query=8, limit=45, trail=None):
    """Return list of (url, region). Never raises: search failures are logged to trail."""
    try:
        from ddgs import DDGS
    except ImportError:
        try:
            from duckduckgo_search import DDGS
        except ImportError:
            if trail is not None:
                trail.append("search: ddgs not installed (pip install ddgs)")
            return []
    regions = regions or REGIONS
    seen, out = set(), []
    for q in build_queries(product):
        for code, label in regions:
            if len(out) >= limit:
                break
            try:
                hits = DDGS().text(q, region=code, max_results=per_query)
            except Exception as e:
                if trail is not None:
                    trail.append(f"search [{label}] «{q[:40]}»: failed ({type(e).__name__})")
                continue
            n = 0
            for h in hits or []:
                url = h.get("href") or h.get("url") or ""
                key = url.split("?")[0].rstrip("/")
                if not url.startswith("http") or key in seen or blocked(url):
                    continue
                seen.add(key)
                out.append((url, label))
                n += 1
            if trail is not None:
                trail.append(f"search [{label}] «{q[:40]}»: {n} new candidate(s)")
    return out[:limit]
