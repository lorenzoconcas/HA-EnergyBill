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


_BILL_FIELDS = {
    vol.Required("start"): cv.date,
    vol.Required("end"): cv.date,
    vol.Required("kwh"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Required("amount"): vol.All(vol.Coerce(float), vol.Range(min=0)),
}


async def _run(hass: HomeAssistant, connection, msg, action) -> None:
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Energy Bill non configurata")
        return
    try:
        result = await action(coordinator)
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_bill", str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "energy_bill/add_bill", **_BILL_FIELDS}
)
@websocket_api.async_response
async def ws_add_bill(hass: HomeAssistant, connection, msg) -> None:
    """Registra una bolletta (solo amministratori)."""
    await _run(
        hass,
        connection,
        msg,
        lambda c: c.add_bill(msg["start"], msg["end"], msg["kwh"], msg["amount"]),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "energy_bill/update_bill",
        vol.Required("bill_id"): str,
        **_BILL_FIELDS,
    }
)
@websocket_api.async_response
async def ws_update_bill(hass: HomeAssistant, connection, msg) -> None:
    """Modifica una bolletta (solo amministratori)."""
    await _run(
        hass,
        connection,
        msg,
        lambda c: c.update_bill(
            msg["bill_id"], msg["start"], msg["end"], msg["kwh"], msg["amount"]
        ),
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {vol.Required("type"): "energy_bill/delete_bill", vol.Required("bill_id"): str}
)
@websocket_api.async_response
async def ws_delete_bill(hass: HomeAssistant, connection, msg) -> None:
    """Elimina una bolletta (solo amministratori)."""

    async def action(c):
        await c.delete_bill(msg["bill_id"])
        return {}

    await _run(hass, connection, msg, action)


def async_register(hass: HomeAssistant) -> None:
    if hass.data.get("energy_bill_ws_registered"):
        return
    hass.data["energy_bill_ws_registered"] = True
    websocket_api.async_register_command(hass, ws_summary)
    websocket_api.async_register_command(hass, ws_cycles)
    websocket_api.async_register_command(hass, ws_add_bill)
    websocket_api.async_register_command(hass, ws_update_bill)
    websocket_api.async_register_command(hass, ws_delete_bill)
