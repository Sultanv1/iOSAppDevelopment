"""Local web UI (stdlib only). Run: python -m pricehunter.web  -> http://localhost:8000
The search takes minutes, so it runs as a background job and the page polls for progress."""
import json
import os
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

from . import pipeline, report
from .landed import Config

JOBS = {}

PAGE = r"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>صائد الأسعار</title>
<style>
:root{--bg:#f7f4ee;--card:#fff;--ink:#1c1a15;--mute:#6d675b;--line:#e9e3d6;--acc:#0e7a5b;--acc2:#0a5c44;
--accbg:#e4f3ec;--warn:#9a5b00;--warnbg:#fdf1d6;--bad:#b3261e;--badbg:#fbe4e1;--shadow:0 1px 2px #0001,0 8px 24px #0000000d}
@media(prefers-color-scheme:dark){:root{--bg:#12110d;--card:#1c1a15;--ink:#f3f0e8;--mute:#a29b8b;--line:#2f2c24;
--acc:#3ecf9f;--acc2:#7fe3c2;--accbg:#12332a;--warn:#f2b84b;--warnbg:#3a2d0e;--bad:#ff8d85;--badbg:#3b1a17;--shadow:none}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.7 "SF Arabic","Segoe UI",system-ui,sans-serif}
.wrap{max-width:760px;margin:0 auto;padding:20px 16px 60px}
header{text-align:center;padding:18px 0 8px}
header .logo{font-size:38px}header h1{margin:4px 0 2px;font-size:28px;letter-spacing:-.3px}
header p{margin:0;color:var(--mute)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-top:16px;box-shadow:var(--shadow)}
label.f{display:block;font-weight:600;font-size:14px;margin:0 0 6px}
input[type=text]{width:100%;padding:14px 16px;font:inherit;border:1.5px solid var(--line);border-radius:12px;
background:var(--bg);color:var(--ink);outline:none;transition:.15s}
input[type=text]:focus{border-color:var(--acc);box-shadow:0 0 0 4px var(--accbg)}
.grid{display:grid;grid-template-columns:1fr;gap:12px;margin-top:12px}
@media(min-width:620px){.grid{grid-template-columns:1fr 1fr}}
.go{width:100%;margin-top:14px;padding:15px;font:inherit;font-weight:700;font-size:17px;color:#fff;background:var(--acc);
border:0;border-radius:14px;cursor:pointer;transition:.15s}.go:hover{background:var(--acc2)}
.go:disabled{opacity:.6;cursor:wait}
details.adv{margin-top:12px;color:var(--mute);font-size:14px}details.adv summary{cursor:pointer}
details.adv label{display:block;margin:8px 0;color:var(--ink)}
.hint{font-size:13px;color:var(--mute);margin:6px 2px 0}
#prog{display:none;text-align:center}
.bar{height:6px;border-radius:6px;background:var(--line);overflow:hidden;margin:14px 0 10px}
.bar i{display:block;height:100%;width:35%;background:var(--acc);border-radius:6px;animation:mv 1.3s ease-in-out infinite}
@keyframes mv{0%{margin-right:-35%}100%{margin-right:100%}}
#msg{font-weight:600}#time{color:var(--mute);font-size:14px}
#res{margin-top:6px}
.summary h2{margin:22px 0 8px;font-size:20px;line-height:1.4}
.pills{display:flex;flex-wrap:wrap;gap:8px}.pill{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:4px 12px;font-size:14px}
.pill.muted{color:var(--mute)}
.sec{margin:22px 0 4px;font-size:15px;color:var(--mute)}
.card{position:relative;background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px;margin-top:12px;box-shadow:var(--shadow)}
.card.best{border:2px solid var(--acc)}
.ribbon{position:absolute;top:-12px;right:16px;background:var(--acc);color:#fff;font-size:13px;font-weight:700;padding:2px 12px;border-radius:999px}
.row{display:flex;gap:10px;justify-content:space-between;align-items:flex-start;flex-wrap:wrap}
.store{font-weight:700;direction:ltr}.title{color:var(--mute);font-size:14px;margin:2px 0 10px;line-height:1.5}
.badge{font-size:13px;font-weight:600;padding:2px 10px;border-radius:999px}
.badge.ok,.chip.ok{background:var(--accbg);color:var(--acc2)}.badge.warn,.chip.warn{background:var(--warnbg);color:var(--warn)}
.chip.bad{background:var(--badbg);color:var(--bad)}
.big{font-size:34px;font-weight:800;line-height:1.1;letter-spacing:-.5px}.big small{font-size:16px;font-weight:600;color:var(--mute)}
.sub{font-size:13px;color:var(--mute);margin-top:4px}.sub.tf{color:var(--acc2)}
.save{font-weight:800;padding:8px 14px;border-radius:12px;font-size:15px}.save span{font-weight:500;font-size:13px}
.save.maybe{background:var(--warnbg);color:var(--warn)}.save.good{background:var(--accbg);color:var(--acc2)}.save.bad{background:var(--badbg);color:var(--bad)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}.chip{font-size:12.5px;padding:2px 10px;border-radius:999px;background:var(--bg);color:var(--mute)}
.act{align-items:center}.btn{display:inline-block;background:var(--ink);color:var(--bg);text-decoration:none;font-weight:700;
padding:10px 18px;border-radius:12px;font-size:15px}
.card details{font-size:14px;color:var(--mute)}.card details summary{cursor:pointer}
.card table{margin-top:6px;border-collapse:collapse}.card td{padding:2px 0 2px 18px}
.empty{text-align:center;background:var(--card);border:1px dashed var(--line);border-radius:18px;padding:26px 18px;margin-top:18px}
.emoji{font-size:34px}.empty h3{margin:6px 0}.empty p{color:var(--mute);margin:6px 0}
.others{margin-top:22px}.others>summary{cursor:pointer;color:var(--warn);font-weight:600}
.note{font-size:13px;color:var(--mute);margin-top:22px}
.trail{margin-top:10px;font-size:13px;color:var(--mute)}.trail summary{cursor:pointer}
.trail ul{direction:ltr;text-align:left;padding-left:18px;line-height:1.6}
</style></head><body><div class="wrap">
<header><div class="logo">🛍️</div><h1>صائد الأسعار</h1><p>الصق رابط المنتج، وأدور لك أرخص سعر جديد من متاجر موثوقة حول العالم</p></header>
<form id="f" class="panel" autocomplete="off">
  <label class="f" for="q">رابط المنتج أو اسمه</label>
  <input type="text" id="q" name="q" required placeholder="الصق الرابط، أو اكتب: Bottega Veneta Parachute small shoulder bag">
  <p class="hint">لو كتبت الاسم، اكتب البراند والموديل بالضبط عشان تطلع النتائج دقيقة.</p>
  <div class="grid"><div><label class="f" for="ref">سعره عندنا بالريال (اختياري)</label>
  <input type="text" id="ref" name="ref" inputmode="numeric" placeholder="مثال: 20000"></div></div>
  <details class="adv"><summary>خيارات متقدمة</summary>
    <label><input type="checkbox" name="tf"> افترض إن المتجر الأجنبي يخصم ضريبة بلده للتصدير (Tax Free)</label>
    <label><input type="checkbox" name="br"> استخدم متصفح كامل للمواقع اللي ترفض الأداة (أبطأ)</label></details>
  <button class="go" id="go">ابحث لي عن أرخص سعر</button>
</form>
<div id="prog" class="panel"><div id="msg">أبدأ البحث…</div><div class="bar"><i></i></div>
<div id="time"></div><p class="hint">البحث ياخذ من دقيقتين إلى خمس. اترك الصفحة مفتوحة.</p></div>
<div id="res"></div></div>
<script>
const $=s=>document.querySelector(s);let t0=0,timer=null;
function friendly(l){if(!l)return"أبدأ البحث…";
 let m=l.match(/^search \[(.+?)\]/);if(m)return"أبحث في: "+m[1];
 if(/candidate pages/.test(l))return"أفحص الصفحات وحدة وحدة…";
 if(/browser/.test(l))return"أفتح المتصفح للصفحات الصعبة…";
 if(/reference price/.test(l))return"أحوّل الأسعار للريال…";
 if(/source page/.test(l))return"أقرأ صفحة المنتج…";
 if(/usable offer/.test(l))return"أرتب النتائج…";return"أبحث…"}
$("#f").addEventListener("submit",async e=>{e.preventDefault();
 const fd=new URLSearchParams(new FormData(e.target));$("#go").disabled=true;$("#res").innerHTML="";
 $("#prog").style.display="block";$("#prog").scrollIntoView({behavior:"smooth"});t0=Date.now();
 timer=setInterval(()=>{const s=Math.round((Date.now()-t0)/1000);$("#time").textContent="مرّ "+Math.floor(s/60)+":"+String(s%60).padStart(2,"0")},500);
 try{const {id}=await (await fetch("/start",{method:"POST",body:fd})).json();
  for(;;){await new Promise(r=>setTimeout(r,1500));const j=await (await fetch("/job/"+id)).json();
   $("#msg").textContent=friendly(j.last);
   if(j.done){$("#res").innerHTML=j.html;break}}
 }catch(err){$("#res").innerHTML='<div class="empty"><div class="emoji">⚠️</div><h3>صار خطأ</h3><p>'+err+'</p></div>'}
 clearInterval(timer);$("#prog").style.display="none";$("#go").disabled=false;
 $("#res").scrollIntoView({behavior:"smooth"})});
</script></body></html>"""


def _work(job, q, ref, tf, br):
    try:
        res = pipeline.run(q, Config(tax_free=tf), progress=lambda m: None, ref_sar=ref,
                           browser=br, trail=job["trail"])
        job["html"] = report.render_html(res)
    except Exception as e:  # never leave the page hanging
        job["html"] = ('<div class="empty"><div class="emoji">⚠️</div><h3>صار خطأ أثناء البحث</h3>'
                       f"<p>{type(e).__name__}: {str(e)[:200]}</p></div>")
    job["done"] = True


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="text/html; charset=utf-8", code=200):
        b = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/job/"):
            job = JOBS.get(self.path[5:])
            if not job:
                return self._send("{}", "application/json", 404)
            t = job["trail"]
            return self._send(json.dumps({"done": job["done"], "last": t[-1] if t else "",
                                          "html": job["html"] if job["done"] else ""}),
                              "application/json")
        self._send(PAGE)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(n).decode("utf-8"))
        q = form.get("q", [""])[0].strip()
        raw = form.get("ref", [""])[0].strip().replace(",", "")
        ref = float(raw) if raw.replace(".", "", 1).isdigit() else None
        jid = uuid.uuid4().hex[:10]
        JOBS[jid] = {"trail": [], "done": False, "html": "", "t": time.time()}
        for k in [k for k, v in JOBS.items() if time.time() - v["t"] > 3600]:
            JOBS.pop(k, None)
        threading.Thread(target=_work, args=(JOBS[jid], q, ref, "tf" in form, "br" in form),
                         daemon=True).start()
        self._send(json.dumps({"id": jid}), "application/json")


def main():
    port = int(os.environ.get("PORT", 8000))
    srv = ThreadingHTTPServer(("0.0.0.0", port), H)
    url = f"http://localhost:{port}"
    print(f"\n✅ صائد الأسعار شغّال: {url}\n   لإيقافه اضغط Control + C\n")
    if not os.environ.get("PH_NO_OPEN"):
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nتم الإيقاف.")


if __name__ == "__main__":
    main()
