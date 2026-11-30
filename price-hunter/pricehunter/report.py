import html as _h

TRUST_AR = {"official": "موقع البراند الرسمي", "retailer": "متجر معروف", "unverified": "غير موثّق ⚠️"}
TRUST_UI = {"official": ("موقع البراند الرسمي", "ok"), "retailer": ("متجر معروف", "ok"),
            "unverified": ("غير موثّق", "warn")}


# ---------- markdown (command line) ----------
def render(res):
    p = res.product
    L = []
    L.append(f"# نتيجة البحث: {p.brand} {p.name}".strip())
    if p.price and p.currency:
        ref = f" ≈ **{res.reference_sar:,.0f} ريال**" if res.reference_sar else ""
        L.append(f"\nالسعر المرجعي (الرابط الأصلي): {p.price:,.0f} {p.currency}{ref}")
    elif res.reference_sar:
        L.append(f"\nالسعر المرجعي: **{res.reference_sar:,.0f} ريال**")
    if p.sku or p.gtin:
        L.append(f"المعرّف: SKU `{p.sku or '-'}` / GTIN `{p.gtin or '-'}`")
    L.append("")
    if not res.listings:
        L.append("**ما لقيت عروض صالحة.** شوف «رحلة البحث» تحت لمعرفة السبب "
                 "(مواقع تحظر الأدوات، أو ما فيها سعر مقروء).")
    else:
        L.append("## المقارنة (الأرخص بعد الشحن والجمارك أولاً)\n")
        L.append("| # | المتجر | سعره بالريال | الواصل لك (تقدير) | الفرق عن المرجع | الثقة | ملاحظات |")
        L.append("|---|---|---|---|---|---|---|")
        for i, x in enumerate(res.listings, 1):
            diff = ""
            if res.reference_sar:
                d = (x.landed_sar - res.reference_sar) / res.reference_sar * 100
                diff = f"{d:+.0f}%"
            L.append(f"| {i} | [{x.domain}]({x.url}) | {x.price:,.0f} {x.currency} = {x.price_sar:,.0f} "
                     f"| **{x.landed_sar:,.0f}** | {diff} | {TRUST_AR[x.trust]} | {'؛ '.join(x.notes)} |")
        b = res.listings[0]
        L.append(f"\n### أفضل عرض: {b.domain}")
        L.append(f"- الرابط: {b.url}")
        bd = b.breakdown
        L.append(f"- السعر {bd.get('item', 0):,.0f} + شحن {bd.get('shipping', 0):,.0f} + جمارك "
                 f"{bd.get('duty', 0):,.0f} + ضريبة {bd.get('vat', 0):,.0f} = **{b.landed_sar:,.0f} ريال**")
    L.append("\n> أرقام الشحن والجمارك والضريبة **تقديرية** (قابلة للتعديل في `landed.py`). "
             "تأكد من الأصالة والمقاس واللون وسياسة الإرجاع قبل الدفع.")
    L.append("\n## رحلة البحث\n")
    L += [f"- {t}" for t in res.trail]
    return "\n".join(L) + "\n"


# ---------- HTML cards (web page) ----------
def _n(x):
    return f"{x:,.0f}"


def _e(x):
    return _h.escape(str(x), quote=True)


def _saving(x, ref, strict=False):
    if not ref:
        return ""
    d = ref - x.landed_sar
    pct = abs(d) / ref * 100
    if strict and x.match != "id":
        word = "توفّر" if d > 0 else "أغلى بـ"
        return (f'<div class="save maybe">لو كان نفس الموديل: {word} {_n(abs(d))} ريال '
                f'<span>({pct:.0f}%)</span></div>')
    if d > 0:
        return f'<div class="save good">توفّر {_n(d)} ريال <span>({pct:.0f}% أرخص)</span></div>'
    return f'<div class="save bad">أغلى بـ {_n(-d)} ريال <span>({pct:.0f}%)</span></div>'


NOTE_AR = {
    "reference code": "رقم الموديل ما ظهر في الصفحة، تأكد أنه نفس المنتج بالضبط",
    "price read from": "السعر مقروء من نص الصفحة، تأكد منه عند الدفع",
    "price excludes local sales tax": "السعر لا يشمل ضريبة المبيعات المحلية (تُضاف عند الدفع وقد تلغي التوفير)",
    "same shop, another region": "نفس المتجر لمنطقة ثانية: غالبًا يشحن لمنطقته فقط، والضمان قد يختلف",
}


def _chips(x, strict=False):
    c = []
    c.append('<span class="chip ok">جديد ✓</span>' if x.condition == "new"
             else '<span class="chip warn">الحالة غير مذكورة، تأكد أنه جديد</span>')
    if x.in_stock is True:
        c.append('<span class="chip ok">متوفر ✓</span>')
    elif x.in_stock is None:
        c.append('<span class="chip">التوفر غير مذكور</span>')
    if x.match == "id":
        c.append('<span class="chip ok">نفس المنتج (رقم مطابق)</span>')
    elif not strict:
        c.append('<span class="chip warn">تطابق بالاسم، تحقق من المقاس واللون</span>')
    for n in x.notes:
        if n.startswith("⚠️"):
            c.append(f'<span class="chip bad">{_e(n)}</span>')
        for k, ar in NOTE_AR.items():
            if n.startswith(k):
                c.append(f'<span class="chip warn">{ar}</span>')
    return "".join(c)


