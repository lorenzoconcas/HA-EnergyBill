"""Coordinator: legge le statistiche del recorder e calcola le stime."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
import logging
from typing import Any
import uuid

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .bills import calibration, check_bill, next_cycle_start
from .calc import Tariff, energy_price, estimate
from .const import (
    CONF_CYCLE_DAYS,
    CONF_CYCLE_START,
    CONF_GRID,
    CONF_PUN,
    CONF_SUPPLY_START,
    CONF_TOTAL,
    DEFAULTS,
    DOMAIN,
    STORAGE_VERSION,
    TARIFF_KEYS,
)

_LOGGER = logging.getLogger(__name__)


def _ts(value: float) -> float:
    """Normalizza start dei record (secondi o millisecondi)."""
    return value / 1000 if value > 1e11 else value


def _month_key(ts: float) -> str:
    return dt_util.as_local(dt_util.utc_from_timestamp(_ts(ts))).strftime("%Y-%m")


def _day_start(day: date) -> datetime:
    return dt_util.as_local(datetime.combine(day, time.min))


def _add_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 febbraio
        return day.replace(year=day.year + years, day=28)


class EnergyBillCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Calcola consumi e costi del ciclo di fatturazione in corso."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, update_interval=timedelta(minutes=15)
        )
        self.entry = entry
        self._store: Store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.stored: dict[str, Any] = {
            "cycle_start": None,
            "calibration": 1.0,
            "pun": {},
            "bills": [],
        }

    async def async_setup(self) -> None:
        loaded = await self._store.async_load()
        if loaded:
            self.stored.update(loaded)
        migrated = False
        for bill in self.stored["bills"]:
            if "id" not in bill:
                bill["id"] = uuid.uuid4().hex
                migrated = True
        stale = bool(self.stored["bills"]) and self.stored["calibration"] != calibration(
            self.stored["bills"]
        )
        if stale:
            self.stored["calibration"] = calibration(self.stored["bills"])
        if migrated or stale:
            await self._save()

    @property
    def cfg(self) -> dict[str, Any]:
        return {**DEFAULTS, **self.entry.data, **self.entry.options}

    async def _save(self) -> None:
        await self._store.async_save(self.stored)

    # ------------------------------------------------------------------ dati
    async def _stat(
        self, entity_id: str, start: datetime, end: datetime, kind: str
    ) -> list[dict[str, Any]]:
        result = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            start,
            end,
            {entity_id},
            "hour",
            None,
            {kind},
        )
        return result.get(entity_id, [])

    async def kwh_by_month(
        self, entity_id: str, start: datetime, end: datetime
    ) -> dict[str, float]:
        """kWh per mese (variazione oraria del contatore cumulativo)."""
        out: dict[str, float] = {}
        for row in await self._stat(entity_id, start, end, "change"):
            change = row.get("change")
            if change is None or change < 0:
                continue
            key = _month_key(row["start"])
            out[key] = out.get(key, 0.0) + change
        return out

    async def pun_by_month(
        self, months: list[str], pun_entity: str, start: datetime, end: datetime
    ) -> tuple[dict[str, float], dict[str, str]]:
        """PUN mensile netto: valore ufficiale inserito, altrimenti media dal sensore."""
        sums: dict[str, list[float]] = {}
        for row in await self._stat(pun_entity, start, end, "mean"):
            if row.get("mean") is not None:
                sums.setdefault(_month_key(row["start"]), []).append(row["mean"])

        state = self.hass.states.get(pun_entity)
        try:
            current = float(state.state) if state else None
        except (TypeError, ValueError):
            current = None

        values: dict[str, float] = {}
        sources: dict[str, str] = {}
        for month in months:
            if month in self.stored["pun"]:
                values[month] = float(self.stored["pun"][month])
                sources[month] = "ufficiale"
            elif sums.get(month):
                values[month] = sum(sums[month]) / len(sums[month])
                sources[month] = "media sensore"
            elif current is not None:
                values[month] = current
                sources[month] = "valore attuale"
            else:
                values[month] = 0.0
                sources[month] = "mancante"
        return values, sources

    async def _already_before(self, start_day: date, factor: float) -> float:
        """kWh già prelevati nell'anno di fornitura prima di start_day (soglia 2.200 kWh)."""
        cfg = self.cfg
        supply = date.fromisoformat(cfg[CONF_SUPPLY_START])
        if start_day <= supply:
            return 0.0
        year_start = supply
        while _add_years(year_start, 1) <= start_day:
            year_start = _add_years(year_start, 1)
        if year_start >= start_day:
            return 0.0
        prior = await self.kwh_by_month(
            cfg[CONF_GRID], _day_start(year_start), _day_start(start_day)
        )
        return sum(prior.values()) * factor

    async def summary(
        self, start_day: date, end_day: date, factor: float | None = None
    ) -> dict[str, Any]:
        """Riepilogo di un periodo qualsiasi (estremi inclusi)."""
        cfg = self.cfg
        tariff = self._tariff()
        factor = float(self.stored.get("calibration", 1.0)) if factor is None else factor
        now = dt_util.now()
        start = _day_start(start_day)
        end = min(_day_start(end_day + timedelta(days=1)), now)
        empty = {
            "start": start_day.isoformat(),
            "end": end_day.isoformat(),
            "grid_kwh": 0.0,
            "total_kwh": 0.0,
            "solar_kwh": 0.0,
            "solar_percent": 0.0,
            "grid_percent": 0.0,
            "variable_cost": 0.0,
            "solar_saving": 0.0,
            "avg_price": 0.0,
            "days": 0,
            "bill": None,
        }
        if end <= start:
            return empty

        grid = {
            m: v * factor
            for m, v in (await self.kwh_by_month(cfg[CONF_GRID], start, end)).items()
        }
        total = sum((await self.kwh_by_month(cfg[CONF_TOTAL], start, end)).values())
        grid_kwh = sum(grid.values())
        months = sorted(grid) or [end.strftime("%Y-%m")]
        for month in months:
            grid.setdefault(month, 0.0)
        pun, _ = await self.pun_by_month(months, cfg[CONF_PUN], start, end)
        already = await self._already_before(start_day, factor)
        variable = estimate(grid, pun, 0, tariff, already)  # solo parte variabile
        # Bolletta completa "come se il periodo fosse un ciclo": quote fisse e
        # potenza proporzionali ai giorni trascorsi nel periodo.
        days = max(1, (min(end_day, now.date()) - start_day).days + 1)
        bill = estimate(grid, pun, days, tariff, already)

        solar_kwh = max(0.0, total - grid_kwh)
        last = months[-1]
        over = already + grid_kwh > tariff.threshold_kwh
        unit = (
            energy_price(pun[last], tariff, over) + tariff.network_kwh + tariff.excise_kwh
        ) * (1 + tariff.vat)
        return {
            **empty,
            "grid_kwh": round(grid_kwh, 2),
            "total_kwh": round(total, 2),
            "solar_kwh": round(solar_kwh, 2),
            "solar_percent": round(solar_kwh / total * 100, 2) if total else 0.0,
            "grid_percent": round(grid_kwh / total * 100, 2) if total else 0.0,
            "variable_cost": variable["total"],
            "solar_saving": round(solar_kwh * unit, 2),
            "avg_price": variable["avg_price"],
            "days": days,
            "bill": bill,
        }

    async def cycles(self) -> list[dict[str, Any]]:
        """Cicli già fatturati (dalle bollette registrate), dal più recente."""
        out = []
        for bill in sorted(
            self.stored.get("bills", []), key=lambda b: b["end"], reverse=True
        ):
            start = date.fromisoformat(bill["start"])
            end = date.fromisoformat(bill["end"])
            detail = await self.summary(start, end, factor=bill.get("factor", 1.0))
            out.append(
                {
                    **detail,
                    "id": bill["id"],
                    "kwh_billed": bill["kwh_billed"],
                    "amount": bill["amount"],
                    "eur_per_kwh": round(bill["amount"] / bill["kwh_billed"], 4)
                    if bill["kwh_billed"]
                    else None,
                }
            )
        return out

    # --------------------------------------------------------------- calcolo
    def _cycle_start(self) -> date:
        raw = self.stored.get("cycle_start") or self.cfg[CONF_CYCLE_START]
        return date.fromisoformat(raw)

    def _tariff(self) -> Tariff:
        cfg = self.cfg
        return Tariff(**{key: float(cfg[key]) for key in TARIFF_KEYS})

    async def _async_update_data(self) -> dict[str, Any]:
        cfg = self.cfg
        tariff = self._tariff()
        factor = float(self.stored.get("calibration", 1.0))
        cycle_days = int(float(cfg[CONF_CYCLE_DAYS]))
        start_day = self._cycle_start()
        start = _day_start(start_day)
        now = dt_util.now()

        raw_grid = await self.kwh_by_month(cfg[CONF_GRID], start, now)
        grid = {m: v * factor for m, v in raw_grid.items()}
        raw_total = await self.kwh_by_month(cfg[CONF_TOTAL], start, now)
        total_kwh = sum(raw_total.values())
        grid_kwh = sum(grid.values())

        current_month = now.strftime("%Y-%m")
        grid.setdefault(current_month, 0.0)
        months = sorted(grid)
        pun, sources = await self.pun_by_month(months, cfg[CONF_PUN], start, now)

        already = await self._already_before(start_day, factor)

        elapsed = max((now - start).total_seconds() / 86400, 0.25)
        elapsed = min(elapsed, cycle_days)
        remaining = max(cycle_days - elapsed, 0.0)
        rate = grid_kwh / elapsed

        so_far = estimate(grid, pun, elapsed, tariff, already)
        forecast_months = dict(grid)
        forecast_months[current_month] += rate * remaining
        forecast = estimate(forecast_months, pun, cycle_days, tariff, already)

        over = already + grid_kwh > tariff.threshold_kwh
        price_now = energy_price(pun[current_month], tariff, over)

        # Risparmio del fotovoltaico: kWh non prelevati dalla rete
        solar_kwh = max(0.0, total_kwh - grid_kwh)
        solar_unit = (price_now + tariff.network_kwh + tariff.excise_kwh) * (
            1 + tariff.vat
        )

        return {
            "cycle_start": start_day.isoformat(),
            "cycle_end": (start_day + timedelta(days=cycle_days - 1)).isoformat(),
            "cycle_days": cycle_days,
            "days_elapsed": round(elapsed, 1),
            "days_remaining": round(remaining, 1),
            "kwh": round(grid_kwh, 2),
            "kwh_forecast": forecast["kwh"],
            "kwh_total": round(total_kwh, 2),
            "solar_kwh": round(solar_kwh, 2),
            "solar_percent": round(solar_kwh / total_kwh * 100, 1) if total_kwh else 0,
            "solar_saving": round(solar_kwh * solar_unit, 2),
            "price_kwh": round(price_now, 5),
            "calibration": round(factor, 4),
            "kwh_year_start": round(already, 2),
            "threshold_reached": over,
            "pun": {m: round(v, 5) for m, v in pun.items()},
            "pun_source": sources,
            "bill_so_far": so_far,
            "bill_forecast": forecast,
        }

    # ---------------------------------------------------------------- servizi
    # --------------------------------------------------------------- bollette
    async def _measured(self, start: date, end: date) -> float:
        """kWh grezzi (non calibrati) prelevati nel periodo."""
        data = await self.kwh_by_month(
            self.cfg[CONF_GRID], _day_start(start), _day_start(end + timedelta(days=1))
        )
        return sum(data.values())

    def _recompute(self) -> None:
        self.stored["calibration"] = calibration(self.stored["bills"])
        self.stored["cycle_start"] = next_cycle_start(self.stored["bills"])

    async def _finish_bill_change(self) -> None:
        self._recompute()
        await self._save()
        await self.async_request_refresh()

    async def add_bill(
        self, period_start: date, period_end: date, kwh: float, amount: float
    ) -> dict[str, Any]:
        """Registra una bolletta reale: calibra la lettura e avanza il ciclo."""
        check_bill(self.stored["bills"], period_start, period_end, kwh, amount)
        measured = await self._measured(period_start, period_end)
        bill = {
            "id": uuid.uuid4().hex,
            "start": period_start.isoformat(),
            "end": period_end.isoformat(),
            "kwh_billed": kwh,
            "kwh_measured": round(measured, 3),
            "amount": amount,
            "factor": round(kwh / measured, 4) if measured > 0 else 1.0,
        }
        self.stored["bills"].append(bill)
        await self._finish_bill_change()
        return bill

    async def update_bill(
        self,
        bill_id: str,
        period_start: date,
        period_end: date,
        kwh: float,
        amount: float,
    ) -> dict[str, Any]:
        """Modifica una bolletta registrata e ricalcola la calibrazione."""
        bill = next((b for b in self.stored["bills"] if b["id"] == bill_id), None)
        if bill is None:
            raise ValueError("Bolletta non trovata")
        check_bill(
            self.stored["bills"], period_start, period_end, kwh, amount, bill_id
        )
        measured = await self._measured(period_start, period_end)
        bill.update(
            {
                "start": period_start.isoformat(),
                "end": period_end.isoformat(),
                "kwh_billed": kwh,
                "kwh_measured": round(measured, 3),
                "amount": amount,
                "factor": round(kwh / measured, 4) if measured > 0 else 1.0,
            }
        )
        await self._finish_bill_change()
        return bill

    async def delete_bill(self, bill_id: str) -> None:
        """Elimina una bolletta registrata."""
        before = len(self.stored["bills"])
        self.stored["bills"] = [b for b in self.stored["bills"] if b["id"] != bill_id]
        if len(self.stored["bills"]) == before:
            raise ValueError("Bolletta non trovata")
        await self._finish_bill_change()

    async def set_pun(self, month: str, value: float) -> None:
        """Imposta il PUN mensile ufficiale (netto perdite, €/kWh)."""
        self.stored["pun"][month] = value
        await self._save()
        await self.async_request_refresh()
