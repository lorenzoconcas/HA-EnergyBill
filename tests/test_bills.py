"""Test della logica pura delle bollette registrate."""

from datetime import date
from pathlib import Path
import sys

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "custom_components" / "energy_bill")
)
from bills import calibration, check_bill, next_cycle_start  # noqa: E402


def bill(i, start, end, billed, measured):
    return {"id": i, "start": start, "end": end, "kwh_billed": billed, "kwh_measured": measured}


def raises(fn):
    try:
        fn()
    except ValueError:
        return True
    return False


bills = [bill("a", "2026-01-01", "2026-02-28", 100, 98)]

# validazione
assert raises(lambda: check_bill(bills, date(2026, 3, 10), date(2026, 3, 1), 10, 10))
assert raises(lambda: check_bill(bills, date(2026, 3, 1), date(2026, 3, 31), -1, 10))
assert raises(lambda: check_bill(bills, date(2026, 2, 28), date(2026, 3, 31), 10, 10))  # sovrapposta
assert raises(lambda: check_bill(bills, date(2025, 12, 1), date(2026, 1, 1), 10, 10))  # sovrapposta
check_bill(bills, date(2026, 3, 1), date(2026, 4, 30), 10, 10)  # ok, adiacente
check_bill(bills, date(2026, 1, 1), date(2026, 2, 28), 100, 50, bill_id="a")  # modifica sé stessa

# calibrazione aggregata: somma fatturati / somma misurati
two = bills + [bill("b", "2026-03-01", "2026-04-30", 200, 204)]
assert calibration(two) == round(300 / 302, 4)
assert calibration([]) == 1.0
assert calibration([bill("z", "2026-01-01", "2026-01-31", 50, 0)]) == 1.0  # misura nulla ignorata

# inizio ciclo = giorno dopo l'ultima bolletta
assert next_cycle_start(two) == "2026-05-01"
assert next_cycle_start([]) is None
assert next_cycle_start(bills) == "2026-03-01"
print("OK")
