"""Collection totals as sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .catalog import Catalog
from .const import DOMAIN, SIGNAL_UPDATED
from .models import METALS_CREDIT, METALS_LINK, PCGS_CREDIT, PCGS_LINK


@dataclass(frozen=True, kw_only=True)
class CoinSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attrs: Callable[[dict[str, Any]], dict[str, Any]] | None = None


def _ts(value: str | None) -> datetime | None:
    return dt_util.parse_datetime(value) if value else None


MONEY = {"device_class": SensorDeviceClass.MONETARY, "native_unit_of_measurement": "USD", "suggested_display_precision": 2}

SENSORS: tuple[CoinSensorDescription, ...] = (
    CoinSensorDescription(key="total_value", translation_key="total_value", state_class=SensorStateClass.TOTAL, value=lambda s: s["total_value"], attrs=lambda s: {"coins_without_value": s["unvalued_count"]}, **MONEY),
    CoinSensorDescription(key="total_cost", translation_key="total_cost", state_class=SensorStateClass.TOTAL, value=lambda s: s["total_cost"], **MONEY),
    CoinSensorDescription(key="gain", translation_key="gain", state_class=SensorStateClass.TOTAL, value=lambda s: s["gain"], attrs=lambda s: {"counts": "items with a value", "cost_of_items_without_value": s.get("unvalued_cost", 0)}, **MONEY),
    CoinSensorDescription(key="melt_value", translation_key="melt_value", state_class=SensorStateClass.TOTAL, value=lambda s: s["melt_value"], **MONEY),
    CoinSensorDescription(key="coin_count", translation_key="coin_count", state_class=SensorStateClass.MEASUREMENT, native_unit_of_measurement="coins", value=lambda s: s["coin_count"], attrs=lambda s: {"sets": {v["name"]: v["percent"] for v in s["sets"].values()}}),
    CoinSensorDescription(key="mint_set_count", translation_key="mint_set_count", state_class=SensorStateClass.MEASUREMENT, native_unit_of_measurement="sets", value=lambda s: s["mint_set_count"]),
    CoinSensorDescription(key="grading_open", translation_key="grading_open", native_unit_of_measurement="coins", value=lambda s: s["grading_open"]),
    CoinSensorDescription(key="wanted_count", translation_key="wanted_count", state_class=SensorStateClass.MEASUREMENT, native_unit_of_measurement="coins", value=lambda s: s["wanted_count"]),
    CoinSensorDescription(key="gold_spot", translation_key="gold_spot", device_class=SensorDeviceClass.MONETARY, native_unit_of_measurement="USD", suggested_display_precision=2, value=lambda s: s["gold_spot"], attrs=lambda s: {"unit": "per troy ounce"}),
    CoinSensorDescription(key="silver_spot", translation_key="silver_spot", device_class=SensorDeviceClass.MONETARY, native_unit_of_measurement="USD", suggested_display_precision=2, value=lambda s: s["silver_spot"], attrs=lambda s: {"unit": "per troy ounce"}),
    CoinSensorDescription(key="pcgs_calls_left", translation_key="pcgs_calls_left", native_unit_of_measurement="lookups", value=lambda s: s["pcgs_calls_left"]),
    CoinSensorDescription(key="numista_requests_left", translation_key="numista_requests_left", native_unit_of_measurement="requests", value=lambda s: s["numista_requests_left"], attrs=lambda s: {"resets": "first day of each month (UTC)"}),
    CoinSensorDescription(key="last_refresh", translation_key="last_refresh", device_class=SensorDeviceClass.TIMESTAMP, value=lambda s: _ts(s["last_refresh"]), attrs=lambda s: {"note": s["last_refresh_note"]}),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    catalog: Catalog = entry.runtime_data
    async_add_entities(CoinSensor(catalog, entry, d) for d in SENSORS)


PCGS_KEYS = {"total_value", "gain"}
# Sensors that show MetalpriceAPI prices or values worked out from them.
METALS_KEYS = {"melt_value", "gold_spot", "silver_spot", "platinum_spot", "total_value", "gain"}


class CoinSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: CoinSensorDescription

    def __init__(self, catalog: Catalog, entry: ConfigEntry, description: CoinSensorDescription) -> None:
        self._catalog = catalog
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="Coin collection", entry_type=DeviceEntryType.SERVICE)
        self._update_from(catalog.stats())

    def _update_from(self, stats: dict[str, Any]) -> None:
        self._attr_native_value = self.entity_description.value(stats)
        # PCGS's terms ask for a credit wherever its data is used.
        uses_pcgs = self.entity_description.key in PCGS_KEYS and stats.get("pcgs_value_part")
        # MetalpriceAPI's free plan asks for its credit wherever its prices show.
        uses_metals = self.entity_description.key in METALS_KEYS and stats.get("spot_from_feed")
        credits = []
        if uses_pcgs:
            credits.append(f"PCGS data ({PCGS_LINK}): {PCGS_CREDIT}")
        if uses_metals and (self.entity_description.key not in PCGS_KEYS or stats.get("melt_value_part")):
            credits.append(f"Spot prices {METALS_CREDIT} ({METALS_LINK})")
        self._attr_attribution = "; ".join(credits) or None
        if self.entity_description.attrs:
            self._attr_extra_state_attributes = self.entity_description.attrs(stats)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATED, self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self._update_from(self._catalog.stats())
        self.async_write_ha_state()
