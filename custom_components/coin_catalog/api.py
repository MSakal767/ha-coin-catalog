"""Clients for PCGS, Numista, UPCitemdb and a spot metal price feed.

Each user supplies their own keys. Numista catalogue data is only fetched
for display and never stored, as its API licence asks (only the N# is kept).
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable
from typing import Any

import aiohttp

from .models import PCGS_LINK_RE

_LOGGER = logging.getLogger(__name__)

PCGS_BASE = "https://api.pcgs.com/publicapi"
NUMISTA_BASE = "https://api.numista.com/v3"
METALS_URL = "https://api.metalpriceapi.com/v1/latest"
# UPCitemdb free plan: no key, no sign-up.
UPC_URL = "https://api.upcitemdb.com/prod/trial/lookup"
TIMEOUT = aiohttp.ClientTimeout(total=20)


class ApiError(Exception):
    """A value source could not answer."""


def _pick(data: dict[str, Any], *keys: str) -> Any:
    """First non-empty value among possible field names."""
    for key in keys:
        value = data.get(key)
        if value not in (None, "", 0, "0"):
            return value
    return None


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).replace("$", "").replace(",", "").strip())
    except ValueError:
        return None


def metal_from_text(text: Any) -> dict[str, Any]:
    """Composition (one of the catalog's choices) and fineness from PCGS's MetalContent."""
    if not text:
        return {}
    low = str(text).lower()
    for metal in ("gold", "platinum", "palladium", "silver"):
        if metal in low:
            out: dict[str, Any] = {"composition": metal.title()}
            pct = re.search(r"(\d{1,3}(?:\.\d+)?)\s*%\s*" + metal, low)
            fine = re.search(r"(0?\.\d{2,4})\s*(?:fine\s+)?" + metal, low)
            if pct and 0 < float(pct.group(1)) <= 100:
                out["fineness"] = round(float(pct.group(1)) / 100, 4)
            elif fine:
                out["fineness"] = float(fine.group(1))
            return out
    rules = (
        ("clad", "Copper-nickel clad"),
        ("steel", "Steel"),
        ("manganese", "Manganese-brass"),
        ("bronze", "Bronze"),
        ("tin", "Bronze"),
        ("zinc", "Other"),
    )
    for word, comp in rules:
        if re.search(r"\b" + word, low):
            return {"composition": comp}
    if "copper" in low and "nickel" in low:
        return {"composition": "Copper-nickel"}
    for word, comp in (("brass", "Brass"), ("nickel", "Nickel"), ("copper", "Copper")):
        if word in low:
            return {"composition": comp}
    return {}


class PcgsClient:
    """PCGS Public API (100 calls a day per its documentation)."""

    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self._session = session
        self._token = token.strip()
        if self._token.lower().startswith("bearer "):
            self._token = self._token[7:].strip()

    async def _get(self, path: str, params: dict | None = None) -> dict[str, Any]:
        headers = {"Authorization": f"bearer {self._token}", "Accept": "application/json"}
        try:
            async with self._session.get(
                f"{PCGS_BASE}/{path}", params=params, headers=headers, timeout=TIMEOUT
            ) as resp:
                if resp.status == 204:
                    raise ApiError("PCGS had no data for that request")
                if resp.status in (401, 403, 500):
                    raise ApiError("PCGS refused the token, or its server failed")
                if resp.status >= 400:
                    raise ApiError(f"PCGS answered {resp.status}")
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise ApiError(f"Could not reach PCGS: {str(err) or 'no answer in time'}") from err
        except ValueError as err:  # not JSON, such as a maintenance page
            raise ApiError("PCGS sent an unexpected answer") from err
        if not isinstance(data, dict):
            raise ApiError("PCGS sent an unexpected answer")
        if data.get("IsValidRequest") is False or (
            str(data.get("ServerMessage", "")).lower().startswith("no data")
        ):
            raise ApiError(str(data.get("ServerMessage") or "PCGS found no matching coin"))
        return data

    @staticmethod
    def _to_fields(data: dict[str, Any]) -> dict[str, Any]:
        """Map a CoinFacts answer to our fields.

        Field names follow PCGS's method page (the Swagger "PCGS Public API").
        CoinFacts has no single variety: MajorVariety, MinorVariety and
        DieVariety are joined. MintLocation, Category and the population
        counts have no place in the catalog and are left out.
        """
        out: dict[str, Any] = {}
        mapping = {
            "pcgs_number": "PCGSNo",
            "title": "Name",
            "year": "Year",
            "denomination": "Denomination",
            "mint_mark": "MintMark",
            "series": "SeriesName",
            "designation": "Designation",
            "mintage": "Mintage",
            "cert_number": "CertNo",
            "obverse_designer": "Designer",
            "edge": "Edge",
            "country": "Country",
        }
        for field, key in mapping.items():
            value = _pick(data, key)
            if value is not None:
                out[field] = value
        varieties = [str(data[k]).strip() for k in ("MajorVariety", "MinorVariety", "DieVariety") if _pick(data, k)]
        if varieties:
            out["variety"] = ", ".join(dict.fromkeys(varieties))
        for field, key in (("weight_g", "Weight"), ("diameter_mm", "Diameter")):
            num = _number(_pick(data, key))
            if num:
                out[field] = num
        out.update(metal_from_text(_pick(data, "MetalContent")))
        grade = _pick(data, "Grade")
        if grade is not None:
            digits = "".join(ch for ch in str(grade) if ch.isdigit())
            if digits:
                out["grade"] = int(digits)
        price = _number(_pick(data, "PriceGuideValue"))
        if price is not None:
            out["pcgs_value"] = price
        link = _pick(data, "CoinFactsLink")
        if link and PCGS_LINK_RE.match(str(link).strip()):
            out["pcgs_link"] = str(link).strip()
        return out

    async def by_grade(self, pcgs_number: str, grade: int, plus: bool = False) -> dict[str, Any]:
        data = await self._get(
            "coindetail/GetCoinFactsByGrade",
            {"PCGSNo": pcgs_number, "GradeNo": grade, "PlusGrade": str(plus).lower()},
        )
        return self._to_fields(data)

    async def by_barcode(self, barcode: str, service: str = "PCGS") -> dict[str, Any]:
        """Look a coin up by the barcode text from a PCGS or NGC holder."""
        service = "NGC" if service.upper() == "NGC" else "PCGS"
        data = await self._get(
            "coindetail/GetCoinFactsByBarcode",
            {"barcode": barcode.strip(), "gradingService": service},
        )
        fields = self._to_fields(data)
        if service == "NGC":
            # The holder's own NGC cert number stays; PCGS's CertNo is for PCGS holders.
            fields.pop("cert_number", None)
        fields["slabbed"] = True
        fields["grading_service"] = service
        fields["barcode"] = barcode.strip()
        return fields

    async def by_cert(self, cert_number: str) -> dict[str, Any]:
        # retrieveAllData is left at PCGS's default (true), which includes prices.
        data = await self._get(f"coindetail/GetCoinFactsByCertNo/{cert_number.strip()}")
        fields = self._to_fields(data)
        fields.setdefault("cert_number", cert_number.strip())
        fields["slabbed"] = True
        fields["grading_service"] = "PCGS"
        return fields


def _credits(data: dict[str, Any]) -> list[dict[str, str]]:
    """Copyright and licence notes Numista gives with each picture."""
    out: list[dict[str, str]] = []
    for side in ("obverse", "reverse"):
        part = data.get(side) or {}
        if not part.get("picture"):
            continue
        note = {
            "side": side,
            "copyright": part.get("picture_copyright"),
            "copyright_url": part.get("picture_copyright_url"),
            "license": part.get("picture_license_name"),
            "license_url": part.get("picture_license_url"),
        }
        note = {k: v for k, v in note.items() if v}
        if len(note) > 1:
            out.append(note)
    return out


class NumistaClient:
    """Numista API v3 (free plan: 2,000 requests a month).

    on_request(kind, ok) is called after every request that reached Numista,
    so the catalog can keep the counts Numista's terms limit. kind is
    "search", "detail" or "other".
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        key: str,
        limit: asyncio.Semaphore | None = None,
        on_request: Callable[[str, bool], None] | None = None,
    ) -> None:
        self._session = session
        self._key = key.strip()
        self._limit = limit or asyncio.Semaphore(1)
        self._on_request = on_request or (lambda kind, ok: None)

    async def _get(self, path: str, params: dict | None = None, kind: str = "other") -> Any:
        async with self._limit:
            try:
                async with self._session.get(
                    f"{NUMISTA_BASE}/{path}",
                    params=params,
                    headers={"Numista-API-Key": self._key},
                    timeout=TIMEOUT,
                ) as resp:
                    ok = resp.status < 400
                    self._on_request(kind, ok)
                    if resp.status in (401, 403):
                        raise ApiError("Numista refused the API key")
                    if resp.status == 404:
                        raise ApiError("Numista has no coin with that N#")
                    if resp.status == 429:
                        raise ApiError("Numista is not taking more requests right now (limit reached)")
                    if resp.status >= 400:
                        raise ApiError(f"Numista answered {resp.status}")
                    data = await resp.json(content_type=None)
            except (aiohttp.ClientError, TimeoutError) as err:
                raise ApiError(f"Could not reach Numista: {str(err) or 'no answer in time'}") from err
            except ValueError as err:  # not JSON, such as a maintenance page
                raise ApiError("Numista sent an unexpected answer") from err
        # Only the list of issues may come as a plain list.
        if not isinstance(data, dict) and not (isinstance(data, list) and path.endswith("/issues")):
            raise ApiError("Numista sent an unexpected answer")
        return data

    async def coin_type(self, numista_id: str) -> dict[str, Any]:
        """Details of one coin type, for display only."""
        nid = "".join(ch for ch in str(numista_id) if ch.isdigit())
        if not nid:
            raise ApiError("Enter a Numista N# made of digits")
        data = await self._get(f"types/{nid}", {"lang": "en"}, kind="detail")

        def text(obj: Any) -> str | None:
            if isinstance(obj, dict):
                return obj.get("text") or obj.get("name")
            return obj

        return {
            "numista_id": nid,
            "url": f"https://en.numista.com/catalogue/pieces{nid}.html",
            "title": data.get("title"),
            "issuer": text(data.get("issuer")),
            "years": f"{data.get('min_year', '')}-{data.get('max_year', '')}".strip("-"),
            "value": text(data.get("value")),
            "composition": text(data.get("composition")),
            "weight": data.get("weight"),
            "size": data.get("size"),
            "thickness": data.get("thickness"),
            "obverse": (data.get("obverse") or {}).get("description"),
            "reverse": (data.get("reverse") or {}).get("description"),
            "obverse_picture": (data.get("obverse") or {}).get("picture"),
            "reverse_picture": (data.get("reverse") or {}).get("picture"),
            "picture_credits": _credits(data),
            "source": "Numista",
        }


    async def search(self, query: str, issuer: str | None = "united-states") -> list[dict[str, Any]]:
        """Find coin types by words, to get their N#. Display only."""
        params: dict[str, Any] = {"q": query, "category": "coin", "count": 20, "lang": "en"}
        if issuer:
            params["issuer"] = issuer
        data = await self._get("types", params, kind="search")
        results = []
        for item in data.get("types", []):
            nid = str(item.get("id", ""))
            results.append(
                {
                    "numista_id": nid,
                    "title": item.get("title"),
                    "years": f"{item.get('min_year', '')}-{item.get('max_year', '')}".strip("-"),
                    "issuer": (item.get("issuer") or {}).get("name"),
                    "picture": item.get("obverse_thumbnail"),
                    "url": f"https://en.numista.com/catalogue/pieces{nid}.html",
                }
            )
        return results

    async def issues(self, numista_id: str) -> list[dict[str, Any]]:
        """Years and mints of a coin type, each with its issue id."""
        nid = "".join(ch for ch in str(numista_id) if ch.isdigit())
        data = await self._get(f"types/{nid}/issues", {"lang": "en"})
        items = data if isinstance(data, list) else data.get("issues", [])
        return [
            {
                "issue_id": i.get("id"),
                "year": i.get("year") or i.get("gregorian_year"),
                "mint_letter": i.get("mint_letter"),
                "mintage": i.get("mintage"),
                "comment": i.get("comment"),
            }
            for i in items
        ]

    async def prices(self, numista_id: str, issue_id: int) -> dict[str, Any]:
        """Numista's price estimates by grade for one issue, in USD. Display only."""
        nid = "".join(ch for ch in str(numista_id) if ch.isdigit())
        data = await self._get(
            f"types/{nid}/issues/{int(issue_id)}/prices", {"currency": "USD", "lang": "en"}
        )
        return {
            "currency": data.get("currency", "USD"),
            "prices": [
                {"grade": p.get("grade"), "price": p.get("price")}
                for p in data.get("prices", [])
            ],
            "source": "Numista",
        }


