"""Prints what Home Assistant's phone integration needs, so that the blueprint test can load it."""

import json
from pathlib import Path

import homeassistant.components as components

ROOT = Path(components.__path__[0])
names, found = ["mobile_app", "conversation"], set()
while names:
    name = names.pop()
    if name not in found:
        found.add(name)
        manifest = json.loads((ROOT / name / "manifest.json").read_text())
        names += manifest.get("dependencies", []) + manifest.get("after_dependencies", [])
for name in sorted(found):
    print(*json.loads((ROOT / name / "manifest.json").read_text()).get("requirements", []), sep="\n")
