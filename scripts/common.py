"""Stdlib-first I/O, evidence, SVG editing and honest export helpers.

The module is deliberately self-contained.  Optional readers/renderers are used
only when already installed; a fallback is never described as vector-accurate.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import math
import os
import re
import subprocess
import time
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

INPUT_DIR = Path(os.environ.get("PG_INPUT_DIR", "/input"))
OUTPUT_DIR = Path(os.environ.get("PG_OUTPUT_DIR", "/app/output"))
WORK_DIR = Path(os.environ.get("PG_WORK_DIR", "/app/work"))
STARTED = time.time()
BUDGET_S = 900
TEXT_EXT = {".txt", ".md", ".markdown", ".json", ".csv", ".tsv", ".yaml", ".yml", ".jsonl", ".svg"}
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "missing", "-", "—", "–", "缺失"}


def log(msg: str) -> None:
    print("[skill] " + str(msg), flush=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def elapsed() -> float:
    return time.time() - STARTED


def budget_left() -> float:
    return max(0.0, BUDGET_S - elapsed())


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        log("read failed: %s (%s)" % (path, exc))
        return ""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def load_case(input_dir: Path = INPUT_DIR) -> tuple[dict, str, list]:
    issues: list[str] = []
    case_path = Path(input_dir) / "case.json"
    task_path = Path(input_dir) / "task.md"
    case: dict = {}
    if case_path.is_file():
        try:
            loaded = json.loads(read_text(case_path))
            if isinstance(loaded, dict):
                case = loaded
            else:
                issues.append("case.json is not a JSON object")
        except json.JSONDecodeError as exc:
            issues.append("case.json invalid JSON: %s" % exc)
    else:
        issues.append("case.json not found at %s" % case_path)
    task = read_text(task_path) if task_path.is_file() else ""
    if not task:
        issues.append("task.md missing or empty; task intent must be read from case.json if present")
    return case, task, issues


def discover_materials(input_dir: Path = INPUT_DIR) -> list[Path]:
    root = Path(input_dir)
    if not root.is_dir():
        return []
    skip = {"case.json", "task.md"}
    return [p for p in sorted(root.rglob("*"))
            if p.is_file() and p.name not in skip and not p.name.startswith(".")]


def read_material(path: Path) -> dict:
    """Read only actual content.  Unsupported/binary content is never guessed."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".xlsx":
        return _read_xlsx(path)
    result = None
    if ext in TEXT_EXT:
        txt = read_text(path)
        result = {"text": txt, "status": "ok" if txt.strip() else "empty",
                  "note": "plain text/XML read verbatim"}
    elif ext == ".pdf":
        result = _read_pdf(path)
    if result is not None:
        if result.get("status") == "ok-partial":
            result["status"] = "ok"
            result["partial_note"] = result["note"]
        return result
    if ext == ".docx":
        return _read_docx(path)
    if ext in {".pptx", ".ppt"}:
        return _read_pptx_text(path)
    if ext in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}:
        return {"text": "", "status": "needs-vision",
                "note": "image file; OCR not asserted. Use a vision-capable step, do not invent labels."}
    return {"text": "", "status": "unsupported",
            "note": "extension %s not handled; content NOT assumed" % ext}


def _read_xlsx(path: Path) -> dict:
    """Optional real workbook reader; values are not recalculated or invented."""
    try:
        import openpyxl  # type: ignore
        wb = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        tables = []
        chunks = []
        for ws in wb.worksheets:
            rows = []
            for row in ws.iter_rows(values_only=True):
                vals = ["" if v is None else str(v) for v in row]
                while vals and vals[-1] == "":
                    vals.pop()
                if any(vals):
                    rows.append(vals)
            if rows:
                tables.append({"sheet": ws.title, "rows": rows})
                chunks.append("[[SHEET %s]]\n" % ws.title +
                              "\n".join("\t".join(r) for r in rows))
        wb.close()
        return {"text": "\n".join(chunks), "tables": tables,
                "status": "ok" if tables else "empty",
                "note": "openpyxl data_only values; formulas are not recalculated"}
    except ImportError:
        return {"text": "", "status": "unavailable",
                "note": "openpyxl unavailable; XLSX content NOT assumed"}
    except Exception as exc:
        return {"text": "", "status": "unavailable",
                "note": "XLSX read failed (%s); content NOT assumed" % type(exc).__name__}


