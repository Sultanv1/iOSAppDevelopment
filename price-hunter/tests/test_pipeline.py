import json

from pricehunter import extract, fx, landed, pipeline, report, search


def page(name, price, cur, cond="NewCondition", avail="InStock", sku="GG-123456", brand="Gucci"):
    ld = {"@context": "https://schema.org", "@type": "Product", "name": name, "sku": sku,
          "brand": {"@type": "Brand", "name": brand},
          "offers": {"@type": "Offer", "price": price, "priceCurrency": cur,
                     "itemCondition": f"https://schema.org/{cond}",
                     "availability": f"https://schema.org/{avail}"}}
    return f'<html><head><title>{name}</title><script type="application/ld+json">{json.dumps(ld)}</script></head><body>{name} {sku}</body></html>'


PAGES = {
    "https://www.gucci.com/sa/marmont": page("GG Marmont Mini Bag", "20000", "SAR"),
    "https://shop.it/marmont": page("Gucci GG Marmont Mini Bag", "1.150,00", "EUR"),
    "https://shop.uk/marmont": page("Gucci GG Marmont Mini Bag", 990, "GBP"),
    "https://used.example/marmont": page("Gucci GG Marmont Mini Bag pre-owned", 500, "EUR", cond="UsedCondition"),
    "https://sold.example/marmont": page("Gucci GG Marmont Mini Bag", 400, "EUR", avail="OutOfStock"),
    "https://other.example/wallet": page("Louis Vuitton Wallet", 100, "EUR", sku="LV-9", brand="LV"),
}
RATES = {"SAR": 1.0, "EUR": 4.4, "GBP": 5.1}


def setup(monkeypatch):
    monkeypatch.setattr(pipeline, "fetch", lambda u, timeout=12: (200, PAGES[u]) if u in PAGES else (403, ""))
    monkeypatch.setattr(fx, "rate_to_sar", lambda c: (RATES[c], "test"))
    monkeypatch.setattr(search, "find_candidates", lambda p, regions=None, trail=None: [
        (u, "T") for u in list(PAGES)[1:]] + [("https://blocked.example/x", "T")])


def test_number_parsing():
    assert extract._num("1.150,00") == 1150.0
    assert extract._num("1,150.00") == 1150.0
    assert extract._num("1150,5") == 1150.5
    assert extract._num("1,150") == 1150.0


def test_end_to_end_filters_and_ranks(monkeypatch):
    setup(monkeypatch)
    res = pipeline.run("https://www.gucci.com/sa/marmont", progress=lambda m: None)
    assert res.reference_sar == 20000
    doms = [l.domain for l in res.listings]
    assert doms == ["shop.uk", "shop.it"]            # used, out-of-stock, other product, blocked dropped
    uk, it = res.listings
    assert round(uk.price_sar) == 5049 and round(it.price_sar) == 5060
    assert uk.landed_sar < 20000 and uk.landed_sar < it.landed_sar
    trail = "\n".join(res.trail)
    for needle in ("used/pre-owned", "out of stock", "same product", "HTTP 403"):
        assert needle in trail
    md = report.render(res)
    assert "shop.uk" in md and "رحلة البحث" in md


def test_landed_cost_math():
    cfg = landed.Config()
    total, bd = landed.landed_cost(1000, "EU", cfg)
    assert round(total, 2) == round((1000 + 150) * 1.05 * 1.15, 2)
    assert landed.landed_cost(1000, "SA", cfg)[0] == 1000
    tf, _ = landed.landed_cost(1200, "EU", landed.Config(tax_free=True))
    assert tf < landed.landed_cost(1200, "EU", cfg)[0]


def test_region_detection():
    assert landed.region_of("shop.co.uk", "GBP") == "UK"
    assert landed.region_of("example.com", "USD") == "US"
    assert landed.region_of("store.ae", "AED") == "AE"


def test_text_query_without_url(monkeypatch):
    setup(monkeypatch)
    res = pipeline.run("Gucci GG Marmont Mini Bag", progress=lambda m: None)
    assert res.reference_sar is None and len(res.listings) == 2


def test_script_json_price_fallback():
    html = '<html><title>Bag</title><script>window.__D={"priceCurrency":"EUR","price":"1.290,00"}</script></html>'
    info = extract.parse_page(html, "u")
    assert info["offers"][0]["currency"] == "EUR" and info["offers"][0]["price"] == 1290.0


