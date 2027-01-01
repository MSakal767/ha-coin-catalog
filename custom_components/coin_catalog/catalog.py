"""The catalog: storage, value refresh and change notifications."""

from __future__ import annotations

import asyncio
import csv
import io
import ipaddress
import json
import logging
import re
import shutil
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import ai
from .api import ApiError, MetalsClient, NumistaClient, PcgsClient, UpcItemDbClient
from .const import (
    CONF_MANUAL_GOLD,
    CONF_MANUAL_PLATINUM,
    CONF_MANUAL_SILVER,
    CONF_METALS_KEY,
    CONF_NUMISTA_KEY,
    CONF_PCGS_DAILY_BUDGET,
    CONF_PCGS_TOKEN,
    CONF_UPC_LOOKUP,
    DEFAULT_PCGS_DAILY_BUDGET,
    HELD_STATUSES,
    NUMISTA_DETAILS_PER_SEARCH,
    NUMISTA_MAX_CONCURRENT,
    NUMISTA_MONTHLY_LIMIT,
    PCGS_DAILY_LIMIT,
    PCGS_LOGO_FILES,
    SIGNAL_UPDATED,
    STORAGE_KEY,
    STORAGE_VERSION,
    UPC_CACHE_MAX,
    UPC_DAILY_LIMIT,
    UPC_MISS_DAYS,
    VERSION,
)
from .models import (
    FIELD_KEYS,
    GRADING_SERVICES,
    ITEM_TYPES,
    OPEN_SUBMISSION,
    PCGS_CREDIT,
    PCGS_DETAIL_FIELDS,
    PCGS_LINK,
    PCGS_LINK_RE,
    PCGS_OWN_USE_NOTE,
    PCGS_VALUE_KEYS,
    PHOTO_SLOTS,
    SUBMISSION_REQUESTS,
    SUBMISSION_STATUSES,
    Spot,
    clean_coin,
    enrich,
    has_pcgs_data,
    new_mint_set,
    stats,
)
from .backup import FORMAT as BACKUP_FORMAT
from .backup import FORMAT_VERSION as BACKUP_FORMAT_VERSION
from .backup import ID_RE as BACKUP_ID_RE
from .backup import read_backup, write_backup
from .package import gtin_key, guess_from_title, normalize_gtin, package_template

HISTORY_MAX_DAYS = 3700  # about ten years of daily points
PACKAGE_PHOTO_MAX_BYTES = 8 * 1024 * 1024
# An id in the form this app makes (an item from another copy of the catalog).
NEW_ID_RE = re.compile(r"^[0-9a-f]{12}$")

_LOGGER = logging.getLogger(__name__)