def _read_pdf(path: Path) -> dict:
    try:
        import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            parts = ["[[PAGE %d]]\n%s" % (i, page.get_text("text"))
                     for i, page in enumerate(doc, start=1)]
        return {"text": "\n".join(parts), "status": "ok", "note": "PyMuPDF page text"}
    except Exception:
        pass
    try:
        proc = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                              capture_output=True, timeout=60)
        if proc.returncode == 0 and proc.stdout.strip():
            return {"text": proc.stdout.decode("utf-8", "replace"), "status": "ok",
                    "note": "pdftotext -layout"}
    except Exception:
        pass
    try:
        import pdfmini
        result = pdfmini.extract(path)
        if result.get("text"):
            return result
        if result.get("note"):
            return {"text": "", "status": "unavailable", "note": result["note"]}
    except Exception:
        pass
    return {"text": "", "status": "unavailable",
            "note": "PDF text extraction unavailable; source NOT hallucinated"}


def _read_docx(path: Path) -> dict:
    try:
        import docx  # type: ignore
        d = docx.Document(str(path))
        paras = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                paras.append(" | ".join(c.text for c in row.cells))
        return {"text": "\n".join(paras), "status": "ok", "note": "python-docx text+tables"}
    except Exception:
        return {"text": "", "status": "unavailable",
                "note": "python-docx unavailable; docx content NOT assumed"}


def _read_pptx_text(path: Path) -> dict:
    try:
        from pptx import Presentation  # type: ignore
        prs = Presentation(str(path))
        lines = []
        for idx, slide in enumerate(prs.slides, start=1):
            lines.append("[[SLIDE %d]]" % idx)
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    lines.append(shape.text)
        return {"text": "\n".join(lines), "status": "ok", "note": "python-pptx shape text"}
    except Exception:
        return {"text": "", "status": "unavailable",
                "note": "python-pptx unavailable; deck content NOT assumed"}


def evidence(source: str, locator: str, quote: str = "", digest: str = "") -> dict:
    return {"source": str(source), "locator": str(locator),
            "quote": quote[:400], "sha256": digest}


def make_quote(text: str, start: int, length: int = 120) -> str:
    """A genuine substring; do not normalize whitespace and call it verbatim."""
    s = max(0, min(start, len(text)))
    return text[s:s + length]


def sentence_spans(text: str) -> list[tuple[int, str]]:
    """Sentence offsets without splitting decimal numbers such as 3.5 mV."""
    spans, start = [], 0
    for i, ch in enumerate(text):
        boundary = ch in "。；\n!?"
        if ch == ".":
            previous_is_digit = i > 0 and text[i - 1].isdigit()
            next_is_digit = i + 1 < len(text) and text[i + 1].isdigit()
            boundary = not (previous_is_digit and next_is_digit)
        if boundary:
            spans.append((start, text[start:i + 1]))
            start = i + 1
    if start < len(text):
        spans.append((start, text[start:]))
    return [item for item in spans if item[1]]


def contract_fields(case: dict) -> list[str]:
    oc = case.get("output_contract")
    if isinstance(oc, dict):
        return [str(k) for k in oc.keys()]
    if isinstance(oc, list):
        return [str(k) if not isinstance(k, dict) else str(k.get("name", k)) for k in oc]
    return []


def new_result(case: dict, task: str, skill_id: str) -> dict:
    cid = case.get("case_id", case.get("id", case.get("caseId", None)))
    return {"case_id": cid, "skill_id": skill_id, "status": "partial",
            "generated_at": now_iso(), "task_excerpt": task[:600],
            "sources": [], "uncertainty": [], "changes": [], "outputs": {}, "self_check": {}}


