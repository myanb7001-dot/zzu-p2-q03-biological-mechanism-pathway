"""Biological semantics regression and isolated synthetic smoke test."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import core  # noqa: E402


@contextmanager
def _workspace():
    base = Path(os.environ.get("ZZU_SELFTEST_TMP", tempfile.gettempdir())) / ("zzu_q03_" + uuid.uuid4().hex)
    base.mkdir(parents=True)
    try:
        yield str(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    text = "KINASA 激活 KINASB。KINASB 抑制 KINASC。KINASC 与 KINASA 结合。KINASD 被 KINASA 抑制。KINASA 不抑制 KINASC。KINASB 位于细胞质。"
    entities = core._entities(text)
    edges, rejected = core._edges(text, entities)
    triples = {(e["source"], e["target"], e["kind"]) for e in edges}
    assert ("KINASA", "KINASB", "activation") in triples
    assert ("KINASB", "KINASC", "inhibition") in triples
    assert ("KINASC", "KINASA", "binding") in triples
    assert ("KINASA", "KINASD", "inhibition") in triples  # passive 被 endpoint
    assert len(rejected) == 1
    spaced = "蛋白 A 抑制蛋白 B。"
    spaced_entities = core._entities(spaced)
    spaced_edges, _ = core._edges(spaced, spaced_entities)
    assert any(e["source"] == "蛋白 A" and e["target"] == "蛋白 B" for e in spaced_edges), spaced_entities
    tbar = core._marker("inhibition", 0, 50, 100, 50, "#dc2626", legend=True)
    perpendicular = re.search(r'data-role="inhibition-tbar"', tbar)
    assert perpendicular and 'x1="100.00"' in tbar and 'x2="100.00"' in tbar and "marker-end" not in tbar
    binding = core._marker("binding", 0, 50, 100, 50, "#7c3aed", legend=True)
    assert "marker-end" not in binding
    with _workspace() as td:
        base = Path(td)
        inp, out, work = base / "input", base / "output", base / "work"
        inp.mkdir()
        (inp / "case.json").write_text(json.dumps({"case_id": "SYNTHETIC_Q03", "output_contract": {
            "editable_source": "", "exported_previews": "", "required_but_absent": ""}}), encoding="utf-8")
        (inp / "task.md").write_text("绘制来源可追溯的机制通路图。", encoding="utf-8")
        (inp / "mechanism.txt").write_text(text, encoding="utf-8")
        env = dict(os.environ, PG_INPUT_DIR=str(inp), PG_OUTPUT_DIR=str(out), PG_WORK_DIR=str(work), PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "reproduce.py")], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert result["case_id"] == "SYNTHETIC_Q03" and result["required_but_absent"] == ""
        manifest = json.loads((out / "pathway_manifest.json").read_text(encoding="utf-8"))
        assert len(manifest["rejected_negated_statements"]) == 1
        assert any(e["source"] == "KINASA" and e["target"] == "KINASD" for e in manifest["edges"])
        assert any(e["label"] == "KINASB" and e["compartment"] == "细胞质" for e in manifest["entities"]), manifest["entities"]
        assert all(e["evidence"]["quote"] in text for e in manifest["edges"])
        root = ET.parse(result["editable_source"]).getroot()
        for el in root.iter():
            if el.attrib.get("data-role") == "undirected-binding":
                assert "marker-end" not in el.attrib
        assert result["self_check"]["layout_ok"], manifest["layout_audit"]
        for preview in result["exported_previews"]:
            p = Path(preview)
            magic = p.read_bytes()[:8]
            assert (p.suffix == ".png" and magic.startswith(b"\x89PNG")) or (p.suffix == ".pdf" and magic.startswith(b"%PDF"))
        print("Q03 PASS", json.dumps({"edges": len(edges), "negated_rejected": len(rejected),
                                     "passive_direction": "passed", "T_bar": "target perpendicular",
                                     "previews": len(result["exported_previews"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
