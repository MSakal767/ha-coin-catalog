"""Package barcodes (UPC and EAN): checking them, remembering what they hold,
and guessing details from a product title.

Kept free of Home Assistant imports so it can be tested on its own.
"""

from __future__ import annotations

import re
from typing import Any

from .models import FIELDS, ITEM_TYPES

# Company prefixes seen on the United States Mint's own packaging.
MINT_PREFIXES = ("704785", "704786")

# Details that describe the product itself, so a second copy of the same
# package can start from them. Price, dates, grade, photos and the like
# belong to one copy and are never copied.
TEMPLATE_GROUPS = {"identity", "mintset", "catalog", "physical", "design"}
TEMPLATE_SKIP = {"order_number", "packaging_condition", "measured_weight_g", "pcgs_link"}
TEMPLATE_KEYS = [
    f["key"] for f in FIELDS
    if f["group"] in TEMPLATE_GROUPS and f["key"] not in TEMPLATE_SKIP and not f.get("readonly")
]


def _check_ok(digits: str) -> bool:
    """GS1 check digit (UPC-A, EAN-13, EAN-8, GTIN-14)."""
    body, check = digits[:-1], int(digits[-1])
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def upce_to_upca(code: str) -> str | None:
    """Expand an 8-digit UPC-E code to its 12-digit UPC-A form."""
    if len(code) != 8 or not code.isdigit() or code[0] not in "01":
        return None
    sys, d, check = code[0], code[1:7], code[7]
    last = d[5]
    if last in "012":
        body = d[0:2] + last + "0000" + d[2:5]
    elif last == "3":
        body = d[0:3] + "00000" + d[3:5]
    elif last == "4":
        body = d[0:4] + "00000" + d[4]
    else:
        body = d[0:5] + "0000" + last
    upca = sys + body + check
    return upca if _check_ok(upca) else None


def normalize_gtin(text: Any, upc_e: bool = False) -> str | None:
    """A product barcode in its usual printed form, or None if it isn't one.

    UPC-A comes back as 12 digits (an EAN-13 that starts with 0 is the same
    code), EAN-13 as 13 and EAN-8 as 8. A UPC-E code (8 digits) is expanded
    to UPC-A when the scanner says it was UPC-E, or when it isn't a valid EAN-8.
    """
    digits = re.sub(r"\D", "", str(text or ""))
    if len(digits) == 8:
        if upc_e or not _check_ok(digits):
            return upce_to_upca(digits)
        return digits
    if len(digits) == 14 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 13 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) in (12, 13) and _check_ok(digits):
        return digits
    return None


def gtin_key(code: str) -> str:
    """One spelling per barcode, for matching."""
    return code.zfill(14)


def is_mint_code(code: str) -> bool:
    return len(code) == 12 and code.startswith(MINT_PREFIXES)


def package_template(coin: dict[str, Any]) -> dict[str, Any]:
    return {k: coin[k] for k in TEMPLATE_KEYS if k in coin and coin[k] not in (None, "", [])}


# Order matters: the first match wins.
_SET_TYPES: list[tuple[str, str]] = [
    (r"limited edition silver proof", "Limited Edition Silver Proof Set"),
    (r"prestige", "Prestige Proof Set"),
    (r"silver proof set", "Silver Proof Set"),
    (r"clad proof set", "Clad Proof Set"),
    (r"special mint set|\bsms\b", "Special Mint Set"),
    (r"proof set", "Proof Set"),
    (r"uncirculated (coin |mint )?set|\bmint set\b", "Uncirculated Mint Set"),
    (r"souvenir set", "Souvenir Set"),
    (r"coin (and|&) currency", "Coin and Currency Set"),
    (r"commemorative.*\bsets?\b", "Commemorative Set"),
    (r"eagle.*\bsets?\b|\bsets?\b.*eagle", "American Eagle Set"),
    (r"\bsets?\b", "Other set"),
]

_COIN_KINDS: list[tuple[str, dict[str, Any]]] = [
    (r"silver eagle|american eagle.*silver|silver.*american eagle", {"denomination": "Silver eagle", "composition": "Silver"}),
    (r"gold eagle|american eagle.*gold|gold.*american eagle", {"denomination": "Gold eagle", "composition": "Gold"}),
    (r"morgan", {"denomination": "Dollar", "series": "Morgan dollar"}),
    (r"peace dollar", {"denomination": "Dollar", "series": "Peace dollar"}),
    (r"half dollar", {"denomination": "Half dollar"}),
    (r"\bquarter", {"denomination": "Quarter"}),
]

_YEAR = re.compile(r"(?<!\d)(1[7-9]\d\d|20\d\d)(?:-?([pdswo]|cc)\b)?(?!\d)", re.IGNORECASE)
_NO_COIN = re.compile(r"no coins?\b|box(es)? only|empty box|supplies", re.IGNORECASE)


def guess_from_title(title: str | None, brand: str | None = None, code: str | None = None) -> dict[str, Any]:
    """Catalog fields a product title points to. Only what the words say."""
    text = re.sub(r"\s+", " ", str(title or "")).strip()
    low = text.lower()
    out: dict[str, Any] = {}
    if not text:
        return out
    item_type = "Coin"
    if not _NO_COIN.search(low):
        for pattern, kind in _SET_TYPES:
            if re.search(pattern, low):
                item_type = kind
                break
    if item_type not in ITEM_TYPES:
        item_type = "Other set"
    out["item_type"] = item_type
    year_match = _YEAR.search(text)
    year = int(year_match.group(1)) if year_match else None
    if year:
        out["year"] = year
    mint = (code and is_mint_code(code)) or re.search(r"\b(u\.?\s?s\.?|united states) mint\b", low) \
        or "mint" in str(brand or "").lower()
    if item_type == "Coin":
        out["title"] = text[:120]
        for pattern, fields in _COIN_KINDS:
            if re.search(pattern, low):
                out.update(fields)
                break
        if year_match and year_match.group(2):
            out["mint_mark"] = year_match.group(2).upper()
        for pattern, strike in (("reverse proof", "Reverse proof"), ("enhanced", "Enhanced"),
                                ("burnished", "Burnished"), ("proof", "Proof")):
            if pattern in low:
                out["strike_type"] = strike
                break
    else:
        out["title"] = f"{year} {item_type}" if year else text[:120]
        out["original_packaging"] = True
        if mint:
            out["issuer"] = "United States Mint"
    if mint:
        out["country"] = "United States"
    return out
