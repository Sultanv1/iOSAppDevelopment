from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Product:
    url: str = ""
    name: str = ""
    brand: str = ""
    sku: str = ""
    gtin: str = ""
    price: Optional[float] = None
    currency: str = ""
    image: str = ""


@dataclass
class Listing:
    url: str
    domain: str
    title: str = ""
    price: Optional[float] = None
    currency: str = ""
    condition: str = "unknown"      # new | unknown | used
    in_stock: Optional[bool] = None
    match: str = ""                 # id (sku/gtin found on page) | name
    score: float = 0.0
    region: str = ""
    trust: str = "unverified"       # official | retailer | unverified
    price_sar: Optional[float] = None
    landed_sar: Optional[float] = None
    client_sar: Optional[float] = None      # landed + your commission
    landed_tf_sar: Optional[float] = None   # if the store deducts its local VAT for export
    breakdown: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


@dataclass
class Result:
    product: Product
    listings: list
    trail: list
    reference_sar: Optional[float] = None
    stats: dict = field(default_factory=dict)
