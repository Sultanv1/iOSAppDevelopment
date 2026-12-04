import json, threading, time, urllib.request, urllib.parse
from http.server import ThreadingHTTPServer

from pricehunter import web, pipeline, report
from pricehunter.models import Listing, Product, Result


def sample():
    p = Product(brand="Bottega Veneta", name="Parachute small <b>bag</b>")
    a = Listing(url="https://www.farfetch.com/x", domain="farfetch.com", title="Parachute", price=3000,
                currency="USD", condition="new", in_stock=True, match="id", trust="retailer",
                price_sar=11250, landed_sar=14000, breakdown={"item": 11250, "shipping": 180, "duty": 571, "vat": 1998})
    b = Listing(url="https://shady.example/x", domain="shady.example", title="Parachute", price=900, currency="USD",
                condition="unknown", match="name", trust="unverified", price_sar=3375, landed_sar=4300,
                notes=["⚠️ far below the other offers"], breakdown={})
    return Result(p, [b, a], ["search [US]: 3 new"], 20000, {"checked": 40, "blocked": 12, "nojs": 9})


def test_html_puts_trusted_first_and_escapes():
    h = report.render_html(sample())
    assert "من أماكن موثوقة" in h and "الأفضل سعرًا" in h
    assert h.index("farfetch.com") < h.index("shady.example")          # unverified is in the collapsed block
    assert "توفّر 6,000 ريال" in h and "&lt;b&gt;bag" in h and "<b>bag</b>" not in h


def test_html_empty_state_has_hint():
    r = Result(Product(name="x"), [], [], None, {"checked": 5, "blocked": 3, "nojs": 2})
    assert "ما لقيت عرض مطابق من مكان موثوق" in report.render_html(r) and "متصفح كامل" in report.render_html(r)


def test_job_flow_over_http(monkeypatch):
    def fake_run(q, cfg, progress=None, ref_sar=None, browser=False, trail=None):
        trail.append("search [US] «x»: 1 new candidate(s)")
        return sample()
    monkeypatch.setattr(pipeline, "run", fake_run)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), web.H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    assert "صائد الأسعار" in urllib.request.urlopen(base).read().decode()
    body = urllib.parse.urlencode({"q": "bag", "ref": "20,000"}).encode()
    jid = json.load(urllib.request.urlopen(urllib.request.Request(base + "/start", body)))["id"]
    for _ in range(50):
        j = json.load(urllib.request.urlopen(f"{base}/job/{jid}"))
        if j["done"]:
            break
        time.sleep(0.1)
    srv.shutdown()
    assert j["done"] and "farfetch.com" in j["html"]


def test_parse_lines_and_config():
    from pricehunter import web
    items = web.parse_lines("https://a.com/p | 3400\nGucci bag\n\nChopard pen | abc", 20000)
    assert items == [("https://a.com/p", 3400.0), ("Gucci bag", 20000), ("Chopard pen | abc", 20000)]
    cfg = web.build_config({"ship": ["95"], "fee": ["12"], "duty": ["0"], "vat": ["15"], "tf": ["on"]})
    assert cfg.ship_override == 95 and cfg.fee == 12 and cfg.duty == 0 and cfg.vat_sa == 0.15 and cfg.tax_free
    d = web.build_config({})
    assert d.ship_override is None and d.fee == 0 and d.duty == 0.05


def test_batch_job_runs_every_line_and_records_history(monkeypatch):
    from pricehunter import history
    seen = []

    def fake_run(q, cfg, progress=None, ref_sar=None, browser=False, trail=None):
        seen.append((q, ref_sar, cfg.fee))
        trail.append(f"search [US] «{q}»: 1 new candidate(s)")
        return sample()
    monkeypatch.setattr(pipeline, "run", fake_run)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), web.H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    body = urllib.parse.urlencode({"q": "pen one | 3400\npen two", "ref": "100", "fee": "10"}).encode()
    jid = json.load(urllib.request.urlopen(urllib.request.Request(base + "/start", body)))["id"]
    for _ in range(80):
        j = json.load(urllib.request.urlopen(f"{base}/job/{jid}"))
        if j["done"]:
            break
        time.sleep(0.1)
    hist = json.load(urllib.request.urlopen(base + "/history"))
    srv.shutdown()
    assert seen == [("pen one", 3400.0, 10.0), ("pen two", 100.0, 10.0)] and j["n"] == 2
    assert j["html"].count("farfetch.com") >= 2 and "<hr>" in j["html"]
    assert {h["q"] for h in hist} == {"pen one", "pen two"}


def test_private_by_default_and_phone_mode(monkeypatch):
    monkeypatch.delenv("PH_LAN", raising=False)
    monkeypatch.delenv("PH_HOST", raising=False)
    assert web.bind_host() == "127.0.0.1"
    monkeypatch.setenv("PH_LAN", "1")
    assert web.bind_host() == "0.0.0.0"
    ip = web.lan_ip()
    assert ip is None or ip.count(".") == 3
