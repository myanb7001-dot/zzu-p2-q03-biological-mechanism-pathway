"""Harness entrypoint: /input -> /app/output with early partial recovery."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C
import core

SKILL_ID = "zzu-p2-q03"


def main() -> int:
    case, task, issues = C.load_case()
    result = C.new_result(case, task, SKILL_ID)
    result["uncertainty"].extend(issues)
    materials = []
    for p in C.discover_materials():
        r = C.read_material(p)
        r["path"] = str(p)
        materials.append(r)
        if r.get("status") != "ok":
            result["uncertainty"].append("%s: %s" % (p.name, r.get("note", r.get("status", "unreadable"))))
        if r.get("partial_note"):
            result["uncertainty"].append("%s: %s" % (p.name, r["partial_note"]))
    ctx = {"case": case, "task": task, "issues": issues, "materials": materials,
           "result": result, "input_dir": C.INPUT_DIR, "work_dir": C.WORK_DIR,
           "out_dir": C.OUTPUT_DIR}
    C.WORK_DIR.mkdir(parents=True, exist_ok=True)
    # A contract-valid snapshot remains if a later renderer/parser fails.
    C.finalize_result(copy.deepcopy(result), case, {"diagnostic": "early partial snapshot; build not complete"})
    try:
        payload = core.build(ctx, result)
    except Exception as exc:
        result["status"] = "failed"
        result["uncertainty"].append("build raised %s: %s" % (type(exc).__name__, exc))
        payload = {"error": str(exc)}
    if result["status"] != "failed":
        checks_ok = bool(result["self_check"].get("ok", False))
        if checks_ok and not result["uncertainty"] and payload.get("exported_previews"):
            result["status"] = "success"
        else:
            result["status"] = "partial"
    path = C.finalize_result(result, case, payload)
    print("result.json ->", path)
    return 0 if result["status"] != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
