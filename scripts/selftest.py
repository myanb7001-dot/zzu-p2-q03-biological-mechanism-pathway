"""Synthetic regressions for Q03 scientific semantics and delivery contract.

These fixtures deliberately exercise defects that the earlier implementation
missed: collapsed modification semantics, recruitment, feedback topology,
source-bound encodings, no-data behaviour, and false transmembrane annotation.
They are not official cases and do not estimate a score.
"""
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
        yield Path(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def _run_case(base, name, mechanism, extra=None, edits=None):
    inp, out, work = base / (name + "_input"), base / (name + "_output"), base / (name + "_work")
    inp.mkdir()
    case = {"case_id": name, "output_contract": {
        "editable_source": "", "exported_previews": "", "required_but_absent": ""}}
    if edits:
        case["edits"] = edits
    (inp / "case.json").write_text(json.dumps(case), encoding="utf-8")
    (inp / "task.md").write_text("绘制来源可追溯的机制通路图；保留否定、不确定性和动态契约。", encoding="utf-8")
    (inp / "a_mechanism.txt").write_text(mechanism, encoding="utf-8")
    for filename, content in (extra or {}).items():
        (inp / filename).write_text(content, encoding="utf-8")
    env = dict(os.environ, PG_INPUT_DIR=str(inp), PG_OUTPUT_DIR=str(out), PG_WORK_DIR=str(work),
               PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "reproduce.py")],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    manifest = json.loads((out / "pathway_manifest.json").read_text(encoding="utf-8"))
    assert result["case_id"] == name and result["required_but_absent"] == ""
    assert result["self_check"]["ok"], json.dumps(result["self_check"], ensure_ascii=False)
    assert manifest["layout_audit"]["ok"], json.dumps(manifest["layout_audit"], ensure_ascii=False)
    for preview in result["exported_previews"]:
        path = Path(preview)
        magic = path.read_bytes()[:8]
        assert (path.suffix == ".png" and magic.startswith(b"\x89PNG")) or (
            path.suffix == ".pdf" and magic.startswith(b"%PDF")), preview
    return result, manifest, ET.parse(result["editable_source"]).getroot()


