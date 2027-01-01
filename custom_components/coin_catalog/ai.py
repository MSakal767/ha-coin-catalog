"""AI help for Coin Catalog, through the AI that Home Assistant already has.

The app has no AI of its own and needs no AI key. It asks an AI Task entity
(Settings > Devices & services, for example Ollama, OpenAI, Google Gemini or
Anthropic) through Home Assistant's own ai_task.generate_data action.

Two rules hold for everything sent to the AI:
- No PCGS data. PCGS's agreement doesn't allow passing its data to anyone
  else, and the AI may be a cloud service. PCGS values, CoinFacts links, PCGS
  numbers and every detail a PCGS lookup filled in stay out of the prompt.
- Only what describes the coin. Prices, sellers, where it's stored, notes and
  dates stay out too.

The AI never sets a grade or a value, and nothing it answers is saved until
the owner ticks it and saves.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import secrets
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from homeassistant.const import ATTR_SUPPORTED_FEATURES
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceNotFound

from .const import AI_TIMEOUT, AI_TMP_DIR, CONF_AI_TASK, DOMAIN
from .models import (
    COMPOSITIONS,
    FIELDS,
    GRADING_SERVICES,
    ITEM_TYPES,
    MINT_MARKS,
    US_DENOMINATIONS,
    clean_coin,
)

AI_DOMAIN = "ai_task"
# AITaskEntityFeature in Home Assistant: GENERATE_DATA = 1, SUPPORT_ATTACHMENTS = 2.
FEATURE_GENERATE_DATA = 1
FEATURE_ATTACHMENTS = 2

MAX_AI_PHOTOS = 6
AI_PHOTO_SIZE = 1600

STRIKES = ["Business", "Proof", "Specimen", "Reverse proof", "Burnished", "Enhanced"]

# Fields the AI may fill. Never grade, designation, values, prices or PCGS data.
PHOTO_KEYS = (
    "item_type", "title", "country", "denomination", "year", "mint_mark", "series",
    "variety", "strike_type", "errors", "composition", "metal_oz",
    "grading_service", "cert_number", "pieces_in_set", "mint_product_code", "contents",
)
GAP_KEYS = (
    "denomination", "year", "mint_mark", "series", "country", "strike_type",
    "composition", "fineness", "weight_g", "diameter_mm", "edge",
    "obverse_design", "obverse_designer", "reverse_design", "reverse_designer",
    "pieces_in_set", "contents",
)
AI_KEYS = frozenset(PHOTO_KEYS) | frozenset(GAP_KEYS)
# What the AI may be told about an item: details that describe the coin.
CONTEXT_KEYS = (
    "item_type", "title", "country", "denomination", "year", "mint_mark", "series",
    "variety", "strike_type", "errors", "composition", "fineness", "weight_g",
    "metal_oz", "diameter_mm", "edge", "obverse_design", "obverse_designer",
    "reverse_design", "reverse_designer", "pieces_in_set", "contents",
    "grading_service", "slabbed",
)
# Never sent, whatever else changes: PCGS's data.
PCGS_KEYS = frozenset({"pcgs_number", "pcgs_link", "pcgs_value", "pcgs_value_date", "pcgs_fields"})
SET_ONLY = frozenset({"pieces_in_set", "contents", "mint_product_code"})

_FIELD_LABELS = {f["key"]: f["label"] for f in FIELDS}
_FIELD_TYPES = {f["key"]: f["type"] for f in FIELDS}

# Plain words people and packages use for US denominations.
_DENOM_WORDS = {
    "penny": "Cent", "one cent": "Cent", "1 cent": "Cent", "1c": "Cent", "1¢": "Cent", "lincoln cent": "Cent",
    "5 cents": "Nickel", "five cents": "Nickel", "5c": "Nickel", "5¢": "Nickel",
    "10 cents": "Dime", "one dime": "Dime", "10c": "Dime", "10¢": "Dime",
    "25 cents": "Quarter", "quarter dollar": "Quarter", "25c": "Quarter", "25¢": "Quarter",
    "50 cents": "Half dollar", "half": "Half dollar", "50c": "Half dollar", "50¢": "Half dollar",
    "one dollar": "Dollar", "$1": "Dollar", "1 dollar": "Dollar",
    "american silver eagle": "Silver eagle", "american gold eagle": "Gold eagle",
}


class AiError(Exception):
    """Something the owner can act on, in plain words."""


# ---- which AI ------------------------------------------------------------------


def _preferred_entity(hass: HomeAssistant) -> str | None:
    """The AI Task entity chosen under Settings > System > General, if any."""
    try:
        from homeassistant.components.ai_task.const import DATA_PREFERENCES  # noqa: PLC0415
    except ImportError:
        return None
    prefs = hass.data.get(DATA_PREFERENCES)
    return getattr(prefs, "gen_data_entity_id", None) if prefs else None


def ai_status(hass: HomeAssistant, options: dict[str, Any]) -> dict[str, Any]:
    """Which AI the app would use, and whether it can read photos."""
    status: dict[str, Any] = {"available": False, "entity_id": None, "name": None, "photos": False, "reason": None}
    if AI_DOMAIN not in hass.config.components or not hass.services.has_service(AI_DOMAIN, "generate_data"):
        status["reason"] = "no_ai_task"
        return status
    entities = [s for s in hass.states.async_all(AI_DOMAIN) if int(s.attributes.get(ATTR_SUPPORTED_FEATURES) or 0) & FEATURE_GENERATE_DATA]
    chosen = options.get(CONF_AI_TASK) or None
    entity_id = None
    if chosen:
        if not any(s.entity_id == chosen for s in entities):
            status["reason"] = "chosen_missing"
            status["entity_id"] = chosen
            return status
        entity_id = chosen
    else:
        preferred = _preferred_entity(hass)
        if preferred and any(s.entity_id == preferred for s in entities):
            entity_id = preferred
        elif len(entities) == 1:
            entity_id = entities[0].entity_id
    if entity_id is None:
        status["reason"] = "choose" if entities else "no_entity"
        return status
    state = hass.states.get(entity_id)
    features = int(state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0) if state else 0
    status.update(
        available=True,
        entity_id=entity_id,
        name=state.name if state else entity_id,
        photos=bool(features & FEATURE_ATTACHMENTS),
    )
    return status


# ---- what to ask ---------------------------------------------------------------


def _text(description: str) -> dict[str, Any]:
    return {"description": description, "selector": {"text": {}}}


def _number(description: str, low: float, high: float, step: float | str = "any") -> dict[str, Any]:
    return {"description": description, "selector": {"number": {"min": low, "max": high, "step": step, "mode": "box"}}}


def _choice(description: str, options: list[str]) -> dict[str, Any]:
    return {"description": description, "selector": {"select": {"options": options}}}


_STRUCTURE: dict[str, dict[str, Any]] = {
    "item_type": _choice("Coin for a single coin (also in a flip, bag or slab), else the kind of packaged set", ITEM_TYPES),
    "title": _text('Short name, like "1964 Kennedy Half Dollar" or "2021 United States Mint Proof Set"'),
    "country": _text("Issuing country, like United States"),
    "denomination": _text("Face value. For US coins use one of: " + ", ".join(US_DENOMINATIONS[:-1])),
    "year": _number("Year on the coin or package", 1700, datetime.now().year + 1, 1),
    "mint_mark": _text("Mint mark letter (P, D, S, O, CC, W, C), or None if the coin has no mint mark"),
    "series": _text("Series or type, like Morgan Dollar, Walking Liberty Half, American Silver Eagle"),
    "variety": _text("Named variety, only if printed on a label or package"),
    "strike_type": _choice("Business strike or proof and the like", STRIKES),
    "errors": _text("Mint error, only if printed on a label or package"),
    "composition": _choice("Main metal", COMPOSITIONS),
    "fineness": _number("Fineness of the precious metal as a decimal, like 0.900 or 0.999", 0, 1),
    "weight_g": _number("Standard weight of one coin in grams", 0, 10000),
    "metal_oz": _number("Pure precious metal of the whole item in troy ounces, if printed (like 1 oz)", 0, 1000),
    "diameter_mm": _number("Standard diameter in millimetres", 0, 200),
    "edge": _text("Edge: Reeded, Plain, Lettered or Decorated"),
    "obverse_design": _text("Obverse (front) design"),
    "obverse_designer": _text("Obverse designer"),
    "reverse_design": _text("Reverse (back) design"),
    "reverse_designer": _text("Reverse designer"),
    "grading_service": _choice("Grading company named on a holder label", GRADING_SERVICES),
    "cert_number": _text("Cert number printed on a grading holder label"),
    "pieces_in_set": _number("How many coins are in the set", 1, 100, 1),
    "mint_product_code": _text("Mint product code printed on a set's package, like 21RH"),
    "contents": _text("Coins in the set, one per line"),
}
_EXTRA_STRUCTURE = {
    "label_text": _text("All other text you can read on labels, packages, flips or bags, word for word, one item per line"),
    "product_number": _text("A seller's product or item number printed on a bag, flip or package, like an APMEX number"),
}

_PHOTO_INSTRUCTIONS = """You are helping catalog a coin collection. The photos show one item: a coin, a packaged coin set, a coin in a flip, bag or plastic holder, or a coin in a grading company holder (slab).
Read only what you can see: printed text on labels, packages, flips and bags, and the date, mint mark, denomination and design on the coin.
Fill a field only when you can read it or it follows plainly from what you read (for example the series from the design). Leave out any field you are unsure of. Do not guess.
Never give a grade, condition, designation or value, even if a label shows one.
Copy any other printed text into label_text, and a seller's product or item number into product_number."""

