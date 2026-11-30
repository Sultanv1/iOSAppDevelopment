import re
import statistics
from concurrent.futures import ThreadPoolExecutor

from . import extract, fx, search
from .http import fetch
import dataclasses

from .landed import Config, landed_cost, region_of
from .models import Listing, Product, Result

RETAILERS = ("farfetch", "mytheresa", "net-a-porter", "ssense", "matchesfashion",
             "luisaviaroma", "nordstrom", "saks", "neimanmarcus", "bloomingdales",
             "harrods", "selfridges", "harveynichols", "24s.com", "printemps",
             "galerieslafayette", "rinascente", "lanecrawford", "level shoes", "levelshoes",
             "ounass", "namshi", "6thstreet", "mrporter", "bergdorfgoodman", "shopbop",
             "zalando", "kadewe", "brownsfashion", "forzieri", "cettire", "fwrd", "yoox",
             "thedoublef", "stylebop", "monnierfreres", "antonioli", "tessabit", "giglio",
             "coltorti", "orientique")
STOP = {"the", "a", "of", "and", "for", "with", "bag", "new", "buy", "women", "men", "in",
        "by", "shop", "online", "official", "store", "sale"}
MIN_SCORE = 0.5
# Words that name a *different product* when they differ (a "tote" is not a "shoulder bag").
CONFLICT_GROUPS = [
    {"shoulder", "tote", "clutch", "crossbody", "backpack", "wallet", "pouch", "bucket",
     "hobo", "satchel", "belt", "cardholder", "briefcase", "duffle", "messenger"},
    {"nano", "micro", "mini", "small", "medium", "large", "maxi", "xl"},
]


def _tokens(s):
    return {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in STOP and len(t) > 1}


def _digits(s):
    return re.sub(r"\D", "", s or "")


TRACKING = {"gclid", "gbraid", "wbraid", "fbclid", "msclkid", "chprdid", "dclid", "yclid", "mc_cid", "mc_eid"}
VARIANT_COUNTRIES = ["us", "gb", "ae", "it", "fr", "de", "jp", "hk", "ca", "au", "intl"]


def strip_tracking(url):
    """Drop ad/tracking parameters (gclid, utm_*, ...) so we never forward them and pages stay clean."""
    from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
    u = urlparse(url)
    q = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True)
         if k.lower() not in TRACKING and not k.lower().startswith(("utm_", "vtp", "gad_"))]
    return urlunparse(u._replace(query=urlencode(q), fragment=""))


def regional_variants(url):
    """Same product page on the same shop's other country sites: /en-sa/ -> /en-us/, /us/en/ -> /de/en/ ..."""
    from urllib.parse import urlparse, urlunparse
    u = urlparse(url)
    paths = []
    m = re.match(r"^/([a-z]{2})-([a-z]{2,4})(/.*)$", u.path)
    if m:
        lang, cc, rest = m.groups()
        paths = [(f"/{lang}-{c}{rest}", c) for c in VARIANT_COUNTRIES if c != cc]
    else:
        m = re.match(r"^/([A-Za-z]{2})/([a-z]{2})(/.*)$", u.path)
        if m:
            cc, lang, rest = m.groups()
            paths = [(f"/{c.upper() if cc.isupper() else c}/{lang}{rest}", c) for c in VARIANT_COUNTRIES
                     if c != "intl" and c != cc.lower()]
    return [(urlunparse(u._replace(path=p, query="")), c.upper() + "*") for p, c in paths]


def _norm(x):
    return re.sub(r"[^a-z0-9]", "", (x or "").lower())


def find_codes(*texts):
    """Model/reference codes (e.g. 95013-0574, GG-123456): have >=4 digits, not a bare year."""
    out = []
    for t in texts:
        for c in re.findall(r"[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*", t or ""):
            d = sum(ch.isdigit() for ch in c)
            if d >= 4 and not re.fullmatch(r"(19|20)\d\d", c) and len(_norm(c)) >= 6 and c not in out:
                out.append(c)
    return out


def enrich(product):
    """Clean page-title noise, recover brand and reference code from title/URL."""
    from urllib.parse import urlparse
    n = product.name or ""
    url_slug = urlparse(product.url).path.rsplit("/", 1)[-1] if product.url else ""
    if not product.sku:
        codes = find_codes(product.sku, n, url_slug)
        if codes:
            product.sku = codes[0]
    if not product.brand:
        m = re.search(r"\|\s*([A-Za-z][A-Za-z' .&-]{1,30}?)\s*[®™]", n)
        if m:
            product.brand = m.group(1).strip()
        elif product.url:
            parts = urlparse(product.url).netloc.lower().split(".")
            label = parts[-2] if len(parts) >= 2 else ""
            if len(label) > 3 and label in re.sub(r"[^a-z]", "", n.lower()):
                product.brand = label.title()
    n = re.split(r"\s[|–—]\s|\s-\s", n)[0]
    product.name = re.sub(r"[®™]", "", n).strip() or product.name
    return product


