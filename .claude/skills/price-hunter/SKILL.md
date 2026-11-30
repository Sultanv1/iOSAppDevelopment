---
name: price-hunter
description: Find the cheapest NEW, authentic price worldwide for a branded product (bags, watches, shoes) and show what it costs landed in Saudi Arabia in SAR. Use when the user sends a product link or name and wants the best price, a price comparison across countries or boutiques, or asks whether buying abroad beats the Saudi price.
---

# Price hunter (Saudi buyer, SAR)

Goal: the user is a personal shopper. Given a product link or name, find where the SAME new item is cheapest
worldwide, convert to SAR, add import costs, and rank. Answer in Arabic (Gulf dialect), lead with the verdict.

## Steps
1. **Identify the exact item**: brand, model, size, colour, material, SKU/style code. Open the given link
   (use the `web-fetch` agent if you have no fetch tool). Different size/colour/tote-vs-shoulder = different product.
2. **Get the Saudi reference price** (ask only if the user did not give it and the link is not a Saudi shop).
3. **Search broadly with WebSearch** (standard mode first, then extended if thin). Query the exact name + SKU, and
   per retailer: Net-a-Porter, Mytheresa, Farfetch, SSENSE, LuisaViaRoma, Harrods, Selfridges, Harvey Nichols,
   Saks, Neiman Marcus, Nordstrom, Cettire, Italist, Giglio, Antonioli, Level Shoes, Ounass, 24S, the brand's own
   regional sites (US/UK/IT/FR/AE/JP). Also look for end-of-season SALE prices and outlet boutiques.
4. **Verify each candidate page** (fetch it). Tools, in order: the TinyFish `fetch_content` connector if connected
   (real browser, about $0.001 per URL, 10 URLs per call; tested 2026-11-30: worked on Selfridges, returned
   `bot_blocked` on Net-a-Porter and Harrods), then the `web-fetch` agent. If every fetch is blocked, say the price is
   an unverified search snippet. Never rank from snippets alone: a Selfridges listing looked cheapest ($3,805) but its
   page said out of stock and not deliverable internationally. Check: in stock, NEW (not pre-owned), same variant, price + currency, and
   whether the shown price includes VAT and whether the shop ships to Saudi (and duties are prepaid/DDP or not).
5. **Compute landed cost** with `python -m pricehunter.calc <price> <CUR> --region <EU|UK|US|AE|TR|JP|ASIA|CH|SA>
   --ref-sar <saudi price> [--rate <SAR per unit>]` (run from `price-hunter/`). It prints the conservative figure
   (store price keeps its VAT) and the Tax-Free figure (store deducts local VAT on export). Shipping/duty/VAT inputs
   are estimates (`pricehunter/landed.py`: duty 5%, VAT 15%, shipping by region); say so.
6. **Report**: ranked table (cheapest landed first): store, price in local currency, SAR, landed (both scenarios),
   difference vs Saudi price, link. Then the verdict: is buying abroad worth it, by how much, and the biggest
   uncertainty. Always list sources as links.

## Rules
- Never invent a price. A price from a search snippet is "unverified" until the page is opened. Mark inference vs fact.
- Reject resale/pre-owned marketplaces, aggregators as sellers, and sellers whose authenticity you cannot judge;
  flag unknown shops instead of ranking them first.
- A price far below the rest is a warning sign (different item, stale price, scam), not a win.
- Say plainly when the Saudi price is already the best deal. Luxury list prices are close worldwide; real savings
  come from Tax Free, seasonal sales, and boutique resellers.
- Check return policy, customs risk for the declared value, and that the user pays the forwarder if the shop will
  not ship to Saudi.
