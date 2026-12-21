"""Logica pura (senza Home Assistant) per la gestione delle bollette registrate."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any


def check_bill(
    bills: list[dict[str, Any]],
    start: date,
    end: date,
    kwh: float,
    amount: float,
    bill_id: str | None = None,
) -> None:
    """Valida una bolletta; solleva ValueError se non è coerente."""
    if end < start:
        raise ValueError("La fine del periodo precede l'inizio")
    if kwh < 0 or amount < 0:
        raise ValueError("kWh e importo non possono essere negativi")
    for other in bills:
        if other["id"] == bill_id:
            continue
        if start <= date.fromisoformat(other["end"]) and end >= date.fromisoformat(
            other["start"]
        ):
            raise ValueError(
                f"Il periodo si sovrappone alla bolletta {other['start']} – {other['end']}"
            )


def calibration(bills: list[dict[str, Any]]) -> float:
    """kWh fatturati / kWh misurati, su tutte le bollette con misura valida."""
    valid = [b for b in bills if b["kwh_measured"] > 0 and b["kwh_billed"] > 0]
    measured = sum(b["kwh_measured"] for b in valid)
    billed = sum(b["kwh_billed"] for b in valid)
    return round(billed / measured, 4) if measured > 0 else 1.0


def next_cycle_start(bills: list[dict[str, Any]]) -> str | None:
    """Il ciclo corrente parte il giorno dopo la fine dell'ultima bolletta."""
    if not bills:
        return None
    last = max(date.fromisoformat(b["end"]) for b in bills)
    return (last + timedelta(days=1)).isoformat()