def finalize_result(result: dict, case: dict, payload: dict, output_dir: Path = OUTPUT_DIR) -> Path:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    fields = contract_fields(case)
    for key in fields:
        if key in payload:
            result[key] = payload[key]
        elif key not in result:
            result[key] = ""
            result.setdefault("uncertainty", []).append(
                "output_contract field '%s' has no value; left empty rather than fabricated" % key)
            if result.get("status") == "success":
                result["status"] = "partial"
    for key, value in payload.items():
        if key not in fields:
            result.setdefault("outputs", {})[key] = value
    result["elapsed_s"] = round(elapsed(), 2)
    if budget_left() < 120:
        result["uncertainty"].append("runtime budget nearly exhausted; deliverable may be partial")
        result["status"] = "partial"
    if not result["sources"]:
        result["uncertainty"].append("no verifiable source quotes were captured from input materials")
    # Stable de-duplication keeps logs bounded on large inputs.
    result["uncertainty"] = list(dict.fromkeys(str(x) for x in result.get("uncertainty", [])))[:100]
    result["sources"] = result.get("sources", [])[:100]
    path = out / "result.json"
    tmp = out / "result.json.tmp"
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return path


# ---------------- SVG primitives and conservative layout audit ----------------

def esc(value) -> str:
    return html.escape(str(value), quote=True)


PALETTE = ("#334155", "#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed", "#0f172a",
           "#0891b2", "#c026d3", "#9333ea", "#64748b")


def _marker_id(color: str) -> str:
    return "arrow-" + re.sub(r"[^A-Za-z0-9_-]", "", str(color).lstrip("#"))


def svg_root(width: int = 1200, height: int = 800, title: str = "", desc: str = "") -> str:
    markers = []
    for color in PALETTE:
        mid = _marker_id(color)
        markers.append('<marker id="%s" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                       'markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" '
                       'fill="%s"/></marker>' % (mid, color))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            'viewBox="0 0 %d %d" width="%d" height="%d" role="img">\n<title>%s</title>\n<desc>%s</desc>\n'
            '<defs>%s</defs>\n' % (width, height, width, height, esc(title), esc(desc), "".join(markers)))


def svg_layer(layer_id: str, label: str, body: str, source: str = "", extra: str = "") -> str:
    src = ' data-source="%s"' % esc(source) if source else ""
    return '<g id="%s" data-layer="%s"%s %s>%s</g>\n' % (esc(layer_id), esc(label), src, extra, body)


def svg_rect(x, y, w, h, fill="#ffffff", stroke="#334155", rx=8, extra="", stroke_width=1.6) -> str:
    return ('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" stroke="%s" '
            'stroke-width="%s" %s/>\n' % (x, y, w, h, rx, fill, stroke, stroke_width, extra))


def svg_text(x, y, value, size=16, anchor="middle", fill="#0f172a", weight="normal", extra="") -> str:
    return ('<text x="%s" y="%s" font-family="DejaVu Sans, Arial, sans-serif" font-size="%s" '
            'text-anchor="%s" fill="%s" font-weight="%s" %s>%s</text>\n'
            % (x, y, size, anchor, fill, weight, extra, esc(value)))


def svg_line(x1, y1, x2, y2, arrow=False, stroke="#334155", dash="", extra="", stroke_width=1.8) -> str:
    marker = ' marker-end="url(#%s)"' % _marker_id(stroke) if arrow else ""
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    return ('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s"%s%s %s/>\n'
            % (x1, y1, x2, y2, stroke, stroke_width, marker, d, extra))


def visual_units(text: str) -> float:
    return sum(2.0 if unicodedata.east_asian_width(ch) in "WFA" else 1.0 for ch in str(text))


def wrap_label(text: str, width: int = 18) -> list[str]:
    """Backward-compatible character wrapper; new layout should use wrap_visual."""
    text = str(text)
    return [text[i:i + width] for i in range(0, len(text), width)] or [""]