class MetalsClient:
    """metalpriceapi.com latest spot prices (USD per troy ounce)."""

    def __init__(self, session: aiohttp.ClientSession, key: str) -> None:
        self._session = session
        self._key = key.strip()

    async def latest(self) -> dict[str, float]:
        try:
            async with self._session.get(
                METALS_URL,
                params={"api_key": self._key, "base": "USD", "currencies": "XAU,XAG,XPT"},
                timeout=TIMEOUT,
            ) as resp:
                if resp.status >= 400:
                    raise ApiError(f"Spot price feed answered {resp.status}")
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise ApiError(f"Could not reach the spot price feed: {str(err) or 'no answer in time'}") from err
        except ValueError as err:  # not JSON, such as a maintenance page
            raise ApiError("Spot price feed sent an unexpected answer") from err
        if not isinstance(data, dict):
            raise ApiError("Spot price feed sent an unexpected answer")
        if not data.get("success", True) or "rates" not in data:
            raise ApiError("Spot price feed refused the request")
        rates = data["rates"]
        if not isinstance(rates, dict):
            raise ApiError("Spot price feed sent an unexpected answer")
        out: dict[str, float] = {}
        try:
            for code, name in (("XAU", "gold"), ("XAG", "silver"), ("XPT", "platinum")):
                if rates.get(f"USD{code}"):
                    out[name] = round(float(rates[f"USD{code}"]), 2)
                elif rates.get(code):
                    out[name] = round(1 / float(rates[code]), 2)
        except (TypeError, ValueError, ZeroDivisionError) as err:
            raise ApiError("Spot price feed sent an unexpected answer") from err
        if not out:
            raise ApiError("Spot price feed sent no metal prices")
        return out


