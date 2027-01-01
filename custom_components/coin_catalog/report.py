"""Printable inventory report (for insurance), as a page to print or save as PDF.

The browser makes the PDF (Print > Save as PDF), so Home Assistant needs no
extra software. Only the owner's own catalog data is used; nothing from
Numista appears in the report. PCGS values are left out unless the owner asks
for them, because PCGS's terms don't allow passing its data to anyone else;
when they are included, every printed page carries PCGS's required credit.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from html import escape
from typing import Any

from .const import HELD_STATUSES
from .models import METALS_CREDIT_HTML, PCGS_CREDIT, PCGS_LINK, Spot, enrich, grade_label, is_mint_set, without_pcgs

GROUPINGS = {
    "year": "Year",
    "type": "Type",
    "denomination": "Denomination",
    "location": "Where stored",
    "none": "No grouping",
}

VALUE_SOURCES = {"manual": "My value", "redbook": "Red Book", "pcgs": "PCGS price guide", "melt": "Melt value"}


def _money(value: Any) -> str:
    if value in (None, ""):
        return "–"
    return f"${float(value):,.2f}"


def _group_key(coin: dict[str, Any], group: str) -> str:
    if group == "year":
        return str(coin.get("year") or "Year not recorded")
    if group == "type":
        if is_mint_set(coin):
            return coin.get("item_type") or "Sets"
        return coin.get("series") or coin.get("denomination") or "Other coins"
    if group == "denomination":
        if is_mint_set(coin):
            return "Mint sets"
        return coin.get("denomination") or "Denomination not recorded"
    if group == "location":
        return coin.get("storage_location") or "Location not recorded"
    return "All items"


def _sort_key(group: str) -> Callable[[str], Any]:
    if group == "year":
        return lambda k: (not k.isdigit(), int(k) if k.isdigit() else 0, k)
    return lambda k: k.lower()


def build_report(
    coins: list[dict[str, Any]],
    spot: Spot,
    *,
    group: str = "year",
    include_sold: bool = False,
    photos: bool = True,
    show_location: bool = False,
    prepared_for: str | None = None,
    include_pcgs: bool = False,
    pcgs_logo_url: str | None = None,
    photo_url: Callable[[str, str], str] | None = None,
    logo_url: str | None = None,
    today: date | None = None,
) -> str:
    """Return the report as one HTML page."""
    group = group if group in GROUPINGS else "year"
    today = today or date.today()
    statuses = set(HELD_STATUSES) | ({"sold"} if include_sold else set())
    items = [
        enrich(c if include_pcgs else without_pcgs(c), spot)
        for c in coins
        if c.get("status", "owned") in statuses
    ]
    uses_pcgs = any(c.get("value_from") == "pcgs" for c in items)

    groups: dict[str, list[dict[str, Any]]] = {}
    for coin in items:
        groups.setdefault(_group_key(coin, group), []).append(coin)
    for rows in groups.values():
        rows.sort(key=lambda c: (c.get("year") or 0, c.get("title") or ""))

    total_value = sum(c["value_total"] or 0 for c in items if c.get("status") != "sold")
    total_cost = sum(c["cost_basis"] or 0 for c in items if c.get("status") != "sold")
    pieces = sum(int(c.get("quantity") or 1) for c in items if c.get("status") != "sold")
    unvalued = sum(1 for c in items if c["value_total"] is None and c.get("status") != "sold")

    def photo_cells(coin: dict[str, Any]) -> str:
        if not photos or not photo_url:
            return ""
        have = coin.get("photos") or []
        slots = [s for s in ("obverse", "reverse") if s in have] or [
            s for s in ("holder_front", "holder_back", "extra") if s in have
        ][:2]
        imgs = "".join(
            f'<img src="{escape(photo_url(coin["id"], s))}" alt="{escape(s)}">' for s in slots
        )
        return f'<td class="ph">{imgs or "<span class=muted>No photo</span>"}</td>'

    def describe(coin: dict[str, Any]) -> str:
        bits = [
            " ".join(str(x) for x in (coin.get("year"), coin.get("mint_mark")) if x),
            coin.get("denomination") if not is_mint_set(coin) else coin.get("item_type"),
            coin.get("variety"),
            coin.get("strike_type") if coin.get("strike_type") not in (None, "Business") else None,
        ]
        line = " · ".join(escape(str(b)) for b in bits if b)
        extra = []
        if is_mint_set(coin):
            if coin.get("pieces_in_set"):
                extra.append(f"{coin['pieces_in_set']} coins")
            if coin.get("original_packaging"):
                extra.append("original Mint packaging")
            if coin.get("certificate_kept"):
                extra.append("certificate kept")
        if coin.get("composition") in ("Silver", "Gold", "Platinum", "Palladium"):
            extra.append(escape(coin["composition"]))
        if coin.get("problems"):
            extra.append("Problems: " + escape(", ".join(coin["problems"])))
        if show_location and coin.get("storage_location"):
            extra.append("Stored: " + escape(coin["storage_location"]))
        if coin.get("status") == "sold":
            extra.append("SOLD " + escape(str(coin.get("sale_date") or "")))
        out = f'<strong>{escape(coin.get("title") or "")}</strong>'
        if line:
            out += f"<br><span>{line}</span>"
        if extra:
            out += f'<br><span class="muted">{"; ".join(extra)}</span>'
        return out

    def grading(coin: dict[str, Any]) -> str:
        label = grade_label(coin)
        parts = [escape(label)] if label else []
        if coin.get("slabbed") or coin.get("cert_number"):
            holder = " ".join(
                escape(str(x)) for x in (coin.get("grading_service"), coin.get("cert_number") and f"#{coin['cert_number']}") if x
            )
            if holder:
                parts.append(f'<span class="muted">{holder}</span>')
        return "<br>".join(parts) or '<span class="muted">Raw</span>'

    def value(coin: dict[str, Any]) -> str:
        source = VALUE_SOURCES.get(coin.get("value_from") or "", "")
        if coin.get("value_from") == "pcgs" and coin.get("pcgs_value_date"):
            source += f", {escape(coin['pcgs_value_date'])}"
        out = f"<strong>{_money(coin['value_total'])}</strong>"
        if int(coin.get("quantity") or 1) > 1 and coin.get("value_each") is not None:
            out += f'<br><span class="muted">{_money(coin["value_each"])} each</span>'
        if source:
            out += f'<br><span class="muted">{source}</span>'
        return out

    head_cols = (
        ("<th>Photos</th>" if photos and photo_url else "")
        + "<th>Item</th><th>Grade</th><th class=r>Qty</th><th class=r>Cost</th><th class=r>Value</th>"
    )
    sections = []
    for key in sorted(groups, key=_sort_key(group)):
        rows = groups[key]
        g_value = sum(c["value_total"] or 0 for c in rows if c.get("status") != "sold")
        g_cost = sum(c["cost_basis"] or 0 for c in rows if c.get("status") != "sold")
        body = "".join(
            "<tr>"
            + photo_cells(c)
            + f"<td>{describe(c)}</td><td>{grading(c)}</td>"
            + f"<td class=r>{int(c.get('quantity') or 1)}</td>"
            + f"<td class=r>{_money(c.get('cost_basis'))}</td><td class=r>{value(c)}</td></tr>"
            for c in rows
        )
        heading = "" if group == "none" else (
            f'<h2>{escape(key)} <span class="muted">· {len(rows)} item{"s" if len(rows) != 1 else ""}'
            f" · {_money(g_value)}</span></h2>"
        )
        foot = (
            f'<tfoot><tr><td colspan="{5 if photos and photo_url else 4}" class=r>Subtotal</td>'
            f"<td class=r><strong>{_money(g_value)}</strong><br><span class=muted>cost {_money(g_cost)}</span></td></tr></tfoot>"
        )
        sections.append(f"<section>{heading}<table><thead><tr>{head_cols}</tr></thead><tbody>{body}</tbody>{foot}</table></section>")

    spot_line = ", ".join(
        f"{name} {_money(price)}/oz" for name, price in (("gold", spot.gold), ("silver", spot.silver), ("platinum", spot.platinum)) if price
    )
    logo = f'<img class="logo" src="{escape(logo_url)}" alt="">' if logo_url else ""
    who = f"<div>Prepared for: <strong>{escape(prepared_for)}</strong></div>" if prepared_for else ""
    unvalued_line = (
        f'<p class="muted">{unvalued} item{"s have" if unvalued != 1 else " has"} no value recorded and '
        "count as $0 in the totals.</p>"
        if unvalued
        else ""
    )
    empty = "" if items else "<p>No items to list.</p>"
    # PCGS API End User Agreement: on each page, a live link to PCGS, its logo
    # (Exhibit A of the agreement; not included until PCGS provides it) and
    # the credit sentence in at least 10-point type.
    pcgs_logo = (
        f'<img class="pcgslogo" src="{escape(pcgs_logo_url)}" alt="PCGS">' if pcgs_logo_url else ""
    )
    pcgs_credit = (
        f'<div class="pcgs">{pcgs_logo}PCGS price guide values come from '
        f'<a href="{PCGS_LINK}">www.pcgs.com</a>; {escape(PCGS_CREDIT)}</div>'
        if uses_pcgs
        else ""
    )
    # MetalpriceAPI free plan: visible credit wherever its prices show. Melt
    # values and the spot line come from them unless every price was typed in.
    uses_metals = spot.from_feed and bool(spot_line)
    metals_credit = f'<div class="metals">Spot prices: {METALS_CREDIT_HTML}</div>' if uses_metals else ""
    credits = f'<div class="credits">{pcgs_credit}{metals_credit}</div>' if (pcgs_credit or metals_credit) else ""
    redbook_note = (
        '; "Red Book" values are ones the owner wrote down from their own copy of '
        "A Guide Book of United States Coins"
        if any(c.get("value_from") == "redbook" for c in items)
        else ""
    )
    pcgs_note = (
        "PCGS price guide values are as of the date shown"
        if uses_pcgs
        else "PCGS price guide values are left out of this report"
    )

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Coin collection inventory {today.isoformat()}</title>
<style>
  body {{ font-family: Roboto, "Segoe UI", Arial, sans-serif; color:#222; margin:24px; font-size:13px; }}
  header {{ display:flex; align-items:center; gap:16px; border-bottom:3px solid #d4af37; padding-bottom:12px; margin-bottom:16px; }}
  header .logo {{ width:64px; height:64px; }}
  h1 {{ font-size:24px; margin:0; font-weight:500; }}
  h2 {{ font-size:16px; margin:22px 0 6px; font-weight:500; }}
  .muted {{ color:#666; font-weight:400; }}
  .totals {{ display:flex; gap:28px; flex-wrap:wrap; margin:8px 0 4px; }}
  .totals div strong {{ display:block; font-size:18px; }}
  table {{ width:100%; border-collapse:collapse; }}
  th, td {{ text-align:left; vertical-align:top; padding:6px 8px; border-bottom:1px solid #ddd; }}
  th {{ font-weight:500; background:#f4f1e6; }}
  tfoot td {{ border-bottom:none; }}
  .r {{ text-align:right; white-space:nowrap; }}
  td.ph {{ white-space:nowrap; width:1%; }}
  td.ph img {{ width:72px; height:72px; object-fit:cover; border-radius:4px; margin-right:4px; border:1px solid #ddd; }}
  tr {{ break-inside: avoid; page-break-inside: avoid; }}
  .bar {{ margin-bottom:16px; }}
  .bar button {{ font-size:14px; padding:8px 14px; }}
  footer {{ margin-top:24px; font-size:11px; }}
  .credits {{ font-size:10.5pt; color:#333; border-top:1px solid #ccc; padding-top:6px; margin-top:16px; }}
  .credits a {{ color:#1a4d8f; }}
  .credits .metals {{ font-size:9pt; margin-top:2px; }}
  .pcgslogo {{ height:18px; vertical-align:middle; margin-right:8px; }}
  @media print {{
    .bar {{ display:none; }} body {{ margin:0; }} @page {{ margin:14mm 14mm 22mm; }}
    .credits {{ position:fixed; bottom:0; left:0; right:0; margin:0; background:#fff; }}
    body.has-credits {{ padding-bottom:20mm; }}
  }}
</style></head>
<body class="{"has-credits" if credits else ""}">
<div class="bar"><button onclick="window.print()">Print or save as PDF</button></div>
<header>{logo}<div><h1>My Coin Catalog: collection inventory</h1>
<div class="muted">Prepared {today.strftime("%B %d, %Y").replace(" 0", " ")}</div>{who}</div></header>
<div class="totals">
  <div><span class="muted">Items</span><strong>{pieces}</strong></div>
  <div><span class="muted">Total value</span><strong>{_money(total_value)}</strong></div>
  <div><span class="muted">Total cost</span><strong>{_money(total_cost)}</strong></div>
</div>
{unvalued_line}
{empty}
{"".join(sections)}
<footer class="muted">
  <p>Values are estimates, not appraisals. "My value" is the owner's own figure{redbook_note}; {pcgs_note}; melt values use spot prices{(" (" + spot_line + ")") if spot_line else ""}.
  Cost includes grading, shipping and fees where recorded.</p>
</footer>
{credits}
</body></html>"""
