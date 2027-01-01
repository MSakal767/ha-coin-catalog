"""Questions about the collection in Assist.

Registers "Coin Catalog" as an API that a Home Assistant voice assistant can
use (Settings > Voice assistants > the assistant's conversation agent >
Control Home Assistant). The AI calls these tools and answers from them.

What the tools give the AI:
- Counts, quantities, metal content and values. Values leave PCGS price guide
  values out: PCGS's agreement doesn't allow passing its data on, and the
  assistant may be a cloud AI. An item valued only by PCGS counts as having
  no value, as on the insurance report.
- Never where coins are stored, what was paid, sellers, notes or cert numbers:
  anyone who can talk to the assistant hears the answers.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.util.json import JsonObjectType

from .const import DOMAIN, HELD_STATUSES, TROY_OUNCE_GRAMS
from .models import enrich, grade_label, is_mint_set, without_pcgs

API_ID = DOMAIN
API_NAME = "Coin Catalog"
MAX_ITEMS = 25

PROMPT = (
    "The user keeps a coin collection in the Coin Catalog app. To answer questions about their coins, "
    "mint sets, want list, metal content or collection value, call the Coin Catalog tools; don't guess. "
    "Values are estimates in US dollars from the owner's own values, Red Book values and melt values; "
    "PCGS price guide values are never included. Say when items have no value. "
    "Never estimate a coin's grade. Keep answers short, as they may be spoken."
)

GROUPS = ("none", "metal", "denomination", "series", "year", "item_type", "status")
STATUS_CHOICES = ("collection", "wanted", "sold", "all")


def _catalog(hass: HomeAssistant):
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


def _status_ok(coin: dict[str, Any], status: str) -> bool:
    have = coin.get("status") or "owned"
    if status == "collection":
        return have in HELD_STATUSES
    if status == "all":
        return True
    return have == status


def _words(text: str) -> list[str]:
    return [w for w in str(text or "").lower().replace("-", " ").split() if w]


def _matches(coin: dict[str, Any], args: dict[str, Any]) -> bool:
    if not _status_ok(coin, args.get("status") or "collection"):
        return False
    kind = args.get("kind") or "any"
    if kind == "coins" and is_mint_set(coin):
        return False
    if kind == "sets" and not is_mint_set(coin):
        return False
    if args.get("metal"):
        if str(coin.get("composition") or "").lower() != str(args["metal"]).lower():
            return False
    if args.get("mint_mark"):
        if str(coin.get("mint_mark") or "").lower() != str(args["mint_mark"]).lower():
            return False
    year = coin.get("year")
    if args.get("year_from") is not None and (year is None or int(year) < int(args["year_from"])):
        return False
    if args.get("year_to") is not None and (year is None or int(year) > int(args["year_to"])):
        return False
    words = _words(args.get("text") or "")
    if words:
        hay = " ".join(
            str(coin.get(k) or "")
            for k in ("title", "series", "denomination", "variety", "item_type", "country", "composition",
                      "strike_type", "year", "mint_mark", "tags")
        ).lower().replace("-", " ")
        hay += " " + (grade_label(coin) or "").lower().replace("-", " ")
        # "silver eagles" finds "Silver eagle": a plural s may be left off.
        for word in words:
            if word not in hay and not (word.endswith("s") and word[:-1] in hay):
                return False
    return True


def _metal_oz(coin: dict[str, Any]) -> float | None:
    """Pure precious metal of the whole line (all pieces), in troy oz."""
    qty = int(coin.get("quantity") or 1)
    if coin.get("metal_oz") not in (None, ""):
        return float(coin["metal_oz"]) * qty
    try:
        each = float(coin["weight_g"]) * float(coin["fineness"]) / TROY_OUNCE_GRAMS
    except (KeyError, TypeError, ValueError):
        return None
    return each * qty


def _summarize(coins: list[dict[str, Any]], spot) -> dict[str, Any]:
    items = pieces = sets = unvalued = 0
    value = melt = 0.0
    oz: dict[str, float] = defaultdict(float)
    for raw in coins:
        coin = enrich(without_pcgs(raw), spot)
        qty = int(coin.get("quantity") or 1)
        items += 1
        if is_mint_set(coin):
            sets += qty
        else:
            pieces += qty
        if coin["value_total"] is None:
            unvalued += 1
        else:
            value += coin["value_total"]
        melt += coin["melt_total"] or 0
        metal = str(coin.get("composition") or "").lower()
        if metal in ("gold", "silver", "platinum"):
            amount = _metal_oz(coin)
            if amount:
                oz[metal] += amount
    out: dict[str, Any] = {
        "items": items,
        "coins": pieces,
        "mint_sets": sets,
        "value_usd": round(value, 2),
        "items_without_value": unvalued,
        "melt_value_usd": round(melt, 2),
    }
    if oz:
        out["precious_metal_troy_oz"] = {k: round(v, 3) for k, v in sorted(oz.items())}
    return out


def _group_key(coin: dict[str, Any], group: str) -> str:
    if group == "metal":
        return coin.get("composition") or "Unknown metal"
    if group == "status":
        return coin.get("status") or "owned"
    value = coin.get(group)
    return str(value) if value not in (None, "") else "Unknown"


def _item_line(coin: dict[str, Any]) -> dict[str, Any]:
    line: dict[str, Any] = {"title": coin.get("title")}
    for key in ("year", "mint_mark", "denomination", "series", "composition"):
        if coin.get(key) not in (None, ""):
            line[key] = coin[key]
    grade = grade_label(coin)
    if grade:
        line["grade"] = grade
    qty = int(coin.get("quantity") or 1)
    if qty > 1:
        line["quantity"] = qty
    if (coin.get("status") or "owned") != "owned":
        line["status"] = coin.get("status")
    line["value_usd"] = coin["value_total"]
    return line


_FILTERS = {
    vol.Optional("text", description="Words to match in the title, series, denomination, year, mint mark or grade, like 'silver eagle' or 'morgan'"): str,
    vol.Optional("metal", description="Only this metal"): vol.In(["Gold", "Silver", "Platinum", "Copper", "Nickel", "Other"]),
    vol.Optional("year_from", description="First year"): vol.Coerce(int),
    vol.Optional("year_to", description="Last year"): vol.Coerce(int),
    vol.Optional("mint_mark", description="Mint mark letter"): str,
    vol.Optional("kind", description="coins, sets (packaged mint sets) or any"): vol.In(["coins", "sets", "any"]),
    vol.Optional("status", description="collection (what the user holds, the default), wanted (want list), sold, or all"): vol.In(list(STATUS_CHOICES)),
}


class CoinTool(llm.Tool):
    """A tool that says which integration it comes from and answers from the catalog."""

    integration = DOMAIN

    async def async_call(self, hass: HomeAssistant, tool_input: llm.ToolInput, llm_context: llm.LLMContext) -> Any:
        catalog = _catalog(hass)
        data = self.answer(catalog, tool_input.tool_args) if catalog else {"error": "Coin Catalog is not set up"}
        # Newer Home Assistant versions want a ToolResult; older ones don't have it.
        result = getattr(llm, "ToolResult", None)
        return result(data=data) if result else data

    def answer(self, catalog: Any, args: dict[str, Any]) -> JsonObjectType:
        raise NotImplementedError


class CollectionSummaryTool(CoinTool):
    name = "coin_collection_summary"
    description = (
        "Totals for the user's coin collection: how many items, coins and mint sets, total value, items without a value, "
        "melt value and ounces of gold, silver and platinum. Optionally filtered, and optionally split into groups "
        "(by metal, denomination, series, year, item type or status). Use for 'how many', 'what is it worth' and 'how much gold' questions."
    )
    parameters = vol.Schema({
        **_FILTERS,
        vol.Optional("group_by", description="Split the totals into groups"): vol.In(list(GROUPS)),
    })

    def answer(self, catalog: Any, args: dict[str, Any]) -> JsonObjectType:
        coins = [c for c in catalog.data["coins"].values() if _matches(c, args)]
        result: dict[str, Any] = {"filters": {k: v for k, v in args.items() if k != "group_by"} or "none", **_summarize(coins, catalog.spot)}
        group = args.get("group_by") or "none"
        if group != "none":
            buckets: dict[str, list] = defaultdict(list)
            for coin in coins:
                buckets[_group_key(coin, group)].append(coin)
            result["groups"] = {key: _summarize(items, catalog.spot) for key, items in sorted(buckets.items())[:40]}
        return result


class FindCoinsTool(CoinTool):
    name = "coin_find"
    description = (
        "List the user's coins and mint sets that match, with year, mint mark, grade, quantity and value of each, "
        f"most valuable first, at most {MAX_ITEMS}. Use for 'which', 'do I have' and 'list' questions."
    )
    parameters = vol.Schema(_FILTERS)

    def answer(self, catalog: Any, args: dict[str, Any]) -> JsonObjectType:
        spot = catalog.spot
        coins = [enrich(without_pcgs(c), spot) for c in catalog.data["coins"].values() if _matches(c, args)]
        coins.sort(key=lambda c: (-(c["value_total"] or 0), str(c.get("title") or "")))
        return {
            "matches": len(coins),
            "shown": min(len(coins), MAX_ITEMS),
            "items": [_item_line(c) for c in coins[:MAX_ITEMS]],
        }


class SpotPriceTool(CoinTool):
    name = "coin_spot_prices"
    description = "Today's gold, silver and platinum spot prices in US dollars per troy ounce, as the Coin Catalog uses them."
    parameters = vol.Schema({})

    def answer(self, catalog: Any, args: dict[str, Any]) -> JsonObjectType:
        spot = catalog.spot
        return {k: getattr(spot, k) for k in ("gold", "silver", "platinum")}


class CoinCatalogAPI(llm.API):
    """The tools Assist may use."""

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__(hass=hass, id=API_ID, name=API_NAME)

    async def async_get_api_instance(self, llm_context: llm.LLMContext) -> llm.APIInstance:
        return llm.APIInstance(
            api=self,
            api_prompt=PROMPT,
            llm_context=llm_context,
            tools=[CollectionSummaryTool(), FindCoinsTool(), SpotPriceTool()],
        )


def async_register(hass: HomeAssistant):
    """Make the API available to voice assistants. Returns the undo."""
    return llm.async_register_api(hass, CoinCatalogAPI(hass))
