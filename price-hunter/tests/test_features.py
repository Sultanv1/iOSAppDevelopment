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
