"""Coin Catalog: your coin collection inside Home Assistant."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType

from . import llm_api, websocket
from .ai import clear_tmp
from .api import ApiError
from .catalog import Catalog
from .const import CONF_REFRESH_HOUR, DEFAULT_REFRESH_HOUR, DOMAIN, PANEL_COMPONENT, PANEL_URL, STATIC_URL, VERSION
from .http import CoinAiPhotoView, CoinBackupView, CoinPcgsLogoView, CoinPhotoView, CoinReportView, CoinRestoreView

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type CoinCatalogConfigEntry = ConfigEntry[Catalog]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the page's files, its websocket commands and services once."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), cache_headers=False)]
    )
    hass.http.register_view(CoinPhotoView())
    hass.http.register_view(CoinReportView())
    hass.http.register_view(CoinBackupView())
    hass.http.register_view(CoinRestoreView())
    hass.http.register_view(CoinPcgsLogoView())
    hass.http.register_view(CoinAiPhotoView())
    websocket.async_register(hass)

    def _catalog() -> Catalog:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise HomeAssistantError("Coin Catalog is not set up")
        return entries[0].runtime_data

    async def refresh_values(call: ServiceCall) -> None:
        await _catalog().refresh_values()

    async def refresh_spot(call: ServiceCall) -> None:
        try:
            await _catalog().refresh_spot()
        except ApiError as err:
            raise HomeAssistantError(str(err)) from err

    hass.services.async_register(DOMAIN, "refresh_values", refresh_values)
    hass.services.async_register(DOMAIN, "refresh_spot", refresh_spot)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CoinCatalogConfigEntry) -> bool:
    catalog = Catalog(hass, entry)
    await catalog.async_load()
    entry.runtime_data = catalog

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title="Coins",
        sidebar_icon="mdi:circle-multiple",
        module_url=f"{STATIC_URL}/coin-catalog-panel.js?v={VERSION}",
        embed_iframe=False,
        require_admin=False,
    )

    hour = int(entry.options.get(CONF_REFRESH_HOUR, entry.data.get(CONF_REFRESH_HOUR, DEFAULT_REFRESH_HOUR)))

    async def nightly(now) -> None:
        await catalog.refresh_values(now)

    entry.async_on_unload(async_track_time_change(hass, nightly, hour=hour, minute=17, second=0))
    # Assist can answer questions about the collection (Coin Catalog under the
    # conversation agent's "Control Home Assistant" setting).
    entry.async_on_unload(llm_api.async_register(hass))
    # Photo copies left by an AI request that a restart cut short.
    await hass.async_add_executor_job(clear_tmp, hass)
    entry.async_on_unload(entry.add_update_listener(_reload_on_change))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _reload_on_change(hass: HomeAssistant, entry: CoinCatalogConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CoinCatalogConfigEntry) -> bool:
    if PANEL_URL in hass.data.get("frontend_panels", {}):
        frontend.async_remove_panel(hass, PANEL_URL)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