class UpcItemDbClient:
    """UPCitemdb's free lookup (100 requests a day, 6 a minute, no key)."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def lookup(self, code: str) -> tuple[dict[str, Any] | None, int | None]:
        """The product for a barcode, or None if UPCitemdb doesn't know it.

        Also returns UPCitemdb's count of requests left today, when it sends one.
        """
        try:
            async with self._session.get(
                UPC_URL, params={"upc": code}, headers={"Accept": "application/json"}, timeout=TIMEOUT
            ) as resp:
                left_header = resp.headers.get("X-RateLimit-Remaining")
                try:
                    data = await resp.json(content_type=None)
                except ValueError:
                    data = {}
                status = resp.status
        except (aiohttp.ClientError, TimeoutError) as err:
            raise ApiError(f"Could not reach UPCitemdb: {err}") from err
        left = int(left_header) if left_header and left_header.isdigit() else None
        if not isinstance(data, dict):
            data = {}
        answer = str(data.get("code") or "")
        if status == 429 or answer in ("EXCEED_LIMIT", "TOO_FAST", "HTTP_TOO_MANY_REQUESTS"):
            if answer == "TOO_FAST":
                raise ApiError("UPCitemdb allows 6 lookups a minute. Wait a minute and scan again")
            raise ApiError("UPCitemdb's 100 free lookups for today are used up. Fill this one in by hand, or scan again tomorrow")
        if status == 404 or answer == "NOT_FOUND":
            return None, left
        if status == 400 or answer in ("INVALID_UPC", "INVALID_QUERY"):
            raise ApiError("UPCitemdb says this isn't a valid barcode")
        if status >= 400:
            raise ApiError(f"UPCitemdb answered {status}")
        items = data.get("items") or []
        if not isinstance(items, list) or not items or not isinstance(items[0], dict):
            return None, left
        item = items[0]

        def text(key: str, limit: int) -> str | None:
            value = item.get(key)
            value = re.sub(r"\s+", " ", str(value)).strip() if value not in (None, "") else ""
            return value[:limit] or None

        images = [
            u.strip() for u in (item.get("images") or [])
            if isinstance(u, str) and re.match(r"^https?://[^\s\"'<>]+$", u.strip())
        ][:4]
        product = {
            "title": text("title", 200),
            "brand": text("brand", 80),
            "description": text("description", 500),
            "category": text("category", 200),
            "images": images,
        }
        if not product["title"]:
            return None, left
        return product, left
