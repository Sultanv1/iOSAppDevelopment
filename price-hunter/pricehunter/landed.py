"""Landed-cost estimate for importing into Saudi Arabia. ALL numbers are editable estimates."""
from dataclasses import dataclass, field
from typing import Optional

TLD_REGION = {
    "uk": "UK", "de": "EU", "fr": "EU", "it": "EU", "es": "EU", "nl": "EU", "be": "EU",
    "at": "EU", "ie": "EU", "pt": "EU", "se": "EU", "dk": "EU", "fi": "EU", "pl": "EU",
    "ae": "AE", "sa": "SA", "tr": "TR", "jp": "JP", "kr": "ASIA", "hk": "ASIA",
    "sg": "ASIA", "cn": "ASIA", "us": "US", "ca": "US", "au": "ASIA", "ch": "CH",
}
CUR_REGION = {"EUR": "EU", "GBP": "UK", "USD": "US", "AED": "AE", "SAR": "SA", "TRY": "TR",
              "JPY": "JP", "KRW": "ASIA", "HKD": "ASIA", "SGD": "ASIA", "CHF": "CH",
              "CAD": "US", "AUD": "ASIA"}


@dataclass
class Config:
    duty: float = 0.05          # Saudi customs duty on CIF (typical 5%; verify for your item)
    vat_sa: float = 0.15        # Saudi VAT on (CIF + duty)
    # forwarder/shipping estimate to Saudi, SAR per bag-sized parcel
    shipping: dict = field(default_factory=lambda: {
        "EU": 150, "UK": 150, "US": 180, "AE": 60, "TR": 140, "JP": 170, "ASIA": 170,
        "CH": 150, "OTHER": 180})
    # VAT included in foreign shelf price, refundable on export at many stores ("tax free")
    foreign_vat: dict = field(default_factory=lambda: {
        "EU": 0.20, "UK": 0.20, "AE": 0.05, "TR": 0.20, "JP": 0.10, "CH": 0.081})
    tax_free: bool = False      # assume the store deducts its local VAT for export
    ship_override: Optional[float] = None   # your real forwarder cost (SAR), replaces the regional guess
    fee: float = 0.0            # your commission, % on top of the landed cost (client price)


def region_of(domain, currency):
    tld = domain.rsplit(".", 1)[-1].lower()
    return TLD_REGION.get(tld) or CUR_REGION.get((currency or "").upper(), "OTHER")


def landed_cost(price_sar, region, cfg=None):
    """Return (landed_sar, breakdown). Domestic (SA) listings pay no import cost."""
    cfg = cfg or Config()
    if region == "SA":
        return price_sar, {"item": price_sar, "shipping": 0, "duty": 0, "vat": 0}
    item = price_sar
    if cfg.tax_free:
        item = price_sar / (1 + cfg.foreign_vat.get(region, 0.0))
    ship = cfg.ship_override if cfg.ship_override is not None else cfg.shipping.get(region, cfg.shipping["OTHER"])
    cif = item + ship
    duty = cif * cfg.duty
    vat = (cif + duty) * cfg.vat_sa
    total = cif + duty + vat
    return total, {"item": round(item, 2), "shipping": ship, "duty": round(duty, 2),
                   "vat": round(vat, 2)}