def _conflicts(want, got):
    for g in CONFLICT_GROUPS:
        w, o = want & g, got & g
        if w and o and not (w & o):
            return True
    return False


def _match(product, info, url):
    """Return (kind, score). 'id' if sku/gtin appears on the page; else token overlap of name."""
    text = (info["title"] + " " + url + " " + info["text"]).lower()
    if product.gtin and _digits(product.gtin) and _digits(product.gtin) in _digits(info["gtin"] + info["text"][:50000]):
        return "id", 1.0
    sku = product.sku.strip().lower()
    if sku and len(sku) >= 5 and sku in text:
        return "id", 1.0
    codes = find_codes(product.sku, product.name)
    page_norm = _norm(text[:80000])
    if any(_norm(c) in page_norm for c in codes):
        return "id", 1.0
    want = _tokens(product.brand + " " + product.name)
    want = {t for t in want if not any(t in _norm(c) for c in codes)}   # codes are judged above
    got = _tokens(info["title"] + " " + url)
    if not want:
        return "name", 0.0
    if _conflicts(want, got):
        return "name", 0.0
    score = len(want & got) / len(want)
    if codes:                      # the page never shows our reference: probably another model
        score = min(score, MIN_SCORE)
    return "name", score


def _trust(domain, brand):
    b = re.sub(r"[^a-z0-9]", "", (brand or "").lower())
    d = domain.replace("-", "").replace(".", "")
    if b and len(b) > 2 and b in d:
        return "official"
    if any(r.replace(" ", "").replace("-", "") in d for r in RETAILERS):
        return "retailer"
    return "unverified"


def _listing(product, url, region, html):
    """Build a Listing from page HTML, or (None, reason)."""
    dom = search.domain_of(url)
    info = extract.parse_page(html, url, hint=product.sku)
    o = extract.best_offer(info["offers"])
    if not o:
        return None, f"{dom}: no machine-readable price (JS-rendered or no markup)"
    kind, score = _match(product, info, url)
    stock = extract.stock_of(o)
    if stock is not True and extract.text_says_unavailable(info["text"][:8000]):
        stock = False                      # price shown, but the page says unavailable / not deliverable
    L = Listing(url=url, domain=dom, title=info["title"][:140], price=o["price"],
                currency=o["currency"], condition=extract.condition_of(o, info["title"], url),
                in_stock=stock, match=kind, score=score, region=region, trust=_trust(dom, product.brand))
    if o.get("via") == "text":
        L.notes.append("price read from the page text; confirm it at checkout")
    return L, None


def _probe(args):
    """Static fetch. Returns (listing, error, needs_browser)."""
    product, url, region = args
    dom = search.domain_of(url)
    try:
        status, html = fetch(url)
    except Exception as e:
        return None, f"{dom}: unreachable ({type(e).__name__})", False
    if status >= 400:
        return None, f"{dom}: blocked/unavailable (HTTP {status})", status in (401, 403, 429)
    L, err = _listing(product, url, region, html)
    return L, err, L is None


