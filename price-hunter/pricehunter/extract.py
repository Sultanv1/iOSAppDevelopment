"""Pull product facts out of a page: JSON-LD (schema.org) first, meta tags as fallback."""
import json
import re
from bs4 import BeautifulSoup

from .models import Product

USED_WORDS = re.compile(
    r"\b(pre[- ]?owned|second[- ]?hand|used|vintage|refurbished|pre[- ]?loved|"
    r"preloved|authenticated resale|like new|d'occasion|gebraucht|usato)\b", re.I)


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"[^\d.,]", "", str(v))
    if not s:
        return None
    if "," in s and "." in s:
        # whichever separator comes last is the decimal mark
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = head.replace(",", "") + "." + tail if len(tail) <= 2 else s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _walk(node):
    if isinstance(node, list):
        for n in node:
            yield from _walk(n)
    elif isinstance(node, dict):
        yield node
        for k in ("@graph", "hasVariant", "itemListElement", "mainEntity"):
            if k in node:
                yield from _walk(node[k])


def _types(d):
    t = d.get("@type", [])
    return [t] if isinstance(t, str) else list(t)


def jsonld_products(soup):
    out = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or tag.get_text() or "")
        except (ValueError, TypeError):
            continue
        for d in _walk(data):
            if any(t in ("Product", "ProductGroup", "IndividualProduct") for t in _types(d)):
                out.append(d)
    return out


def _offers(d):
    """Yield dicts with price/currency/availability/condition from a Product node."""
    raw = d.get("offers")
    items = raw if isinstance(raw, list) else [raw] if raw else []
    for o in items:
        if not isinstance(o, dict):
            continue
        subs = o.get("offers") if isinstance(o.get("offers"), list) else [o]
        for s in subs:
            price = _num(s.get("price") or s.get("lowPrice"))
            if price is None and isinstance(s.get("priceSpecification"), dict):
                price = _num(s["priceSpecification"].get("price"))
            cur = s.get("priceCurrency") or o.get("priceCurrency") or ""
            if price is not None:
                yield {"price": price, "currency": str(cur).upper(),
                       "availability": str(s.get("availability", "")),
                       "condition": str(s.get("itemCondition", ""))}


def _name(v):
    if isinstance(v, dict):
        return str(v.get("name", ""))
    return str(v or "")


def _meta(soup, *keys):
    for k in keys:
        t = soup.find("meta", attrs={"property": k}) or soup.find("meta", attrs={"name": k}) \
            or soup.find("meta", attrs={"itemprop": k})
        if t and t.get("content"):
            return t["content"].strip()
    return ""


CUR_CODES = "SAR|AED|USD|EUR|GBP|CAD|AUD|CHF|JPY|HKD|TRY|QAR|KWD|BHD|OMR|SGD|CNY|KRW"
PRICE_RE = re.compile(
    rf"(?:\b(?P<c1>{CUR_CODES})\s?(?P<a1>\d[\d.,]*\d|\d)|(?P<s2>[$€£¥])\s?(?P<a2>\d[\d.,]*\d|\d)"
    rf"|(?<![\w.,-])(?P<a3>\d[\d.,]*\d)\s?(?P<c3>{CUR_CODES})\b)")
SYMBOL_CUR = {"€": "EUR", "£": "GBP", "¥": "JPY", "$": "USD"}


def _price_hits(text):
    for m in PRICE_RE.finditer(text):
        if m.group("c1"):
            cur, amt = m.group("c1"), m.group("a1")
        elif m.group("s2"):
            cur, amt = SYMBOL_CUR[m.group("s2")], m.group("a2")
        else:
            cur, amt = m.group("c3"), m.group("a3")
        v = _num(amt)
        if v and v > 0:
            yield m.start(), cur, v


def text_price(text, sku="", title="", url=""):
    """Price shown as plain page text ('SAR 3,640.00', '$855', '£ 605.00') when there is no structured data.
    Only trusted when anchored: right after the reference code (most frequent such price wins) or after the
    product title. Never guesses an unanchored number (shipping thresholds, gift-card prices...)."""
    from collections import Counter
    hits = list(_price_hits(text))
    if not hits:
        return None
    pick = None
    if sku and len(sku) >= 5:
        near = []
        for sm in re.finditer(re.escape(sku), text):
            for pos, cur, v in hits:
                if sm.end() <= pos <= sm.end() + 40:
                    near.append((cur, v))
                    break
        if near:
            pick = Counter(near).most_common(1)[0][0]
    if pick is None and title:
        t = re.split(r"\s[|–—]\s", title)[0].strip()[:60]
        i = text.lower().find(t.lower()) if len(t) >= 6 else -1
        if i >= 0:
            for pos, cur, v in hits:
                if i <= pos <= i + 250:
                    pick = (cur, v)
                    break
    if pick is None:
        return None
    cur, v = pick
    u = url.lower()
    if cur == "USD" and (re.search(r"[-/]ca[/-]|\.ca/", u)):
        cur = "CAD"
    elif cur == "USD" and re.search(r"[-/]au[/-]|\.com\.au", u):
        cur = "AUD"
    elif cur == "USD" and re.search(r"[-/]hk[/-]|\.com\.hk", u):
        cur = "HKD"
    return {"price": v, "currency": cur, "availability": "", "condition": "", "via": "text"}


