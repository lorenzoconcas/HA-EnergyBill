"""Config flow e opzioni di Energy Bill."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_CYCLE_DAYS,
    CONF_CYCLE_START,
    CONF_GRID,
    CONF_PUN,
    CONF_SUPPLY_START,
    CONF_TOTAL,
    DEFAULTS,
    DOMAIN,
    TARIFF_KEYS,
)

_SENSOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
_NUMBER = selector.NumberSelector(
    selector.NumberSelectorConfig(
        mode=selector.NumberSelectorMode.BOX, step="any", min=0, max=100000
    )
)


def _schema(values: dict[str, Any]) -> vol.Schema:
    fields: dict[Any, Any] = {
        vol.Required(CONF_GRID, default=values[CONF_GRID]): _SENSOR,
        vol.Required(CONF_TOTAL, default=values[CONF_TOTAL]): _SENSOR,
        vol.Required(CONF_PUN, default=values[CONF_PUN]): _SENSOR,
        vol.Required(CONF_SUPPLY_START, default=values[CONF_SUPPLY_START]): selector.DateSelector(),
        vol.Required(CONF_CYCLE_START, default=values[CONF_CYCLE_START]): selector.DateSelector(),
        vol.Required(CONF_CYCLE_DAYS, default=values[CONF_CYCLE_DAYS]): _NUMBER,
    }
    for key in TARIFF_KEYS:
        fields[vol.Required(key, default=values[key])] = _NUMBER
    return vol.Schema(fields)


class EnergyBillConfigFlow(ConfigFlow, domain=DOMAIN):
    """Configurazione guidata."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="Energy Bill", data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema(DEFAULTS))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EnergyBillOptionsFlow()


class EnergyBillOptionsFlow(OptionsFlow):
    """Modifica tariffe e sensori senza reinstallare."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = {**DEFAULTS, **self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_schema(current))
