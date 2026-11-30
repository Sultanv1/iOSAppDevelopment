import re
from concurrent.futures import ThreadPoolExecutor

from . import extract, fx, search
from .http import fetch
from .landed import Config, landed_cost, region_of
from .models import Listing, Product, Result

RETAILERS = ("farfetch", "mytheresa", "net-a-porter", "ssense", "matchesfashion",
             "luisaviaroma", "nordstrom", "saks", "neimanmarcus", "bloomingdales",
             "harrods", "selfridges", "harveynichols", "24s.com", "printemps",
             "galerieslafayette", "rinascente", "lanecrawford", "level shoes", "levelshoes",
             "ounass", "namshi", "6thstreet", "mrporter", "bergdorfgoodman", "shopbop",
             "zalando", "kadewe", "brownsfashion", "forzieri", "cettire")
STOP = {"the", "a", "of", "and", "for", "with", "bag", "new", "buy", "women", "men", "in",
        "by", "shop", "online", "official", "store", "sale"}
MIN_SCORE = 0.5


def _tokens(s):
    return {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in STOP and len(t) > 1}


def _digits(s):
    return re.sub(r"\D", "", s or "")


def _match(product, info, url):
    """Return (kind, score). 'id' if sku/gtin appears on the page; else token overlap of name."""
    text = (info["title"] + " " + url + " " + info["text"]).lower()
    if product.gtin and _digits(product.gtin) and _digits(product.gtin) in _digits(info["gtin"] + info["text"][:50000]):
        return "id", 1.0
    sku = product.sku.strip().lower()
    if sku and len(sku) >= 5 and sku in text:
        return "id", 1.0
    want = _tokens(product.brand + " " + product.name)
    got = _tokens(info["title"] + " " + url)
    if not want:
        return "name", 0.0
    return "name", len(want & got) / len(want)


def _trust(domain, brand):
    b = re.sub(r"[^a-z0-9]", "", (brand or "").lower())
    d = domain.replace("-", "").replace(".", "")
    if b and len(b) > 2 and b in d:
        return "official"
    if any(r.replace(" ", "").replace("-", "") in d for r in RETAILERS):
        return "retailer"
    return "unverified"


def _probe(args):
    product, url, region = args
    dom = search.domain_of(url)
    try:
        status, html = fetch(url)
    except Exception as e:
        return dom, None, f"{dom}: unreachable ({type(e).__name__})"
    if status >= 400:
        return dom, None, f"{dom}: blocked/unavailable (HTTP {status})"
    info = extract.parse_page(html, url)
    o = extract.best_offer(info["offers"])
    if not o:
        return dom, None, f"{dom}: no machine-readable price (JS-rendered or no markup)"
    kind, score = _match(product, info, url)
    L = Listing(url=url, domain=dom, title=info["title"][:140], price=o["price"],
                currency=o["currency"], condition=extract.condition_of(o, info["title"], url),
                in_stock=extract.stock_of(o), match=kind, score=score, region=region,
                trust=_trust(dom, product.brand))
    return dom, L, None


def run(url_or_query, cfg=None, regions=None, progress=print):
    cfg = cfg or Config()
    trail = []
    log = lambda m: (trail.append(m), progress(m))

    # 1. identify the product
    if url_or_query.startswith("http"):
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
    if not (product.name or product.sku or product.gtin):
        log("could not identify the product; give a clearer link or type its name/model")
        return Result(product, [], trail)

    # 2. reference price in SAR
    ref_sar = None
    if product.price and product.currency:
        try:
            r, src = fx.rate_to_sar(product.currency)
            ref_sar = product.price * r
            log(f"reference price {product.price:g} {product.currency} = {ref_sar:,.0f} SAR ({src})")
        except RuntimeError as e:
            log(f"reference price FX failed: {e}")

    # 3. search + probe
    cands = search.find_candidates(product, regions=regions, trail=trail)
    log(f"{len(cands)} candidate pages to check")
    with ThreadPoolExecutor(8) as ex:
        probed = list(ex.map(_probe, [(product, u, r) for u, r in cands]))
    listings = []
    for dom, L, err in probed:
        if err:
            trail.append(err)
        elif L:
            listings.append(L)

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
        L.landed_sar, L.breakdown = landed_cost(L.price_sar, region_of(L.domain, L.currency), cfg)
        if L.condition == "unknown":
            L.notes.append("condition not stated; verify it's new")
        if L.in_stock is None:
            L.notes.append("stock not stated")
        if L.match == "name":
            L.notes.append("matched by name only; check colour/size/model")
        if L.trust == "unverified":
            L.notes.append("unknown seller; verify authenticity")
        kept.append(L)
    kept.sort(key=lambda x: x.landed_sar)
    log(f"{len(kept)} usable offer(s) after filtering")
    return Result(product, kept, trail, ref_sar)
