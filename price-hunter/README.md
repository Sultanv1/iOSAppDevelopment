# صائد الأسعار (Price Hunter)

ترسل رابط منتج (أو اسمه/موديله) ← يبحث في عدة دول ← يحوّل كل الأسعار للريال ← يرتب الأرخص بعد الشحن والجمارك ← يعطيك تقرير ورحلة البحث.

كل شيء مجاني وبدون مفاتيح: `ddgs` (بحث DuckDuckGo) + `requests` + `beautifulsoup4` + أسعار الصرف من frankfurter.dev و open.er-api.com.

## التشغيل (أسهل طريقة بدون جهاز: GitHub Codespaces المجاني)
    pip install -r requirements.txt
    python -m pricehunter "https://رابط-المنتج"            # سطر أوامر
    python -m pricehunter "Gucci GG Marmont Mini" --tax-free --out report.md
    python -m pricehunter.web                              # واجهة ويب على المنفذ 8000

## الاختبار
    python -m pytest -q

## كيف يشتغل
1. يقرأ الرابط (JSON-LD/schema.org) ويستخرج البراند والموديل وSKU/GTIN والسعر.
2. يبحث بـ12 منطقة (أمريكا، بريطانيا، ألمانيا، فرنسا، إيطاليا، إسبانيا، العرب، اليابان، هونغ كونغ، تركيا، سويسرا، عالمي) ويستبعد مواقع المستعمل والأسواق (eBay، Vestiaire...).
3. يفتح كل نتيجة ويقرأ السعر والحالة (جديد/مستعمل) والتوفر، ويتأكد أنه نفس المنتج (SKU/GTIN أو تطابق الاسم).
4. يحوّل للريال ويحسب الواصل لك: سعر + شحن + جمارك 5% + ضريبة 15% (كلها تقديرية في `pricehunter/landed.py`).

## حدود لازم تعرفها
- مواقع كثيرة (خصوصًا البراندات الفاخرة) تحظر الأدوات أو تعرض السعر بجافاسكربت؛ تظهر في «رحلة البحث» كـ blocked/no price.
- بحث DuckDuckGo المجاني قد يتأخر أو يحدّ الطلبات؛ الدقة أقل من خدمات مدفوعة.
- الأداة لا تضمن أصالة البائع؛ العلامة «غير موثّق» تعني تحقق بنفسك.
- بعض المتاجر تخصم ضريبة بلدها للتصدير (Tax Free) وبعضها لا؛ استخدم `--tax-free` للتقدير المتفائل.

## وضع المتصفح الكامل (للمواقع المحظورة أو اللي تعرض السعر بجافاسكربت)
    pip install playwright && playwright install chromium
    python -m pricehunter "Bottega Veneta Parachute small Intrecciato leather shoulder bag" --browser --ref-sar 20000
في الواجهة: فعّل خيار «متصفح كامل». أبطأ، ولا يضمن تجاوز كل أنظمة الحماية.