def _card(x, res, best=False, strict=False):
    label, kind = TRUST_UI[x.trust]
    bd = x.breakdown or {}
    rows = [("سعر المنتج", bd.get("item", x.price_sar)), ("الشحن (تقدير)", bd.get("shipping", 0)),
            ("الجمارك (تقدير)", bd.get("duty", 0)), ("الضريبة (تقدير)", bd.get("vat", 0))]
    tf = ""
    if x.landed_tf_sar and x.landed_tf_sar < x.landed_sar - 1:
        extra = ""
        if res.reference_sar and x.landed_tf_sar < res.reference_sar:
            extra = f" · توفّر {_n(res.reference_sar - x.landed_tf_sar)} ريال"
        tf = (f'<div class="sub tf">لو المتجر يخصم ضريبة بلده (Tax Free): <b>{_n(x.landed_tf_sar)} ريال</b>{extra}'
              " · تأكد من الشرط عند الدفع</div>")
    cl = ""
    if x.client_sar:
        cl = f'<div class="sub client">سعر العميل (مع عمولتك): <b>{_n(x.client_sar)} ريال</b></div>'
    det = "".join(f"<tr><td>{a}</td><td>{_n(b)} ريال</td></tr>" for a, b in rows)
    return f"""<article class="card{' best' if best else ''}">
  {'<div class="ribbon">الأفضل سعرًا</div>' if best else ''}
  <div class="row top"><div class="store">{_e(x.domain)}</div><span class="badge {kind}">{label}</span></div>
  <div class="title">{_e(x.title)}</div>
  <div class="row price"><div><div class="big">{_n(x.landed_sar)} <small>ريال</small></div>
  <div class="sub">الواصل لك بعد الشحن والجمارك والضريبة (تقدير)</div>
  {tf}{cl}<div class="sub">سعر المتجر: <bdi>{_n(x.price)} {_e(x.currency)}</bdi> ≈ <bdi>{_n(x.price_sar)}</bdi> ريال</div></div>
  {_saving(x, res.reference_sar, strict)}</div>
  <div class="chips">{_chips(x, strict)}</div>
  <div class="row act"><a class="btn" href="{_e(x.url)}" target="_blank" rel="noopener">افتح صفحة المنتج ↗</a>
  <details><summary>كيف حُسب السعر؟</summary><table>{det}</table></details></div>
</article>"""


def split(res):
    """(good, abroad, other, strict).
    good   = trusted, exact-model offers you can order for a Saudi address;
    abroad = the same shop's page for another country (ships only there: needs a forwarder);
    other  = unverified sellers or unconfirmed model."""
    strict = bool((res.stats or {}).get("has_code"))
    exact = [x for x in res.listings if x.trust != "unverified" and (x.match == "id" or not strict)]
    abroad = [x for x in exact if x.region.endswith("*")]
    good = [x for x in exact if not x.region.endswith("*")]
    other = [x for x in res.listings if x not in exact]
    return good, abroad, other, strict


def best_of(res):
    good, _abroad, _other, _ = split(res)
    return good[0] if good else None


def whatsapp_text(res):
    """Ready-to-send Arabic summary for the client."""
    p = res.product
    b = best_of(res)
    name = f"{p.brand} {p.name}".strip()
    L = [f"🛍️ {name}"]
    if not b:
        _g, abroad, _o, _s = split(res)
        if abroad:
            a = abroad[0]
            L.append("ما في عرض مباشر يشحن لعنوان سعودي.")
            L.append(f"أرخص سعر من موقع البراند الرسمي في دولة ثانية: {a.domain}، الواصل تقديريًا "
                     f"{_n(a.landed_sar)} ريال، ويحتاج شركة شحن وسيطة.")
            L.append(f"🔗 {a.url}")
        else:
            L.append("ما لقيت عرض موثوق ومطابق أرخص من السعر المحلي حتى الحين." if res.reference_sar
                     else "ما لقيت عرض موثوق ومطابق حتى الحين.")
        return "\n".join(L)
    L.append(f"✅ أفضل عرض: {b.domain} ({TRUST_UI[b.trust][0]})")
    L.append(f"💰 السعر الواصل لك: {_n(b.landed_sar)} ريال (شامل الشحن والجمارك والضريبة، تقدير)")
    if res.reference_sar:
        d = res.reference_sar - b.landed_sar
        L.append(f"📉 توفير {_n(d)} ريال عن السعر المحلي ({_n(res.reference_sar)})" if d > 0
                 else f"⚠️ أغلى بـ {_n(-d)} ريال من السعر المحلي ({_n(res.reference_sar)})")
    if b.client_sar:
        L.append(f"🧾 سعرك مع الخدمة: {_n(b.client_sar)} ريال")
    L.append(f"🔗 {b.url}")
    L.append("ℹ️ الأسعار تقديرية وتتغير، وتأكد من المقاس واللون وسياسة الإرجاع قبل الدفع.")
    return "\n".join(L)