class Catalog:
    """Holds the coins and sets, and keeps values fresh."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.data: dict[str, Any] = {}
        self.photo_dir = Path(hass.config.path("coin_catalog", "photos"))
        self._numista_limit = asyncio.Semaphore(NUMISTA_MAX_CONCURRENT)
        self._stats: dict[str, Any] | None = None

    # ---- setup and storage -------------------------------------------------

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        self.data = stored or {}
        self.data.setdefault("coins", {})
        self.data.setdefault("sets", {})
        self.data.setdefault("submissions", {})
        meta = self.data.setdefault("meta", {})
        meta.setdefault("pcgs_calls", {"date": None, "count": 0})
        meta.setdefault("spot", {})
        meta.setdefault("last_refresh", None)
        meta.setdefault("last_refresh_note", None)
        meta.setdefault("numista", {})
        meta.setdefault("history", [])
        # Package barcodes: what each one held when it was last saved here,
        # UPCitemdb's answers, and today's count of UPCitemdb lookups.
        meta.setdefault("packages", {})
        meta.setdefault("upc_cache", {})
        meta.setdefault("upc_calls", {"date": None, "count": 0, "left": None})

    async def _save(self) -> None:
        # Totals are worked out once per change and shared by the sensors,
        # the value history and the Coins page.
        self._stats = None
        self._record_history()
        await self._store.async_save(self.data)
        self._notify()

    # ---- value history -------------------------------------------------------

    def _record_history(self) -> None:
        """Keep one point a day (local date) of the collection's totals.

        Today's point is rewritten on every change, so it ends the day with
        the day's last totals. Home Assistant's own statistics also keep the
        sensors' history for dashboards.
        """
        if "coins" not in self.data:
            return
        totals = self.stats()
        point = {
            "d": dt_util.now().date().isoformat(),
            "v": totals["total_value"],
            # Part of the value that came from PCGS, so it can be taken out.
            "p": totals["pcgs_value_part"],
            "c": totals["total_cost"],
            "m": totals["melt_value"],
            "n": totals["coin_count"] + totals["mint_set_count"],
        }
        history = self.data["meta"].setdefault("history", [])
        if history and history[-1]["d"] == point["d"]:
            history[-1] = point
        else:
            history.append(point)
        del history[:-HISTORY_MAX_DAYS]

    def history(self, days: int | None = None) -> list[dict[str, Any]]:
        points = self.data["meta"].get("history", [])
        if not days:
            return list(points)
        start = (dt_util.now().date() - timedelta(days=days)).isoformat()
        return [p for p in points if p["d"] >= start]

    @callback
    def _notify(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    @property
    def options(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    # ---- spot prices and totals -------------------------------------------

    @property
    def spot(self) -> Spot:
        live = self.data["meta"].get("spot", {})
        opts = self.options

        fed: list[str] = []

        def pick(name: str, manual_key: str) -> float | None:
            manual = opts.get(manual_key)
            if manual:
                return float(manual)
            if live.get(name):
                fed.append(name)
            return live.get(name)

        prices = {
            "gold": pick("gold", CONF_MANUAL_GOLD),
            "silver": pick("silver", CONF_MANUAL_SILVER),
            "platinum": pick("platinum", CONF_MANUAL_PLATINUM),
        }
        return Spot(**prices, from_feed=bool(fed))

    def stats(self) -> dict[str, Any]:
        """Collection totals. The sums over every item are worked out once per
        change; the rest (spot prices, lookups left) is cheap and read fresh."""
        if self._stats is None:
            self._stats = stats(list(self.data["coins"].values()), self.data["sets"], self.spot)
        result = dict(self._stats)
        spot = self.spot
        meta = self.data["meta"]
        result.update(
            {
                "gold_spot": spot.gold,
                "silver_spot": spot.silver,
                "platinum_spot": spot.platinum,
                "spot_updated": meta["spot"].get("updated"),
                "spot_from_feed": spot.from_feed,
                "pcgs_calls_left": self.pcgs_calls_left() if self.options.get(CONF_PCGS_TOKEN) else None,
                "numista_requests_left": self.numista_requests_left() if self.options.get(CONF_NUMISTA_KEY) else None,
                "upc_lookups_left": self.upc_lookups_left() if self.upc_lookup_on else None,
                "grading_open": self.grading_open(),
                "last_refresh": meta.get("last_refresh"),
                "last_refresh_note": meta.get("last_refresh_note"),
            }
        )
        return result

    def snapshot(self) -> dict[str, Any]:
        spot = self.spot
        return {
            "coins": [enrich(c, spot) for c in self.data["coins"].values()],
            "sets": [dict(s, id=k) for k, s in self.data["sets"].items()],
            "submissions": [dict(s, id=k) for k, s in self.data["submissions"].items()],
            "stats": self.stats(),
            "version": VERSION,
            "sources": {
                "pcgs": bool(self.options.get(CONF_PCGS_TOKEN)),
                "numista": bool(self.options.get(CONF_NUMISTA_KEY)),
                "metals": bool(self.options.get(CONF_METALS_KEY)),
                "upc": self.upc_lookup_on,
            },
            "ai": self.ai,
        }

    # ---- coins ---------------------------------------------------------------

    async def save_coin(self, raw: dict[str, Any], coin_id: str | None = None) -> str:
        coin = clean_coin(raw)
        if not coin.get("title"):
            raise ValueError("A coin needs a title")
        now = dt_util.utcnow().isoformat()
        if coin_id and coin_id in self.data["coins"]:
            _carry_app_values(self.data["coins"][coin_id], coin)
        else:
            coin_id = uuid.uuid4().hex[:12]
            coin["created"] = now
        # A PCGS lookup made in the coin window (sent by the Coins page).
        found = raw.get("pcgs")
        if isinstance(found, dict):
            value = found.get("pcgs_value")
            if isinstance(value, int | float) and not isinstance(value, bool) and value >= 0:
                coin["pcgs_value"] = float(value)
                date = str(found.get("pcgs_value_date") or "")
                coin["pcgs_value_date"] = date if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) else dt_util.now().date().isoformat()
            link = str(found.get("pcgs_link") or "").strip()
            if PCGS_LINK_RE.match(link):
                coin["pcgs_link"] = link
        # Which details came from a PCGS lookup (sent by the Coins page).
        if isinstance(raw.get("pcgs_fields"), list):
            coin["pcgs_fields"] = [f for f in PCGS_DETAIL_FIELDS if f in raw["pcgs_fields"]]
        if "pcgs_fields" in coin:
            coin["pcgs_fields"] = [f for f in coin["pcgs_fields"] if f in coin]
            if not coin["pcgs_fields"]:
                del coin["pcgs_fields"]
        coin["id"] = coin_id
        coin["updated"] = now
        coin.setdefault("photos", [])
        self.data["coins"][coin_id] = coin
        self._remember_package(coin, coin_id, now)
        await self._save()
        return coin_id

    def _remember_package(self, coin: dict[str, Any], coin_id: str, now: str) -> None:
        """Keep what this package holds, so the next copy scanned fills in.

        Kept even if the item is later deleted or sold.
        """
        code = normalize_gtin(coin.get("package_barcode"))
        if not code:
            return
        coin["package_barcode"] = code
        self.data["meta"]["packages"][gtin_key(code)] = {
            "template": package_template(coin),
            "title": coin.get("title"),
            "coin_id": coin_id,
            "updated": now,
        }

    async def remove_pcgs_data(self) -> dict[str, int]:
        """Delete every stored PCGS value and PCGS-filled detail.

        For when the PCGS agreement ends. History points keep their value
        minus the PCGS part; points from before 0.6, which don't record that
        part, are deleted. PCGS numbers, grades and cert numbers stay, since
        they are printed on the owner's own holders.
        """
        coins = details = 0
        for coin in self.data["coins"].values():
            touched = False
            for key in PCGS_VALUE_KEYS:
                if coin.pop(key, None) is not None:
                    touched = True
            if str(coin.get("value_source") or "").lower() == "pcgs":
                coin["value_source"] = "Auto"
                touched = True
            for key in coin.pop("pcgs_fields", []):
                if coin.pop(key, None) is not None:
                    details += 1
                    touched = True
            coins += touched
        history = self.data["meta"].get("history", [])
        kept = []
        for point in history:
            if "p" not in point:
                continue
            point = dict(point)
            point["v"] = round(point["v"] - (point.pop("p") or 0), 2)
            point["p"] = 0
            kept.append(point)
        removed_points = len(history) - len(kept)
        self.data["meta"]["history"] = kept
        await self._save()
        return {"coins": coins, "details": details, "history_points_removed": removed_points}

    def _insert(self, coin: dict[str, Any], coin_id: str | None = None) -> str:
        now = dt_util.utcnow().isoformat()
        coin_id = coin_id or uuid.uuid4().hex[:12]
        coin.update({"id": coin_id, "created": now, "updated": now, "photos": []})
        self.data["coins"][coin_id] = coin
        return coin_id

    async def add_mint_sets(
        self, item_type: str, from_year: int, to_year: int, price_paid: float | None = None
    ) -> list[str]:
        """One packaged set per year, e.g. Uncirculated Mint Sets 2010 to 2026."""
        if item_type not in ITEM_TYPES or item_type == "Coin":
            raise ValueError("Pick a set type")
        if to_year < from_year:
            from_year, to_year = to_year, from_year
        if to_year - from_year > 150:
            raise ValueError("That is more than 150 years")
        existing = {
            (c.get("item_type"), c.get("year"))
            for c in self.data["coins"].values()
            if c.get("status", "owned") != "sold"
        }
        ids = []
        for year in range(from_year, to_year + 1):
            if (item_type, year) in existing:
                continue
            ids.append(self._insert(new_mint_set(item_type, year, price_paid=price_paid)))
        await self._save()
        return ids

    async def copy_for_next_year(self, coin_id: str) -> str:
        """Same set, next year: keeps type, packaging and where bought; clears the rest."""
        old = self.data["coins"].get(coin_id)
        if old is None:
            raise ValueError("That item is not in the catalog")
        keep = (
            "item_type", "country", "issuer", "original_packaging", "certificate_kept",
            "outer_box", "pieces_in_set", "composition", "storage_location", "status",
            "quantity", "purchase_place", "seller", "value_source", "set_id", "denomination", "series",
        )
        year = int(old.get("year") or dt_util.now().year) + 1
        coin = {k: old[k] for k in keep if k in old}
        coin["year"] = year
        if old.get("item_type", "Coin") != "Coin":
            coin["title"] = f"{year} {old['item_type']}"
        else:
            title = str(old.get("title", ""))
            coin["title"] = title.replace(str(year - 1), str(year)) if str(year - 1) in title else f"{year} {title}".strip()
        coin_id = self._insert(clean_coin(coin))
        await self._save()
        return coin_id

    async def delete_coin(self, coin_id: str) -> None:
        self.data["coins"].pop(coin_id, None)
        for sub in self.data["submissions"].values():
            sub["items"] = [i for i in sub.get("items", []) if i.get("coin_id") != coin_id]
        folder = self.photo_dir / coin_id
        # All disk work, the check for a missing folder included, runs in the executor.
        await self.hass.async_add_executor_job(lambda: shutil.rmtree(folder, ignore_errors=True))
        await self._save()

    # ---- photos --------------------------------------------------------------

    def photo_path(self, coin_id: str, slot: str) -> Path | None:
        if slot not in PHOTO_SLOTS or coin_id not in self.data["coins"]:
            return None
        return self.photo_dir / coin_id / f"{slot}.jpg"

    async def add_photo(self, coin_id: str, slot: str, content: bytes) -> None:
        path = self.photo_path(coin_id, slot)
        if path is None:
            raise ValueError("Unknown coin or photo slot")

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

        await self.hass.async_add_executor_job(write)
        photos = self.data["coins"][coin_id].setdefault("photos", [])
        if slot not in photos:
            photos.append(slot)
        await self._save()

    async def delete_photo(self, coin_id: str, slot: str) -> None:
        path = self.photo_path(coin_id, slot)
        if path is None:
            return
        await self.hass.async_add_executor_job(lambda: path.unlink(missing_ok=True))
        photos = self.data["coins"][coin_id].get("photos", [])
        if slot in photos:
            photos.remove(slot)
        await self._save()

    # ---- sets ----------------------------------------------------------------

    async def save_set(self, name: str, target: int | None, notes: str | None, set_id: str | None) -> str:
        set_id = set_id or uuid.uuid4().hex[:8]
        self.data["sets"][set_id] = {"name": name.strip(), "target": target or 0, "notes": notes or ""}
        await self._save()
        return set_id

    async def delete_set(self, set_id: str) -> None:
        self.data["sets"].pop(set_id, None)
        for coin in self.data["coins"].values():
            if coin.get("set_id") == set_id:
                coin.pop("set_id")
        await self._save()

    # ---- grading submissions -------------------------------------------------

    def _clean_submission(self, raw: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
        def text(key: str) -> str | None:
            value = str(raw.get(key) or "").strip()
            return value or None

        def money(value: Any) -> float | None:
            try:
                return round(float(value), 2) if value not in (None, "") else None
            except (TypeError, ValueError):
                return None

        statuses = [s["value"] for s in SUBMISSION_STATUSES]
        sub: dict[str, Any] = {
            "service": raw.get("service") if raw.get("service") in GRADING_SERVICES else "Other",
            "status": raw.get("status") if raw.get("status") in statuses else "preparing",
        }
        for key in ("number", "tier", "date_sent", "date_received", "date_shipped_back",
                    "date_returned", "tracking_out", "tracking_back", "notes"):
            if value := text(key):
                sub[key] = value
        for key in ("shipping_cost", "insurance_cost", "other_fees"):
            if (value := money(raw.get(key))) is not None:
                sub[key] = value
        applied = {i.get("coin_id") for i in (old or {}).get("items", []) if i.get("applied")}
        items = []
        for item in raw.get("items") or []:
            coin_id = item.get("coin_id")
            if coin_id not in self.data["coins"] or any(i["coin_id"] == coin_id for i in items):
                continue
            clean: dict[str, Any] = {
                "coin_id": coin_id,
                "request": item.get("request") if item.get("request") in SUBMISSION_REQUESTS else "Grading",
            }
            for key in ("declared_value", "fee"):
                if (value := money(item.get(key))) is not None:
                    clean[key] = value
            try:
                grade = int(item.get("result_grade"))
                if 1 <= grade <= 70:
                    clean["result_grade"] = grade
            except (TypeError, ValueError):
                pass
            for key in ("result_designation", "result_cert", "result_notes"):
                if value := str(item.get(key) or "").strip():
                    clean[key] = value
            if item.get("result_details"):
                clean["result_details"] = True
            if coin_id in applied:
                clean["applied"] = True
            items.append(clean)
        sub["items"] = items
        sub["created"] = (old or {}).get("created") or dt_util.utcnow().isoformat()
        return sub

    async def save_submission(self, raw: dict[str, Any], sub_id: str | None = None) -> str:
        if sub_id and sub_id not in self.data["submissions"]:
            raise ValueError("That grading submission is not in the catalog")
        old = self.data["submissions"].get(sub_id) if sub_id else None
        sub_id = sub_id or uuid.uuid4().hex[:8]
        self.data["submissions"][sub_id] = self._clean_submission(raw, old)
        await self._save()
        return sub_id

    async def delete_submission(self, sub_id: str) -> None:
        self.data["submissions"].pop(sub_id, None)
        await self._save()

    async def apply_submission_results(self, sub_id: str) -> int:
        """Copy grades and cert numbers back to the coins. Each coin once."""
        sub = self.data["submissions"].get(sub_id)
        if sub is None:
            raise ValueError("That grading submission is not in the catalog")
        changed = 0
        for item in sub["items"]:
            coin = self.data["coins"].get(item["coin_id"])
            if coin is None or item.get("applied"):
                continue
            if "result_grade" not in item and "result_cert" not in item and "fee" not in item:
                continue
            old_grade = coin.get("grade")
            if "result_grade" in item:
                coin["grade"] = item["result_grade"]
                coin["details_grade"] = bool(item.get("result_details"))
                coin["slabbed"] = True
                coin["grading_service"] = sub["service"]
                if item.get("result_designation"):
                    coin["designation"] = item["result_designation"]
            if item.get("result_cert"):
                coin["cert_number"] = item["result_cert"]
            if item.get("fee"):
                coin["extra_costs"] = round(float(coin.get("extra_costs") or 0) + item["fee"], 2)
            if coin.get("grade") != old_grade:
                coin.pop("pcgs_value", None)
                coin.pop("pcgs_value_date", None)
            item["applied"] = True
            changed += 1
        await self._save()
        return changed

    def grading_open(self) -> int:
        return sum(
            len(s.get("items", []))
            for s in self.data["submissions"].values()
            if s.get("status") in OPEN_SUBMISSION
        )

    # ---- CSV -----------------------------------------------------------------

    def export_csv(self, kind: str = "collection") -> str:
        spot = self.spot
        computed = ["value_each", "value_total", "value_from", "melt_total", "cost_basis", "gain"]
        buf = io.StringIO()
        rows = []
        for coin in self.data["coins"].values():
            status = coin.get("status", "owned")
            if kind == "wanted" and status != "wanted":
                continue
            if kind == "collection" and status not in HELD_STATUSES:
                continue
            rows.append(coin)
        if any(has_pcgs_data(c) for c in rows):
            # PCGS's agreement: its data isn't to be passed on, and wherever it
            # is used it carries PCGS's credit. Import skips these # lines.
            notes = csv.writer(buf)
            notes.writerow([f"# {PCGS_OWN_USE_NOTE}"])
            notes.writerow([f"# PCGS data from {PCGS_LINK}: {PCGS_CREDIT}"])
        writer = csv.DictWriter(buf, fieldnames=["id", *FIELD_KEYS, *computed], extrasaction="ignore")
        writer.writeheader()
        for coin in rows:
            row = enrich(coin, spot)
            writer.writerow({k: "; ".join(v) if isinstance(v, list) else v for k, v in row.items()})
        return buf.getvalue()

    def has_pcgs_data(self) -> bool:
        """True when any item holds PCGS data."""
        return any(has_pcgs_data(c) for c in self.data["coins"].values())

    def pcgs_logo_file(self) -> Path | None:
        """PCGS's logo file, if the owner has put one in config/coin_catalog/.

        Does file work, so it runs in an executor job.
        """
        for name in PCGS_LOGO_FILES:
            path = Path(self.hass.config.path("coin_catalog", name))
            if path.is_file():
                return path
        return None

    async def import_csv(self, text: str) -> dict[str, int]:
        """Add or update items from a CSV.

        A row whose id is an item already in the catalog (as in a CSV this app
        exported) updates that item, so importing an export again doesn't add
        everything twice. Only the columns the CSV has are changed. A row with
        no id, or an id the catalog doesn't have, is added as a new item, so
        two identical coins or sets always stay two items. If the same id is
        on two rows, the second row is added as a new item.
        """
        # Skip note lines starting with # before the header (an export with
        # PCGS data starts with two).
        lines = text.lstrip("\ufeff").splitlines(keepends=True)
        while lines and lines[0].lstrip().lstrip('"').startswith("#"):
            lines.pop(0)
        reader = csv.DictReader(io.StringIO("".join(lines)))
        columns = {(k or "").strip() for k in (reader.fieldnames or [])}
        changeable = [k for k in FIELD_KEYS if k in columns and k not in PCGS_VALUE_KEYS]
        added = updated = skipped = 0
        seen: set[str] = set()
        now = dt_util.utcnow().isoformat()
        for row in reader:
            row = {(k or "").strip(): v for k, v in row.items()}
            row_id = str(row.get("id") or "").strip()
            if row_id in self.data["coins"] and row_id not in seen:
                seen.add(row_id)
                self._update_from_row(row_id, row, changeable, now)
                updated += 1
                continue
            coin = clean_coin(row)
            if not coin.get("title"):
                parts = [str(coin.get(k, "")) for k in ("year", "mint_mark", "denomination")]
                title = " ".join(p for p in parts if p).strip()
                if not title:
                    skipped += 1
                    continue
                coin["title"] = title
            # An id from another copy of this catalog is kept, so importing
            # the same file there again later updates instead of adding.
            keep_id = row_id if NEW_ID_RE.match(row_id) and row_id not in self.data["coins"] else None
            coin_id = self._insert(coin, keep_id)
            if keep_id:
                seen.add(keep_id)
            self._remember_package(coin, coin_id, now)
            added += 1
        await self._save()
        return {"imported": added + updated, "added": added, "updated": updated, "skipped": skipped}

    def _update_from_row(self, coin_id: str, row: dict[str, Any], columns: list[str], now: str) -> None:
        old = self.data["coins"][coin_id]
        cleaned = clean_coin(row)
        merged = {k: v for k, v in old.items() if k in FIELD_KEYS}
        for key in columns:
            if key in cleaned:
                merged[key] = cleaned[key]
            else:
                merged.pop(key, None)
        if not merged.get("title"):
            merged["title"] = old.get("title")
        coin = clean_coin(merged)
        _carry_app_values(old, coin)
        coin["id"] = coin_id
        coin["updated"] = now
        coin.setdefault("photos", [])
        self.data["coins"][coin_id] = coin
        self._remember_package(coin, coin_id, now)

    # ---- small edits -----------------------------------------------------------

    async def set_value(self, coin_id: str, field: str, value: float | None) -> None:
        """Set My value or Red Book value on one item (from the report check)."""
        coin = self.data["coins"].get(coin_id)
        if coin is None:
            raise ValueError("That item is not in the catalog")
        if field not in ("manual_value", "redbook_value"):
            raise ValueError("Only My value or Red Book value can be set here")
        if value is None:
            coin.pop(field, None)
        else:
            if value < 0:
                raise ValueError("A value can't be below zero")
            coin[field] = round(float(value), 2)
        coin["updated"] = dt_util.utcnow().isoformat()
        await self._save()

    # ---- AI help (through Home Assistant's own AI Task) ----------------------------

    @property
    def ai(self) -> dict[str, Any]:
        """Which AI the app would use, and whether it reads photos."""
        return ai.ai_status(self.hass, self.options)

    async def _item_photos(self, batch: ai.PhotoBatch, coin_id: str) -> None:
        coin = self.data["coins"].get(coin_id) or {}
        for slot in PHOTO_SLOTS:
            if slot in (coin.get("photos") or []):
                path = self.photo_path(coin_id, slot)
                if path and await self.hass.async_add_executor_job(path.is_file):
                    await batch.add_file(path)

    async def ai_read_photos(self, uploads: list[bytes], coin_id: str | None = None, title: str | None = None) -> dict[str, Any]:
        """Details the AI reads from new photos, or the item's saved photos."""
        status = self.ai
        if coin_id is not None and coin_id not in self.data["coins"]:
            raise ValueError("That item is not in the catalog")
        batch = ai.PhotoBatch(self.hass)
        try:
            for content in uploads:
                await batch.add_bytes(content)
            if not uploads and coin_id:
                await self._item_photos(batch, coin_id)
            if not batch.count:
                raise ai.AiError("There's no photo to read. Add one first.")
            return await ai.read_photos(self.hass, status, batch.attachments(), title)
        finally:
            await batch.cleanup()

    async def ai_suggest(self, coin_id: str, use_photos: bool = True) -> dict[str, Any]:
        """Suggestions for one saved item's missing details. Nothing is saved."""
        coin = self.data["coins"].get(coin_id)
        if coin is None:
            raise ValueError("That item is not in the catalog")
        status = self.ai
        batch = ai.PhotoBatch(self.hass)
        try:
            if use_photos and status.get("photos"):
                await self._item_photos(batch, coin_id)
            result = await ai.suggest_gaps(self.hass, status, coin, batch.attachments() or None)
        finally:
            await batch.cleanup()
        result["coin_id"] = coin_id
        return result

    async def ai_fill(self, coin_id: str, fields: dict[str, Any], note: str | None = None) -> list[str]:
        """Save the AI suggestions the owner ticked, into empty fields only."""
        coin = self.data["coins"].get(coin_id)
        if coin is None:
            raise ValueError("That item is not in the catalog")
        wanted = {k: v for k, v in (fields or {}).items() if k in ai.AI_KEYS and ai._empty(coin.get(k))}
        if not wanted and not note:
            return []
        merged = {**coin, **wanted}
        if note:
            note = str(note).strip()[:1500]
            merged["notes"] = f"{coin['notes']}\n{note}" if coin.get("notes") else note
        cleaned = clean_coin(merged)
        filled = [k for k in wanted if k in cleaned and cleaned[k] != coin.get(k)]
        for key in filled:
            coin[key] = cleaned[key]
        if note and cleaned.get("notes") != coin.get("notes"):
            coin["notes"] = cleaned["notes"]
            filled.append("notes")
        if filled:
            coin["updated"] = dt_util.utcnow().isoformat()
            await self._save()
        return filled

    # ---- full backup -------------------------------------------------------------

    def backup_content(self) -> dict[str, Any]:
        """Everything the catalog holds, for the backup file."""
        meta = self.data["meta"]
        return {
            "format": BACKUP_FORMAT,
            "format_version": BACKUP_FORMAT_VERSION,
            "app_version": VERSION,
            "created": dt_util.utcnow().isoformat(),
            "coins": self.data["coins"],
            "sets": self.data["sets"],
            "submissions": self.data["submissions"],
            "history": meta.get("history", []),
            "packages": meta.get("packages", {}),
            **({"pcgs_notice": f"{PCGS_OWN_USE_NOTE} PCGS data from {PCGS_LINK}: {PCGS_CREDIT}"} if self.has_pcgs_data() else {}),
        }

    async def write_backup(self, target: Path) -> int:
        content = json.loads(json.dumps(self.backup_content()))  # a copy, safe to read in a thread
        return await self.hass.async_add_executor_job(write_backup, target, content, self.photo_dir, PHOTO_SLOTS)

    async def restore_backup(self, source: Path, replace: bool = False) -> dict[str, int]:
        """Bring a backup back into the catalog. Nothing is deleted.

        Items, goals and grading submissions the catalog doesn't have are
        added, with their own ids, so the same backup can be restored twice
        without doubling anything. Ones it already has are kept as they are,
        unless replace is True; then the backup's copy replaces them. Photos
        are written for items that were added or replaced, and for any photo
        box that is empty now.
        """
        backup, photos = await self.hass.async_add_executor_job(read_backup, source, PHOTO_SLOTS)
        counts = {"added": 0, "replaced": 0, "kept": 0, "photos": 0, "goals": 0, "submissions": 0, "skipped": 0}

        def id_ok(key: Any) -> bool:
            return isinstance(key, str) and bool(BACKUP_ID_RE.match(key))

        # Goals first, so items can point at them.
        for set_id, raw in (backup.get("sets") or {}).items():
            if not id_ok(set_id) or not isinstance(raw, dict) or not str(raw.get("name") or "").strip():
                continue
            if set_id in self.data["sets"] and not replace:
                continue
            try:
                target = int(raw.get("target") or 0)
            except (TypeError, ValueError):
                target = 0
            self.data["sets"][set_id] = {"name": str(raw["name"]).strip(), "target": max(target, 0), "notes": str(raw.get("notes") or "")}
            counts["goals"] += 1

        now = dt_util.utcnow().isoformat()
        written: set[str] = set()
        for coin_id, raw in (backup.get("coins") or {}).items():
            if not id_ok(coin_id) or not isinstance(raw, dict):
                counts["skipped"] += 1
                continue
            if coin_id in self.data["coins"] and not replace:
                counts["kept"] += 1
                continue
            coin = clean_coin(raw)
            if not coin.get("title"):
                counts["skipped"] += 1
                continue
            if coin.get("set_id") and coin["set_id"] not in self.data["sets"]:
                coin.pop("set_id")
            _carry_app_values(_checked_app_values(raw), coin, stale_check=False)
            counts["replaced" if coin_id in self.data["coins"] else "added"] += 1
            old_photos = (self.data["coins"].get(coin_id) or {}).get("photos") or []
            coin["id"] = coin_id
            coin.setdefault("created", now)
            coin["updated"] = now
            coin["photos"] = [s for s in PHOTO_SLOTS if s in old_photos]
            self.data["coins"][coin_id] = coin
            self._remember_package(coin, coin_id, now)
            written.add(coin_id)

        # Photos: for items just restored, and for empty boxes of the rest.
        to_write = []
        for (coin_id, slot), content in photos.items():
            coin = self.data["coins"].get(coin_id)
            if coin is None:
                continue
            if coin_id in written or slot not in (coin.get("photos") or []):
                to_write.append((coin_id, slot, content))

        def write_all() -> None:
            for coin_id, slot, content in to_write:
                path = self.photo_dir / coin_id / f"{slot}.jpg"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                for thumb in (path.parent / "thumbs").glob(f"{slot}-*.jpg"):
                    thumb.unlink(missing_ok=True)

        await self.hass.async_add_executor_job(write_all)
        for coin_id, slot, _ in to_write:
            have = self.data["coins"][coin_id].setdefault("photos", [])
            if slot not in have:
                have.append(slot)
            counts["photos"] += 1

        for sub_id, raw in (backup.get("submissions") or {}).items():
            if not id_ok(sub_id) or not isinstance(raw, dict):
                continue
            if sub_id in self.data["submissions"] and not replace:
                continue
            self.data["submissions"][sub_id] = self._clean_submission(raw, raw)
            counts["submissions"] += 1

        # Value history: days the catalog has no point for.
        history = self.data["meta"].setdefault("history", [])
        have_days = {p.get("d") for p in history}
        for point in backup.get("history") or []:
            if (
                isinstance(point, dict)
                and isinstance(point.get("d"), str)
                and re.fullmatch(r"\d{4}-\d{2}-\d{2}", point["d"])
                and point["d"] not in have_days
                and all(isinstance(point.get(k), int | float) for k in ("v", "c"))
            ):
                history.append({k: point[k] for k in ("d", "v", "p", "c", "m", "n") if k in point})
                have_days.add(point["d"])
        history.sort(key=lambda p: p["d"])
        del history[:-HISTORY_MAX_DAYS]

        packages = self.data["meta"].setdefault("packages", {})
        for key, raw in (backup.get("packages") or {}).items():
            if isinstance(key, str) and re.fullmatch(r"\d{8,14}", key) and isinstance(raw, dict) and key not in packages:
                packages[key] = {
                    "template": package_template(clean_coin(raw.get("template") or {})),
                    "title": str(raw.get("title") or "") or None,
                    "coin_id": raw.get("coin_id") if id_ok(raw.get("coin_id")) else None,
                    "updated": str(raw.get("updated") or now),
                }

        await self._save()
        return counts

    # ---- outside lookups -----------------------------------------------------

    def _pcgs(self) -> PcgsClient:
        token = self.options.get(CONF_PCGS_TOKEN)
        if not token:
            raise ApiError("Add a PCGS token in the integration's settings first")
        return PcgsClient(async_get_clientsession(self.hass), token)

    def _numista(self) -> NumistaClient:
        key = self.options.get(CONF_NUMISTA_KEY)
        if not key:
            raise ApiError("Add a Numista API key in the integration's settings first")
        return NumistaClient(
            async_get_clientsession(self.hass), key, self._numista_limit, self._count_numista
        )

    # Numista's API terms count requests by calendar month and by calendar
    # day. Numista is in France and doesn't say which clock it uses, so these
    # counts use UTC. Only counts are kept here, never Numista's data.

    def _numista_usage(self) -> dict[str, Any]:
        now = dt_util.utcnow()
        month = now.strftime("%Y-%m")
        keep = {now.date().isoformat(), (now.date() - timedelta(days=1)).isoformat()}
        usage = self.data["meta"].setdefault("numista", {})
        if usage.get("month") != month:
            usage.update(month=month, requests=0, searches=0, details=0)
        usage["days"] = {d: v for d, v in usage.get("days", {}).items() if d in keep}
        return usage

    def _count_numista(self, kind: str, ok: bool) -> None:
        usage = self._numista_usage()
        usage["requests"] += 1
        if not ok or kind == "other":
            return
        field = "searches" if kind == "search" else "details"
        usage[field] += 1
        today = usage["days"].setdefault(
            dt_util.utcnow().date().isoformat(), {"searches": 0, "details": 0}
        )
        today[field] += 1

    def numista_requests_left(self) -> int:
        return max(NUMISTA_MONTHLY_LIMIT - self._numista_usage()["requests"], 0)

    def numista_details_left(self) -> int:
        """Detail lookups allowed now: 15 per search, both month to date and
        since the start of yesterday."""
        usage = self._numista_usage()
        window = usage["days"].values()
        w_searches = sum(d["searches"] for d in window)
        w_details = sum(d["details"] for d in window)
        return max(
            min(
                NUMISTA_DETAILS_PER_SEARCH * usage["searches"] - usage["details"],
                NUMISTA_DETAILS_PER_SEARCH * w_searches - w_details,
            ),
            0,
        )

    def _check_numista_room(self, requests: int, detail: bool = False) -> None:
        if self.numista_requests_left() < requests:
            raise ApiError(
                f"Numista's {NUMISTA_MONTHLY_LIMIT:,} requests for this month are used up"
            )
        if detail and self.numista_details_left() < 1:
            raise ApiError(
                "Numista allows 15 coin detail lookups for each search. "
                "Use Find on Numista first, then open the details"
            )

    def pcgs_calls_left(self) -> int:
        today = dt_util.now().date().isoformat()
        calls = self.data["meta"]["pcgs_calls"]
        used = calls["count"] if calls.get("date") == today else 0
        return max(PCGS_DAILY_LIMIT - used, 0)

    def _count_pcgs_call(self) -> None:
        today = dt_util.now().date().isoformat()
        calls = self.data["meta"]["pcgs_calls"]
        if calls.get("date") != today:
            calls["date"], calls["count"] = today, 0
        calls["count"] += 1

    def _check_pcgs_room(self) -> None:
        if self.pcgs_calls_left() <= 0:
            raise ApiError("PCGS's 100 lookups for today are used up")

    # ---- package barcodes (UPCitemdb) ------------------------------------------

    @property
    def upc_lookup_on(self) -> bool:
        return bool(self.options.get(CONF_UPC_LOOKUP, True))

    def _upc_calls(self) -> dict[str, Any]:
        today = dt_util.now().date().isoformat()
        calls = self.data["meta"].setdefault("upc_calls", {})
        if calls.get("date") != today:
            calls.update(date=today, count=0, left=None)
        return calls

    def upc_lookups_left(self) -> int:
        calls = self._upc_calls()
        mine = max(UPC_DAILY_LIMIT - calls["count"], 0)
        return min(mine, calls["left"]) if isinstance(calls.get("left"), int) else mine

    def _cached_package(self, key: str) -> dict[str, Any] | None:
        hit = self.data["meta"]["upc_cache"].get(key)
        if not hit:
            return None
        if not hit.get("found"):
            try:
                asked = datetime.fromisoformat(hit["at"])
            except (KeyError, TypeError, ValueError):
                return None
            if dt_util.utcnow() - asked > timedelta(days=UPC_MISS_DAYS):
                return None
        return hit

    def _cache_package(self, key: str, product: dict[str, Any] | None) -> dict[str, Any]:
        cache = self.data["meta"]["upc_cache"]
        entry = {"found": product is not None, "at": dt_util.utcnow().isoformat(), **(product or {})}
        cache.pop(key, None)
        cache[key] = entry
        while len(cache) > UPC_CACHE_MAX:
            cache.pop(next(iter(cache)))
        return entry

    async def package_lookup(self, text: str, upc_e: bool = False) -> dict[str, Any]:
        """What a package barcode holds: from this catalog first, then UPCitemdb.

        UPCitemdb is only asked about barcodes this catalog has never saved,
        and each answer is kept, so a barcode is looked up once.
        """
        code = normalize_gtin(text, upc_e)
        if not code:
            raise ValueError("That isn't a UPC or EAN barcode. Check the digits under the bars")
        key = gtin_key(code)
        have = sum(
            1 for c in self.data["coins"].values()
            if c.get("package_barcode") and normalize_gtin(c["package_barcode"]) == code
            and c.get("status", "owned") != "sold"
        )
        known = self.data["meta"]["packages"].get(key)
        if known:
            return {
                "barcode": code, "source": "catalog", "found": True, "have": have,
                "known_title": known.get("title"),
                "fields": {**known.get("template", {}), "package_barcode": code},
            }
        hit = self._cached_package(key)
        from_cache = hit is not None
        if hit is None:
            if not self.upc_lookup_on:
                return {"barcode": code, "source": "none", "found": False, "lookup_off": True,
                        "fields": {"package_barcode": code}}
            if self.upc_lookups_left() <= 0:
                raise ApiError("UPCitemdb's 100 free lookups for today are used up. Fill this one in by hand, or scan again tomorrow")
            calls = self._upc_calls()
            calls["count"] += 1
            try:
                product, left = await UpcItemDbClient(async_get_clientsession(self.hass)).lookup(code)
            except ApiError:
                await self._save()
                raise
            if left is not None:
                calls["left"] = left
            hit = self._cache_package(key, product)
            await self._save()
        result: dict[str, Any] = {"barcode": code, "source": "upcitemdb", "found": hit["found"],
                                  "from_cache": from_cache, "fields": {"package_barcode": code}}
        if hit["found"]:
            guess = guess_from_title(hit.get("title"), hit.get("brand"), code)
            result.update(
                fields={**guess, "package_barcode": code},
                package_title=hit.get("title"),
                brand=hit.get("brand"),
                images=list(hit.get("images") or []),
            )
        return result

    async def use_package_photo(self, coin_id: str, barcode: str, index: int = 0, slot: str = "obverse") -> None:
        """Save UPCitemdb's picture of a package as one of the item's photos.

        Only a picture UPCitemdb gave for this barcode can be fetched, and
        never one on this network.
        """
        if self.photo_path(coin_id, slot) is None:
            raise ValueError("Unknown item or photo slot")
        code = normalize_gtin(barcode)
        hit = self.data["meta"]["upc_cache"].get(gtin_key(code)) if code else None
        images = (hit or {}).get("images") or []
        if not 0 <= index < len(images):
            raise ValueError("No package picture for this barcode")
        content = await self._fetch_picture(images[index])
        jpeg = await self.hass.async_add_executor_job(_to_jpeg, content)
        await self.add_photo(coin_id, slot, jpeg)

    async def _fetch_picture(self, url: str) -> bytes:
        session = async_get_clientsession(self.hass)
        for _ in range(4):
            _check_public_url(url)
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=20), allow_redirects=False) as resp:
                    if resp.status in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
                        url = urljoin(url, resp.headers["Location"])
                        continue
                    if resp.status >= 400:
                        raise ApiError(f"The picture's site answered {resp.status}")
                    if int(resp.headers.get("Content-Length") or 0) > PACKAGE_PHOTO_MAX_BYTES:
                        raise ApiError("The package picture is too large")
                    content = bytearray()
                    async for chunk in resp.content.iter_chunked(65536):
                        content.extend(chunk)
                        if len(content) > PACKAGE_PHOTO_MAX_BYTES:
                            raise ApiError("The package picture is too large")
                    return bytes(content)
            except (aiohttp.ClientError, TimeoutError) as err:
                raise ApiError(f"Could not fetch the package picture: {err}") from err
        raise ApiError("The package picture's address kept moving")

    async def pcgs_barcode_lookup(self, barcode: str, cert: str | None = None, service: str = "PCGS") -> dict[str, Any]:
        """Look a PCGS or NGC holder up by its barcode.

        For a PCGS holder, fall back to the cert number; PCGS's cert lookup
        only knows PCGS cert numbers, so an NGC holder gets no fallback.
        """
        self._check_pcgs_room()
        client = self._pcgs()
        self._count_pcgs_call()
        try:
            result = await client.by_barcode(barcode, service)
        except ApiError as err:
            if service != "PCGS" or not cert or self.pcgs_calls_left() <= 0:
                await self._save()
                raise
            _LOGGER.debug("PCGS barcode lookup failed (%s); trying the cert number", err)
            self._count_pcgs_call()
            try:
                result = await client.by_cert(cert)
            finally:
                await self._save()
            result["looked_up_by"] = "cert"
        else:
            await self._save()
            result["looked_up_by"] = "barcode"
        if "pcgs_value" in result:
            result["pcgs_value_date"] = dt_util.now().date().isoformat()
        return result

    async def pcgs_cert_lookup(self, cert: str) -> dict[str, Any]:
        self._check_pcgs_room()
        client = self._pcgs()
        self._count_pcgs_call()
        try:
            result = await client.by_cert(cert)
        finally:
            await self._save()
        if "pcgs_value" in result:
            result["pcgs_value_date"] = dt_util.now().date().isoformat()
        return result

    async def refresh_coin(self, coin_id: str) -> dict[str, Any]:
        coin = self.data["coins"].get(coin_id)
        if coin is None:
            raise ApiError("That coin is not in the catalog")
        if not coin.get("pcgs_number") or not coin.get("grade"):
            raise ApiError("The coin needs a PCGS number and a grade")
        self._check_pcgs_room()
        client = self._pcgs()
        self._count_pcgs_call()
        try:
            result = await client.by_grade(str(coin["pcgs_number"]), int(coin["grade"]))
        finally:
            await self._save()
        if "pcgs_value" not in result:
            raise ApiError("PCGS returned no price guide value for that coin and grade")
        coin["pcgs_value"] = result["pcgs_value"]
        coin["pcgs_value_date"] = dt_util.now().date().isoformat()
        if result.get("pcgs_link"):
            coin["pcgs_link"] = result["pcgs_link"]
        await self._save()
        return enrich(coin, self.spot)

    async def numista_lookup(self, numista_id: str) -> dict[str, Any]:
        """Coin details, its issues and (for the coin's year) price estimates.

        Nothing here is stored: Numista's licence allows keeping only the N#.
        """
        client = self._numista()
        self._check_numista_room(2, detail=True)
        try:
            details = await client.coin_type(numista_id)
            try:
                details["issues"] = await client.issues(numista_id)
            except ApiError as err:
                details["issues"] = []
                details["issues_note"] = str(err)
        finally:
            await self._save()
        return details

    async def numista_prices(self, numista_id: str, issue_id: int) -> dict[str, Any]:
        client = self._numista()
        self._check_numista_room(1)
        try:
            return await client.prices(numista_id, issue_id)
        finally:
            await self._save()

    async def numista_search(self, query: str, us_only: bool = True) -> list[dict[str, Any]]:
        client = self._numista()
        self._check_numista_room(1)
        try:
            return await client.search(query, "united-states" if us_only else None)
        finally:
            await self._save()

    async def refresh_spot(self) -> dict[str, float]:
        key = self.options.get(CONF_METALS_KEY)
        if not key:
            raise ApiError("Add a spot price key, or type spot prices in the settings")
        prices = await MetalsClient(async_get_clientsession(self.hass), key).latest()
        self.data["meta"]["spot"] = {**prices, "updated": dt_util.utcnow().isoformat()}
        await self._save()
        return prices

    async def refresh_values(self, now: datetime | None = None) -> dict[str, Any]:
        """Nightly job: spot prices, then PCGS values, oldest first, within budget."""
        notes: list[str] = []
        if self.options.get(CONF_METALS_KEY):
            try:
                await self.refresh_spot()
            except ApiError as err:
                notes.append(f"Spot prices: {err}")
        refreshed = 0
        if self.options.get(CONF_PCGS_TOKEN):
            budget = int(self.options.get(CONF_PCGS_DAILY_BUDGET, DEFAULT_PCGS_DAILY_BUDGET))
            room = min(budget, self.pcgs_calls_left())
            due = [
                c for c in self.data["coins"].values()
                if c.get("pcgs_number") and c.get("grade") and c.get("status", "owned") in HELD_STATUSES
            ]
            due.sort(key=lambda c: c.get("pcgs_value_date") or "")
            for coin in due[:room]:
                try:
                    await self.refresh_coin(coin["id"])
                    refreshed += 1
                except ApiError as err:
                    notes.append(f"{coin.get('title')}: {err}")
                    if "refused" in str(err) or "used up" in str(err):
                        break
            if len(due) > room:
                notes.append(f"{len(due) - room} coins wait for the next nightly run")
        meta = self.data["meta"]
        meta["last_refresh"] = dt_util.utcnow().isoformat()
        meta["last_refresh_note"] = "; ".join(notes[:5]) or None
        await self._save()
        return {"refreshed": refreshed, "notes": notes}


