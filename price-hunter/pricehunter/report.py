TRUST_AR = {"official": "موقع البراند الرسمي", "retailer": "متجر معروف", "unverified": "غير موثّق ⚠️"}


def render(res):
    p = res.product
    L = []
    L.append(f"# نتيجة البحث: {p.brand} {p.name}".strip())
    if p.price and p.currency:
        ref = f" ≈ **{res.reference_sar:,.0f} ريال**" if res.reference_sar else ""
        L.append(f"\nالسعر المرجعي (الرابط الأصلي): {p.price:,.0f} {p.currency}{ref}")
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
