"""Find candidate shop pages across regions using free DuckDuckGo search (ddgs, no key)."""
import random
import re
import time
from urllib.parse import urlparse

from . import cache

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
PAUSE = 0.8                              # minimum seconds between uncached searches (adapts upward)
GENERIC_IF_BELOW = 12                    # run broad name searches only if precise ones found fewer
PRECISE_REGIONS = [("wt-wt", "Global"), ("us-en", "US"), ("uk-en", "UK"), ("xa-ar", "Arabia")]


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
    """One search with disk cache, engine rotation and backoff. Returns (hits | None, from_cache)."""
    key = f"search:{q}|{region}|{max_results}"
    hit = cache.get(key, 6 * 3600)
    if hit:
        return hit, True
    last = None
    for n, be in enumerate(BACKENDS):
        try:
            try:
                hits = DDGS().text(q, region=region, max_results=max_results, backend=be)
            except TypeError:                  # old library without `backend`
                hits = DDGS().text(q, region=region, max_results=max_results)
            hits = list(hits or [])
            if hits:
                cache.set(key, hits)
            return hits, False
        except Exception as e:
            if "no results" in str(e).lower():     # an empty answer, not a block: don't rotate or back off
                return [], False
            last = e
            time.sleep(PAUSE * (n + 1))
    if trail is not None:
        trail.append(f"search [{label}] «{q[:40]}»: failed on all engines "
                     f"({type(last).__name__}: {str(last)[:60]})")
    return None, False


def _job_groups(product, regions, per_query):
    """Most precise searches first; the broad name searches only run if those found too little."""
    base = re.sub(r"\s+", " ", " ".join(x for x in (product.brand, product.name) if x))[:100]
    slug = re.sub(r"[^a-z0-9]", "", (product.brand or "").lower())
    qs = build_queries(product)
    precise, sites, generic = [], [], []
    if slug:                                          # the brand's own site first: most reliable
        precise.append((f"{product.sku or base} site:{slug}.com", "wt-wt", f"{slug} (official)", 6))
    for q in qs[:-1]:                                 # gtin / reference-code queries
        for code, label in PRECISE_REGIONS:
            precise.append((q, code, label, per_query))
    for site in RETAIL_SITES:
        sites.append((f"{base} site:{site}", "wt-wt", site.split(".")[0], 3))
    for code, label in (regions or REGIONS):
        generic.append((qs[-1], code, label, per_query))
    return precise, sites, generic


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
    groups = _job_groups(product, regions, per_query)
    has_precise = bool(product.sku or product.gtin)
    seen, out, fails, pace = set(), [], 0, PAUSE
    for gi, group in enumerate(groups):
        if gi == 2 and has_precise and len(out) >= GENERIC_IF_BELOW:
            if trail is not None:
                trail.append(f"search: {len(out)} precise candidates found, skipping broad name searches")
            break
        for q, code, label, n_max in group:
            if len(out) >= limit:
                break
            hits, cached = _search(DDGS, q, code, n_max, trail, label)
            if hits is None:
                fails += 1
                pace = min(pace * 2, 8) if pace else 0      # back off when the engine pushes back
            elif not cached:
                pace = max(PAUSE, pace * 0.8)               # recover slowly
            if not cached:
                time.sleep(pace + random.random() * 0.5 * bool(pace))
            if hits is None:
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
                trail.append(f"search [{label}] «{q[:40]}»: {n} new candidate(s)" + (" (cached)" if cached else ""))
    if trail is not None and fails:
        trail.append(f"search: {fails} search(es) failed (rate limit?). Wait a few minutes and retry.")
    return out[:limit]