def _checked_app_values(raw: dict[str, Any]) -> dict[str, Any]:
    """The app-written values of an item read from a file, checked."""
    out: dict[str, Any] = {}
    value = raw.get("pcgs_value")
    if isinstance(value, int | float) and not isinstance(value, bool) and value >= 0:
        out["pcgs_value"] = float(value)
    date = str(raw.get("pcgs_value_date") or "")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        out["pcgs_value_date"] = date
    link = str(raw.get("pcgs_link") or "").strip()
    if PCGS_LINK_RE.match(link):
        out["pcgs_link"] = link
    if isinstance(raw.get("pcgs_fields"), list):
        out["pcgs_fields"] = [f for f in PCGS_DETAIL_FIELDS if f in raw["pcgs_fields"]]
    created = str(raw.get("created") or "")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T[\d:.+\-]+(Z)?", created):
        out["created"] = created
    return out


def _carry_app_values(old: dict[str, Any], coin: dict[str, Any], stale_check: bool = True) -> None:
    """Keep the values only the app writes (PCGS value, photos, created).

    A changed PCGS number or grade makes the old PCGS value stale, so then
    it's dropped.
    """
    for key in (*PCGS_VALUE_KEYS, "pcgs_fields", "photos", "created"):
        if key in old and key not in coin:
            coin[key] = old[key]
    if stale_check and (old.get("pcgs_number"), old.get("grade")) != (coin.get("pcgs_number"), coin.get("grade")):
        for key in PCGS_VALUE_KEYS:
            coin.pop(key, None)
    if "pcgs_fields" in coin:
        coin["pcgs_fields"] = [f for f in coin["pcgs_fields"] if f in coin]
        if not coin["pcgs_fields"]:
            del coin["pcgs_fields"]


def _check_public_url(url: str) -> None:
    """Refuse addresses on this computer or this home network."""
    parts = urlparse(url)
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host or "." not in host or host.endswith((".local", ".lan", ".home", ".internal")):
        raise ApiError("The package picture's address can't be used")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return
    if not ip.is_global:
        raise ApiError("The package picture's address can't be used")


def _to_jpeg(content: bytes) -> bytes:
    """Any picture Pillow reads, as a JPEG no larger than 2000 pixels a side."""
    from PIL import Image, ImageOps, UnidentifiedImageError  # Pillow ships with Home Assistant

    try:
        with Image.open(io.BytesIO(content)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((2000, 2000))
            out = io.BytesIO()
            img.convert("RGB").save(out, "JPEG", quality=90)
            return out.getvalue()
    except (UnidentifiedImageError, OSError) as err:
        raise ApiError("The package picture isn't an image the app can read") from err