_GAP_INSTRUCTIONS = """You are helping fill in missing details for one item in a coin collection.
Known details (JSON): {known}
Suggest values only for these missing fields: {wanted}.
Suggest a value only when it follows with high confidence from the known details, such as standard United States Mint specifications for that coin type and year, the series name, or the designers. Leave out any field you are unsure of. Do not guess a mint mark.
Never give a grade, condition or value."""


def item_context(coin: dict[str, Any]) -> dict[str, Any]:
    """What the AI may be told about an item: no PCGS data, prices, places or notes."""
    from_pcgs = set(coin.get("pcgs_fields") or [])
    out: dict[str, Any] = {}
    for key in CONTEXT_KEYS:
        if key in PCGS_KEYS or key in from_pcgs:
            continue
        value = coin.get(key)
        if value in (None, "", []):
            continue
        out[key] = value
    return out


def _empty(value: Any) -> bool:
    return value in (None, "", [], False)


def gap_keys(coin: dict[str, Any]) -> list[str]:
    """Missing details the AI could suggest for this item."""
    is_set = (coin.get("item_type") or "Coin") != "Coin"
    from_pcgs = set(coin.get("pcgs_fields") or [])
    keys = []
    for key in GAP_KEYS:
        if key in SET_ONLY and not is_set:
            continue
        if is_set and key in ("mint_mark", "edge", "diameter_mm", "weight_g", "fineness", "obverse_design",
                              "obverse_designer", "reverse_design", "reverse_designer"):
            continue
        if key in from_pcgs or not _empty(coin.get(key)):
            continue
        keys.append(key)
    return keys


