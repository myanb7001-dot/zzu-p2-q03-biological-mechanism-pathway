"""Source-bound biological pathway extraction, semantics, layout and audits.

The module deliberately separates interaction semantics from quantitative data
encoding.  Interaction colour/dash/endpoint glyphs are fixed by the shared
legend.  Node fill, border width and node size are quantitative only when an
explicit, exactly matched source table supplies usable values.  Ambiguous
modification endpoints and conflicting static-node values are left unmapped.
"""
from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import common as C

# kind, trigger stems, fixed semantic colour.  These colours never encode data.
INTERACTIONS = [
    ("inhibition", ("抑制", "阻断", "下调", "降解", "inhibit", "block", "downregulat", "degrad"), "#dc2626"),
    ("activation", ("激活", "促进", "上调", "诱导", "activate", "promote", "upregulat", "induc"), "#2563eb"),
    ("binding", ("结合", "相互作用", "形成复合物", "bind", "interact", "complex"), "#7c3aed"),
    ("phosphorylation", ("磷酸化", "phosphorylat"), "#0891b2"),
    ("ubiquitination", ("泛素化", "ubiquitinat"), "#c026d3"),
    ("transcription", ("转录", "transcrib"), "#059669"),
    ("recruitment", ("募集", "招募", "recruit"), "#9333ea"),
    ("translocation", ("转位", "易位", "转运", "进入", "translocat", "transport"), "#d97706"),
    ("regulation", ("调控", "表达", "regulat", "express"), "#64748b"),
]
KIND_COLORS = {kind: color for kind, _, color in INTERACTIONS}
MODIFICATION_KINDS = {"phosphorylation", "ubiquitination"}
PROCESS_TARGET_KINDS = MODIFICATION_KINDS | {"transcription"}
BIO_PAT = re.compile(
    r"(?:跨膜)?(?:蛋白|激酶|受体|因子|基因|酶|复合物|信号通路)\s*[A-Za-z0-9][A-Za-z0-9\-]{0,15}|"
    r"\b[A-Z][A-Z0-9]{1,11}\b(?:-\d+)?|"
    r"[「『\"“]([^」』\"”]{2,32})[」』\"”]|"
    r"(?:跨膜)?[\u4e00-\u9fa5A-Za-z0-9\-]{2,20}?(?:蛋白|激酶|受体|因子|基因|酶|复合物|信号通路|细胞(?!质|核|膜))(?!\s*[A-Za-z0-9])|"
    r"细胞外|细胞内|细胞质|胞质|细胞核|核内|细胞膜|线粒体|内质网")
COMPARTMENTS = ("细胞外", "细胞膜", "细胞质", "细胞核")
COMPARTMENT_ALIASES = {"胞质": "细胞质", "细胞内": "细胞质", "核内": "细胞核"}
KNOWN_EXTRA_COMPARTMENTS = ("线粒体", "内质网")
LEADING_NOISE = re.compile(r"^(?:结果|研究|实验|数据)?(?:显示|表明|证明|发现|其中|然后|随后|通过|采用|使用|在|由|的|和|与|及|了)+")
SVG_WIDTH = 1500
NODE_W, NODE_H = 220, 66


def _clean_label(label):
    label = LEADING_NOISE.sub("", label.strip())
    for cue in ("磷酸化", "泛素化", "转录", "募集", "招募", "激活", "抑制", "促进", "阻断", "诱导", "调控", "表达", "结合", "转位", "转运"):
        if cue in label[:-2]:
            label = label.rsplit(cue, 1)[-1]
    return label.strip(" ，,：:的")


def _entity_kind(label):
    if "跨膜" in label:
        return "transmembrane_receptor" if "受体" in label else "transmembrane_entity"
    if any(x in label for x in COMPARTMENTS + KNOWN_EXTRA_COMPARTMENTS) or label in COMPARTMENT_ALIASES:
        return "compartment"
    if "基因" in label:
        return "gene"
    if "蛋白" in label:
        return "protein"
    if "受体" in label:
        return "receptor"
    if "细胞" in label:
        return "cell"
    if "复合物" in label:
        return "complex"
    return "biological_entity"


def _entities(text):
    out, seen = [], set()
    for m in BIO_PAT.finditer(text):
        label = _clean_label(next((g for g in m.groups() if g), m.group(0)))
        if len(label) < 2 or label.lower() in {"the", "and", "for", "with", "from"}:
            continue
        if label not in seen:
            seen.add(label)
            out.append({"label": label, "start": m.start(), "end": m.end(),
                        "kind": _entity_kind(label),
                        "quote": C.make_quote(text, m.start(), max(1, m.end() - m.start()))})
    return out


def _sentences(text):
    return C.sentence_spans(text)


def _negated(sent, start):
    prefix = sent[max(0, start - 28):start]
    return bool(re.search(r"(?:不|未|无|没有|并未|未能|不能)\s*$|(?i:\b(?:not|no|never|without)\s+)$", prefix))


