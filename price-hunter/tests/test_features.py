import sys
import types

from pricehunter import cache, extract, history, http, landed, pipeline, report, search
from pricehunter.models import Listing, Product, Result


def test_cache_roundtrip_and_ttl():
    assert cache.get("k", 60) is None
    cache.set("k", {"a": [1, 2]})
    assert cache.get("k", 60) == {"a": [1, 2]}
    assert cache.get("k", -1) is None            # expired


def test_page_fetch_is_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(http, "_fetch", lambda u, t: (calls.append(u), (200, "<html>x</html>"))[1])
    assert http.fetch("https://a.example/p") == (200, "<html>x</html>")
    assert http.fetch("https://a.example/p") == (200, "<html>x</html>")
    assert len(calls) == 1
    monkeypatch.setattr(http, "_fetch", lambda u, t: (calls.append(u), (403, ""))[1])
    http.fetch("https://b.example/p"); http.fetch("https://b.example/p")
    assert len(calls) == 3                        # failures are NOT cached


def _fake_ddgs(monkeypatch, record):
    class F:
        n = 0

        def text(self, q, region=None, max_results=5, backend="auto"):
            record.append(q)
            F.n += 1
            return [{"href": f"https://shop{F.n}-{i}.example/chopard-pen-95013-0574", "title": "Chopard pen",
                     "body": "95013-0574"} for i in range(max_results)]
    mod = types.ModuleType("ddgs"); mod.DDGS = F
    monkeypatch.setitem(sys.modules, "ddgs", mod)
    monkeypatch.setattr(search, "PAUSE", 0)
    monkeypatch.setattr(search, "RETAIL_SITES", [])


def test_precise_searches_first_and_broad_skipped_when_enough(monkeypatch):
    rec = []
    _fake_ddgs(monkeypatch, rec)
    p = Product(brand="Chopard", name="Ice Cube ballpoint pen", sku="95013-0574")
    trail = []
    out = search.find_candidates(p, trail=trail)
    assert out and not any(q.endswith("buy new") for q in rec)
    assert rec[0].endswith("site:chopard.com") and any("skipping broad" in t for t in trail)


def test_broad_search_runs_without_a_code_and_second_run_is_cached(monkeypatch):
    rec = []
    _fake_ddgs(monkeypatch, rec)
    p = Product(brand="Gucci", name="Marmont mini bag")
    search.find_candidates(p, limit=10)
    first = len(rec)
    assert any(q.endswith("buy new") for q in rec)
    search.find_candidates(p, limit=10)
    assert len(rec) == first                      # everything served from cache


def test_shipping_override_and_client_fee():
    cfg = landed.Config(ship_override=100, fee=10)
    total, bd = landed.landed_cost(1000, "EU", cfg)
    assert bd["shipping"] == 100 and round(total, 2) == round((1000 + 100) * 1.05 * 1.15, 2)


def _listing(**kw):
    d = dict(url="https://www.farfetch.com/x", domain="farfetch.com", title="t", price=3000, currency="USD",
             condition="new", in_stock=True, match="id", trust="retailer", price_sar=11250, landed_sar=14000,
             client_sar=15400, breakdown={})
    d.update(kw)
    return Listing(**d)


def test_whatsapp_text_and_copy_button():
    res = Result(Product(brand="Gucci", name="Bag"), [_listing()], [], 20000, {})
    t = report.whatsapp_text(res)
    assert "farfetch.com" in t and "14,000" in t and "توفير 6,000" in t and "15,400" in t and "https://www.farfetch.com/x" in t
    h = report.render_html(res)
    assert 'class="copy"' in h and "سعر العميل" in h
    none = Result(Product(name="x"), [], [], 3400, {})
    assert "ما لقيت" in report.whatsapp_text(none)


def test_history_and_price_change_banner():
    assert history.previous("Gucci Bag") is None
    history.record("Gucci Bag", "Gucci Bag", 15000, "farfetch.com", 20000)
    prev = history.previous("  gucci   bag ")
    assert prev and prev["best"] == 15000
    res = Result(Product(name="Bag"), [_listing(landed_sar=14000)], [], 20000, {})
    h = report.render_html(res, prev)
    assert "نزل 1,000 ريال" in h
    assert history.recent()[0]["q"] == "Gucci Bag"
    # tracking params don't create a "different" product
    assert history.key_of("https://x.com/p?gclid=1&utm_source=a") == history.key_of("https://x.com/p")


def test_unavailable_text_detected_even_when_price_is_shown():
    page = ("<html><title>Parachute</title><body>from $3,805.00 So sorry, this product is currently unavailable "
            "Sorry, this product is unavailable for International Delivery</body></html>")
    assert extract.text_says_unavailable(extract.parse_page(page)["text"])
    assert not extract.text_says_unavailable("Add to bag. In stock. Free delivery to Saudi Arabia")