def can_suggest(coin: dict[str, Any]) -> bool:
    """True when the item has enough to go on and something is missing."""
    known = item_context(coin)
    basis = known.get("title") or (known.get("year") and known.get("denomination")) or known.get("series")
    return bool(basis) and bool(gap_keys(coin))


# ---- reading the answer --------------------------------------------------------


def _pick(value: str, options: list[str]) -> str | None:
    low = value.strip().lower()
    for option in options:
        if option.lower() == low:
            return option
    return None


def _denomination(value: str) -> str:
    text = value.strip()
    known = _pick(text, US_DENOMINATIONS)
    if known:
        return known
    low = text.lower().rstrip(".")
    return _DENOM_WORDS.get(low, text)


def _mint_mark(value: str) -> str | None:
    text = value.strip().strip('"').strip()
    low = text.lower()
    if low in ("none", "no mint mark", "no mintmark", "n/a", "-", "philadelphia (none)"):
        return "None"
    upper = text.upper()
    if upper in ("P", "D", "S", "O", "CC", "W", "C"):
        return upper
    return _pick(text, MINT_MARKS)


def clean_answer(data: Any, allowed: tuple[str, ...] | frozenset[str]) -> tuple[dict[str, Any], dict[str, str]]:
    """The AI's answer as catalog values, and the extra text it read.

    Anything the catalog doesn't take, the AI wasn't asked for, or that looks
    like a grade or a value is dropped.
    """
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            data = {}
    if not isinstance(data, dict):
        data = {}
    raw: dict[str, Any] = {}
    for key in allowed:
        if key not in AI_KEYS or key not in data:
            continue
        value = data[key]
        if isinstance(value, str):
            value = value.strip()
            if value.lower() in ("", "unknown", "n/a", "none visible", "not visible", "null"):
                continue
        if value in (None, "", []):
            continue
        if key == "contents" and isinstance(value, list):
            value = "\n".join(str(v).strip() for v in value if str(v).strip())
        if isinstance(value, list | dict):
            continue
        if key == "denomination":
            value = _denomination(str(value))
        elif key == "mint_mark":
            value = _mint_mark(str(value))
            if value is None:
                continue
        elif key in ("item_type", "composition", "grading_service", "strike_type"):
            options = {"item_type": ITEM_TYPES, "composition": COMPOSITIONS, "grading_service": GRADING_SERVICES, "strike_type": STRIKES}[key]
            value = _pick(str(value), options)
            if value is None:
                continue
        elif key == "year":
            match = re.search(r"\d{4}", str(value))
            if not match or not 1700 <= int(match.group()) <= datetime.now().year + 1:
                continue
            value = int(match.group())
        elif key == "fineness":
            try:
                num = float(str(value).replace("%", ""))
            except ValueError:
                continue
            if num > 1:
                num = num / 1000 if num > 100 else num / 100
            if not 0 < num <= 1:
                continue
            value = round(num, 4)
        elif _FIELD_TYPES.get(key) in ("int", "number"):
            match = re.search(r"\d+(\.\d+)?", str(value).replace(",", ""))
            if not match:
                continue
            value = float(match.group())
            if value <= 0:
                continue
        elif key == "cert_number":
            value = re.sub(r"[^\w\-]", "", str(value))[:30]
            if len(value) < 4:
                continue
        else:
            value = str(value)[:2000 if key == "contents" else 200]
        raw[key] = value
    # The catalog's own checks (numbers, lists) as for any saved coin.
    cleaned = clean_coin({**raw, "item_type": raw.get("item_type", "Other set" if SET_ONLY & raw.keys() else "Coin")})
    fields = {k: cleaned[k] for k in raw if k in cleaned}
    extra = {}
    for key in ("label_text", "product_number"):
        value = data.get(key)
        if isinstance(value, list):
            value = "\n".join(str(v) for v in value)
        if isinstance(value, str) and value.strip() and value.strip().lower() not in ("none", "n/a", "unknown"):
            extra[key] = value.strip()[:1500]
    return fields, extra