def test_search_rotates_engines_and_survives_failures(monkeypatch):
    import sys, types
    calls = []

    class FakeDDGS:
        def text(self, q, region=None, max_results=5, backend="auto"):
            calls.append(backend)
            if backend == "auto":
                raise RuntimeError("ratelimit")
            return [{"href": f"https://shop-{region}.example/p"}]
    mod = types.ModuleType("ddgs"); mod.DDGS = FakeDDGS
    monkeypatch.setitem(sys.modules, "ddgs", mod)
    monkeypatch.setattr(search, "PAUSE", 0)
    monkeypatch.setattr(search, "RETAIL_SITES", [])
    trail = []
    from pricehunter.models import Product
    out = search.find_candidates(Product(name="Bag", brand="X"), regions=[("us-en", "US")], trail=trail)
    assert out and "brave" in calls                       # fell back after 'auto' failed


def test_tote_is_not_shoulder_bag_and_size_conflict():
    from pricehunter.models import Product
    p = Product(brand="Bottega Veneta", name="Parachute small Intrecciato leather shoulder bag")
    tote = {"title": "Parachute small Intrecciato leather tote bag", "text": "", "gtin": ""}
    assert pipeline._match(p, tote, "https://x/parachute-small-tote")[1] == 0.0
    big = {"title": "Bottega Veneta Parachute large Intrecciato leather shoulder bag", "text": "", "gtin": ""}
    assert pipeline._match(p, big, "https://x/a")[1] == 0.0
    ok = {"title": "Bottega Veneta Parachute small Intrecciato leather shoulder bag", "text": "", "gtin": ""}
    assert pipeline._match(p, ok, "https://x/a")[1] > 0.9


def test_search_prefilter_and_aggregator_blocklist():
    from pricehunter.models import Product
    p = Product(brand="Bottega Veneta", name="Parachute small Intrecciato leather shoulder bag")
    assert search.blocked("https://www.lyst.com/bags/x") and search.blocked("https://stackoverflow.com/q")
    assert search.relevant(p, {"title": "Bottega Veneta Parachute shoulder bag", "body": "", "href": "https://a.com"})
    assert not search.relevant(p, {"title": "How to fix Excel", "body": "spreadsheet", "href": "https://a.com"})


def test_outlier_warning_and_user_reference(monkeypatch):
    prices = {"https://a.example/p": 5000, "https://b.example/p": 5200, "https://c.example/p": 1000}
    html = lambda pr: page("Gucci GG Marmont Mini Bag", pr, "SAR")
    monkeypatch.setattr(pipeline, "fetch", lambda u, timeout=12: (200, html(prices[u])))
    monkeypatch.setattr(fx, "rate_to_sar", lambda c: (1.0, "t"))
    monkeypatch.setattr(search, "find_candidates", lambda p, regions=None, trail=None: [(u, "T") for u in prices])
    res = pipeline.run("Gucci GG Marmont Mini Bag", progress=lambda m: None, ref_sar=20000)
    assert res.reference_sar == 20000
    cheap = [l for l in res.listings if l.price_sar == 1000][0]
    assert any("far below" in n for n in cheap.notes)


def test_browser_fallback_renders_js_price(monkeypatch):
    import os, threading, http.server, functools, tempfile, pytest
    pytest.importorskip("playwright")
    exe = os.environ.get("PH_CHROME") or "/opt/pw-browsers/chromium"
    if not os.path.exists(exe):
        pytest.skip("no chromium available")
    d = tempfile.mkdtemp()
    open(os.path.join(d, "p.html"), "w").write(
        '<html><title>Gucci GG Marmont Mini Bag</title><body>loading</body><script>'
        'var s=document.createElement("script");s.type="application/ld+json";'
        's.text=JSON.stringify({"@type":"Product","name":"Gucci GG Marmont Mini Bag","sku":"GG-123456",'
        '"offers":{"price":String(7*100),"priceCurrency":["G","B","P"].join(""),"availability":"InStock","itemCondition":"NewCondition"}});'
        'document.head.appendChild(s);</script></html>')
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=d)
    srv = http.server.HTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/p.html"
    monkeypatch.setenv("PH_CHROME", exe)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr(fx, "rate_to_sar", lambda c: (RATES[c], "t"))
    monkeypatch.setattr(search, "find_candidates", lambda p, regions=None, trail=None: [(url, "T")])
    # static fetch must NOT see the JS price; browser mode must
    import requests
    monkeypatch.setattr(pipeline, "fetch", lambda u, timeout=12: (200, requests.get(u, proxies={"http": None, "https": None}).text))
    off = pipeline.run("Gucci GG Marmont Mini Bag", progress=lambda m: None, browser=False)
    on = pipeline.run("Gucci GG Marmont Mini Bag", progress=lambda m: None, browser=True)
    srv.shutdown()
    assert off.listings == [] and len(on.listings) == 1 and on.listings[0].currency == "GBP"


