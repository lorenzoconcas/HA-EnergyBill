"""Test del calcolo della bolletta con valori di esempio verificabili a mano."""

from pathlib import Path
import sys

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "custom_components" / "energy_bill")
)
from calc import Tariff, energy_price, estimate  # noqa: E402

T = Tariff(
    loss=0.10,
    contrib_a=0.02,
    contrib_b=0.03,
    threshold_kwh=2200,
    cdispd=0.01,
    network_kwh=0.05,
    fixed_month=10.0,
    power_kw=3.0,
    power_kw_day=0.06,
    excise_kwh=0.02,
    vat=0.10,
)


def close(a, b, tol=0.005):
    assert abs(a - b) <= tol, (a, b)


# Prezzo: PUN 0,20 * 1,10 + 0,02 + 0,01 = 0,25 (sotto soglia), 0,26 (oltre)
close(energy_price(0.20, T, False), 0.25, 1e-9)
close(energy_price(0.20, T, True), 0.26, 1e-9)

# 100 kWh in un mese, 30 giorni, sotto soglia
r = estimate({"2026-01": 100}, {"2026-01": 0.20}, days=30, tariff=T)
close(r["energy"], 25.00)  # 100 * 0,25
close(r["network"], 5.00)  # 100 * 0,05
close(r["fixed"], 10.00)  # 10 €/mese * 30/30
close(r["power"], 5.40)  # 3 kW * 0,06 * 30
close(r["excise"], 2.00)  # 100 * 0,02
close(r["taxable"], 47.40)
close(r["vat"], 4.74)
close(r["total"], 52.14)

# Soglia annua: 50 kWh già consumati sotto soglia, 100 kWh in totale con soglia a 100
t2 = Tariff(**{**T.__dict__, "threshold_kwh": 100})
r2 = estimate({"2026-01": 100}, {"2026-01": 0.20}, days=30, tariff=t2, kwh_already=50)
close(r2["energy"], 50 * 0.25 + 50 * 0.26)  # metà sotto soglia, metà sopra

# Due mesi con PUN diversi
r3 = estimate(
    {"2026-01": 50, "2026-02": 50},
    {"2026-01": 0.20, "2026-02": 0.30},
    days=60,
    tariff=T,
)
close(r3["energy"], 50 * 0.25 + 50 * (0.30 * 1.1 + 0.03))

print("OK")