# ---- asking --------------------------------------------------------------------


async def _generate(hass: HomeAssistant, entity_id: str, task_name: str, instructions: str,
                    structure: dict[str, Any], attachments: list[dict[str, str]] | None = None) -> Any:
    payload: dict[str, Any] = {
        "task_name": task_name,
        "entity_id": entity_id,
        "instructions": instructions,
        "structure": structure,
    }
    if attachments:
        payload["attachments"] = attachments
    try:
        async with asyncio.timeout(AI_TIMEOUT):
            response = await hass.services.async_call(
                AI_DOMAIN, "generate_data", payload, blocking=True, return_response=True
            )
    except TimeoutError as err:
        raise AiError(f"The AI didn't answer within {AI_TIMEOUT // 60} minutes. Try again, or try a smaller or faster model.") from err
    except ServiceNotFound as err:
        raise AiError("Home Assistant's AI Task isn't set up") from err
    except HomeAssistantError as err:
        raise AiError(f"The AI couldn't do it: {err}") from err
    return (response or {}).get("data")


def _labels(keys: list[str]) -> str:
    return ", ".join(f"{k} ({_FIELD_LABELS.get(k, k)})" for k in keys)


async def read_photos(hass: HomeAssistant, status: dict[str, Any], attachments: list[dict[str, str]],
                      title: str | None = None) -> dict[str, Any]:
    """Details read from photos of one item."""
    if not status.get("available"):
        raise AiError("No AI is set up for Coin Catalog")
    if not status.get("photos"):
        raise AiError(f"{status.get('name') or 'The AI'} can't read photos. Pick an AI that can under Coin Catalog's Configure screen.")
    structure = {**{k: _STRUCTURE[k] for k in PHOTO_KEYS}, **_EXTRA_STRUCTURE}
    instructions = _PHOTO_INSTRUCTIONS
    if title:
        instructions += f"\nThe owner calls this item: {title[:120]}"
    data = await _generate(hass, status["entity_id"], "Coin Catalog: read photo", instructions, structure, attachments)
    fields, extra = clean_answer(data, PHOTO_KEYS)
    return {"fields": fields, **extra, "ai": status.get("name")}


