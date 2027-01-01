"""Setup screen: each person enters their own keys. All are optional."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_AI_TASK,
    CONF_MANUAL_GOLD,
    CONF_MANUAL_PLATINUM,
    CONF_MANUAL_SILVER,
    CONF_METALS_KEY,
    CONF_NUMISTA_KEY,
    CONF_PCGS_DAILY_BUDGET,
    CONF_PCGS_TOKEN,
    CONF_REFRESH_HOUR,
    CONF_UPC_LOOKUP,
    DEFAULT_PCGS_DAILY_BUDGET,
    DEFAULT_REFRESH_HOUR,
    DOMAIN,
    PCGS_DAILY_LIMIT,
)

# The keys a person can enter at setup and later empty under Configure.
KEYS = (CONF_PCGS_TOKEN, CONF_NUMISTA_KEY, CONF_METALS_KEY)

SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
MONEY = NumberSelector(NumberSelectorConfig(min=0, max=100000, step=0.01, mode=NumberSelectorMode.BOX, unit_of_measurement="USD/oz"))


def _schema(values: dict[str, Any], with_spot: bool) -> vol.Schema:
    fields: dict[Any, Any] = {
        vol.Optional(CONF_PCGS_TOKEN, description={"suggested_value": values.get(CONF_PCGS_TOKEN)}): SECRET,
        vol.Optional(CONF_NUMISTA_KEY, description={"suggested_value": values.get(CONF_NUMISTA_KEY)}): SECRET,
        vol.Optional(CONF_METALS_KEY, description={"suggested_value": values.get(CONF_METALS_KEY)}): SECRET,
        vol.Optional(CONF_PCGS_DAILY_BUDGET, default=values.get(CONF_PCGS_DAILY_BUDGET, DEFAULT_PCGS_DAILY_BUDGET)): NumberSelector(
            NumberSelectorConfig(min=0, max=PCGS_DAILY_LIMIT, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Optional(CONF_REFRESH_HOUR, default=values.get(CONF_REFRESH_HOUR, DEFAULT_REFRESH_HOUR)): NumberSelector(
            NumberSelectorConfig(min=0, max=23, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Optional(CONF_UPC_LOOKUP, default=values.get(CONF_UPC_LOOKUP, True)): BooleanSelector(),
    }
    if with_spot:
        for key in (CONF_MANUAL_GOLD, CONF_MANUAL_SILVER, CONF_MANUAL_PLATINUM):
            fields[vol.Optional(key, description={"suggested_value": values.get(key)})] = MONEY
        # The AI Task entity the app asks for photo reading and missing details.
        # Blank: the one preferred in Home Assistant, or the only one there is.
        fields[vol.Optional(CONF_AI_TASK, description={"suggested_value": values.get(CONF_AI_TASK)})] = EntitySelector(
            EntitySelectorConfig(domain="ai_task")
        )
    return vol.Schema(fields)


def _clean(user_input: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in user_input.items() if v not in (None, "")}
    for key in (CONF_PCGS_DAILY_BUDGET, CONF_REFRESH_HOUR):
        if key in out:
            out[key] = int(out[key])
    return out


class CoinCatalogConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Coin Catalog", data=_clean(user_input))
        return self.async_show_form(step_id="user", data_schema=_schema({}, with_spot=False))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CoinCatalogOptionsFlow()


class CoinCatalogOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            options = _clean(user_input)
            # Keys entered at setup are in entry.data. From the first save here
            # they live in the options only, so an emptied key is really gone.
            # Data and options are saved in one update, so the app reloads once.
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={k: v for k, v in self.config_entry.data.items() if k not in KEYS},
                options=options,
            )
            return self.async_create_entry(data=options)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_schema(current, with_spot=True))
