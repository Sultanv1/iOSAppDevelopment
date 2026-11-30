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
    det = "".join(f"<tr><td>{a}</td><td>{_n(b)} ريال</td></tr>" for a, b in rows)
    return f"""<article class="card{' best' if best else ''}">
  {'<div class="ribbon">الأفضل سعرًا</div>' if best else ''}
  <div class="row top"><div class="store">{_e(x.domain)}</div><span class="badge {kind}">{label}</span></div>
  <div class="title">{_e(x.title)}</div>
  <div class="row price"><div><div class="big">{_n(x.landed_sar)} <small>ريال</small></div>
  <div class="sub">الواصل لك بعد الشحن والجمارك والضريبة (تقدير)</div>
  {tf}<div class="sub">سعر المتجر: <bdi>{_n(x.price)} {_e(x.currency)}</bdi> ≈ <bdi>{_n(x.price_sar)}</bdi> ريال</div></div>
  {_saving(x, res.reference_sar, strict)}</div>
  <div class="chips">{_chips(x, strict)}</div>
  <div class="row act"><a class="btn" href="{_e(x.url)}" target="_blank" rel="noopener">افتح صفحة المنتج ↗</a>
  <details><summary>كيف حُسب السعر؟</summary><table>{det}</table></details></div>
</article>"""


def render_html(res):
    p = res.product
    s = res.stats or {}
    strict = s.get("has_code")      # with a model number, only an exact-code match counts as "the same item"
    good = [x for x in res.listings if x.trust != "unverified" and (x.match == "id" or not strict)]
    other = [x for x in res.listings if x not in good]
    out = []
    head = _e(f"{p.brand} {p.name}".strip())
    ref = f'<span class="pill">سعره عندنا: <b>{_n(res.reference_sar)} ريال</b></span>' if res.reference_sar else \
        '<span class="pill muted">أضف سعره عندنا لأعرض لك كم توفّر</span>'
    out.append(f'<section class="summary"><h2>{head}</h2><div class="pills">{ref}'
               f'<span class="pill">فحصت <b>{s.get("checked", 0)}</b> صفحة</span>'
               f'<span class="pill">عروض موثوقة: <b>{len(good)}</b></span></div></section>')
    if good:
        out.append('<h3 class="sec">من أماكن موثوقة</h3>')
        out += [_card(x, res, best=(i == 0), strict=strict) for i, x in enumerate(good)]
    else:
        hint = ""
        if s.get("search_failed", 0) >= 3:
            hint = (f'<p>محرك البحث نفسه انحظر مؤقتًا ({s["search_failed"]} عملية بحث فشلت). غالبًا بسبب كثرة '
                    "المحاولات المتتالية. انتظر 10 دقائق وجرّب مرة وحدة بس.</p>")
        elif s.get("blocked") or s.get("nojs"):
            hint = (f'<p>{s.get("blocked", 0)} صفحة رفضت الأداة و{s.get("nojs", 0)} صفحة تعرض السعر '
                    "بجافاسكربت. جرّب خيار «متصفح كامل» في الخيارات المتقدمة.</p>")
        out.append('<div class="empty"><div class="emoji">🔍</div><h3>ما لقيت عرض مطابق من مكان موثوق</h3>'
                   f"{hint}<p>جرّب تكتب اسم البراند مع الموديل بالضبط، أو الصق رابط المنتج من موقع البراند.</p></div>")
    if other:
        out.append(f'<details class="others"><summary>عروض أخرى ({len(other)}) · غير موثّقة أو ما تأكدت أنها نفس الموديل، تحقق بنفسك</summary>'
                   + "".join(_card(x, res, strict=strict) for x in other) + "</details>")
    out.append('<p class="note">الشحن والجمارك والضريبة أرقام تقديرية. تأكد من الأصالة والمقاس واللون '
               "وسياسة الإرجاع قبل الدفع.</p>")
    log = "".join(f"<li>{_e(t)}</li>" for t in res.trail)
    out.append(f'<details class="trail"><summary>رحلة البحث (كل خطوة سويتها)</summary><ul>{log}</ul></details>')
    return "\n".join(out)