def main():
    # Backward-compatible extraction plus explicit modification/recruitment roles.
    text = ("KINASA 激活 KINASB。KINASB 抑制 KINASC。KINASC 与 KINASA 结合。"
            "KINASD 被 KINASA 抑制。KINASA 不抑制 KINASC。KINASB 位于细胞质。"
            "KINASA 磷酸化 KINASB。KINASB 泛素化 KINASC。KINASE 招募 RECR。"
            "AMBA 与 AMBB 的磷酸化。")
    entities = core._entities(text)
    edges, rejected, unresolved = core._edges(text, entities)
    triples = {(e["source"], e["target"], e["kind"]) for e in edges}
    assert ("KINASA", "KINASB", "activation") in triples
    assert ("KINASB", "KINASC", "inhibition") in triples
    assert ("KINASC", "KINASA", "binding") in triples
    assert ("KINASA", "KINASD", "inhibition") in triples  # passive 被 endpoint
    assert ("KINASA", "KINASB", "phosphorylation") in triples
    assert ("KINASB", "KINASC", "ubiquitination") in triples
    assert ("KINASE", "RECR", "recruitment") in triples
    assert ("AMBA", "AMBB", "phosphorylation") not in triples  # no guessed modifier
    assert any(x["kind"] == "phosphorylation" and "AMBA" in x["quote"] for x in unresolved)
    assert len(rejected) == 1
    modifications = [e for e in edges if e["kind"] in core.MODIFICATION_KINDS]
    assert modifications and all(e["modifier"] == e["source"] and e["modified_target"] == e["target"]
                                for e in modifications)
    spaced = "蛋白 A 抑制蛋白 B。"
    spaced_edges, _, _ = core._edges(spaced, core._entities(spaced))
    assert any(e["source"] == "蛋白 A" and e["target"] == "蛋白 B" for e in spaced_edges)

    # Shared glyph functions: T-bar target, binding without arrow, P/Ub target badges.
    tbar = core._marker("inhibition", 0, 50, 100, 50, "#dc2626", legend=True)
    assert re.search(r'data-role="inhibition-tbar"', tbar) and 'x1="100.00"' in tbar and 'x2="100.00"' in tbar
    assert "marker-end" not in tbar
    binding = core._marker("binding", 0, 50, 100, 50, "#7c3aed", legend=True)
    assert "marker-end" not in binding and 'data-role="undirected-binding"' in binding
    assert "modification-target-badge" in core._marker("phosphorylation", 0, 50, 100, 50, "#0891b2", legend=True)
    assert ">Ub</text>" in core._marker("ubiquitination", 0, 50, 100, 50, "#c026d3", legend=True)

    rich_text = (
        "跨膜受体 TMR 激活 KINASA。KINASA 激活 KINASB。KINASA 激活 BRANCHD。"
        "KINASB 磷酸化 KINASC。KINASC 泛素化 BRANCHD。BRANCHD 抑制跨膜受体 TMR。"
        "KINASC 与 KINASA 结合。KINASE 招募 RECR。KINASD 被 KINASA 抑制。"
        "KINASA 不抑制 KINASC。KINASB 位于细胞质。TFX 转录 GENEX。KINASC 转位至细胞核。"
        "AMBA 与 AMBB 的磷酸化。"
    )
    with _workspace() as base:
        source_svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 100"><text x="10" y="30">OLDLABEL</text></svg>'
        result, manifest, root = _run_case(
            base, "SYNTHETIC_Q03_NO_DATA", rich_text,
            extra={"original.svg": source_svg}, edits={"OLDLABEL": "EDITED_LONG_LABEL"})
        # Old defect: phosphorylation/ubiquitination/transcription/recruitment all collapsed.
        kinds = {e["kind"] for e in manifest["edges"]}
        assert {"phosphorylation", "ubiquitination", "transcription", "recruitment", "translocation"} <= kinds
        assert len(manifest["legend"]) == 9 and len({item["kind"] for item in manifest["legend"]}) == 9
        assert "data_encoding" not in manifest  # no source values => no visual data claim
        assert result["self_check"]["data_encoding_channels"] == []
        # Branch and directed feedback cycle are identified, and feedback is routed.
        assert any(b["entity"] == "KINASA" for b in manifest["topology"]["branches"])
        assert manifest["topology"]["feedback_present"] and manifest["topology"]["cycles"]
        assert set(manifest["topology"]["feedback_edge_ids"])
        assert manifest["layout_audit"]["routed_feedback_edges"] >= 1
        assert manifest["layout_audit"]["unrouted_long_cross_region_edges"] == 0
        # Passive/negative evidence survives integration.
        assert len(manifest["rejected_negated_statements"]) == 1
        assert any(e["source"] == "KINASA" and e["target"] == "KINASD" for e in manifest["edges"])
        assert any(e["label"] == "KINASB" and e["compartment"] == "细胞质" for e in manifest["entities"])
        assert all(e["evidence"]["quote"] in rich_text for e in manifest["edges"])
        assert any(e["label"] == "AMBA" for e in manifest["entities"])
        assert not any(e["source"] == "AMBA" and e["kind"] == "phosphorylation" for e in manifest["edges"])
        # Real membrane crossing: source annotation and geometry agree.
        tm = next(e for e in manifest["entities"] if e["label"] == "跨膜受体 TMR")
        assert tm["visual_straddles_membrane"] is True
        membrane = next(b for b in manifest["compartment_bands"] if b["compartment"] == "细胞膜")
        assert tm["box"][1] < membrane["y"] and tm["box"][1] + tm["box"][3] > membrane["y"] + membrane["height"]
        svg_nodes = [el for el in root.iter() if el.attrib.get("data-entity") == "跨膜受体 TMR" and
                     el.attrib.get("data-role") == "pathway-node"]
        assert len(svg_nodes) == 1 and svg_nodes[0].attrib["data-straddles-membrane"] == "true"
        for element in root.iter():
            if element.attrib.get("data-role") == "undirected-binding":
                assert "marker-end" not in element.attrib
        # Source-preserving edit is a copy; original bytes remain unchanged.
        original = (base / "SYNTHETIC_Q03_NO_DATA_input" / "original.svg").read_text(encoding="utf-8")
        assert original == source_svg
        edited = result["outputs"]["source_edit"]["files"][0]
        assert edited["edits"][0]["occurrences_replaced"] == 1
        assert "EDITED_LONG_LABEL" in Path(edited["editable_source"]).read_text(encoding="utf-8")

        # Explicit table data drive exactly the declared node channels.  NA and a
        # malformed time value remain unmapped; no arbitrary colour is assigned.
        data_text = "KINASA 激活 KINASB。KINASA 激活 KINASC。KINASB 位于细胞质。"
        csv_text = ("entity,expression (TPM),p_value,time,time_unit\n"
                    "KINASA,1,0.01,0,h\nKINASB,4,0.001,2,h\nKINASC,NA,NA,not-a-time,\n")
        data_result, data_manifest, data_root = _run_case(
            base, "SYNTHETIC_Q03_DATA", data_text, extra={"measurements.csv": csv_text})
        encoding = data_manifest["data_encoding"]
        assert set(encoding["channels"]) == {"expression", "significance", "timepoint"}
        assert encoding["audit"]["ok"], encoding["audit"]
        assert set(encoding["channels"]["expression"]["entries"]) == {"KINASA", "KINASB"}
        for canonical, channel in encoding["channels"].items():
            for entity, entry in channel["entries"].items():
                assert entry["field"] and entry["source"].endswith("measurements.csv")
                assert "value" in entry and "unit" in entry and "locator" in entry and "quote" in entry
                assert entity in {"KINASA", "KINASB"}
        assert any(item.get("entity") == "KINASC" and item.get("reason") == "missing"
                   for item in data_manifest["data_encoding_diagnostics"])
        encoded_rects = [el for el in data_root.iter() if el.attrib.get("data-role") == "pathway-node" and
                         el.attrib.get("data-expression-value")]
        assert len(encoded_rects) == 2
        assert all(el.attrib.get("data-expression-unit") == "tpm" for el in encoded_rects)
        assert data_result["self_check"]["data_encoding_channels"] == ["expression", "significance", "timepoint"]

    print("Q03 PASS", json.dumps({
        "semantic_edges": len(edges), "negated_rejected": len(rejected),
        "modifier_target": "explicit; ambiguous phosphorylation unresolved",
        "recruitment_transcription_translocation": "passed",
        "branch_feedback": "passed", "true_membrane_crossing": "passed",
        "data_encoding": "passed", "no_data_encoding_omitted": "passed",
        "source_preserving_edit": "passed"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