def wrap_visual(text: str, max_units: float) -> list[str]:
    """Lossless greedy wrapping; no source word is silently truncated."""
    text = str(text)
    if not text:
        return [""]
    lines, current, used = [], "", 0.0
    for ch in text:
        if ch == "\n":
            lines.append(current)
            current, used = "", 0.0
            continue
        u = 2.0 if unicodedata.east_asian_width(ch) in "WFA" else 1.0
        if current and used + u > max_units:
            # Prefer a nearby ASCII word boundary without dropping whitespace.
            cut = max(current.rfind(" "), current.rfind("\t"))
            if cut >= max(1, len(current) - 18):
                remainder = current[cut + 1:]
                lines.append(current[:cut + 1].rstrip())
                current = remainder
                used = visual_units(current)
            else:
                lines.append(current)
                current, used = "", 0.0
        current += ch
        used += u
    lines.append(current)
    return lines


def svg_multiline(x, y, lines, size=14, line_height=22, anchor="start", fill="#0f172a", extra="") -> str:
    return "".join(svg_text(x, y + i * line_height, line, size, anchor, fill, extra=extra)
                   for i, line in enumerate(lines))


def audit_svg(svg: str) -> dict:
    """Conservative numeric bounds audit, not a substitute for visual font inspection."""
    root = ET.fromstring(svg)
    vb = [float(v) for v in root.attrib.get("viewBox", "0 0 1200 800").split()]
    width, height = vb[2], vb[3]
    issues = []
    counts = {"text": 0, "rect": 0, "line": 0, "groups": 0}
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "g":
            counts["groups"] += 1
        try:
            if tag == "rect":
                counts["rect"] += 1
                x, y = float(el.attrib.get("x", 0)), float(el.attrib.get("y", 0))
                w, h = float(el.attrib.get("width", 0)), float(el.attrib.get("height", 0))
                if x < 0 or y < 0 or x + w > width + 0.01 or y + h > height + 0.01:
                    issues.append("rect outside viewBox at (%s,%s)" % (x, y))
            elif tag == "line":
                counts["line"] += 1
                vals = [float(el.attrib.get(k, 0)) for k in ("x1", "y1", "x2", "y2")]
                if min(vals[0], vals[2]) < 0 or max(vals[0], vals[2]) > width or min(vals[1], vals[3]) < 0 or max(vals[1], vals[3]) > height:
                    issues.append("line outside viewBox")
            elif tag == "text":
                counts["text"] += 1
                x, y = float(el.attrib.get("x", 0)), float(el.attrib.get("y", 0))
                size = float(el.attrib.get("font-size", 16))
                value = "".join(el.itertext())
                estimate = visual_units(value) * size * 0.55
                anchor = el.attrib.get("text-anchor", "start")
                left = x - estimate / 2 if anchor == "middle" else (x - estimate if anchor == "end" else x)
                if left < -0.01 or left + estimate > width + 0.01 or y - size < 0 or y > height:
                    issues.append("possible text overflow: %s" % value[:50])
        except (ValueError, TypeError):
            issues.append("non-numeric geometry requires manual inspection")
    return {"viewBox": [width, height], "element_counts": counts,
            "possible_overflow": issues[:50], "ok": not issues}


def save_svg(svg: str, out_dir: Path, stem: str) -> dict:
    """Write editable SVG and independently export PNG/PDF with truthful quality."""
    ET.fromstring(svg)  # never deliver malformed XML as editable source
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    svg_path = out / (stem + ".svg")
    svg_path.write_text(svg, encoding="utf-8")
    info = {"svg": str(svg_path), "preview_quality": "none", "previews": [], "exports": {},
            "layout_audit": audit_svg(svg)}
    png_path, pdf_path = out / (stem + ".png"), out / (stem + ".pdf")
    cairo_errors = []
    try:
        import cairosvg  # type: ignore
        try:
            cairosvg.svg2png(bytestring=svg.encode("utf-8"), write_to=str(png_path), scale=2)
            info["exports"]["png"] = "CairoSVG raster"
        except Exception as exc:
            cairo_errors.append("PNG: " + type(exc).__name__)
        try:
            cairosvg.svg2pdf(bytestring=svg.encode("utf-8"), write_to=str(pdf_path))
            info["exports"]["pdf"] = "CairoSVG vector"
        except Exception as exc:
            cairo_errors.append("PDF: " + type(exc).__name__)
    except ImportError:
        cairo_errors.append("CairoSVG unavailable")
    missing = [ext for ext, p in (("png", png_path), ("pdf", pdf_path)) if not p.is_file() or p.stat().st_size == 0]
    if missing:
        approx = _approx_preview(svg, png_path, only=missing)
        info["exports"].update(approx)
    for ext, p in (("png", png_path), ("pdf", pdf_path)):
        if p.is_file() and p.stat().st_size > 0:
            info["previews"].append(str(p))
    kinds = set(info["exports"])
    if info["exports"].get("pdf") == "CairoSVG vector" and info["exports"].get("png") == "CairoSVG raster":
        info["preview_quality"] = "vector-accurate PDF + rendered PNG"
    elif info["previews"]:
        info["preview_quality"] = "approximate/mixed previews; inspect glyphs, markers and routing manually"
    else:
        info["preview_quality"] = "export unavailable: " + "; ".join(cairo_errors)
    info["export_notes"] = cairo_errors
    return info


