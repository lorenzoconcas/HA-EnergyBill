"""Comandi websocket usati dalla card."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN


def _coordinator(hass: HomeAssistant):
    entries = hass.data.get(DOMAIN, {})
    return next(iter(entries.values()), None)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "energy_bill/summary",
        vol.Required("start"): cv.date,
        vol.Required("end"): cv.date,
    }
)
@websocket_api.async_response
async def ws_summary(hass: HomeAssistant, connection, msg) -> None:
    """Riepilogo (consumi, quota solare, costo) di un periodo qualsiasi."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Energy Bill non configurata")
        return
    if msg["end"] < msg["start"]:
        connection.send_error(msg["id"], "invalid_range", "Periodo non valido")
        return
    connection.send_result(msg["id"], await coordinator.summary(msg["start"], msg["end"]))


@websocket_api.websocket_command({vol.Required("type"): "energy_bill/cycles"})
@websocket_api.async_response
async def ws_cycles(hass: HomeAssistant, connection, msg) -> None:
    """Cicli già fatturati, dal più recente."""
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Energy Bill non configurata")
        return
    connection.send_result(msg["id"], {"cycles": await coordinator.cycles()})


def async_register(hass: HomeAssistant) -> None:
    if hass.data.get("energy_bill_ws_registered"):
        return
    hass.data["energy_bill_ws_registered"] = True
    websocket_api.async_register_command(hass, ws_summary)
    websocket_api.async_register_command(hass, ws_cycles)
