"""Find candidate shop pages across regions using free DuckDuckGo search (ddgs, no key)."""
import random
import re
import time
from urllib.parse import urlparse

# Resale / second-hand / marketplaces: excluded because the goal is NEW items from shops.
BLOCKED = (
    "ebay.", "vestiairecollective.", "therealreal.", "poshmark.", "depop.", "vinted.",
    "mercari.", "rebag.", "fashionphile.", "2ndstreet", "yahoo.co.jp", "aliexpress.",
    "alibaba.", "temu.", "dhgate.", "wish.com", "pinterest.", "facebook.", "instagram.",
    "youtube.", "reddit.", "tiktok.", "wikipedia.", "quora.", "grailed.", "stockx.",
    "goat.com", "etsy.", "olx.", "haraj.", "carousell.",
    # price aggregators (not sellers) and unrelated sites that leak in from fallback engines
    "lyst.", "shopstyle.", "pricerunner.", "idealo.", "kelkoo.", "google.", "bing.",
    "zhihu.", "stackoverflow.", "economictimes.", "marieclaire.", "der3.", "baidu.",
    "twitter.", "x.com", "linkedin.", "medium.com", "blogspot.", "wordpress.",
)
ALL_REGIONS = [("us-en", "US"), ("uk-en", "UK"), ("de-de", "DE"), ("fr-fr", "FR"),
               ("it-it", "IT"), ("es-es", "ES"), ("xa-ar", "Arabia"), ("jp-jp", "JP"),
               ("hk-tzh", "HK"), ("tr-tr", "TR"), ("ch-de", "CH"), ("wt-wt", "Global")]
# Fewer regions by default: hammering the free search engine gets us rate-limited.
REGIONS = [("us-en", "US"), ("uk-en", "UK"), ("de-de", "DE"), ("fr-fr", "FR"),
           ("it-it", "IT"), ("xa-ar", "Arabia"), ("wt-wt", "Global")]
# Luxury retailers searched directly (site:) so we hit product pages, not blogs/forums.
RETAIL_SITES = ["farfetch.com", "mytheresa.com", "ssense.com", "net-a-porter.com",
                "luisaviaroma.com", "nordstrom.com", "saks.com", "harrods.com",
                "selfridges.com", "ounass.com", "mrporter.com", "cettire.com",
                "forzieri.com", "24s.com"]
BACKENDS = ["auto", "brave", "yahoo"]   # ddgs engines to rotate through on failure
PAUSE = 1.5                              # seconds between searches (+ jitter)


def domain_of(url):
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith("www.") else d


STOPW = {"the", "a", "of", "and", "for", "with", "bag", "new", "buy", "in", "by", "site"}


def _tok(s):
    return {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in STOPW and len(t) > 1}


def relevant(product, hit):
    """Cheap pre-filter on the search hit (title+snippet+url) before we spend a fetch on it."""
    want = _tok(f"{product.brand} {product.name}")
    if not want:
        return True
    text = f"{hit.get('title', '')} {hit.get('body', '')} {hit.get('href', '')}"
    sku = re.sub(r"[^a-z0-9]", "", (product.sku or "").lower())
    if len(sku) >= 6 and sku in re.sub(r"[^a-z0-9]", "", text.lower()):
        return True                                  # the reference code is decisive
    return len(want & _tok(text)) / len(want) >= 0.4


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


def _search(DDGS, q, region, max_results, trail, label):
    """One search with engine rotation + backoff. Returns hits list, or None if all failed."""
    last = None
    for n, be in enumerate(BACKENDS):
        try:
            return DDGS().text(q, region=region, max_results=max_results, backend=be) or []
        except TypeError:                      # old library without `backend`
            try:
                return DDGS().text(q, region=region, max_results=max_results) or []
            except Exception as e:
                last = e
        except Exception as e:
            last = e
        time.sleep(PAUSE * (n + 1))
    if trail is not None:
        trail.append(f"search [{label}] «{q[:40]}»: failed on all engines "
                     f"({type(last).__name__}: {str(last)[:60]})")
    return None


def find_candidates(product, regions=None, per_query=8, limit=60, trail=None):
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
    base = re.sub(r"\s+", " ", " ".join(x for x in (product.brand, product.name) if x))[:100]
    jobs = []
    slug = re.sub(r"[^a-z0-9]", "", (product.brand or "").lower())
    if slug:                                          # the brand's own site first: most reliable
        jobs.append((f"{product.sku or base} site:{slug}.com", "wt-wt", f"{slug} (official)", 6))
    for q in build_queries(product):
        for code, label in (regions or REGIONS):
            jobs.append((q, code, label, per_query))
    for site in RETAIL_SITES:
        jobs.append((f"{base} site:{site}", "wt-wt", site.split(".")[0], 3))
    seen, out, fails = set(), [], 0
    for q, code, label, n_max in jobs:
        if len(out) >= limit:
            break
        hits = _search(DDGS, q, code, n_max, trail, label)
        time.sleep(PAUSE + random.random())
        if hits is None:
            fails += 1
            continue
        n = 0
        for h in hits:
            url = h.get("href") or h.get("url") or ""
            key = url.split("?")[0].rstrip("/")
            if not url.startswith("http") or key in seen or blocked(url) or not relevant(product, h):
                continue
            seen.add(key)
            out.append((url, label))
            n += 1
        if trail is not None:
            trail.append(f"search [{label}] «{q[:40]}»: {n} new candidate(s)")
    if trail is not None and fails:
        trail.append(f"search: {fails} search(es) failed (rate limit?). Wait a few minutes and retry.")
    return out[:limit]
