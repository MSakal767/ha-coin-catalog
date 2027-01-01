"""Coin fields, grades and value math for Coin Catalog.

The field list merges what common coin software tracks (OpenNumismat,
CoinManage, Coin Collector's Assistant, Numista collections and PCGS).
The panel draws its form from FIELDS, so a field added here shows up there.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .const import HELD_STATUSES, TROY_OUNCE_GRAMS

# A CoinFacts page on pcgs.com, the only kind of link the catalog stores.
PCGS_LINK_RE = re.compile(r"^https://(www\.)?pcgs\.com/[^\s\"'<>]*$", re.IGNORECASE)

GROUPS: list[tuple[str, str]] = [
    ("identity", "Identity"),
    ("mintset", "Mint set"),
    ("catalog", "Catalog numbers"),
    ("condition", "Grade and holder"),
    ("holding", "Where it stands"),
    ("value", "Value"),
    ("purchase", "Purchase"),
    ("physical", "Metal and size"),
    ("design", "Design"),
    ("sale", "Sale"),
    ("other", "Notes"),
]

US_DENOMINATIONS = [
    "Half cent", "Cent", "Two cents", "Three cents", "Half dime", "Nickel",
    "Dime", "Twenty cents", "Quarter", "Half dollar", "Dollar",
    "Gold dollar", "Quarter eagle ($2.50)", "Three dollars", "Half eagle ($5)",
    "Eagle ($10)", "Double eagle ($20)", "Silver eagle", "Gold eagle",
    "Commemorative", "Token", "Medal", "Other",
]

MINT_MARKS = ["P", "D", "S", "O", "CC", "W", "C", "D (Dahlonega)", "None"]

DESIGNATIONS = [
    "RD", "RB", "BN", "CAM", "DCAM", "PL", "DMPL", "FB", "FBL", "FS", "FH",
    "FT", "SMS", "First Strike", "Other",
]

SHELDON = [
    (1, "PO"), (2, "FR"), (3, "AG"), (4, "G"), (6, "G"), (8, "VG"),
    (10, "VG"), (12, "F"), (15, "F"), (20, "VF"), (25, "VF"), (30, "VF"),
    (35, "VF"), (40, "EF"), (45, "EF"), (50, "AU"), (53, "AU"), (55, "AU"),
    (58, "AU"),
] + [(n, "MS") for n in range(60, 71)]

GRADES = [{"value": n, "label": f"{p}-{n}"} for n, p in SHELDON]

ITEM_TYPES = [
    "Coin",
    "Uncirculated Mint Set",
    "Proof Set",
    "Silver Proof Set",
    "Limited Edition Silver Proof Set",
    "Clad Proof Set",
    "Prestige Proof Set",
    "Special Mint Set",
    "Souvenir Set",
    "Commemorative Set",
    "American Eagle Set",
    "Coin and Currency Set",
    "Other set",
]

STATUSES = [
    {"value": "owned", "label": "Owned"},
    {"value": "wanted", "label": "Want list"},
    {"value": "for_trade", "label": "For trade"},
    {"value": "duplicate", "label": "Duplicate"},
    {"value": "sold", "label": "Sold"},
]

COMPOSITIONS = [
    "Silver", "Gold", "Platinum", "Palladium", "Copper", "Bronze",
    "Copper-nickel", "Copper-nickel clad", "Nickel", "Steel", "Brass",
    "Manganese-brass", "Other",
]

PRECIOUS = {"silver": "silver", "gold": "gold", "platinum": "platinum"}

# Problems graders and collectors note on a coin (PCGS and NGC "details"
# reasons, plus common collector notes).
PROBLEMS = [
    "Cleaned", "Harshly cleaned", "Polished", "Whizzed", "Artificial toning",
    "Environmental damage", "Corrosion", "PVC residue", "Spots", "Scratched",
    "Rim damage", "Edge damage", "Bent", "Holed", "Plugged", "Repaired",
    "Tooled", "Altered surfaces", "Graffiti", "Questionable color",
]

TONING = [
    "None", "Light", "Moderate", "Heavy", "Rainbow", "Target", "Crescent",
    "Album", "Bag", "Mottled", "Rim", "Dark",
]

GRADING_SERVICES = ["PCGS", "NGC", "ANACS", "ICG", "CAC", "Other"]

SUBMISSION_STATUSES = [
    {"value": "preparing", "label": "Preparing"},
    {"value": "sent", "label": "Sent"},
    {"value": "received", "label": "Received by grader"},
    {"value": "grading", "label": "Being graded"},
    {"value": "shipped_back", "label": "Shipped back"},
    {"value": "returned", "label": "Back home"},
]
OPEN_SUBMISSION = {"preparing", "sent", "received", "grading", "shipped_back"}

SUBMISSION_REQUESTS = ["Grading", "Crossover", "Regrade", "Reholder", "Review", "Sticker (CAC)", "Other"]


def _f(key: str, label: str, group: str, ftype: str = "text", **extra: Any) -> dict:
    return {"key": key, "label": label, "group": group, "type": ftype, **extra}


FIELDS: list[dict[str, Any]] = [
    # Identity
    _f("item_type", "Item", "identity", "select", options=ITEM_TYPES, default="Coin"),
    _f("title", "Title", "identity", required=True, wide=True),
    _f("country", "Country", "identity", default="United States"),
    _f("denomination", "Denomination", "identity", "text", suggestions=US_DENOMINATIONS),
    _f("year", "Year", "identity", "int"),
    _f("mint_mark", "Mint mark", "identity", "text", suggestions=MINT_MARKS),
    _f("series", "Series / type", "identity"),
    _f("variety", "Variety", "identity"),
    _f("strike_type", "Strike", "identity", "select",
       options=["Business", "Proof", "Specimen", "Reverse proof", "Burnished", "Enhanced"]),
    _f("errors", "Errors", "identity"),
    _f("rarity", "Rarity", "identity"),
    _f("package_barcode", "Package barcode (UPC or EAN)", "identity"),
    # Mint set (packaged sets, kept as one item)
    _f("issuer", "Issued by", "mintset", default="United States Mint"),
    _f("original_packaging", "Original packaging", "mintset", "bool"),
    _f("certificate_kept", "Certificate of authenticity kept", "mintset", "bool"),
    _f("outer_box", "Outer mailing box kept", "mintset", "bool"),
    _f("packaging_condition", "Packaging condition", "mintset"),
    _f("mint_product_code", "Mint product code", "mintset"),
    _f("order_number", "Mint order number", "mintset"),
    _f("pieces_in_set", "Coins in set", "mintset", "int"),
    _f("contents", "Coins inside (one per line)", "mintset", "textarea", wide=True),
    # Catalog numbers
    _f("pcgs_number", "PCGS number", "catalog"),
    _f("pcgs_link", "PCGS CoinFacts page", "catalog", "link", readonly=True),
    _f("numista_id", "Numista N#", "catalog"),
    _f("km_number", "KM number", "catalog"),
    _f("redbook_number", "Red Book number", "catalog"),
    _f("other_catalog", "Other catalog number", "catalog"),
    # Condition
    _f("grade", "Grade", "condition", "grade"),
    _f("designation", "Designation", "condition", "text", suggestions=DESIGNATIONS),
    _f("slabbed", "In a grading holder", "condition", "bool"),
    _f("grading_service", "Grading service", "condition", "select",
       options=["PCGS", "NGC", "ANACS", "ICG", "CAC", "Self", "Other"]),
    _f("graded_by", "Graded by", "condition"),
    _f("cert_number", "Cert number", "condition"),
    _f("barcode", "Barcode", "condition"),
    _f("problems", "Problems", "condition", "multi", options=PROBLEMS, wide=True),
    _f("details_grade", "Details grade (grader noted a problem)", "condition", "bool"),
    _f("defects", "Problem notes", "condition"),
    _f("toning", "Toning", "condition", "select", options=TONING),
    _f("toning_notes", "Toning colors and notes", "condition"),
    _f("eye_appeal", "Eye appeal notes", "condition", "textarea"),
    # Holding
    _f("status", "Status", "holding", "status", default="owned"),
    _f("quantity", "Quantity", "holding", "int", default=1),
    _f("storage_location", "Stored in", "holding"),
    _f("set_id", "Collecting goal", "holding", "set"),
    _f("target_grade", "Target grade (want list)", "holding", "grade"),
    _f("budget", "Budget (want list)", "holding", "money"),
    # Value
    _f("value_source", "Value to use", "value", "select",
       options=["Auto", "Manual", "Red Book", "PCGS", "Melt"], default="Auto"),
    _f("manual_value", "My value (each)", "value", "money"),
    # Typed in by the owner from their own copy of the Red Book (A Guide Book
    # of United States Coins). There is no free source for it to look up.
    _f("redbook_value", "Red Book value (each)", "value", "money"),
    _f("pcgs_value", "PCGS price guide (each)", "value", "money", readonly=True),
    _f("pcgs_value_date", "PCGS value checked", "value", "text", readonly=True),
    # Purchase
    _f("purchase_date", "Date bought", "purchase", "date"),
    _f("price_paid", "Price paid (all)", "purchase", "money"),
    _f("extra_costs", "Grading, shipping, fees", "purchase", "money"),
    _f("seller", "Seller", "purchase"),
    _f("purchase_place", "Where bought", "purchase"),
    _f("purchase_invoice", "Invoice / receipt", "purchase"),
    # Physical
    _f("composition", "Composition", "physical", "select", options=COMPOSITIONS),
    _f("fineness", "Fineness (e.g. 0.900)", "physical", "number"),
    _f("weight_g", "Weight (g)", "physical", "number"),
    _f("metal_oz", "Pure metal, all coins (troy oz)", "physical", "number"),
    _f("measured_weight_g", "Measured weight (g)", "physical", "number"),
    _f("diameter_mm", "Diameter (mm)", "physical", "number"),
    _f("thickness_mm", "Thickness (mm)", "physical", "number"),
    _f("edge", "Edge", "physical", "text", suggestions=["Reeded", "Plain", "Lettered", "Decorated"]),
    _f("mintage", "Mintage", "physical", "int"),
    # Design
    _f("obverse_design", "Obverse design", "design"),
    _f("obverse_designer", "Obverse designer", "design"),
    _f("reverse_design", "Reverse design", "design"),
    _f("reverse_designer", "Reverse designer", "design"),
    _f("edge_lettering", "Edge lettering", "design"),
    # Sale
    _f("sale_date", "Date sold", "sale", "date"),
    _f("sale_price", "Sale price", "sale", "money"),
    _f("buyer", "Buyer", "sale"),
    _f("sale_place", "Where sold", "sale"),
    _f("sale_invoice", "Sale invoice", "sale"),
    # Other
    _f("tags", "Tags", "other"),
    _f("notes", "Notes", "other", "textarea", wide=True),
]

FIELD_KEYS = [f["key"] for f in FIELDS]
MINT_SET_ONLY = [f["key"] for f in FIELDS if f["group"] == "mintset"]
NUMERIC_TYPES = {"int", "number", "money", "grade"}
PHOTO_SLOTS = ["obverse", "reverse", "edge", "holder_front", "holder_back", "extra"]

# Standard US silver and gold coin specs (public mint specifications), used
# only to suggest metal content. Each entry: denomination, first year,
# last year, composition, fineness, weight in grams.
METAL_SPECS: list[tuple[str, int, int, str, float, float]] = [
    ("Dime", 1837, 1964, "Silver", 0.900, 2.50),
    ("Quarter", 1873, 1964, "Silver", 0.900, 6.25),
    ("Half dollar", 1873, 1964, "Silver", 0.900, 12.50),
    ("Half dollar", 1965, 1970, "Silver", 0.400, 11.50),
    ("Dollar", 1878, 1935, "Silver", 0.900, 26.73),
    ("Nickel", 1942, 1945, "Silver", 0.350, 5.00),
    ("Silver eagle", 1986, 2100, "Silver", 0.999, 31.103),
    ("Double eagle ($20)", 1850, 1933, "Gold", 0.900, 33.436),
    ("Eagle ($10)", 1838, 1933, "Gold", 0.900, 16.718),
    ("Half eagle ($5)", 1834, 1929, "Gold", 0.900, 8.359),
    ("Quarter eagle ($2.50)", 1834, 1929, "Gold", 0.900, 4.18),
    ("Gold dollar", 1849, 1889, "Gold", 0.900, 1.672),
]


def suggest_metal(denomination: str | None, year: int | None, mint_mark: str | None = None) -> dict | None:
    """Suggest composition, fineness and weight for a common US coin."""
    if not denomination or not year:
        return None
    # 1942-1945 nickels: only the "P", "D" and "S" over Monticello are silver;
    # 1942 has both kinds, so only suggest when a mint mark is given.
    for denom, start, end, comp, fine, weight in METAL_SPECS:
        if denom.lower() == denomination.lower() and start <= int(year) <= end:
            if denom == "Nickel" and int(year) == 1942 and not mint_mark:
                return None
            return {"composition": comp, "fineness": fine, "weight_g": weight}
    return None


def _num(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def clean_coin(raw: dict[str, Any]) -> dict[str, Any]:
    """Keep known fields, convert numbers, drop empty values."""
    coin: dict[str, Any] = {}
    types = {f["key"]: f["type"] for f in FIELDS}
    choices = {f["key"]: f.get("options") for f in FIELDS}
    for key in FIELD_KEYS:
        if key not in raw:
            continue
        value = raw[key]
        ftype = types[key]
        if ftype in NUMERIC_TYPES:
            num = _num(value)
            if num is None:
                continue
            value = int(num) if ftype in ("int", "grade") else num
        elif ftype == "bool":
            value = value in (True, "true", "True", "1", 1, "yes", "Yes")
        elif ftype == "multi":
            items = value if isinstance(value, list | tuple) else str(value or "").split(";")
            allowed = choices[key]
            value = list(dict.fromkeys(
                str(v).strip() for v in items if str(v).strip() and (not allowed or str(v).strip() in allowed)))
            if not value:
                continue
        elif ftype == "link":
            value = str(value or "").strip()
            if not PCGS_LINK_RE.match(value):
                continue
        else:
            value = str(value).strip() if value is not None else ""
            if value == "":
                continue
        coin[key] = value
    coin.setdefault("status", "owned")
    coin.setdefault("quantity", 1)
    coin.setdefault("item_type", "Coin")
    if coin["item_type"] not in ITEM_TYPES:
        coin["item_type"] = "Other set"
    if coin["item_type"] == "Coin":
        for key in MINT_SET_ONLY:
            coin.pop(key, None)
    elif not coin.get("title") and coin.get("year"):
        coin["title"] = f"{coin['year']} {coin['item_type']}"
    return coin


def grade_label(coin: dict[str, Any]) -> str | None:
    """Grade as printed on a label, e.g. "MS-65 RD" or "PR-69 DCAM"."""
    grade = coin.get("grade")
    if grade in (None, ""):
        return None
    try:
        num = int(grade)
    except (TypeError, ValueError):
        return str(grade)
    prefix = next((p for n, p in SHELDON if n == num), None) or "MS"
    if num >= 60 and (coin.get("strike_type") or "").lower() in ("proof", "reverse proof"):
        prefix = "PR"
    if num >= 60 and (coin.get("strike_type") or "").lower() == "specimen":
        prefix = "SP"
    text = f"{prefix}-{num}"
    if coin.get("designation"):
        text += f" {coin['designation']}"
    if coin.get("details_grade"):
        text += " Details"
    return text


def is_mint_set(coin: dict[str, Any]) -> bool:
    return (coin.get("item_type") or "Coin") != "Coin"


def new_mint_set(item_type: str, year: int, **extra: Any) -> dict[str, Any]:
    """A packaged set as bought from the Mint."""
    return clean_coin(
        {
            "item_type": item_type,
            "year": year,
            "title": f"{year} {item_type}",
            "country": "United States",
            "issuer": "United States Mint",
            "original_packaging": True,
            "certificate_kept": True,
            "status": "owned",
            "quantity": 1,
            "purchase_place": "United States Mint",
            **{k: v for k, v in extra.items() if v not in (None, "")},
        }
    )


@dataclass
class Spot:
    """Spot prices in USD per troy ounce."""

    gold: float | None = None
    silver: float | None = None
    platinum: float | None = None
    # True when at least one price in use came from MetalpriceAPI rather than
    # being typed in; their free plan asks for a credit wherever it shows.
    from_feed: bool = False

    def for_metal(self, composition: str | None) -> float | None:
        if not composition:
            return None
        metal = PRECIOUS.get(composition.lower())
        return getattr(self, metal) if metal else None


def melt_each(coin: dict[str, Any], spot: Spot) -> float | None:
    """Melt value of one coin, or None if it has no precious metal data."""
    price = spot.for_metal(coin.get("composition"))
    metal_oz = _num(coin.get("metal_oz"))
    if price is not None and metal_oz is not None:
        return round(metal_oz * price, 2)
    weight = _num(coin.get("weight_g"))
    fine = _num(coin.get("fineness"))
    if price is None or weight is None or fine is None:
        return None
    return round(weight * fine / TROY_OUNCE_GRAMS * price, 2)


def value_each(coin: dict[str, Any], spot: Spot) -> tuple[float | None, str | None]:
    """Value of one coin and where it came from."""
    source = (coin.get("value_source") or "Auto").lower()
    manual = _num(coin.get("manual_value"))
    redbook = _num(coin.get("redbook_value"))
    pcgs = _num(coin.get("pcgs_value"))
    melt = melt_each(coin, spot)
    if source == "manual":
        return manual, "manual" if manual is not None else None
    if source == "red book":
        return redbook, "redbook" if redbook is not None else None
    if source == "pcgs":
        return pcgs, "pcgs" if pcgs is not None else None
    if source == "melt":
        return melt, "melt" if melt is not None else None
    # Auto: my value, then my Red Book value, then PCGS, then melt; never
    # below melt. The first two are the owner's own figures, so they also
    # carry the insurance report, which leaves PCGS values out.
    for value, name in ((manual, "manual"), (redbook, "redbook"), (pcgs, "pcgs")):
        if value is not None:
            if melt is not None and melt > value:
                return melt, "melt"
            return value, name
    return (melt, "melt") if melt is not None else (None, None)


# MetalpriceAPI free plan: visible attribution on any page that shows their
# data, in the wording and link they give.
METALS_LINK = "https://metalpriceapi.com/"
METALS_LINK_TITLE = "Free Precious Metal Rates API"
METALS_NAME = "MetalpriceAPI.com"
METALS_CREDIT = f"Powered by {METALS_NAME}"
METALS_CREDIT_HTML = f'Powered by <a href="{METALS_LINK}" title="{METALS_LINK_TITLE}">{METALS_NAME}</a>'

# PCGS API End User Agreement: credit on every page that shows PCGS data.
PCGS_LINK = "https://www.pcgs.com"
PCGS_CREDIT = (
    "the Data is obtained from and is subject to a license agreement with "
    "Collectors Universe, Inc. and its divisions PCGS and PSA."
)
# PCGS's agreement doesn't allow its data to be passed to anyone else. Files
# the app writes that hold PCGS data (CSV exports, backups) carry this note.
PCGS_OWN_USE_NOTE = (
    "For your own use only. This file holds PCGS data, and PCGS's license "
    "agreement doesn't allow passing PCGS data to anyone else."
)
# Details a PCGS lookup can fill in that are PCGS's data rather than what the
# owner can read off their own holder. "Remove PCGS data" clears these when the
# coin records that they came from PCGS.
PCGS_DETAIL_FIELDS = (
    "mintage", "obverse_designer", "edge", "variety", "series",
    "composition", "fineness", "weight_g", "diameter_mm",
)
# Values only a PCGS lookup writes; "Remove PCGS data" always clears these.
PCGS_VALUE_KEYS = ("pcgs_value", "pcgs_value_date", "pcgs_link")


def has_pcgs_data(coin: dict[str, Any]) -> bool:
    """True when the item holds a PCGS value, CoinFacts link or PCGS-filled detail."""
    return any(coin.get(k) not in (None, "") for k in PCGS_VALUE_KEYS) or bool(coin.get("pcgs_fields"))


def without_pcgs(coin: dict[str, Any]) -> dict[str, Any]:
    """A copy of the coin valued without PCGS data (own value, then melt)."""
    out = dict(coin)
    for key in PCGS_VALUE_KEYS:
        out.pop(key, None)
    if str(out.get("value_source") or "").lower() == "pcgs":
        out["value_source"] = "Auto"
    return out


def enrich(coin: dict[str, Any], spot: Spot) -> dict[str, Any]:
    """Coin with computed values added (not stored)."""
    qty = int(coin.get("quantity") or 1)
    each, source = value_each(coin, spot)
    melt = melt_each(coin, spot)
    cost = (_num(coin.get("price_paid")) or 0) + (_num(coin.get("extra_costs")) or 0)
    out = dict(coin)
    out["value_each"] = each
    out["value_total"] = round(each * qty, 2) if each is not None else None
    out["value_from"] = source
    out["melt_total"] = round(melt * qty, 2) if melt is not None else None
    out["cost_basis"] = round(cost, 2) if cost else None
    out["gain"] = (
        round(out["value_total"] - cost, 2)
        if out["value_total"] is not None and cost
        else None
    )
    return out


def stats(coins: list[dict[str, Any]], sets: dict[str, dict], spot: Spot) -> dict[str, Any]:
    """Collection totals.

    Gain or loss compares value with cost only for items that have a value:
    an item the app can't value yet would otherwise count its whole cost as a
    loss. Its cost still counts in the total cost, and is given separately as
    unvalued_cost.
    """
    total = cost = melt = pcgs_total = melt_total = unvalued_cost = 0.0
    count = wanted = unvalued = mint_sets = 0
    set_counts: dict[str, int] = {}
    for raw in coins:
        coin = enrich(raw, spot)
        status = coin.get("status", "owned")
        qty = int(coin.get("quantity") or 1)
        if status == "wanted":
            wanted += 1
            continue
        if status not in HELD_STATUSES:
            continue
        if is_mint_set(coin):
            mint_sets += qty
        else:
            count += qty
        if coin["value_total"] is None:
            unvalued += 1
        total += coin["value_total"] or 0
        if coin["value_from"] == "pcgs":
            pcgs_total += coin["value_total"] or 0
        elif coin["value_from"] == "melt":
            melt_total += coin["value_total"] or 0
        cost += coin["cost_basis"] or 0
        if coin["value_total"] is None:
            unvalued_cost += coin["cost_basis"] or 0
        melt += coin["melt_total"] or 0
        if coin.get("set_id"):
            set_counts[coin["set_id"]] = set_counts.get(coin["set_id"], 0) + 1
    set_progress = {}
    for set_id, item in sets.items():
        target = int(item.get("target") or 0)
        have = set_counts.get(set_id, 0)
        set_progress[set_id] = {
            "name": item.get("name", ""),
            "have": have,
            "target": target,
            "percent": round(min(have / target, 1) * 100, 1) if target else None,
        }
    return {
        "total_value": round(total, 2),
        "total_cost": round(cost, 2),
        "gain": round(total - (cost - unvalued_cost), 2),
        "coin_count": count,
        "mint_set_count": mint_sets,
        "wanted_count": wanted,
        "unvalued_count": unvalued,
        "unvalued_cost": round(unvalued_cost, 2),
        "melt_value": round(melt, 2),
        "pcgs_value_part": round(pcgs_total, 2),
        "melt_value_part": round(melt_total, 2),
        "sets": set_progress,
    }