def run(url_or_query, cfg=None, regions=None, progress=print, ref_sar=None, browser=False, trail=None):
    cfg = cfg or Config()
    trail = trail if trail is not None else []
    log = lambda m: (trail.append(m), progress(m))

    # 1. identify the product
    if url_or_query.startswith("http"):
        url_or_query = strip_tracking(url_or_query)
        try:
            status, html = fetch(url_or_query)
            product = extract.extract_product(html, url_or_query) if status < 400 else Product(url=url_or_query)
            log(f"source page: HTTP {status}; name='{product.name[:70]}' brand='{product.brand}' "
                f"sku='{product.sku}' gtin='{product.gtin}' price={product.price} {product.currency}")
        except Exception as e:
            product = Product(url=url_or_query)
            log(f"source page: unreachable ({type(e).__name__})")
    else:
        product = Product(name=url_or_query)
        log(f"text query: '{url_or_query}'")
    enrich(product)
    if not (product.name or product.sku or product.gtin):
        log("could not identify the product; give a clearer link or type its name/model")
        return Result(product, [], trail)

    # 2. reference price in SAR (given by the user, else read from the source page)
    if ref_sar:
        log(f"reference price (given): {ref_sar:,.0f} SAR")
    elif product.price and product.currency:
        try:
            r, src = fx.rate_to_sar(product.currency)
            ref_sar = product.price * r
            log(f"reference price {product.price:g} {product.currency} = {ref_sar:,.0f} SAR ({src})")
        except RuntimeError as e:
            log(f"reference price FX failed: {e}")

    # 3. search + probe (static first, real browser only for pages that need it)
    cands = search.find_candidates(product, regions=regions, trail=trail)
    if product.url:
        known = {u.split("?")[0].rstrip("/") for u, _ in cands} | {product.url.split("?")[0].rstrip("/")}
        var = [(u, r) for u, r in regional_variants(product.url) if u.rstrip("/") not in known]
        if var:
            log(f"{len(var)} regional version(s) of the same shop page added")
            cands += var
    log(f"{len(cands)} relevant candidate pages to check")
    with ThreadPoolExecutor(8) as ex:
        probed = list(ex.map(_probe, [(product, u, r) for u, r in cands]))
    listings, retry = [], []
    for (u, r), (L, err, need) in zip(cands, probed):
        if L:
            listings.append(L)
        else:
            trail.append(err)
            if need:
                retry.append((u, r))
    if retry and browser:
        log(f"opening a real browser for {len(retry)} page(s) that need JavaScript or blocked the quick fetch")
        try:
            from .render import Renderer
            with Renderer() as rd:
                for u, r in retry:
                    try:
                        status, html = rd.get(u)
                        L, err = _listing(product, u, r, html) if status < 400 else (None, f"HTTP {status}")
                    except Exception as e:
                        L, err = None, f"{type(e).__name__}"
                    trail.append(f"{search.domain_of(u)}: browser " + ("OK" if L else f"failed ({err})"))
                    if L:
                        listings.append(L)
        except ImportError:
            log("browser mode needs: pip install playwright && playwright install chromium")
        except Exception as e:
            log(f"browser mode failed to start ({type(e).__name__}: {str(e)[:80]})")
    elif retry:
        log(f"{len(retry)} page(s) were blocked or need JavaScript; re-run with --browser to try them")

    # 4. filter, convert, landed cost
    kept = []
    for L in listings:
        if L.condition == "used":
            trail.append(f"{L.domain}: skipped (used/pre-owned)")
            continue
        if L.in_stock is False:
            trail.append(f"{L.domain}: skipped (out of stock)")
            continue
        if L.score < MIN_SCORE:
            trail.append(f"{L.domain}: skipped (doesn't look like the same product, match {L.score:.0%})")
            continue
        try:
            rate, src = fx.rate_to_sar(L.currency)
        except RuntimeError as e:
            trail.append(f"{L.domain}: skipped (FX: {e})")
            continue
        L.price_sar = L.price * rate
        reg = region_of(L.domain, L.currency)
        L.landed_sar, L.breakdown = landed_cost(L.price_sar, reg, cfg)
        if cfg.fee:
            L.client_sar = L.landed_sar * (1 + cfg.fee / 100)
        if reg in cfg.foreign_vat and not cfg.tax_free:
            L.landed_tf_sar = landed_cost(L.price_sar, reg, dataclasses.replace(cfg, tax_free=True))[0]
        if L.condition == "unknown":
            L.notes.append("condition not stated; verify it's new")
        if L.in_stock is None:
            L.notes.append("stock not stated")
        if L.match == "name":
            L.notes.append("reference code not shown on the page; confirm it is the same model"
                           if find_codes(product.sku, product.name)
                           else "matched by name only; check colour/size/model")
        if L.trust == "unverified":
            L.notes.append("unknown seller; verify authenticity")
        if L.currency in ("USD", "CAD", "AUD") and reg != "SA":
            L.notes.append("price excludes local sales tax added at checkout; it can erase a small saving")
        if L.region.endswith("*"):
            L.notes.append("same shop, another region: it may ship only to that region; warranty may differ")
        kept.append(L)
    if len(kept) >= 3:
        med = statistics.median(x.price_sar for x in kept)
        for L in kept:
            if L.price_sar < 0.5 * med:
                L.notes.append("⚠️ far below the other offers: likely a different item, stale price or a scam")
    kept.sort(key=lambda x: x.landed_sar)
    log(f"{len(kept)} usable offer(s) after filtering")
    stats = {"checked": len(cands),
             "blocked": sum("blocked/unavailable" in t and "browser" not in t for t in trail),
             "nojs": sum("no machine-readable" in t and "browser" not in t for t in trail),
             "browser_used": bool(browser and retry),
             "search_failed": sum("failed on all engines" in t for t in trail),
             "has_code": bool(find_codes(product.sku, product.name))}
    return Result(product, kept, trail, ref_sar, stats)
