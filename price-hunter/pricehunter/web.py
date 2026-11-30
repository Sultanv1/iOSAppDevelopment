"""Tiny web UI (stdlib only). Run: python -m pricehunter.web  then open http://localhost:8000"""
import html
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

from . import pipeline, report
from .landed import Config

PAGE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>صائد الأسعار</title>
<style>body{{font-family:system-ui;max-width:900px;margin:auto;padding:16px;line-height:1.7}}
input[type=text]{{width:100%;padding:12px;font-size:16px;box-sizing:border-box}}
button{{padding:12px 20px;font-size:16px;margin-top:8px}}pre{{white-space:pre-wrap;background:#f6f6f6;padding:12px;border-radius:8px}}</style></head>
<body><h2>🛍️ صائد الأسعار</h2>
<form method="post"><input type="text" name="q" placeholder="الصق رابط المنتج أو اسمه/موديله" value="{q}" required>
<input type="text" name="ref" placeholder="سعره عندنا بالريال (اختياري) مثال: 20000" value="{ref}" inputmode="numeric" style="margin-top:8px">
<label><input type="checkbox" name="tf" {tf}> افترض خصم ضريبة البلد الأجنبي (Tax Free)</label><br>
<label><input type="checkbox" name="br" {br}> متصفح كامل للمواقع المحظورة (أبطأ، يحتاج playwright)</label><br>
<button>ابحث</button></form>{out}</body></html>"""


class H(BaseHTTPRequestHandler):
    def _send(self, body):
        b = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._send(PAGE.format(q="", tf="", br="", ref="", out=""))

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(n).decode("utf-8"))
        q = form.get("q", [""])[0].strip()
        tf, br = "tf" in form, "br" in form
        ref_raw = form.get("ref", [""])[0].strip().replace(",", "")
        ref = float(ref_raw) if ref_raw.replace(".", "", 1).isdigit() else None
        res = pipeline.run(q, Config(tax_free=tf), progress=lambda m: None, ref_sar=ref, browser=br)
        md = report.render(res)
        self._send(PAGE.format(q=html.escape(q, quote=True), tf="checked" if tf else "", br="checked" if br else "",
                               ref=html.escape(ref_raw, quote=True),
                               out=f"<pre>{html.escape(md)}</pre>"))


def main():
    port = int(os.environ.get("PORT", 8000))
    print(f"http://localhost:{port}")
    HTTPServer(("0.0.0.0", port), H).serve_forever()


if __name__ == "__main__":
    main()
