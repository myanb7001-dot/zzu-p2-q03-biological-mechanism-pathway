"""Stable platform entrypoint: forwards to the path declared in meta.json."""
from __future__ import annotations

import json
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
meta = json.loads((ROOT / "meta.json").read_text(encoding="utf-8"))
entry = ROOT / meta["entrypoint"]
sys.path.insert(0, str(entry.parent))
runpy.run_path(str(entry), run_name="__main__")
