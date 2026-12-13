"""Biological pathway extraction with explicit interaction and location semantics.

Activation uses an arrow, inhibition a target-end T-bar, binding an undirected
line, and translocation a dashed arrow.  Negated statements are not promoted to
positive claims.  Passive Chinese/English constructions reverse endpoints where
indicated by 被/by.  No gene or pathway instance is built in.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import common as C

INTERACTIONS = [
    ("inhibition", ("抑制", "阻断", "下调", "降解", "inhibit", "block", "downregulat"), "#dc2626"),
    ("activation", ("激活", "促进", "上调", "诱导", "activate", "promote", "upregulat"), "#2563eb"),
    ("binding", ("结合", "相互作用", "形成复合物", "bind", "interact", "complex"), "#7c3aed"),
    ("regulation", ("转录", "表达", "调控", "磷酸化", "泛素化", "transcrib", "regulat", "phosphorylat", "ubiquitinat"), "#059669"),
    ("translocation", ("转位", "进入", "定位", "转运", "translocat", "localiz"), "#d97706"),
]
BIO_PAT = re.compile(
    r"(?:蛋白|激酶|受体|因子|基因|酶|复合物|信号通路)\s*[A-Za-z0-9][A-Za-z0-9\-]{0,15}|"
    r"\b[A-Z][A-Z0-9]{1,11}\b(?:-\d+)?|"
    r"[「『\"“]([^」』\"”]{2,32})[」』\"”]|"
    r"(?:跨膜)?[\u4e00-\u9fa5A-Za-z0-9\-]{2,20}?(?:蛋白|激酶|受体|因子|基因|酶|复合物|信号通路|细胞(?!质|核|膜))(?!\s*[A-Za-z0-9])|"
    r"细胞外|细胞内|细胞质|胞质|细胞核|核内|细胞膜|线粒体|内质网")
COMPARTMENTS = ("细胞外", "细胞膜", "细胞质", "细胞核")
COMPARTMENT_ALIASES = {"胞质": "细胞质", "细胞内": "细胞质", "核内": "细胞核"}
LEADING_NOISE = re.compile(r"^(?:结果|研究|实验|数据)?(?:显示|表明|证明|发现|其中|然后|随后|通过|采用|使用|在|由|的|和|与|及|了)+")


def _clean_label(label):
    label = LEADING_NOISE.sub("", label.strip())
    for cue in ("激活", "抑制", "促进", "阻断", "诱导", "调控", "表达", "结合", "转位"):
        if cue in label[:-2]:
            label = label.rsplit(cue, 1)[-1]
    return label.strip(" ，,：:的")


def _entity_kind(label):
    if "跨膜" in label:
        return "transmembrane_receptor" if "受体" in label else "transmembrane_entity"
    if any(x in label for x in COMPARTMENTS) or label in COMPARTMENT_ALIASES:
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
        # The label is kept verbatim after only leading syntactic noise removal;
        # its original occurrence is still identified by the match span.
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
    return bool(re.search(r"(?:不|未|无|没有|并未|未能)\s*$|(?i:\b(?:not|no|never|without)\s+)$", prefix))


def _edges(text, entities):
    if entities and isinstance(entities[0], str):
        labels = entities
    else:
        labels = [e["label"] for e in entities]
    # Unique entity records carry first-occurrence evidence; relation parsing
    # must nevertheless inspect every occurrence in every sentence.
    occurrences = [{"label": label, "start": m.start(), "end": m.end()}
                   for label in dict.fromkeys(labels) for m in re.finditer(re.escape(label), text)]
    edges, rejected = [], []
    for offset, sent in _sentences(text):
        spans = [{"label": e["label"], "start": e["start"] - offset,
                  "end": e["end"] - offset} for e in occurrences
                 if offset <= e["start"] < offset + len(sent)]
        spans.sort(key=lambda x: x["start"])
        for kind, words, color in INTERACTIONS:
            for word in words:
                for hit in re.finditer(re.escape(word), sent, re.I):
                    if _negated(sent, hit.start()):
                        rejected.append({"trigger": word, "reason": "negated",
                                         "start": offset + hit.start(), "quote": sent})
                        continue
                    left = [e for e in spans if e["end"] <= hit.start()]
                    right = [e for e in spans if e["start"] >= hit.end()]
                    a = b = None
                    # B 被 A 抑制: regulator follows 被 and precedes trigger.
                    passive = list(re.finditer("被", sent[:hit.start()]))
                    if passive:
                        p = passive[-1].start()
                        targets = [e for e in left if e["end"] <= p]
                        sources = [e for e in left if e["start"] >= p + 1]
                        if targets and sources:
                            a, b = sources[-1], targets[-1]
                    # B is inhibited by A: by marks the actual source.
                    by = re.search(r"(?i)\bby\b", sent[hit.end():])
                    if a is None and by and left and right:
                        a, b = right[0], left[-1]
                    if a is None and left and right:
                        a, b = left[-1], right[0]
                    # A 与 B 结合 / A and B bind: no regulator direction.
                    if a is None and kind == "binding" and len(left) >= 2:
                        a, b = left[-2], left[-1]
                    # A 使 B 磷酸化: modification target precedes the trigger.
                    if a is None and kind == "regulation" and len(left) >= 2:
                        a, b = left[-2], left[-1]
                    if a is None or b is None or a["label"] == b["label"]:
                        continue
                    edges.append({"source": a["label"], "target": b["label"], "kind": kind,
                                  "trigger": sent[hit.start():hit.end()],
                                  "direction": "undirected" if kind == "binding" else "forward",
                                  "start": offset, "quote": sent})
    uniq = list({(e["source"], e["target"], e["kind"], e["start"]): e for e in edges}.values())
    return uniq, rejected


def _locations(text, entities):
    locations = []
    occurrences = []
    for entity in entities:
        for match in re.finditer(re.escape(entity["label"]), text):
            occurrences.append({**entity, "start": match.start(), "end": match.end(),
                                "quote": C.make_quote(text, match.start(), len(match.group(0)))})
    for offset, sent in _sentences(text):
        spans = [e for e in occurrences if offset <= e["start"] < offset + len(sent)]
        for entity in spans:
            if entity["kind"] == "compartment":
                continue
            local = entity["start"] - offset
            tail = sent[local:local + 90]
            for raw, canonical in list(COMPARTMENT_ALIASES.items()) + [(x, x) for x in COMPARTMENTS]:
                if re.search(r"(?:位于|定位于|locali[sz]\w*\s+(?:to|in))\s*" + re.escape(raw), tail, re.I):
                    locations.append({"entity": entity["label"], "compartment": canonical,
                                      "start": offset, "quote": sent})
                    break
            if entity["kind"].startswith("transmembrane"):
                locations.append({"entity": entity["label"], "compartment": "细胞膜",
                                  "start": entity["start"], "quote": entity["quote"]})
    return list({(x["entity"], x["compartment"]): x for x in locations}.values())


def _border_points(a, b, w=220, h=66):
    """Rectangle-boundary endpoints; T-bars are perpendicular at the target."""
    ac = (a[0] + w / 2, a[1] + h / 2)
    bc = (b[0] + w / 2, b[1] + h / 2)
    dx, dy = bc[0] - ac[0], bc[1] - ac[1]
    if dx == 0 and dy == 0:
        return ac[0], ac[1], bc[0], bc[1]
    scale_a = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    scale_b = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    return ac[0] + dx * scale_a, ac[1] + dy * scale_a, bc[0] - dx * scale_b, bc[1] - dy * scale_b


def _marker(kind, x1, y1, x2, y2, color, legend=False):
    if not legend:
        x1, y1, x2, y2 = _border_points((x1, y1), (x2, y2))
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    if kind == "inhibition":
        px, py = -dy / length * 10, dx / length * 10
        return (C.svg_line(x1, y1, x2, y2, stroke=color) +
                '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="3" data-role="inhibition-tbar"/>\n' %
                (x2 - px, y2 - py, x2 + px, y2 + py, color))
    if kind == "binding":
        return C.svg_line(x1, y1, x2, y2, stroke=color, extra='data-role="undirected-binding"')
    dash = "7 4" if kind == "translocation" else ("3 3" if kind == "regulation" else "")
    return C.svg_line(x1, y1, x2, y2, arrow=True, stroke=color, dash=dash)


def _layout(entities, location_map):
    groups = {c: [] for c in COMPARTMENTS}
    groups["位置未注明"] = []
    for e in entities:
        if e["kind"] == "compartment":
            compartment = COMPARTMENT_ALIASES.get(e["label"], e["label"])
            groups.setdefault(compartment, []).append(e["label"])
        else:
            groups[location_map.get(e["label"], "位置未注明")].append(e["label"])
    pos, bands = {}, []
    y = 115
    extra = sorted(set(groups) - set(COMPARTMENTS) - {"位置未注明"})
    for compartment in list(COMPARTMENTS) + extra + ["位置未注明"]:
        labels = groups[compartment]
        if not labels:
            continue
        rows = (len(labels) + 3) // 4
        band_h = max(112, rows * 104 + 38)
        bands.append((compartment, y, band_h))
        for i, label in enumerate(labels):
            # Transmembrane entities straddle the membrane band boundary.
            yy = y + 40 + (i // 4) * 104
            pos[label] = (70 + (i % 4) * 285, yy)
        y += band_h + 18
    return pos, bands, max(780, y + 45)


def build(ctx, result):
    out_dir = Path(ctx["out_dir"])
    texts = [m for m in ctx["materials"] if m.get("status") == "ok" and m.get("text", "").strip()
             and Path(m["path"]).suffix.lower() != ".svg"]
    if not texts:
        result["uncertainty"].append("no readable biological source; pathway not asserted")
    entities, edges, locations, evidence, rejected = [], [], [], {}, []
    for m in texts:
        ents = _entities(m["text"])
        digest = C.sha256_file(Path(m["path"]))
        for e in ents:
            ev = C.evidence(m["path"], "char:%d" % e["start"], e["quote"], digest)
            evidence.setdefault(e["label"], ev)
            e["file"] = m["path"]
        new_edges, negated = _edges(m["text"], ents)
        for e in new_edges:
            e["file"] = m["path"]
            e["evidence"] = C.evidence(m["path"], "char:%d" % e["start"], e["quote"], digest)
        for loc in _locations(m["text"], ents):
            loc["evidence"] = C.evidence(m["path"], "char:%d" % loc["start"], loc["quote"], digest)
            locations.append(loc)
        rejected.extend(dict(x, file=m["path"]) for x in negated)
        entities.extend(ents)
        edges.extend(new_edges)
    entities = list({e["label"]: e for e in entities}.values())  # first occurrence wins
    edges = list({(e["source"], e["target"], e["kind"], e["start"]): e for e in edges}.values())
    labels = {e["label"] for e in entities}
    edges = [e for e in edges if e["source"] in labels and e["target"] in labels]
    location_map = {}
    for loc in locations:
        if loc["entity"] in location_map and location_map[loc["entity"]] != loc["compartment"]:
            result["uncertainty"].append("conflicting compartment statements for %s; manual review required" % loc["entity"])
        location_map.setdefault(loc["entity"], loc["compartment"])
    pos, bands, height = _layout(entities, location_map)
    svg = [C.svg_root(1240, height, "Editable biological pathway",
                      "Source-linked entities; arrow/T-bar/binding/translocation semantics and sourced compartments.")]
    legend = []
    for i, (kind, _, color) in enumerate(INTERACTIONS):
        x = 42 + i * 235
        legend.append(_marker(kind, x, 65, x + 42, 65, color, legend=True) +
                      C.svg_text(x + 52, 70, kind, 12, "start"))
    svg.append(C.svg_layer("legend", "图例_语义与线型", "".join(legend)))
    band_body = []
    for name, y, h in bands:
        band_body.append(C.svg_rect(30, y, 1180, h, "#f8fafc", "#cbd5e1", 6,
                                    'data-compartment="%s"' % C.esc(name)) +
                         C.svg_text(45, y + 24, name, 13, "start", "#475569", "bold"))
    svg.append(C.svg_layer("compartments", "区室_仅有来源者定位", "".join(band_body)))
    for i, e in enumerate(edges):
        a, b = pos.get(e["source"]), pos.get(e["target"])
        if not a or not b:
            continue
        color = next(c for k, _, c in INTERACTIONS if k == e["kind"])
        body = _marker(e["kind"], a[0], a[1], b[0], b[1], color)
        body += C.svg_text((a[0] + b[0]) / 2 + 110, (a[1] + b[1]) / 2 + 22,
                           e["trigger"], 11, fill=color)
        svg.append(C.svg_layer("interaction_%d" % i, "相互作用_" + e["kind"], body,
                               e["file"], 'data-source-entity="%s" data-target-entity="%s" data-direction="%s"' %
                               (C.esc(e["source"]), C.esc(e["target"]), e["direction"])))
    for i, e in enumerate(entities):
        x, y = pos[e["label"]]
        lines = C.wrap_visual(e["label"], 25)
        omitted = sum(len(line) for line in lines[2:])
        visible = lines[:2]
        if omitted:
            visible[-1] += "…"
            result["uncertainty"].append("entity label display abbreviated; full label retained in manifest: %s" % e["label"])
        body = C.svg_rect(x, y, 220, 66, "#ffffff", "#334155", 8,
                          'data-entity-type="%s" data-compartment="%s"' %
                          (e["kind"], C.esc(location_map.get(e["label"], "位置未注明"))))
        body += C.svg_multiline(x + 110, y + (27 if len(visible) == 1 else 21), visible, 14, 20, "middle")
        svg.append(C.svg_layer("entity_%d" % i, "生物实体_" + e["kind"], body,
                               evidence[e["label"]]["source"], 'data-entity="%s"' % C.esc(e["label"])))
    svg.append("</svg>\n")
    svg_text = "".join(svg)
    preview = C.save_svg(svg_text, out_dir, "biological_pathway")
    kinds_used = sorted({e["kind"] for e in edges})
    manifest = {"entities": [{"label": e["label"], "kind": e["kind"],
                               "compartment": location_map.get(e["label"]),
                               "evidence": evidence.get(e["label"])} for e in entities],
                "edges": [{k: e[k] for k in ("source", "target", "kind", "trigger", "direction", "evidence")} for e in edges],
                "locations": locations, "rejected_negated_statements": rejected,
                "legend_kinds": [k for k, _, _ in INTERACTIONS], "kinds_used": kinds_used,
                "layout_audit": preview["layout_audit"]}
    C.write_json(out_dir / "pathway_manifest.json", manifest)
    result["sources"].extend(list(evidence.values())[:35])
    result["sources"].extend(e["evidence"] for e in edges[:20])
    result["changes"].append("typed interactions, passive endpoints, negation rejection and source-bound compartments applied")
    if not entities or not edges:
        result["uncertainty"].append("entities or edges empty; no complete scientific pathway claim is made")
    if rejected:
        result["uncertainty"].append("%d negated interaction statement(s) excluded; see pathway_manifest.json" % len(rejected))
    if preview["preview_quality"] != "vector-accurate PDF + rendered PNG":
        result["uncertainty"].append(preview["preview_quality"])
    source_edit = C.preserve_svg_sources(ctx, result)
    result["self_check"] = {
        "entities": len(entities), "edges": len(edges),
        "entities_with_evidence": sum(1 for e in entities if e["label"] in evidence),
        "edges_with_sentence_evidence": sum(1 for e in edges if e.get("evidence", {}).get("quote")),
        "negated_statements_rejected": len(rejected), "legend_kind_count": len(INTERACTIONS),
        "binding_edges_undirected": all(e["direction"] == "undirected" for e in edges if e["kind"] == "binding"),
        "layout_ok": preview["layout_audit"]["ok"], "kinds_used": kinds_used,
    }
    result["self_check"]["ok"] = bool(entities and edges) and result["self_check"]["layout_ok"] and \
        result["self_check"]["entities_with_evidence"] == len(entities) and \
        result["self_check"]["edges_with_sentence_evidence"] == len(edges)
    return {"editable_source": preview["svg"], "exported_previews": preview["previews"] + source_edit.get("exported_previews", []),
            "pathway_manifest": str(out_dir / "pathway_manifest.json"), "evidence_map": manifest,
            "source_edit": source_edit,
            "output_format": "layered editable SVG with source-typed interactions and compartment bands; PDF/PNG previews"}