def _edges(text, entities):
    """Return directed/undirected claims, negations and unresolved triggers.

    A two-left-entity fallback is allowed only for an explicit causative process
    construction (for example ``A 使 B 磷酸化``).  Thus ``A 与 B 的磷酸化`` is
    recorded as unresolved instead of inventing A as the modifier.
    """
    labels = entities if entities and isinstance(entities[0], str) else [e["label"] for e in entities]
    occurrences = [{"label": label, "start": m.start(), "end": m.end()}
                   for label in dict.fromkeys(labels) for m in re.finditer(re.escape(label), text)]
    edges, rejected, unresolved = [], [], []
    for offset, sent in _sentences(text):
        spans = [{"label": e["label"], "start": e["start"] - offset,
                  "end": e["end"] - offset} for e in occurrences
                 if offset <= e["start"] < offset + len(sent)]
        spans.sort(key=lambda x: x["start"])
        for kind, words, _ in INTERACTIONS:
            for word in words:
                for hit in re.finditer(re.escape(word), sent, re.I):
                    if _negated(sent, hit.start()):
                        rejected.append({"trigger": word, "kind": kind, "reason": "negated",
                                         "start": offset + hit.start(), "quote": sent})
                        continue
                    left = [e for e in spans if e["end"] <= hit.start()]
                    right = [e for e in spans if e["start"] >= hit.end()]
                    a = b = None
                    assignment = "unresolved"
                    if kind != "binding":
                        passive = list(re.finditer("被", sent[:hit.start()]))
                        if passive:
                            p = passive[-1].start()
                            targets = [e for e in left if e["end"] <= p]
                            sources = [e for e in left if e["start"] >= p + 1]
                            if targets and sources:
                                a, b = sources[-1], targets[-1]
                                assignment = "explicit_passive_被"
                        by = re.search(r"(?i)\bby\b", sent[hit.end():])
                        if a is None and by and left and right:
                            a, b = right[0], left[-1]
                            assignment = "explicit_passive_by"
                    if a is None and left and right:
                        a, b = left[-1], right[0]
                        assignment = "explicit_left_to_right"
                    if a is None and kind == "binding" and len(left) >= 2:
                        a, b = left[-2], left[-1]
                        assignment = "explicit_symmetric_binding"
                    if a is None and kind in PROCESS_TARGET_KINDS and len(left) >= 2:
                        first, second = left[-2], left[-1]
                        between = sent[first["end"]:second["start"]]
                        if re.search(r"使|促进|诱导|激活", between):
                            a, b = first, second
                            assignment = "explicit_causative_process_target"
                    if a is None or b is None or a["label"] == b["label"]:
                        unresolved.append({"trigger": word, "kind": kind, "start": offset + hit.start(),
                                           "quote": sent, "reason": "modifier/target or relation endpoints ambiguous"})
                        continue
                    edge = {"source": a["label"], "target": b["label"], "kind": kind,
                            "trigger": sent[hit.start():hit.end()],
                            "direction": "undirected" if kind == "binding" else "forward",
                            "endpoint_assignment": assignment,
                            "start": offset, "quote": sent}
                    if kind in MODIFICATION_KINDS:
                        edge["modifier"] = a["label"]
                        edge["modified_target"] = b["label"]
                    edges.append(edge)
    # In constructions such as "A 激活 B 转录", the specific process relation
    # carries the semantics; do not also assert a generic direct activation.
    specific = {(e["source"], e["target"], e["quote"]) for e in edges if e["kind"] in PROCESS_TARGET_KINDS}
    edges = [e for e in edges if not (e["kind"] in {"activation", "regulation"} and
                                      (e["source"], e["target"], e["quote"]) in specific)]
    uniq = list({(e["source"], e["target"], e["kind"], e["start"]): e for e in edges}.values())
    rejected = list({(e["kind"], e["start"], e["trigger"]): e for e in rejected}.values())
    unresolved = list({(e["kind"], e["start"], e["trigger"]): e for e in unresolved}.values())
    return uniq, rejected, unresolved


def _locations(text, entities):
    locations, occurrences = [], []
    for entity in entities:
        for match in re.finditer(re.escape(entity["label"]), text):
            occurrences.append({**entity, "start": match.start(), "end": match.end(),
                                "quote": C.make_quote(text, match.start(), len(match.group(0)))})
    raw_compartments = list(COMPARTMENT_ALIASES.items()) + [(x, x) for x in COMPARTMENTS + KNOWN_EXTRA_COMPARTMENTS]
    for offset, sent in _sentences(text):
        spans = [e for e in occurrences if offset <= e["start"] < offset + len(sent)]
        for entity in spans:
            if entity["kind"] == "compartment":
                continue
            local = entity["start"] - offset
            tail = sent[local:local + 100]
            for raw, canonical in raw_compartments:
                match = re.search(r"(?:位于|定位于|locali[sz]\w*\s+(?:to|in))\s*" + re.escape(raw), tail, re.I)
                if match and not _negated(tail, match.start()):
                    locations.append({"entity": entity["label"], "compartment": canonical,
                                      "start": offset, "quote": sent})
                    break
            if entity["kind"].startswith("transmembrane"):
                locations.append({"entity": entity["label"], "compartment": "细胞膜",
                                  "start": entity["start"], "quote": entity["quote"]})
    return list({(x["entity"], x["compartment"], x["start"]): x for x in locations}.values())


# ---------------- Explicit source-data encoding ----------------

DATA_ALIASES = {
    "expression": {"expression", "expr", "expression_value", "abundance", "log2fc", "表达量", "表达值", "丰度"},
    "significance": {"p", "p_value", "pvalue", "padj", "adjusted_p", "q_value", "fdr", "显著性", "校正p值"},
    "timepoint": {"time", "timepoint", "time_point", "时间点", "时间"},
}
ENTITY_ALIASES = {"entity", "name", "id", "gene", "protein", "实体", "名称", "基因", "蛋白"}
UNIT_ALIASES = {
    "expression": {"expression_unit", "expr_unit", "表达量单位", "表达单位"},
    "significance": {"significance_unit", "p_unit", "显著性单位"},
    "timepoint": {"time_unit", "timepoint_unit", "时间单位"},
}


def _norm_header(value):
    return re.sub(r"\s+", "_", str(value).strip().lower().replace("（", "(").replace("）", ")"))


def _canonical_field(header):
    norm = _norm_header(header)
    bare = re.sub(r"\([^)]*\)$", "", norm).rstrip("_")
    for canonical, aliases in DATA_ALIASES.items():
        if norm in aliases or bare in aliases:
            return canonical
    return None


def _header_unit(header):
    match = re.search(r"\(([^)]*)\)\s*$", _norm_header(header))
    return match.group(1).strip() if match else None


def _table_records(material):
    """Yield header, row, locator and verbatim-ish row quote from real tables."""
    tables = material.get("tables") or []
    if tables:
        for table in tables:
            rows = table.get("rows") or []
            if len(rows) < 2:
                continue
            for index, row in enumerate(rows[1:], start=2):
                yield rows[0], row, "sheet:%s!row:%d" % (table.get("sheet", "?"), index), "\t".join(row)
        return
    path = Path(material.get("path", ""))
    if path.suffix.lower() in {".csv", ".tsv"}:
        text = material.get("text", "")
        rows = C.parse_delimited(text)
        source_lines = [line for line in text.splitlines() if line.strip()]
        if len(rows) >= 2:
            for index, row in enumerate(rows[1:], start=2):
                quote = source_lines[index - 1] if index - 1 < len(source_lines) else "\t".join(row)
                yield rows[0], row, "row:%d" % index, quote
    elif path.suffix.lower() == ".json":
        try:
            value = json.loads(material.get("text", ""))
        except (json.JSONDecodeError, TypeError):
            return
        records = value if isinstance(value, list) else value.get("records", []) if isinstance(value, dict) else []
        if records and all(isinstance(row, dict) for row in records):
            header = list(dict.fromkeys(str(key) for row in records for key in row))
            for index, row in enumerate(records, start=1):
                values = ["" if row.get(key) is None else str(row.get(key)) for key in header]
                yield header, values, "record:%d" % index, json.dumps(row, ensure_ascii=False)


def _is_explicit_data_table(material):
    """Do not parse measurement headers/cells as mechanism prose."""
    for header, _, _, _ in _table_records(material):
        norms = [_norm_header(value) for value in header]
        has_entity = any(value in ENTITY_ALIASES for value in norms)
        has_data = any(_canonical_field(value) for value in header)
        return bool(has_entity and has_data)
    return False


