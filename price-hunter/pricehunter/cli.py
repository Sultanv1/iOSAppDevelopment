import argparse
import sys

from . import pipeline, report
from .landed import Config


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pricehunter",
                                 description="Find the cheapest NEW offer worldwide, landed in Saudi Arabia (SAR).")
    ap.add_argument("target", help="product URL, or product name/model text")
    ap.add_argument("--tax-free", action="store_true",
                    help="assume foreign stores deduct their local VAT on export")
    ap.add_argument("--out", help="save the markdown report to this file")
    a = ap.parse_args(argv)
    res = pipeline.run(a.target, Config(tax_free=a.tax_free),
                       progress=lambda m: print("·", m, file=sys.stderr))
    md = report.render(res)
    if a.out:
        open(a.out, "w", encoding="utf-8").write(md)
    print(md)


if __name__ == "__main__":
    main()