def _change_banner(res, prev):
    b = best_of(res)
    if not prev or not prev.get("best") or not b:
        return ""
    d = b.landed_sar - prev["best"]
    if abs(d) < 1:
        return '<div class="chg same">نفس أفضل سعر آخر مرة بحثت فيها عن هذا المنتج.</div>'
    days = int((__import__("time").time() - prev.get("ts", 0)) / 86400)
    when = "اليوم" if days < 1 else f"قبل {days} يوم"
    word, cls = ("نزل", "down") if d < 0 else ("ارتفع", "up")
    return (f'<div class="chg {cls}">{when} كان أفضل سعر {_n(prev["best"])} ريال، والحين {_n(b.landed_sar)}: '
            f"<b>{word} {_n(abs(d))} ريال</b></div>")


def render_html(res, prev=None):
    p = res.product
    good, abroad, other, strict = split(res)
    s = res.stats or {}
    out = []
    head = _e(f"{p.brand} {p.name}".strip())
    ref = f'<span class="pill">سعره عندنا: <b>{_n(res.reference_sar)} ريال</b></span>' if res.reference_sar else \
        '<span class="pill muted">أضف سعره عندنا لأعرض لك كم توفّر</span>'
    out.append(f'<section class="summary"><h2>{head}</h2><div class="pills">{ref}'
               f'<span class="pill">فحصت <b>{s.get("checked", 0)}</b> صفحة</span>'
               f'<span class="pill">عروض موثوقة: <b>{len(good)}</b></span></div>'
               f"{_change_banner(res, prev)}</section>")
    if good:
        out.append('<h3 class="sec">من أماكن موثوقة</h3>')
        out += [_card(x, res, best=(i == 0), strict=strict) for i, x in enumerate(good)]
    elif not abroad:
        hint = ""
        if s.get("search_failed", 0) >= 3:
            hint = (f'<p>محرك البحث نفسه انحظر مؤقتًا ({s["search_failed"]} عملية بحث فشلت). غالبًا بسبب كثرة '
                    "المحاولات المتتالية. انتظر 10 دقائق وجرّب مرة وحدة بس.</p>")
        elif (s.get("blocked") or s.get("nojs")) and s.get("browser_used"):
            hint = (f'<p>{s.get("blocked", 0)} صفحة رفضت الأداة و{s.get("nojs", 0)} صفحة ما قدرت أقرأ سعرها، '
                    "حتى بالمتصفح الكامل. هذي مواقع حمايتها قوية: افتح الصفحة بنفسك، أو أرسل الرابط لـ Claude في "
                    "المحادثة ويقرأه بـ TinyFish.</p>")
        elif s.get("blocked") or s.get("nojs"):
            hint = (f'<p>{s.get("blocked", 0)} صفحة رفضت الأداة و{s.get("nojs", 0)} صفحة تعرض السعر '
                    "بجافاسكربت. جرّب خيار «متصفح كامل» في الخيارات المتقدمة.</p>")
        out.append('<div class="empty"><div class="emoji">🔍</div><h3>ما لقيت عرض مطابق من مكان موثوق</h3>'
                   f"{hint}<p>جرّب تكتب اسم البراند مع الموديل بالضبط، أو الصق رابط المنتج من موقع البراند.</p></div>")
    if abroad:
        if not good:
            out.append('<div class="chg same">ما في عرض مباشر يشحن لعنوان سعودي. الأسعار تحت من مواقع البراند '
                       "الرسمية لدول ثانية، وتحتاج شركة شحن وسيطة بعنوان في تلك الدولة.</div>")
        out.append('<h3 class="sec">من موقع البراند الرسمي في دول ثانية · تحتاج شحن وسيط</h3>')
        out += [_card(x, res, strict=strict) for x in abroad]
    if other:
        out.append(f'<details class="others"><summary>عروض أخرى ({len(other)}) · غير موثّقة أو ما تأكدت أنها نفس الموديل، تحقق بنفسك</summary>'
                   + "".join(_card(x, res, strict=strict) for x in other) + "</details>")
    out.append(f'<button type="button" class="copy" data-text="{_e(whatsapp_text(res))}">📋 نسخ ملخص للواتساب</button>')
    out.append('<p class="note">الشحن والجمارك والضريبة أرقام تقديرية. تأكد من الأصالة والمقاس واللون '
               "وسياسة الإرجاع قبل الدفع.</p>")
    log = "".join(f"<li>{_e(t)}</li>" for t in res.trail)
    out.append(f'<details class="trail"><summary>رحلة البحث (كل خطوة سويتها)</summary><ul>{log}</ul></details>')
    return "\n".join(out)
