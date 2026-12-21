"""`id` è riservato da Home Assistant ai messaggi websocket: non va usato come parametro."""

from pathlib import Path
import re

ROOT = Path(__file__).parent.parent / "custom_components" / "energy_bill"


def test_no_reserved_id():
    assert not re.search(r'vol\.(Required|Optional)\("id"\)', (ROOT / "ws.py").read_text())
    card = (ROOT / "frontend" / "energy-bill-card.js").read_text()
    for call in re.findall(r"callWS\(\{(.*?)\}\);", card, re.S):
        assert not re.search(r"(?:^|[{,])\s*id\s*(?::|,|\}|$)", call.strip()), call


if __name__ == "__main__":
    test_no_reserved_id()
    print("OK")