def _numeric_value(raw, canonical):
    text = str(raw).strip()
    if text.lower() in C.MISSING_TOKENS:
        return None, None, "missing"
    unit = None
    number = text
    if canonical == "timepoint":
        match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*([A-Za-zμ小时分钟天]+)?", text)
        if match:
            number, unit = match.group(1), match.group(2)
    try:
        value = float(number)
    except ValueError:
        return None, unit, "not_an_exact_numeric_value"
    if not math.isfinite(value):
        return None, unit, "non_finite"
    if canonical == "significance" and not 0 < value <= 1:
        return None, unit, "significance_requires_0_lt_value_lte_1"
    if canonical == "timepoint" and value < 0:
        return None, unit, "negative_timepoint_not_mapped"
    return value, unit, None


def _mix(a, b, t):
    av = tuple(int(a[i:i + 2], 16) for i in (1, 3, 5))
    bv = tuple(int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join("%02x" % round(x + (y - x) * t) for x, y in zip(av, bv))


def _extract_data_encoding(materials, labels, result):
    candidates = {key: [] for key in DATA_ALIASES}
    diagnostics, digest_cache = [], {}
    recognized_any = False
    for material in materials:
        if material.get("status") != "ok":
            continue
        source = str(material.get("path", ""))
        if not source:
            continue
        for header, row, locator, quote in _table_records(material):
            if not header:
                continue
            norms = [_norm_header(x) for x in header]
            entity_columns = [i for i, value in enumerate(norms) if value in ENTITY_ALIASES]
            field_columns = [(i, _canonical_field(value)) for i, value in enumerate(header)]
            field_columns = [(i, key) for i, key in field_columns if key and norms[i] not in UNIT_ALIASES.get(key, set())]
            if not entity_columns or not field_columns:
                continue
            if len(entity_columns) > 1:
                diagnostics.append({"source": source, "locator": locator, "reason": "multiple_entity_columns_ambiguous"})
                continue
            recognized_any = True
            entity_index = entity_columns[0]
            raw_entity = row[entity_index].strip() if entity_index < len(row) else ""
            if raw_entity not in labels:
                continue  # exact matching only; unrelated table rows are not errors
            for column, canonical in field_columns:
                raw = row[column] if column < len(row) else ""
                value, inline_unit, error = _numeric_value(raw, canonical)
                if error:
                    diagnostics.append({"source": source, "locator": locator, "entity": raw_entity,
                                        "field": str(header[column]), "raw_value": str(raw), "reason": error})
                    continue
                unit = inline_unit or _header_unit(header[column])
                unit_aliases = UNIT_ALIASES[canonical]
                for possible, norm in enumerate(norms):
                    if norm in unit_aliases and possible < len(row) and str(row[possible]).strip():
                        unit = str(row[possible]).strip()
                        break
                if source not in digest_cache:
                    digest_cache[source] = C.sha256_file(Path(source))
                candidates[canonical].append({
                    "entity": raw_entity, "field": str(header[column]), "value": value,
                    "raw_value": str(raw), "unit": unit, "unit_status": "stated" if unit else "not_stated",
                    "source": source, "locator": locator, "quote": quote,
                    "sha256": digest_cache[source]})
    channels = {}
    for canonical, records in candidates.items():
        if not records:
            continue
        signatures = {(r["field"], r["unit"]) for r in records}
        if len(signatures) > 1:
            diagnostics.append({"field": canonical, "reason": "multiple_source_fields_or_units_not_combined",
                                "variants": sorted([list(x) for x in signatures], key=str)})
            continue
        by_entity = {}
        conflicts = set()
        for record in records:
            previous = by_entity.get(record["entity"])
            if previous and previous["value"] != record["value"]:
                conflicts.add(record["entity"])
                diagnostics.append({"field": canonical, "entity": record["entity"],
                                    "reason": "multiple_distinct_values_cannot_encode_one_static_node"})
            else:
                by_entity[record["entity"]] = record
        usable = {key: value for key, value in by_entity.items() if key not in conflicts}
        if not usable:
            continue
        values = [r["value"] for r in usable.values()]
        low, high = min(values), max(values)
        entries = {}
        for entity, record in usable.items():
            if canonical == "significance":
                scaled = [-math.log10(r["value"]) for r in usable.values()]
                lo, hi = min(scaled), max(scaled)
                score = -math.log10(record["value"])
                t = 0.5 if hi == lo else (score - lo) / (hi - lo)
                visual = {"stroke_width": round(1.6 + 2.4 * t, 3)}
            else:
                t = 0.5 if high == low else (record["value"] - low) / (high - low)
                if canonical == "expression":
                    visual = {"fill": _mix("#f8fafc", "#2563eb", t)}
                else:
                    visual = {"width": round(200 + 35 * t, 3), "height": round(60 + 16 * t, 3)}
            entries[entity] = {**record, "normalized": round(t, 6), "visual_value": visual}
        channel_name = {"expression": "node_fill", "significance": "node_stroke_width",
                        "timepoint": "node_size_non_transmembrane"}[canonical]
        scale = "-log10(value), then linear normalization; constant values use midpoint" if canonical == "significance" else "linear normalization; constant values use midpoint"
        channels[canonical] = {"visual_channel": channel_name, "field": records[0]["field"],
                               "unit": records[0]["unit"], "unit_status": records[0]["unit_status"],
                               "range": [low, high], "scale": scale, "entries": entries}
    if recognized_any and not channels:
        result["uncertainty"].append("explicit data columns found but no unambiguous numeric node encoding was generated")
    if diagnostics:
        result["uncertainty"].append("%d source-data value(s)/group(s) left unencoded; see data_encoding_diagnostics" % len(diagnostics))
    return {"channels": channels, "diagnostics": diagnostics[:100]}


# ---------------- Topology and source-bound layout ----------------

def _topology(edges):
    directed = [e for e in edges if e.get("direction") == "forward"]
    nodes = sorted({e["source"] for e in directed} | {e["target"] for e in directed})
    outgoing = {node: [] for node in nodes}
    incoming = {node: [] for node in nodes}
    for edge in directed:
        outgoing.setdefault(edge["source"], []).append(edge)
        incoming.setdefault(edge["target"], []).append(edge)
    branches = [{"entity": node, "targets": [e["target"] for e in outgoing[node]],
                 "edge_ids": [e["id"] for e in outgoing[node]]}
                for node in nodes if len(outgoing[node]) >= 2]
    convergences = [{"entity": node, "sources": [e["source"] for e in incoming[node]],
                     "edge_ids": [e["id"] for e in incoming[node]]}
                    for node in nodes if len(incoming[node]) >= 2]
    cycles, seen = [], set()
    # Bounded simple-cycle enumeration; official figures are small, and the cap
    # prevents pathological graphs from consuming the runtime budget.
    for start in nodes:
        def visit(node, path_nodes, path_edges):
            if len(cycles) >= 200:
                return
            for edge in outgoing.get(node, []):
                target = edge["target"]
                if target == start and path_edges:
                    key = tuple(sorted(path_edges + [edge["id"]]))
                    if key not in seen:
                        seen.add(key)
                        cycles.append({"nodes": path_nodes[:], "edge_ids": list(key)})
                elif target not in path_nodes and target >= start:
                    visit(target, path_nodes + [target], path_edges + [edge["id"]])
        visit(start, [start], [])
    feedback_ids = sorted({edge_id for cycle in cycles for edge_id in cycle["edge_ids"]})
    return {"directed_edge_count": len(directed), "branches": branches,
            "convergences": convergences, "cycles": cycles[:200],
            "feedback_present": bool(cycles), "feedback_edge_ids": feedback_ids,
            "binding_edges_excluded_from_direction_analysis": len(edges) - len(directed)}


def _ordered_groups(groups, edges):
    groups = {key: list(value) for key, value in groups.items()}
    neighbours = {label: set() for labels in groups.values() for label in labels}
    for edge in edges:
        a, b = edge["source"], edge["target"]
        if a in neighbours and b in neighbours:
            neighbours[a].add(b)
            neighbours[b].add(a)
    column = {}
    for labels in groups.values():
        for index, label in enumerate(labels):
            column[label] = index % 4
    for _ in range(3):
        for labels in groups.values():
            def score(label):
                related = [column[n] for n in neighbours.get(label, ()) if n in column]
                return (sum(related) / len(related) if related else column[label], column[label])
            labels.sort(key=score)
            for index, label in enumerate(labels):
                column[label] = index
    return groups


def _layout(entities, location_map, edges=(), size_map=None):
    size_map = size_map or {}
    by_label = {e["label"]: e for e in entities}
    groups = {c: [] for c in COMPARTMENTS}
    groups["位置未注明"] = []
    for entity in entities:
        if entity["kind"] == "compartment":
            compartment = COMPARTMENT_ALIASES.get(entity["label"], entity["label"])
            groups.setdefault(compartment, []).append(entity["label"])
        else:
            groups.setdefault(location_map.get(entity["label"], "位置未注明"), []).append(entity["label"])
    groups = _ordered_groups(groups, edges)
    pos, bands, entity_band = {}, [], {}
    y = 180
    extra = sorted(set(groups) - set(COMPARTMENTS) - {"位置未注明"})
    for compartment in list(COMPARTMENTS) + extra + ["位置未注明"]:
        labels = groups.get(compartment, [])
        if not labels:
            continue
        if compartment == "细胞膜":
            y += 50  # clearance for nodes that genuinely extend above the membrane
            for row_index in range(0, len(labels), 4):
                row_labels = labels[row_index:row_index + 4]
                band = {"compartment": compartment, "x": 30, "y": y,
                        "width": SVG_WIDTH - 60, "height": 96, "row": row_index // 4 + 1}
                bands.append(band)
                for index, label in enumerate(row_labels):
                    entity = by_label[label]
                    is_tm = entity["kind"].startswith("transmembrane") and location_map.get(label) == "细胞膜"
                    w, h = (NODE_W, 144) if is_tm else (NODE_W, NODE_H)
                    x = 180 + index * 330 - w / 2
                    yy = y - 24 if is_tm else y + (96 - h) / 2
                    pos[label] = (x, yy, w, h)
                    entity_band[label] = len(bands) - 1
                y += 96 + 60
            continue
        rows = [labels[i:i + 4] for i in range(0, len(labels), 4)]
        band_h = max(112, len(rows) * 118 + 38)
        band = {"compartment": compartment, "x": 30, "y": y,
                "width": SVG_WIDTH - 60, "height": band_h, "row": 1}
        bands.append(band)
        for row_index, row_labels in enumerate(rows):
            for index, label in enumerate(row_labels):
                visual = size_map.get(label, {})
                w, h = visual.get("width", NODE_W), visual.get("height", NODE_H)
                x = 180 + index * 330 - w / 2
                yy = y + 42 + row_index * 118 + (NODE_H - h) / 2
                pos[label] = (x, yy, w, h)
                entity_band[label] = len(bands) - 1
        y += band_h + 22
    return pos, bands, max(780, y + 45), entity_band


def _transmembrane_audit(entities, location_map, pos, bands):
    records, issues = [], []
    for entity in entities:
        if not entity["kind"].startswith("transmembrane"):
            continue
        label = entity["label"]
        box = pos.get(label)
        candidates = [b for b in bands if b["compartment"] == "细胞膜" and box and
                      box[0] < b["x"] + b["width"] and box[0] + box[2] > b["x"]]
        straddles = False
        band = None
        for candidate in candidates:
            if box[1] < candidate["y"] and box[1] + box[3] > candidate["y"] + candidate["height"]:
                straddles, band = True, candidate
                break
        record = {"entity": label, "declared_compartment": location_map.get(label),
                  "visual_straddles_membrane": straddles, "box": list(box) if box else None,
                  "membrane_band": band}
        if not straddles:
            record["limitation"] = "cannot verify a source-supported membrane band crossing; entity not annotated as straddling"
            issues.append(label)
        records.append(record)
    return {"ok": not issues, "records": records, "unresolved": issues}


# ---------------- Shared interaction glyphs and collision-aware labels ----------------

def _border_points(a, b, w=NODE_W, h=NODE_H):
    ac = (a[0] + w / 2, a[1] + h / 2)
    bc = (b[0] + w / 2, b[1] + h / 2)
    dx, dy = bc[0] - ac[0], bc[1] - ac[1]
    if dx == 0 and dy == 0:
        return ac[0], ac[1], bc[0], bc[1]
    scale_a = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    scale_b = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    return ac[0] + dx * scale_a, ac[1] + dy * scale_a, bc[0] - dx * scale_b, bc[1] - dy * scale_b


def _box_border_points(a, b):
    ac = (a[0] + a[2] / 2, a[1] + a[3] / 2)
    bc = (b[0] + b[2] / 2, b[1] + b[3] / 2)
    dx, dy = bc[0] - ac[0], bc[1] - ac[1]
    if dx == 0 and dy == 0:
        return ac[0], ac[1], bc[0], bc[1]
    sa = 1 / max(abs(dx) / (a[2] / 2), abs(dy) / (a[3] / 2))
    sb = 1 / max(abs(dx) / (b[2] / 2), abs(dy) / (b[3] / 2))
    return ac[0] + dx * sa, ac[1] + dy * sa, bc[0] - dx * sb, bc[1] - dy * sb


def _dash(kind):
    return {"regulation": "3 3", "phosphorylation": "6 3", "ubiquitination": "2 3 8 3",
            "transcription": "2 3", "recruitment": "8 3 2 3", "translocation": "12 5"}.get(kind, "")


def _target_badge(kind, x1, y1, x2, y2, color):
    label = {"phosphorylation": "P", "ubiquitination": "Ub"}.get(kind)
    if not label:
        return ""
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1
    x, y = x2 - dx / length * 18, y2 - dy / length * 18
    radius = 9 if label == "P" else 11
    return ('<circle cx="%.2f" cy="%.2f" r="%d" fill="#ffffff" stroke="%s" stroke-width="1.5" data-role="modification-target-badge"/>\n'
            % (x, y, radius, color) +
            C.svg_text(x, y + 3.5, label, 9, "middle", color, "bold", 'data-role="modification-target-label"'))


def _line_glyph(kind, x1, y1, x2, y2, color):
    role = "undirected-binding" if kind == "binding" else kind
    extra = 'data-role="%s" data-interaction-kind="%s"' % (role, kind)
    if kind == "inhibition":
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        px, py = -dy / length * 10, dx / length * 10
        return (C.svg_line(x1, y1, x2, y2, stroke=color, extra=extra) +
                '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="3" data-role="inhibition-tbar"/>\n' %
                (x2 - px, y2 - py, x2 + px, y2 + py, color))
    body = C.svg_line(x1, y1, x2, y2, arrow=kind != "binding", stroke=color,
                      dash=_dash(kind), extra=extra)
    return body + _target_badge(kind, x1, y1, x2, y2, color)


def _marker(kind, x1, y1, x2, y2, color, legend=False):
    if not legend:
        x1, y1, x2, y2 = _border_points((x1, y1), (x2, y2))
    return _line_glyph(kind, x1, y1, x2, y2, color)


def _path_glyph(kind, d, x1, y1, x2, y2, color):
    marker = "" if kind == "binding" else ' marker-end="url(#%s)"' % C._marker_id(color)
    dash = ' stroke-dasharray="%s"' % _dash(kind) if _dash(kind) else ""
    role = "undirected-binding" if kind == "binding" else kind
    body = ('<path d="%s" fill="none" stroke="%s" stroke-width="1.8"%s%s data-role="%s" data-interaction-kind="%s"/>\n' %
            (d, color, marker, dash, role, kind))
    if kind == "inhibition":
        body += '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="3" data-role="inhibition-tbar"/>\n' % (x2, y2 - 10, x2, y2 + 10, color)
    return body + _target_badge(kind, x1, y1, x2, y2, color)


def _truncate_visual(value, max_units):
    text = str(value)
    if C.visual_units(text) <= max_units:
        return text, False
    current = ""
    for char in text:
        if C.visual_units(current + char + "…") > max_units:
            break
        current += char
    return current + "…", True


def _intersects(a, b, padding=0):
    return not (a[0] + a[2] + padding <= b[0] or b[0] + b[2] + padding <= a[0] or
                a[1] + a[3] + padding <= b[1] or b[1] + b[3] + padding <= a[1])


def _edge_labels(edge_geometries, pos, height):
    reserved = [tuple(box) for box in pos.values()]
    placed, omissions, truncated, label_boxes = [], [], [], []
    for geometry in edge_geometries:
        edge = geometry["edge"]
        label, was_truncated = _truncate_visual(edge["trigger"], 18)
        if was_truncated:
            truncated.append(edge["id"])
        width = max(22, C.visual_units(label) * 11 * 0.55 + 10)
        mx, my = geometry["label_point"]
        candidates = [(mx, my - 16), (mx, my + 14), (mx + 80, my - 16),
                      (mx - 80, my - 16), (mx, my - 36), (mx + 80, my + 14), (mx - 80, my + 14)]
        chosen = None
        for cx, cy in candidates:
            box = (cx - width / 2, cy - 15, width, 19)
            if box[0] < 5 or box[0] + box[2] > SVG_WIDTH - 5 or box[1] < 5 or box[1] + box[3] > height - 5:
                continue
            if any(_intersects(box, other, 5) for other in reserved):
                continue
            chosen = (cx, cy, box)
            break
        if chosen is None:
            omissions.append(edge["id"])
            continue
        cx, cy, box = chosen
        reserved.append(box)
        label_boxes.append(box)
        body = C.svg_rect(box[0], box[1], box[2], box[3], "#ffffff", "none", 3,
                          'data-role="edge-label-background" opacity="0.94"')
        body += C.svg_text(cx, cy, label, 11, "middle", KIND_COLORS[edge["kind"]],
                           extra='data-full-trigger="%s"' % C.esc(edge["trigger"]))
        placed.append(C.svg_layer("edge_label_" + edge["id"], "边标签_" + edge["kind"], body,
                                  edge["file"], 'data-edge-id="%s"' % edge["id"]))
    overlap_count = sum(1 for index, a in enumerate(label_boxes) for b in label_boxes[index + 1:]
                        if _intersects(a, b))
    return "".join(placed), {"placed": len(placed), "omitted_edge_ids": omissions,
                             "truncated_edge_ids": truncated, "overlap_count": overlap_count}


def _audit_encoding(svg, encoding):
    issues = []
    channels = encoding.get("channels", {})
    try:
        root = ET.fromstring(svg)
    except Exception as exc:
        return {"ok": False, "issues": ["SVG parse failed: " + type(exc).__name__], "checked_nodes": 0}
    nodes = {}
    legend_channels = set()
    for element in root.iter():
        if element.attrib.get("data-encoding-channel"):
            legend_channels.add(element.attrib["data-encoding-channel"])
        if element.attrib.get("data-role") == "pathway-node":
            nodes[element.attrib.get("data-entity", "")] = element
    for canonical, channel in channels.items():
        for entity, entry in channel["entries"].items():
            rect = nodes.get(entity)
            if rect is None:
                issues.append("missing encoded node: " + entity)
                continue
            visual = entry["visual_value"]
            if "fill" in visual and rect.attrib.get("fill", "").lower() != visual["fill"].lower():
                issues.append("expression fill mismatch: " + entity)
            if "stroke_width" in visual and abs(float(rect.attrib.get("stroke-width", 0)) - visual["stroke_width"]) > 0.001:
                issues.append("significance stroke width mismatch: " + entity)
            if "width" in visual and rect.attrib.get("data-size-encoding-applied") == "true":
                if abs(float(rect.attrib["width"]) - visual["width"]) > 0.001 or abs(float(rect.attrib["height"]) - visual["height"]) > 0.001:
                    issues.append("timepoint node size mismatch: " + entity)
    if legend_channels != set(channels):
        issues.append("quantitative legend channels differ from data_encoding")
    return {"ok": not issues, "issues": issues, "checked_nodes": len(nodes),
            "legend_channels": sorted(legend_channels), "encoded_channels": sorted(channels)}


def _data_legend(encoding):
    channels = encoding.get("channels", {})
    if not channels:
        return C.svg_text(42, 145, "Node fill, border width and size are fixed: no source-bound quantitative encoding", 12, "start", "#64748b")
    body = []
    positions = {"expression": 42, "significance": 525, "timepoint": 1010}
    for canonical, channel in channels.items():
        x = positions[canonical]
        unit = channel["unit"] if channel["unit"] is not None else "unit not stated"
        text = "%s → %s | %s | %s | range %g–%g" % (canonical, channel["visual_channel"],
                                                   channel["field"], unit, *channel["range"])
        text, _ = _truncate_visual(text, 66 if canonical != "timepoint" else 58)
        content = C.svg_text(x + 54, 145, text, 11, "start", "#334155")
        if canonical == "expression":
            for index, t in enumerate((0, 0.5, 1)):
                content = C.svg_rect(x + index * 16, 128, 14, 18, _mix("#f8fafc", "#2563eb", t), "#cbd5e1", 2) + content
        elif canonical == "significance":
            content = C.svg_line(x, 140, x + 44, 140, stroke="#334155", stroke_width=3) + content
        else:
            content = C.svg_rect(x + 8, 130, 28, 16, "#ffffff", "#334155", 3) + content
        body.append(C.svg_layer("data_legend_" + canonical, "数据图例_" + canonical, content,
                                extra='data-encoding-channel="%s"' % canonical))
    return "".join(body)


def build(ctx, result):
    out_dir = Path(ctx["out_dir"])
    texts = [m for m in ctx["materials"] if m.get("status") == "ok" and m.get("text", "").strip()
             and Path(m["path"]).suffix.lower() != ".svg" and not _is_explicit_data_table(m)]
    if not texts:
        result["uncertainty"].append("no readable biological source; pathway not asserted")
    entities, edges, locations, evidence, rejected, unresolved = [], [], [], {}, [], []
    for material in texts:
        ents = _entities(material["text"])
        digest = C.sha256_file(Path(material["path"]))
        for entity in ents:
            ev = C.evidence(material["path"], "char:%d" % entity["start"], entity["quote"], digest)
            evidence.setdefault(entity["label"], ev)
            entity["file"] = material["path"]
        new_edges, negated, ambiguous = _edges(material["text"], ents)
        for edge in new_edges:
            edge["file"] = material["path"]
            edge["evidence"] = C.evidence(material["path"], "char:%d" % edge["start"], edge["quote"], digest)
        for location in _locations(material["text"], ents):
            location["evidence"] = C.evidence(material["path"], "char:%d" % location["start"], location["quote"], digest)
            locations.append(location)
        rejected.extend(dict(x, file=material["path"]) for x in negated)
        unresolved.extend(dict(x, file=material["path"]) for x in ambiguous)
        entities.extend(ents)
        edges.extend(new_edges)
    entities = list({e["label"]: e for e in entities}.values())
    edges = list({(e["file"], e["source"], e["target"], e["kind"], e["start"]): e for e in edges}.values())
    labels = {e["label"] for e in entities}
    edges = [e for e in edges if e["source"] in labels and e["target"] in labels]
    for index, edge in enumerate(edges, start=1):
        edge["id"] = "E%03d" % index
    location_map = {}
    for location in locations:
        if location["entity"] in location_map and location_map[location["entity"]] != location["compartment"]:
            result["uncertainty"].append("conflicting compartment statements for %s; manual review required" % location["entity"])
        location_map.setdefault(location["entity"], location["compartment"])
    encoding = _extract_data_encoding(ctx["materials"], labels, result)
    time_channel = encoding["channels"].get("timepoint")
    if time_channel:
        for entity in entities:
            if entity["kind"].startswith("transmembrane") and entity["label"] in time_channel["entries"]:
                removed = time_channel["entries"].pop(entity["label"])
                encoding["diagnostics"].append({"field": "timepoint", "entity": entity["label"],
                                                "reason": "transmembrane_size_fixed_to_preserve_membrane_crossing",
                                                "source": removed["source"], "locator": removed["locator"]})
        if not time_channel["entries"]:
            encoding["channels"].pop("timepoint")
        else:
            values = [entry["value"] for entry in time_channel["entries"].values()]
            low, high = min(values), max(values)
            time_channel["range"] = [low, high]
            for entry in time_channel["entries"].values():
                t = 0.5 if high == low else (entry["value"] - low) / (high - low)
                entry["normalized"] = round(t, 6)
                entry["visual_value"] = {"width": round(200 + 35 * t, 3), "height": round(60 + 16 * t, 3)}
    if any(item.get("reason") == "transmembrane_size_fixed_to_preserve_membrane_crossing" for item in encoding["diagnostics"]):
        result["uncertainty"].append("timepoint size encoding omitted for transmembrane nodes to preserve verified membrane crossing")
    size_map = {entity: entry["visual_value"] for entity, entry in
                encoding["channels"].get("timepoint", {}).get("entries", {}).items()}
    topology = _topology(edges)
    pos, bands, height, entity_band = _layout(entities, location_map, edges, size_map)
    tm_audit = _transmembrane_audit(entities, location_map, pos, bands)
    if tm_audit["unresolved"]:
        result["uncertainty"].append("transmembrane position could not be implemented as a membrane-band crossing for: %s" %
                                     ", ".join(tm_audit["unresolved"]))

    desc = "Source-linked entities; nine interaction glyphs; feedback routing; sourced membrane crossings."
    if encoding["channels"]:
        desc += " Quantitative node encodings are explicitly sourced and audited."
    else:
        desc += " No quantitative node encoding is asserted."
    svg = [C.svg_root(SVG_WIDTH, height, "Editable biological pathway", desc)]
    legend = []
    chinese = {"activation": "激活", "inhibition": "抑制", "binding": "结合", "phosphorylation": "磷酸化",
               "ubiquitination": "泛素化", "transcription": "转录", "recruitment": "募集",
               "translocation": "转位", "regulation": "一般调控"}
    for index, (kind, _, color) in enumerate(INTERACTIONS):
        x, y = 42 + (index % 5) * 285, 43 + (index // 5) * 44
        legend.append(_marker(kind, x, y, x + 48, y, color, legend=True) +
                      C.svg_text(x + 58, y + 5, "%s %s" % (kind, chinese[kind]), 11, "start"))
    legend.append(_data_legend(encoding))
    svg.append(C.svg_layer("legend", "图例_九类语义与显式数据编码", "".join(legend)))
    band_body = []
    for band in bands:
        band_body.append(C.svg_rect(band["x"], band["y"], band["width"], band["height"],
                                    "#f8fafc" if band["compartment"] != "细胞膜" else "#e2e8f0",
                                    "#cbd5e1", 6,
                                    'data-compartment="%s" data-band-y="%s" data-band-height="%s"' %
                                    (C.esc(band["compartment"]), band["y"], band["height"])) +
                         C.svg_text(45, band["y"] + 24, band["compartment"], 13, "start", "#475569", "bold"))
    svg.append(C.svg_layer("compartments", "区室_膜带真实跨界", "".join(band_body)))

    feedback_ids = set(topology["feedback_edge_ids"])
    edge_geometries, routed_cross_region, routed_feedback, unrouted_cross_region = [], 0, 0, 0
    for index, edge in enumerate(edges):
        a, b = pos.get(edge["source"]), pos.get(edge["target"])
        if not a or not b:
            continue
        source_band, target_band = entity_band.get(edge["source"]), entity_band.get(edge["target"])
        cross_region = source_band is not None and target_band is not None and abs(source_band - target_band) > 1
        routed = edge["id"] in feedback_ids or cross_region
        color = KIND_COLORS[edge["kind"]]
        if routed:
            sx, sy = a[0] + a[2], a[1] + a[3] / 2
            tx, ty = b[0] + b[2], b[1] + b[3] / 2
            route_x = 1350 + (index % 3) * 38
            d = "M %.2f %.2f C %.2f %.2f %.2f %.2f %.2f %.2f" % (sx, sy, route_x, sy, route_x, ty, tx, ty)
            body = _path_glyph(edge["kind"], d, route_x, ty, tx, ty, color)
            label_point = (min(route_x - 30, SVG_WIDTH - 100), (sy + ty) / 2)
            route_reason = "feedback" if edge["id"] in feedback_ids else "long_cross_region"
            routed_feedback += int(edge["id"] in feedback_ids)
            routed_cross_region += int(cross_region)
        else:
            unrouted_cross_region += int(cross_region)
            x1, y1, x2, y2 = _box_border_points(a, b)
            body = _line_glyph(edge["kind"], x1, y1, x2, y2, color)
            label_point = ((x1 + x2) / 2, (y1 + y2) / 2)
            route_reason = "straight_short_or_local"
        svg.append(C.svg_layer("interaction_" + edge["id"], "相互作用_" + edge["kind"], body,
                               edge["file"], 'data-edge-id="%s" data-source-entity="%s" data-target-entity="%s" data-direction="%s" data-route="%s"' %
                               (edge["id"], C.esc(edge["source"]), C.esc(edge["target"]), edge["direction"], route_reason)))
        edge_geometries.append({"edge": edge, "label_point": label_point})

    entity_records = []
    for index, entity in enumerate(entities):
        label = entity["label"]
        x, y, w, h = pos[label]
        expression = encoding["channels"].get("expression", {}).get("entries", {}).get(label)
        significance = encoding["channels"].get("significance", {}).get("entries", {}).get(label)
        timepoint = encoding["channels"].get("timepoint", {}).get("entries", {}).get(label)
        fill = expression["visual_value"]["fill"] if expression else "#ffffff"
        stroke_width = significance["visual_value"]["stroke_width"] if significance else 1.6
        tm_record = next((r for r in tm_audit["records"] if r["entity"] == label), None)
        straddles = bool(tm_record and tm_record["visual_straddles_membrane"])
        size_applied = bool(timepoint and not entity["kind"].startswith("transmembrane"))
        attrs = ['data-role="pathway-node"', 'data-entity="%s"' % C.esc(label),
                 'data-entity-type="%s"' % C.esc(entity["kind"]),
                 'data-compartment="%s"' % C.esc(location_map.get(label, "位置未注明")),
                 'data-transmembrane="%s"' % str(entity["kind"].startswith("transmembrane")).lower(),
                 'data-straddles-membrane="%s"' % str(straddles).lower(),
                 'data-size-encoding-applied="%s"' % str(size_applied).lower()]
        for canonical, entry in (("expression", expression), ("significance", significance), ("timepoint", timepoint)):
            if entry:
                attrs.extend(['data-%s-field="%s"' % (canonical, C.esc(entry["field"])),
                              'data-%s-value="%s"' % (canonical, entry["value"]),
                              'data-%s-unit="%s"' % (canonical, C.esc(entry["unit"] or "not stated"))])
        lines = C.wrap_visual(label, max(12, (w - 20) / 7.7))
        visible = lines[:2]
        abbreviated = len(lines) > 2
        if abbreviated:
            visible[-1], _ = _truncate_visual(visible[-1] + "…", max(12, (w - 20) / 7.7))
            result["uncertainty"].append("entity label display abbreviated; full label retained in SVG attributes and manifest: %s" % label)
        body = "<title>%s</title>\n" % C.esc(label)
        body += C.svg_rect(x, y, w, h, fill, "#334155", 8, " ".join(attrs), stroke_width=stroke_width)
        body += C.svg_multiline(x + w / 2, y + (h / 2 + 5 if len(visible) == 1 else h / 2 - 5), visible, 14, 20, "middle")
        svg.append(C.svg_layer("entity_%d" % index, "生物实体_" + entity["kind"], body,
                               evidence[label]["source"], 'data-entity="%s" data-full-label="%s"' % (C.esc(label), C.esc(label))))
        entity_records.append({"label": label, "kind": entity["kind"],
                               "compartment": location_map.get(label), "box": [x, y, w, h],
                               "label_display_abbreviated": abbreviated,
                               "visual_straddles_membrane": straddles if tm_record else None,
                               "evidence": evidence.get(label)})
    labels_svg, label_audit = _edge_labels(edge_geometries, pos, height)
    svg.append(C.svg_layer("edge_labels", "边标签_碰撞规避", labels_svg))
    if label_audit["omitted_edge_ids"]:
        result["uncertainty"].append("%d edge label(s) omitted to avoid overlap; full triggers remain on edges and in manifest" % len(label_audit["omitted_edge_ids"]))
    if label_audit["truncated_edge_ids"]:
        result["uncertainty"].append("%d edge label(s) visually abbreviated; full triggers retained" % len(label_audit["truncated_edge_ids"]))
    svg.append("</svg>\n")
    svg_text = "".join(svg)
    encoding_audit = _audit_encoding(svg_text, encoding) if encoding["channels"] else None
    if encoding_audit:
        encoding["audit"] = encoding_audit
    preview = C.save_svg(svg_text, out_dir, "biological_pathway")
    node_boxes = list(pos.values())
    node_overlap_count = sum(1 for i, a in enumerate(node_boxes) for b in node_boxes[i + 1:] if _intersects(a, b, 2))
    layout_audit = dict(preview["layout_audit"])
    layout_audit.update({"svg_bounds_ok": preview["layout_audit"]["ok"],
                         "node_overlap_count": node_overlap_count, "edge_labels": label_audit,
                         "routed_cross_region_edges": routed_cross_region,
                         "routed_feedback_edges": routed_feedback,
                         "unrouted_long_cross_region_edges": unrouted_cross_region,
                         "transmembrane": tm_audit})
    layout_audit["ok"] = bool(layout_audit["svg_bounds_ok"] and node_overlap_count == 0 and
                              label_audit["overlap_count"] == 0 and unrouted_cross_region == 0 and tm_audit["ok"])
    legend_records = [{"kind": kind, "color": color, "dash": _dash(kind) or "solid",
                       "endpoint": "T-bar" if kind == "inhibition" else "none/undirected" if kind == "binding" else "arrow",
                       "target_badge": "P" if kind == "phosphorylation" else "Ub" if kind == "ubiquitination" else None,
                       "data_encoding": False} for kind, _, color in INTERACTIONS]
    manifest = {"schema_version": "q03-pathway-2", "entities": entity_records,
                "edges": [{k: e[k] for k in ("id", "source", "target", "kind", "trigger", "direction",
                                               "endpoint_assignment", "evidence") if k in e} |
                          ({"modifier": e["modifier"], "modified_target": e["modified_target"]} if e["kind"] in MODIFICATION_KINDS else {})
                          for e in edges],
                "locations": locations, "rejected_negated_statements": rejected,
                "unresolved_relations": unresolved, "legend": legend_records,
                "legend_kinds": [k for k, _, _ in INTERACTIONS],
                "kinds_used": sorted({e["kind"] for e in edges}), "topology": topology,
                "compartment_bands": bands, "layout_audit": layout_audit}
    if encoding["channels"]:
        manifest["data_encoding"] = encoding
    if encoding["diagnostics"]:
        manifest["data_encoding_diagnostics"] = encoding["diagnostics"]
    C.write_json(out_dir / "pathway_manifest.json", manifest)
    result["sources"].extend(list(evidence.values())[:35])
    result["sources"].extend(e["evidence"] for e in edges[:20])
    result["changes"].append("nine typed interaction glyphs, explicit modifier/target endpoints, negation rejection and source-bound compartments applied")
    result["changes"].append("branch/cycle audit, feedback and long-cross-region routing, collision-aware labels and true membrane-band crossing applied")
    if encoding["channels"]:
        result["changes"].append("only explicit exactly matched source values mapped to node fill/stroke-width/size with source and unit records")
    else:
        result["changes"].append("no source-bound quantitative mapping found; data_encoding intentionally omitted")
    if not entities or not edges:
        result["uncertainty"].append("entities or edges empty; no complete scientific pathway claim is made")
    if rejected:
        result["uncertainty"].append("%d negated interaction statement(s) excluded; see pathway_manifest.json" % len(rejected))
    if unresolved:
        result["uncertainty"].append("%d ambiguous relation trigger(s) left unresolved; no endpoint guessed" % len(unresolved))
    if preview["preview_quality"] != "vector-accurate PDF + rendered PNG":
        result["uncertainty"].append(preview["preview_quality"])
    source_edit = C.preserve_svg_sources(ctx, result)
    negation_clean = not any(edge["file"] == rejected_item["file"] and edge["quote"] == rejected_item["quote"] and
                             edge["trigger"] == rejected_item["trigger"] and edge["kind"] == rejected_item["kind"]
                             for edge in edges for rejected_item in rejected)
    modifications_ok = all(e.get("modifier") == e["source"] and e.get("modified_target") == e["target"] and
                           e["endpoint_assignment"] != "unresolved" for e in edges if e["kind"] in MODIFICATION_KINDS)
    all_edge_ids = {e["id"] for e in edges}
    topology_ok = set(topology["feedback_edge_ids"]).issubset(all_edge_ids) and all(
        set(branch["edge_ids"]).issubset(all_edge_ids) for branch in topology["branches"]) and all(
        set(cycle["edge_ids"]).issubset(all_edge_ids) for cycle in topology["cycles"])
    source_text = {str(m["path"]): m.get("text", "") for m in texts}
    source_quotes_ok = all(item["quote"] in source_text.get(item["source"], "") for item in evidence.values()) and all(
        edge["evidence"]["quote"] in source_text.get(edge["file"], "") for edge in edges) and all(
        location["evidence"]["quote"] in source_text.get(location["evidence"]["source"], "") for location in locations)
    data_records = [entry for channel in encoding["channels"].values() for entry in channel["entries"].values()]
    data_records_complete = all(entry.get("source") and entry.get("field") and entry.get("locator") and
                                "value" in entry and "unit" in entry and entry.get("quote") for entry in data_records)
    checks = {
        "nonempty_scientific_claim": bool(entities and edges),
        "all_entities_have_source_evidence": all(e["label"] in evidence for e in entities),
        "all_edges_have_sentence_evidence": all(e.get("evidence", {}).get("quote") for e in edges),
        "source_quotes_verified_against_material": source_quotes_ok,
        "negated_claims_not_promoted": negation_clean,
        "binding_is_undirected": all(e["direction"] == "undirected" for e in edges if e["kind"] == "binding"),
        "directed_claims_forward": all(e["direction"] == "forward" for e in edges if e["kind"] != "binding"),
        "modification_modifier_target_explicit": modifications_ok,
        "supported_legend_semantics": all(e["kind"] in KIND_COLORS for e in edges),
        "topology_references_valid": topology_ok,
        "transmembrane_annotation_matches_geometry": tm_audit["ok"],
        "data_encoding_consistent_or_absent": encoding_audit["ok"] if encoding_audit else "data_encoding" not in manifest,
        "data_encoding_source_records_complete": data_records_complete,
        "node_and_edge_label_overlap_free": node_overlap_count == 0 and label_audit["overlap_count"] == 0,
        "layout_ok": layout_audit["ok"],
        "svg_and_previews_present": Path(preview["svg"]).is_file() and len(preview["previews"]) >= 2,
    }
    result["self_check"] = {
        "entities": len(entities), "edges": len(edges),
        "entities_with_evidence": sum(1 for e in entities if e["label"] in evidence),
        "edges_with_sentence_evidence": sum(1 for e in edges if e.get("evidence", {}).get("quote")),
        "negated_statements_rejected": len(rejected), "ambiguous_relations_unresolved": len(unresolved),
        "legend_kind_count": len(INTERACTIONS), "kinds_used": manifest["kinds_used"],
        "branches": len(topology["branches"]), "feedback_cycles": len(topology["cycles"]),
        "transmembrane_entities": len(tm_audit["records"]),
        "data_encoding_channels": sorted(encoding["channels"]),
        "scientific_integrity": {"checks": checks,
                                 "failed_checks": [key for key, value in checks.items() if not value]},
        "layout_ok": layout_audit["ok"], "ok": all(checks.values()),
    }
    return {"editable_source": preview["svg"], "exported_previews": preview["previews"] + source_edit.get("exported_previews", []),
            "pathway_manifest": str(out_dir / "pathway_manifest.json"), "evidence_map": manifest,
            "source_edit": source_edit,
            "output_format": "layered editable SVG with nine source-typed interactions, topology/membrane/data audits; PDF/PNG previews"}
