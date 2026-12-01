"""Costanti di Energy Bill."""

DOMAIN = "energy_bill"
VERSION = "0.4.0"
PLATFORMS = ["sensor"]

FRONTEND_URL = f"/{DOMAIN}"
FRONTEND_MODULE = f"{FRONTEND_URL}/energy-bill-card.js"

CONF_GRID = "grid_entity"  # kWh prelevati dalla rete (cumulativo)
CONF_TOTAL = "total_entity"  # kWh consumo totale (cumulativo)
CONF_PUN = "pun_entity"  # PUN €/kWh (valore giornaliero, netto perdite)
CONF_CYCLE_START = "cycle_start"
CONF_CYCLE_DAYS = "cycle_days"
CONF_SUPPLY_START = "supply_start"

# Parametri tariffari (stessi nomi dei campi di calc.Tariff)
TARIFF_KEYS = {
    "loss": 0.10,
    "contrib_a": 0.018,
    "contrib_b": 0.023,
    "threshold_kwh": 2200.0,
    "cdispd": 0.014642,
    "network_kwh": 0.047895,
    "fixed_month": 10.24,
    "power_kw": 3.0,
    "power_kw_day": 0.0656,
    "excise_kwh": 0.0227,
    "vat": 0.10,
}

DEFAULTS = {
    CONF_GRID: "sensor.total_imported_energy",
    CONF_TOTAL: "sensor.total_direct_energy_consumption",
    CONF_PUN: "sensor.pun_index_gme",
    CONF_CYCLE_START: "2026-01-01",
    CONF_SUPPLY_START: "2026-01-01",
    CONF_CYCLE_DAYS: 60,
    **TARIFF_KEYS,
}

STORAGE_VERSION = 1
SERVICE_ADD_BILL = "add_bill"
SERVICE_SET_PUN = "set_pun"
