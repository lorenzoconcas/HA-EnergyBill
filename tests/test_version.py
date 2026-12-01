"""La versione in const.py (usata per invalidare la cache della card) deve
coincidere con quella del manifest."""

import json
from pathlib import Path
import re

base = Path(__file__).resolve().parents[1] / "custom_components" / "energy_bill"
manifest = json.loads((base / "manifest.json").read_text())["version"]
const = re.search(r'^VERSION = "([^"]+)"', (base / "const.py").read_text(), re.M).group(1)
assert manifest == const, (manifest, const)
print("OK", manifest)