async def suggest_gaps(hass: HomeAssistant, status: dict[str, Any], coin: dict[str, Any],
                       attachments: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Suggestions for one item's missing details."""
    if not status.get("available"):
        raise AiError("No AI is set up for Coin Catalog")
    keys = gap_keys(coin)
    if not keys:
        return {"fields": {}, "ai": status.get("name")}
    known = item_context(coin)
    instructions = _GAP_INSTRUCTIONS.format(known=json.dumps(known, ensure_ascii=False, default=str), wanted=_labels(keys))
    if attachments:
        instructions += "\nPhotos of the item are attached; use what you can read on them."
    structure = {k: _STRUCTURE[k] for k in keys}
    data = await _generate(hass, status["entity_id"], "Coin Catalog: missing details", instructions, structure,
                           attachments if attachments and status.get("photos") else None)
    fields, _extra = clean_answer(data, tuple(keys))
    return {"fields": {k: v for k, v in fields.items() if _empty(coin.get(k))}, "ai": status.get("name")}


# ---- photos for the AI -----------------------------------------------------------


def tmp_dir(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(DOMAIN, AI_TMP_DIR))


def _small_jpeg(content: bytes) -> bytes:
    """A JPEG no larger than AI_PHOTO_SIZE a side: big enough to read a label,
    small enough for any AI to take."""
    from PIL import Image, ImageOps, UnidentifiedImageError  # Pillow ships with Home Assistant

    try:
        with Image.open(io.BytesIO(content)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((AI_PHOTO_SIZE, AI_PHOTO_SIZE))
            out = io.BytesIO()
            img.convert("RGB").save(out, "JPEG", quality=88)
            return out.getvalue()
    except (UnidentifiedImageError, OSError) as err:
        raise AiError("That photo isn't one the app can read. Use a JPEG, PNG or WebP photo.") from err


class PhotoBatch:
    """Small copies of photos for one AI request, deleted afterwards."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.token = secrets.token_hex(12)
        self.folder = tmp_dir(hass) / self.token
        self.count = 0

    def _write(self, content: bytes) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / f"{self.count}.jpg").write_bytes(_small_jpeg(content))

    async def add_bytes(self, content: bytes) -> None:
        if self.count >= MAX_AI_PHOTOS:
            return
        await self.hass.async_add_executor_job(self._write, content)
        self.count += 1

    async def add_file(self, path: Path) -> None:
        if self.count >= MAX_AI_PHOTOS:
            return
        content = await self.hass.async_add_executor_job(path.read_bytes)
        await self.add_bytes(content)

    def attachments(self) -> list[dict[str, str]]:
        return [
            {"media_content_id": f"media-source://{DOMAIN}/{AI_TMP_DIR}/{self.token}/{n}.jpg", "media_content_type": "image/jpeg"}
            for n in range(self.count)
        ]

    async def cleanup(self) -> None:
        await self.hass.async_add_executor_job(shutil.rmtree, self.folder, True)


def clear_tmp(hass: HomeAssistant) -> None:
    """Remove photo copies a restart interrupted."""
    shutil.rmtree(tmp_dir(hass), ignore_errors=True)
