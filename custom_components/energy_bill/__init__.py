"""Energy Bill: stime dei consumi e della bolletta elettrica."""

from __future__ import annotations

from datetime import date
import logging
from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    DOMAIN,
    FRONTEND_MODULE,
    FRONTEND_URL,
    PLATFORMS,
    SERVICE_ADD_BILL,
    SERVICE_SET_PUN,
    VERSION,
)
from . import ws
from .coordinator import EnergyBillCoordinator

_LOGGER = logging.getLogger(__name__)
_FRONTEND_DIR = Path(__file__).parent / "frontend"

ADD_BILL_SCHEMA = vol.Schema(
    {
        vol.Required("period_start"): cv.date,
        vol.Required("period_end"): cv.date,
        vol.Required("kwh"): vol.Coerce(float),
        vol.Required("amount"): vol.Coerce(float),
    }
)
SET_PUN_SCHEMA = vol.Schema(
    {
        vol.Required("month"): vol.Match(r"^\d{4}-\d{2}$"),
        vol.Required("value"): vol.Coerce(float),
    }
)


def _coordinator(hass: HomeAssistant) -> EnergyBillCoordinator:
    entries = hass.data.get(DOMAIN, {})
    if not entries:
        raise vol.Invalid("Energy Bill non è configurata")
    return next(iter(entries.values()))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinator = EnergyBillCoordinator(hass, entry)
    await coordinator.async_setup()
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(FRONTEND_URL, str(_FRONTEND_DIR), False)]
        )
    except RuntimeError:
        _LOGGER.debug("Percorso frontend già registrato")
    add_extra_js_url(hass, f"{FRONTEND_MODULE}?v={VERSION}")
    ws.async_register(hass)

    async def _add_bill(call: ServiceCall):
        start: date = call.data["period_start"]
        end: date = call.data["period_end"]
        try:
            return await _coordinator(hass).add_bill(
                start, end, call.data["kwh"], call.data["amount"]
            )
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err

    async def _set_pun(call: ServiceCall) -> None:
        await _coordinator(hass).set_pun(call.data["month"], call.data["value"])

    if not hass.services.has_service(DOMAIN, SERVICE_ADD_BILL):
        hass.services.async_register(
            DOMAIN,
            SERVICE_ADD_BILL,
            _add_bill,
            schema=ADD_BILL_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )
        hass.services.async_register(
            DOMAIN, SERVICE_SET_PUN, _set_pun, schema=SET_PUN_SCHEMA
        )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_options_updated))
    return True


async def _options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data[DOMAIN].pop(entry.entry_id)
    if not hass.data[DOMAIN]:
        hass.services.async_remove(DOMAIN, SERVICE_ADD_BILL)
        hass.services.async_remove(DOMAIN, SERVICE_SET_PUN)
    return True