def parse_page(html, url="", hint=""):
    """Return dict: title, brand, sku, gtin, offers[], page_text (for id matching)."""
    soup = BeautifulSoup(html, "html.parser")
    prods = jsonld_products(soup)
    info = {"title": "", "brand": "", "sku": "", "gtin": "", "offers": [], "image": ""}
    for d in prods:
        info["title"] = info["title"] or _name(d.get("name"))
        info["brand"] = info["brand"] or _name(d.get("brand"))
        info["sku"] = info["sku"] or str(d.get("sku") or d.get("mpn") or "")
        info["gtin"] = info["gtin"] or str(d.get("gtin13") or d.get("gtin") or d.get("gtin14")
                                           or d.get("gtin12") or "")
        img = d.get("image")
        img = img[0] if isinstance(img, list) and img else img
        info["image"] = info["image"] or (img if isinstance(img, str) else "")
        info["offers"].extend(_offers(d))
    if not info["title"]:
        info["title"] = _meta(soup, "og:title", "twitter:title") or \
            (soup.title.get_text(strip=True) if soup.title else "")
    if not info["offers"]:
        p = _num(_meta(soup, "product:price:amount", "og:price:amount", "price"))
        c = _meta(soup, "product:price:currency", "og:price:currency", "priceCurrency")
        if p is not None:
            info["offers"].append({"price": p, "currency": c.upper(), "availability": "",
                                   "condition": _meta(soup, "product:condition")})
    if not info["offers"]:
        m = re.search(r'"priceCurrency"\s*:\s*"([A-Z]{3})"[^{}]{0,200}?"price"\s*:\s*"?([\d.,]+)', html) \
            or re.search(r'"price"\s*:\s*"?([\d.,]+)"?[^{}]{0,200}?"priceCurrency"\s*:\s*"([A-Z]{3})"', html)
        if m:
            a, b = m.groups()
            cur, price = (a, b) if a.isalpha() else (b, a)
            if _num(price) is not None:
                info["offers"].append({"price": _num(price), "currency": cur, "availability": "",
                                       "condition": ""})
    info["brand"] = info["brand"] or _meta(soup, "product:brand", "og:brand")
    info["image"] = info["image"] or _meta(soup, "og:image")
    info["text"] = soup.get_text(" ", strip=True)[:200000]
    if not info["offers"]:
        o = text_price(info["text"], hint or info["sku"], info["title"], url)
        if o:
            info["offers"].append(o)
    return info


def best_offer(offers):
    """Prefer in-stock, then lowest price."""
    if not offers:
        return None
    def key(o):
        oos = "OutOfStock" in o["availability"] or "SoldOut" in o["availability"]
        return (oos, o["price"])
    return sorted(offers, key=key)[0]


def condition_of(offer, title, url):
    c = (offer or {}).get("condition", "")
    if "UsedCondition" in c or "RefurbishedCondition" in c or "DamagedCondition" in c:
        return "used"
    if USED_WORDS.search(title or "") or USED_WORDS.search(url or ""):
        return "used"
    if "NewCondition" in c:
        return "new"
    return "unknown"


UNAVAILABLE = re.compile(
    r"currently unavailable|this product is (now )?(currently )?(out of stock|unavailable)|"
    r"this item is (currently )?(sold out|out of stock|unavailable)|item is no longer available|"
    r"sorry, this product is|unavailable for (international|united states|saudi)[a-z ]{0,20}delivery|"
    r"we don.t ship to your|cannot be shipped to", re.I)


def text_says_unavailable(text):
    """Pages often keep showing a price while saying the item is out of stock / can't ship to you."""
    return bool(UNAVAILABLE.search(text or ""))


def stock_of(offer):
    a = (offer or {}).get("availability", "")
    if not a:
        return None
    return not any(x in a for x in ("OutOfStock", "SoldOut", "Discontinued"))


def extract_product(html, url):
    info = parse_page(html, url)
    o = best_offer(info["offers"])
    return Product(url=url, name=info["title"], brand=info["brand"], sku=info["sku"],
                   gtin=info["gtin"], price=o["price"] if o else None,
                   currency=o["currency"] if o else "", image=info["image"])