CHOPARD_TEXT = ("ICE CUBE BALLPOINT PEN brushed bronze-toned & silver-toned metal Ref. Number: 95013-0574 "
                "Also available in Variations brushed black-toned & silver-toned metal SAR 3,640.00 SAR 3,740.00 "
                "brushed & polished black-toned metal SAR 4,610.00 SAR 3,640.00 ICE CUBE BALLPOINT PEN "
                "brushed bronze-toned & silver-toned metal 95013-0574 SAR 3,640.00 Boutique availability "
                "95013-0574 SAR 3,640.00 Orders over $100 ship free")


def test_text_price_is_anchored_to_the_reference_code():
    o = extract.text_price(CHOPARD_TEXT, sku="95013-0574")
    assert o and o["price"] == 3640 and o["currency"] == "SAR" and o["via"] == "text"
    for t, cur, v in (("95013-0574 $855 x", "USD", 855), ("95013-0574 £ 605.00", "GBP", 605),
                      ("95013-0574 AED 3,250.00", "AED", 3250), ("95013-0574 1.060,00 EUR", "EUR", 1060)):
        o = extract.text_price(t, sku="95013-0574")
        assert (o["currency"], o["price"]) == (cur, v)
    assert extract.text_price("Orders over $100 ship free. Gift card $50", sku="95013-0574") is None   # never guess
    assert extract.text_price("Chopard pen Ice Cube $855", title="Chopard pen Ice Cube | Brand")["price"] == 855
    assert extract.text_price("x $5", sku="95013-0574", url="https://s.com/en-ca/p")  is None


def test_page_with_only_text_price_becomes_an_offer():
    html = f"<html><head><title>ICE CUBE BALLPOINT PEN | Chopard® 95013-0574</title></head><body>{CHOPARD_TEXT}</body></html>"
    info = extract.parse_page(html, "https://www.chopard.com/en-sa/ballpoint-pen/95013-0574.html", hint="95013-0574")
    assert info["offers"] and info["offers"][0]["price"] == 3640


def test_no_results_is_not_counted_as_a_failure(monkeypatch):
    class F:
        def text(self, q, region=None, max_results=5, backend="auto"):
            raise Exception("No results found.")
    mod = types.ModuleType("ddgs"); mod.DDGS = F
    monkeypatch.setitem(sys.modules, "ddgs", mod)
    monkeypatch.setattr(search, "PAUSE", 0)
    monkeypatch.setattr(search, "RETAIL_SITES", [])
    trail = []
    search.find_candidates(Product(brand="X", name="Y pen", sku="95013-0574"), regions=[("us-en", "US")], trail=trail)
    assert not any("failed" in t for t in trail)


def test_other_country_official_pages_are_separate_from_direct_offers():
    direct = _listing(region="Global", landed_sar=3700)
    abroad = _listing(url="https://www.chopard.com/en-ca/x", domain="chopard.com", region="CA*", landed_sar=3379,
                      trust="official", notes=["same shop, another region: it may ship only to that region"])
    res = Result(Product(brand="Chopard", name="pen"), [abroad, direct], [], 3640, {"has_code": True})
    good, ab, other, strict = report.split(res)
    assert good == [direct] and ab == [abroad] and other == []
    h = report.render_html(res)
    assert "تحتاج شحن وسيط" in h and h.count("الأفضل سعرًا") == 1
    # only abroad offers: no 'best' ribbon, clear explanation, WhatsApp says a forwarder is needed
    only = Result(Product(brand="Chopard", name="pen"), [abroad], [], 3640, {"has_code": True})
    h2 = report.render_html(only)
    assert "الأفضل سعرًا" not in h2 and "ما في عرض مباشر" in h2
    assert "شركة شحن وسيطة" in report.whatsapp_text(only)
    assert report.best_of(only) is None


def test_usd_cad_prices_get_a_sales_tax_warning(monkeypatch):
    html = ('<html><title>Chopard pen 95013-0574</title><body>Chopard pen 95013-0574 CAD 995.00 shop</body></html>')
    monkeypatch.setattr(pipeline, "fetch", lambda u, timeout=12: (200, html))
    monkeypatch.setattr(pipeline.fx, "rate_to_sar", lambda c: (2.63, "t"))
    monkeypatch.setattr(search, "find_candidates", lambda p, regions=None, trail=None: [("https://www.chopard.com/en-ca/p/95013-0574.html", "CA*")])
    res = pipeline.run("Chopard pen 95013-0574", progress=lambda m: None)
    L = res.listings[0]
    assert L.currency == "CAD" and any("sales tax" in n for n in L.notes) and any("another region" in n for n in L.notes)
    assert "ضريبة المبيعات" in report.render_html(res)
