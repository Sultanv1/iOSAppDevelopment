"""Landed cost of one price, in SAR.  python -m pricehunter.calc 4500 USD --region US
Use --rate when you are offline or want to fix the exchange rate yourself."""
import argparse

from . import fx
from .landed import Config, landed_cost


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pricehunter.calc")
    ap.add_argument("price", type=float)
    ap.add_argument("currency")
    ap.add_argument("--region", default="OTHER", help="EU UK US AE TR JP ASIA CH SA")
    ap.add_argument("--rate", type=float, help="SAR per 1 unit of the currency (skips the online lookup)")
    ap.add_argument("--ref-sar", type=float, help="Saudi price to compare against")
    a = ap.parse_args(argv)
    rate = a.rate or fx.rate_to_sar(a.currency)[0]
    sar = a.price * rate
    cfg = Config()
    base, bd = landed_cost(sar, a.region, cfg)
    tf, bd2 = landed_cost(sar, a.region, Config(tax_free=True))
    print(f"{a.price:,.0f} {a.currency} = {sar:,.0f} SAR (rate {rate:.4f})")
    print(f"Landed (store price includes its VAT): {base:,.0f} SAR  {bd}")
    if a.region in cfg.foreign_vat:
        print(f"Landed (store deducts its local VAT): {tf:,.0f} SAR  {bd2}")
    if a.ref_sar:
        print(f"vs Saudi {a.ref_sar:,.0f}: {a.ref_sar - base:+,.0f} / tax-free {a.ref_sar - tf:+,.0f} SAR in your favour")


if __name__ == "__main__":
    main()
