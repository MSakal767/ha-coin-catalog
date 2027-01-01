"""Websocket commands the Coins page uses."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .ai import AI_KEYS, AiError, can_suggest, gap_keys
from .api import ApiError
from .catalog import Catalog
from .const import DOMAIN, PCGS_LOGO_URL, VERSION
from .models import (
    FIELDS,
    GRADES,
    GRADING_SERVICES,
    GROUPS,
    ITEM_TYPES,
    METALS_LINK,
    METALS_LINK_TITLE,
    METALS_NAME,
    PCGS_CREDIT,
    PCGS_LINK,
    PCGS_OWN_USE_NOTE,
    PHOTO_SLOTS,
    STATUSES,
    SUBMISSION_REQUESTS,
    SUBMISSION_STATUSES,
    suggest_metal,
)
from .report import GROUPINGS


def _catalog(hass: HomeAssistant) -> Catalog | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


def _wrap(handler):
    """Answer with the catalog, or a readable error."""

    @websocket_api.async_response
    async def inner(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
        catalog = _catalog(hass)
        if catalog is None:
            connection.send_error(msg["id"], "not_loaded", "Coin Catalog is not set up")
            return
        try:
            result = await handler(catalog, msg)
        except ApiError as err:
            connection.send_error(msg["id"], "lookup_failed", str(err))
            return
        except AiError as err:
            connection.send_error(msg["id"], "ai_failed", str(err))
            return
        except ValueError as err:
            connection.send_error(msg["id"], "invalid", str(err))
            return
        connection.send_result(msg["id"], result)

    inner.__name__ = handler.__name__
    return inner


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/schema"})
@websocket_api.async_response
async def ws_schema(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    catalog = _catalog(hass)

    def logo_version() -> int | None:
        path = catalog.pcgs_logo_file() if catalog else None
        return int(path.stat().st_mtime) if path else None

    logo = await hass.async_add_executor_job(logo_version)
    connection.send_result(
        msg["id"],
        {
            "fields": FIELDS, "groups": GROUPS, "grades": GRADES, "statuses": STATUSES,
            "photo_slots": PHOTO_SLOTS, "item_types": ITEM_TYPES,
            "grading_services": GRADING_SERVICES, "submission_statuses": SUBMISSION_STATUSES,
            "submission_requests": SUBMISSION_REQUESTS,
            "report_groupings": [{"value": k, "label": v} for k, v in GROUPINGS.items()],
            "pcgs_link": PCGS_LINK, "pcgs_credit": PCGS_CREDIT, "pcgs_own_use_note": PCGS_OWN_USE_NOTE,
            # PCGS's Exhibit A logo, when the owner has added the file.
            "pcgs_logo_url": f"{PCGS_LOGO_URL}?v={logo}" if logo is not None else None,
            "metals_link": METALS_LINK, "metals_link_title": METALS_LINK_TITLE, "metals_name": METALS_NAME,
        },
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/version"})
@callback
def ws_version(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """The version Home Assistant runs, so an open Coins page can ask to be reloaded."""
    connection.send_result(msg["id"], {"version": VERSION})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/list"})
@_wrap
async def ws_list(catalog: Catalog, msg: dict) -> Any:
    return catalog.snapshot()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/save_coin", vol.Required("coin"): dict, vol.Optional("coin_id"): vol.Any(str, None)}
)
@_wrap
async def ws_save_coin(catalog: Catalog, msg: dict) -> Any:
    return {"coin_id": await catalog.save_coin(msg["coin"], msg.get("coin_id"))}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/delete_coin", vol.Required("coin_id"): str})
@_wrap
async def ws_delete_coin(catalog: Catalog, msg: dict) -> Any:
    await catalog.delete_coin(msg["coin_id"])
    return {}


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/delete_photo", vol.Required("coin_id"): str, vol.Required("slot"): vol.In(PHOTO_SLOTS)}
)
@_wrap
async def ws_delete_photo(catalog: Catalog, msg: dict) -> Any:
    await catalog.delete_photo(msg["coin_id"], msg["slot"])
    return {}


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_set",
        vol.Required("name"): vol.All(str, vol.Length(min=1)),
        vol.Optional("target"): vol.Any(vol.Coerce(int), None),
        vol.Optional("notes"): vol.Any(str, None),
        vol.Optional("set_id"): vol.Any(str, None),
    }
)
@_wrap
async def ws_save_set(catalog: Catalog, msg: dict) -> Any:
    return {"set_id": await catalog.save_set(msg["name"], msg.get("target"), msg.get("notes"), msg.get("set_id"))}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/delete_set", vol.Required("set_id"): str})
@_wrap
async def ws_delete_set(catalog: Catalog, msg: dict) -> Any:
    await catalog.delete_set(msg["set_id"])
    return {}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/export_csv", vol.Optional("kind", default="collection"): vol.In(["collection", "wanted", "all"])}
)
@_wrap
async def ws_export_csv(catalog: Catalog, msg: dict) -> Any:
    return {"csv": catalog.export_csv(msg["kind"])}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/import_csv", vol.Required("csv"): str})
@_wrap
async def ws_import_csv(catalog: Catalog, msg: dict) -> Any:
    return await catalog.import_csv(msg["csv"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_value",
        vol.Required("coin_id"): str,
        vol.Required("field"): vol.In(["manual_value", "redbook_value"]),
        vol.Required("value"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0))),
    }
)
@_wrap
async def ws_set_value(catalog: Catalog, msg: dict) -> Any:
    await catalog.set_value(msg["coin_id"], msg["field"], msg["value"])
    return {}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/refresh_coin", vol.Required("coin_id"): str})
@_wrap
async def ws_refresh_coin(catalog: Catalog, msg: dict) -> Any:
    return await catalog.refresh_coin(msg["coin_id"])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/pcgs_cert", vol.Required("cert"): vol.All(str, vol.Length(min=3))})
@_wrap
async def ws_pcgs_cert(catalog: Catalog, msg: dict) -> Any:
    return await catalog.pcgs_cert_lookup(msg["cert"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/pcgs_barcode",
        vol.Required("barcode"): vol.All(str, vol.Length(min=8, max=200)),
        vol.Optional("cert"): vol.Any(None, str),
        vol.Optional("service", default="PCGS"): vol.In(["PCGS", "NGC"]),
    }
)
@_wrap
async def ws_pcgs_barcode(catalog: Catalog, msg: dict) -> Any:
    return await catalog.pcgs_barcode_lookup(msg["barcode"], msg.get("cert"), msg["service"])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/remove_pcgs_data"})
@_wrap
async def ws_remove_pcgs_data(catalog: Catalog, msg: dict) -> Any:
    return await catalog.remove_pcgs_data()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/numista_type", vol.Required("numista_id"): str})
@_wrap
async def ws_numista_type(catalog: Catalog, msg: dict) -> Any:
    return await catalog.numista_lookup(msg["numista_id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/numista_prices", vol.Required("numista_id"): str, vol.Required("issue_id"): vol.Coerce(int)}
)
@_wrap
async def ws_numista_prices(catalog: Catalog, msg: dict) -> Any:
    return await catalog.numista_prices(msg["numista_id"], msg["issue_id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/numista_search", vol.Required("query"): vol.All(str, vol.Length(min=2)), vol.Optional("us_only", default=True): bool}
)
@_wrap
async def ws_numista_search(catalog: Catalog, msg: dict) -> Any:
    return {"results": await catalog.numista_search(msg["query"], msg["us_only"])}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/suggest_metal", vol.Optional("denomination"): vol.Any(str, None), vol.Optional("year"): vol.Any(vol.Coerce(int), None), vol.Optional("mint_mark"): vol.Any(str, None)}
)
@callback
def ws_suggest_metal(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    connection.send_result(msg["id"], {"suggestion": suggest_metal(msg.get("denomination"), msg.get("year"), msg.get("mint_mark"))})


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/refresh_all"})
@_wrap
async def ws_refresh_all(catalog: Catalog, msg: dict) -> Any:
    return await catalog.refresh_values()


@websocket_api.require_admin
@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/add_mint_sets",
        vol.Required("item_type"): str,
        vol.Required("from_year"): vol.All(vol.Coerce(int), vol.Range(min=1792, max=2200)),
        vol.Required("to_year"): vol.All(vol.Coerce(int), vol.Range(min=1792, max=2200)),
        vol.Optional("price_paid"): vol.Any(vol.Coerce(float), None),
    }
)
@_wrap
async def ws_add_mint_sets(catalog: Catalog, msg: dict) -> Any:
    ids = await catalog.add_mint_sets(msg["item_type"], msg["from_year"], msg["to_year"], msg.get("price_paid"))
    return {"added": len(ids), "ids": ids}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/copy_next_year", vol.Required("coin_id"): str})
@_wrap
async def ws_copy_next_year(catalog: Catalog, msg: dict) -> Any:
    return {"coin_id": await catalog.copy_for_next_year(msg["coin_id"])}


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/history", vol.Optional("days"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=1, max=36500)))}
)
@_wrap
async def ws_history(catalog: Catalog, msg: dict) -> Any:
    return {"points": catalog.history(msg.get("days"))}


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/save_submission",
        vol.Optional("submission_id"): vol.Any(str, None),
        vol.Required("submission"): dict,
    }
)
@_wrap
async def ws_save_submission(catalog: Catalog, msg: dict) -> Any:
    return {"submission_id": await catalog.save_submission(msg["submission"], msg.get("submission_id"))}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/delete_submission", vol.Required("submission_id"): str})
@_wrap
async def ws_delete_submission(catalog: Catalog, msg: dict) -> Any:
    await catalog.delete_submission(msg["submission_id"])
    return {"ok": True}


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/apply_submission", vol.Required("submission_id"): str})
@_wrap
async def ws_apply_submission(catalog: Catalog, msg: dict) -> Any:
    return {"updated": await catalog.apply_submission_results(msg["submission_id"])}


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/package_lookup",
        vol.Required("barcode"): vol.All(str, vol.Length(min=6, max=40)),
        vol.Optional("upc_e", default=False): bool,
    }
)
@_wrap
async def ws_package_lookup(catalog: Catalog, msg: dict) -> Any:
    return await catalog.package_lookup(msg["barcode"], msg["upc_e"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/use_package_photo",
        vol.Required("coin_id"): str,
        vol.Required("barcode"): vol.All(str, vol.Length(min=6, max=40)),
        vol.Optional("index", default=0): vol.All(vol.Coerce(int), vol.Range(min=0, max=3)),
        vol.Optional("slot", default="obverse"): vol.In(["obverse", "extra"]),
    }
)
@_wrap
async def ws_use_package_photo(catalog: Catalog, msg: dict) -> Any:
    await catalog.use_package_photo(msg["coin_id"], msg["barcode"], msg["index"], msg["slot"])
    return {"ok": True}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/ai_status"})
@_wrap
async def ws_ai_status(catalog: Catalog, msg: dict) -> Any:
    """Which AI the app uses, and the saved items it could fill gaps on."""
    status = catalog.ai
    status["gaps"] = {cid: gap_keys(c) for cid, c in catalog.data["coins"].items() if can_suggest(c)}
    return status


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/ai_read_photos", vol.Required("coin_id"): str, vol.Optional("title"): vol.Any(str, None)}
)
@_wrap
async def ws_ai_read_photos(catalog: Catalog, msg: dict) -> Any:
    """Read a saved item's own photos. New photos go through /api/coin_catalog/ai_photo."""
    return await catalog.ai_read_photos([], msg["coin_id"], msg.get("title"))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/ai_suggest", vol.Required("coin_id"): str, vol.Optional("use_photos", default=True): bool}
)
@_wrap
async def ws_ai_suggest(catalog: Catalog, msg: dict) -> Any:
    return await catalog.ai_suggest(msg["coin_id"], msg["use_photos"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/ai_fill",
        vol.Required("coin_id"): str,
        vol.Required("fields"): vol.Schema({vol.In(sorted(AI_KEYS)): vol.Any(str, int, float)}),
        vol.Optional("note"): vol.Any(None, vol.All(str, vol.Length(max=1500))),
    }
)
@_wrap
async def ws_ai_fill(catalog: Catalog, msg: dict) -> Any:
    return {"filled": await catalog.ai_fill(msg["coin_id"], msg["fields"], msg.get("note"))}


COMMANDS = [
    ws_ai_status, ws_ai_read_photos, ws_ai_suggest, ws_ai_fill,
    ws_package_lookup, ws_use_package_photo,
    ws_pcgs_barcode, ws_remove_pcgs_data,
    ws_history, ws_save_submission, ws_delete_submission, ws_apply_submission,
    ws_add_mint_sets, ws_copy_next_year,
    ws_schema, ws_version, ws_list, ws_save_coin, ws_delete_coin, ws_delete_photo, ws_save_set,
    ws_delete_set, ws_export_csv, ws_import_csv, ws_set_value, ws_refresh_coin, ws_pcgs_cert,
    ws_numista_type, ws_numista_prices, ws_numista_search, ws_suggest_metal, ws_refresh_all,
]


@callback
def async_register(hass: HomeAssistant) -> None:
    for command in COMMANDS:
        websocket_api.async_register_command(hass, command)