def test_tax_free_scenario_is_cheaper_and_calc_cli(capsys):
    cfg = landed.Config()
    base, _ = landed.landed_cost(3800 * 4.4, "EU", cfg)
    tf, _ = landed.landed_cost(3800 * 4.4, "EU", landed.Config(tax_free=True))
    assert tf < base * 0.9
    from pricehunter import calc
    calc.main(["3800", "EUR", "--region", "EU", "--rate", "4.4", "--ref-sar", "20000"])
    out = capsys.readouterr().out
    assert "Landed (store deducts" in out and "in your favour" in out


def test_enrich_pulls_code_brand_and_clean_name_from_noisy_title():
    from pricehunter.models import Product
    p = Product(url="https://www.chopard.com/en-intl/ballpoint-pen/95013-0574.html",
                name="ICE CUBE BALLPOINT PEN | Chopard® Luxury Accessories 95013-0574")
    pipeline.enrich(p)
    assert p.sku == "95013-0574" and p.brand == "Chopard" and p.name == "ICE CUBE BALLPOINT PEN"


def test_reference_code_is_decisive():
    from pricehunter.models import Product
    p = pipeline.enrich(Product(brand="Chopard", name="Ice Cube ballpoint pen 95013-0574"))
    right = {"title": "Chopard Ice Cube Ballpoint Pen", "text": "ref 95013-0574", "gtin": ""}
    wrong = {"title": "Chopard Ice Cube Ballpoint Pen Black", "text": "ref 95013-0560", "gtin": ""}
    assert pipeline._match(p, right, "https://x/a") == ("id", 1.0)
    kind, score = pipeline._match(p, wrong, "https://x/b")
    assert kind == "name" and score <= pipeline.MIN_SCORE
    assert pipeline.find_codes("iOS 10 and 2024 collection") == []


def test_other_reference_goes_to_collapsed_section_and_search_failure_hint():
    from pricehunter.models import Listing, Product, Result
    wrong = Listing(url="https://www.harrods.com/p", domain="harrods.com", title="Chopard pen", price=564, currency="GBP",
                    condition="new", in_stock=True, match="name", score=0.5, trust="retailer",
                    price_sar=2900, landed_sar=3100, breakdown={}, notes=["reference code not shown on the page"])
    h = report.render_html(Result(Product(name="x"), [wrong], [], 3400, {"checked": 5, "has_code": True}))
    assert "من أماكن موثوقة" not in h and "عروض أخرى (1)" in h
    h2 = report.render_html(Result(Product(name="x"), [], [], None, {"checked": 5, "search_failed": 6}))
    assert "انحظر مؤقتًا" in h2


def test_strip_tracking_and_regional_variants():
    u = ("https://www.chopard.com/en-sa/ballpoint-pen/95013-0574.html?chprdid=AAA&gad_source=1&gclid=BBB&gbraid=C&color=white")
    c = pipeline.strip_tracking(u)
    assert c == "https://www.chopard.com/en-sa/ballpoint-pen/95013-0574.html?color=white"
    v = dict(pipeline.regional_variants(c))
    assert "https://www.chopard.com/en-us/ballpoint-pen/95013-0574.html" in v
    assert "https://www.chopard.com/en-sa/ballpoint-pen/95013-0574.html" not in v
    m = [u for u, _ in pipeline.regional_variants("https://www.mytheresa.com/us/en/women/x-p01")]
    assert "https://www.mytheresa.com/de/en/women/x-p01" in m
    s = [u for u, _ in pipeline.regional_variants("https://www.selfridges.com/GB/en/product/x_R1/")]
    assert "https://www.selfridges.com/US/en/product/x_R1/" in s
    assert pipeline.regional_variants("https://shop.example/p/123") == []


def test_unconfirmed_model_shows_conditional_saving_not_green_win():
    from pricehunter.models import Listing, Product, Result
    L = Listing(url="https://a.example/p", domain="a.example", title="pen", price=1, currency="GBP", condition="new",
                in_stock=True, match="name", trust="unverified", price_sar=2400, landed_sar=3100, breakdown={},
                notes=["reference code not shown on the page; confirm it is the same model"])
    h = report.render_html(Result(Product(name="x"), [L], [], 3400, {"has_code": True}))
    assert "لو كان نفس الموديل: توفّر 300" in h and "save good" not in h and "رقم الموديل ما ظهر" in h
