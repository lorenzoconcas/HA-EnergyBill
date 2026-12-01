"""Calcolo puro (senza Home Assistant) della bolletta Edison Dynamic Luce."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Tariff:
    """Parametri economici dell'offerta e della fornitura."""

    loss: float = 0.10  # λ perdite di rete (BT)
    contrib_a: float = 0.018  # €/kWh fino alla soglia annua
    contrib_b: float = 0.023  # €/kWh oltre la soglia annua
    threshold_kwh: float = 2200.0
    cdispd: float = 0.014642  # €/kWh corrispettivo dispacciamento
    network_kwh: float = 0.047895  # €/kWh rete + oneri di sistema
    fixed_month: float = 10.24  # €/mese quota fissa (vendita + rete)
    power_kw: float = 4.5  # kW impegnati
    power_kw_day: float = 0.0656  # €/kW/giorno quota potenza
    excise_kwh: float = 0.0227  # €/kWh accisa
    vat: float = 0.10


def energy_price(pun_net: float, tariff: Tariff, over_threshold: bool = False) -> float:
    """Prezzo €/kWh dell'energia: PUN*(1+λ) + A|B + C_DISPD."""
    contrib = tariff.contrib_b if over_threshold else tariff.contrib_a
    return pun_net * (1 + tariff.loss) + contrib + tariff.cdispd


def estimate(
    kwh_by_month: dict[str, float],
    pun_by_month: dict[str, float],
    days: float,
    tariff: Tariff,
    kwh_already: float = 0.0,
) -> dict[str, float]:
    """Stima una bolletta.

    kwh_by_month: kWh prelevati per mese ("YYYY-MM"), in ordine cronologico.
    pun_by_month: PUN mensile *netto* perdite (€/kWh) per ogni mese.
    days: giorni del periodo (per quota fissa e potenza).
    kwh_already: kWh già consumati nell'anno di fornitura prima del periodo.
    """
    energy = 0.0
    kwh_total = 0.0
    cumulative = kwh_already
    for month in sorted(kwh_by_month):
        kwh = kwh_by_month[month]
        pun = pun_by_month[month]
        under = max(0.0, min(kwh, tariff.threshold_kwh - cumulative))
        over = kwh - under
        energy += under * energy_price(pun, tariff, False)
        energy += over * energy_price(pun, tariff, True)
        cumulative += kwh
        kwh_total += kwh

    network = kwh_total * tariff.network_kwh
    fixed = tariff.fixed_month * days / 30
    power = tariff.power_kw * tariff.power_kw_day * days
    excise = kwh_total * tariff.excise_kwh
    taxable = energy + network + fixed + power + excise
    vat = taxable * tariff.vat
    return {
        "kwh": round(kwh_total, 3),
        "energy": round(energy, 2),
        "network": round(network, 2),
        "fixed": round(fixed, 2),
        "power": round(power, 2),
        "excise": round(excise, 2),
        "taxable": round(taxable, 2),
        "vat": round(vat, 2),
        "total": round(taxable + vat, 2),
        "avg_price": round(energy / kwh_total, 5) if kwh_total else 0.0,
    }