def _approx_preview(svg: str, target: Path, only=("png", "pdf")) -> dict:
    """Inspection-only PIL fallback; resulting PDF is raster, never called vector."""
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except ImportError:
        return {}
    m = re.search(r'viewBox="0 0 ([0-9.]+) ([0-9.]+)"', svg)
    w, h = (int(float(m.group(1))), int(float(m.group(2)))) if m else (1200, 800)
    img = Image.new("RGB", (max(1, w), max(1, h)), "white")
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in ("C:/Windows/Fonts/msyh.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(candidate):
            try:
                font = ImageFont.truetype(candidate, 16)
                break
            except Exception:
                pass
    for attrs in re.findall(r"<rect\s([^>]*)/>", svg):
        def a(name, default=0):
            mm = re.search(r'(?:^|\s)%s="([^"]+)"' % re.escape(name), attrs)
            try:
                return float(mm.group(1)) if mm else default
            except ValueError:
                return default
        draw.rectangle([a("x"), a("y"), a("x") + a("width"), a("y") + a("height")],
                       outline="#334155", width=2, fill="#f8fafc")
    for attrs in re.findall(r"<line\s([^>]*)/>", svg):
        def b(name):
            mm = re.search(r'(?:^|\s)%s="([^"]+)"' % re.escape(name), attrs)
            try:
                return float(mm.group(1)) if mm else 0.0
            except ValueError:
                return 0.0
        draw.line([b("x1"), b("y1"), b("x2"), b("y2")], fill="#334155", width=2)
    for attrs, value in re.findall(r"<text\s([^>]*)>(.*?)</text>", svg, re.S):
        xm, ym = re.search(r'x="([^"]+)"', attrs), re.search(r'y="([^"]+)"', attrs)
        if xm and ym:
            txt = html.unescape(re.sub(r"<[^>]+>", "", value))
            try:
                draw.text((float(xm.group(1)), float(ym.group(1)) - 14), txt, fill="#0f172a", font=font)
            except ValueError:
                pass
    exports = {}
    try:
        if "png" in only:
            img.save(target)
            exports["png"] = "PIL approximate raster"
        if "pdf" in only:
            img.save(target.with_suffix(".pdf"), "PDF", resolution=150.0)
            exports["pdf"] = "PIL approximate raster-in-PDF"
    except Exception:
        pass
    return exports


def write_json(path: Path, obj) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def parse_delimited(text: str) -> list[list[str]]:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    delim = "\t" if "\t" in lines[0] else ("," if "," in lines[0] else None)
    if not delim:
        return []
    return [row for row in csv.reader(lines, delimiter=delim)]


# ---------------- Source-preserving SVG text editing ----------------

def requested_replacements(case: dict, task: str) -> list[dict]:
    """Accept explicit structured edits or unambiguous quoted task commands only."""
    rules = []
    def add(old, new):
        old, new = str(old), str(new)
        if old and old != new:
            rules.append({"old": old, "new": new})
    def visit(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if str(key).lower() in {"edits", "replacements", "text_replacements", "modifications"}:
                    if isinstance(value, dict):
                        for old, new in value.items():
                            add(old, new)
                    elif isinstance(value, list):
                        for item in value:
                            if isinstance(item, dict):
                                old = next((item[k] for k in ("old", "from", "source", "old_text") if k in item), None)
                                new = next((item[k] for k in ("new", "to", "target", "new_text") if k in item), None)
                                if old is not None and new is not None:
                                    add(old, new)
                elif isinstance(value, (dict, list)):
                    visit(value)
        elif isinstance(obj, list):
            for value in obj:
                visit(value)
    visit(case)
    patterns = [
        r"(?:将|把)\s*[「“\"]([^」”\"]+)[」”\"]\s*(?:改为|改成|替换为|更新为)\s*[「“\"]([^」”\"]+)[」”\"]",
        r"(?i:replace)\s+[\"']([^\"']+)[\"']\s+(?i:with)\s+[\"']([^\"']+)[\"']",
        r"(?i:change)\s+[\"']([^\"']+)[\"']\s+(?i:to)\s+[\"']([^\"']+)[\"']",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, task or ""):
            add(match.group(1), match.group(2))
    return list({(r["old"], r["new"]): r for r in rules}.values())


def preserve_svg_sources(ctx: dict, result: dict) -> dict:
    """Edit only SVG text nodes, retain all other XML and render the edited source."""
    sources = [m for m in ctx.get("materials", [])
               if Path(m.get("path", "")).suffix.lower() == ".svg" and m.get("status") == "ok"]
    rules = requested_replacements(ctx.get("case", {}), ctx.get("task", ""))
    if not sources:
        if rules:
            result["uncertainty"].append("explicit text edits requested but no readable SVG source was supplied")
        return {"status": "not_available" if rules else "not_applicable", "files": [], "rules": rules}
    records, exported = [], []
    for idx, material in enumerate(sources, start=1):
        source_path = Path(material["path"])
        original = material["text"]
        try:
            ET.register_namespace("", "http://www.w3.org/2000/svg")
            ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
            root = ET.fromstring(original)
            applied = []
            for rule in rules:
                hits = 0
                for el in root.iter():
                    if el.tag.rsplit("}", 1)[-1] not in {"text", "tspan", "title", "desc"}:
                        continue
                    if el.text and rule["old"] in el.text:
                        hits += el.text.count(rule["old"])
                        el.text = el.text.replace(rule["old"], rule["new"])
                    if el.tail and rule["old"] in el.tail:
                        hits += el.tail.count(rule["old"])
                        el.tail = el.tail.replace(rule["old"], rule["new"])
                applied.append({**rule, "occurrences_replaced": hits})
                if hits:
                    result["sources"].append(evidence(str(source_path), "SVG text: " + rule["old"],
                                                     rule["old"], sha256_file(source_path)))
                    result["changes"].append("%s: replaced text %r with %r (%d occurrence(s))" %
                                             (source_path.name, rule["old"], rule["new"], hits))
                else:
                    result["uncertainty"].append("%s: edit target %r not found in a single SVG text node" %
                                                 (source_path.name, rule["old"]))
            stem = "source_%d_edited" % idx if rules else "source_%d_preserved" % idx
            xml = ET.tostring(root, encoding="unicode", xml_declaration=False)
            preview = save_svg(xml, Path(ctx["out_dir"]), stem)
            record = {"source": str(source_path), "source_sha256": sha256_file(source_path),
                      "editable_source": preview["svg"], "previews": preview["previews"],
                      "preview_quality": preview["preview_quality"], "edits": applied,
                      "layout_audit": preview["layout_audit"]}
            records.append(record)
            exported.extend(preview["previews"])
        except Exception as exc:
            result["uncertainty"].append("%s: SVG edit/export failed (%s); original was not modified" %
                                         (source_path.name, type(exc).__name__))
    write_json(Path(ctx["out_dir"]) / "source_edit_manifest.json", {"rules": rules, "files": records})
    return {"status": "edited" if rules else "preserved", "files": records,
            "rules": rules, "exported_previews": exported,
            "manifest": str(Path(ctx["out_dir"]) / "source_edit_manifest.json")}
