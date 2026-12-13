"""Zero-dependency PDF text extraction (draft, stdlib only).

Extracts FlateDecode streams, parses ToUnicode CMap when present, and reads
Tj/TJ show-text strings. Output order follows stream order; page attribution is
approximate and reported as such. Never invents text for scanned pages.
"""
from __future__ import annotations

import re
import zlib
from pathlib import Path

OCTAL = re.compile(rb"\\([0-7]{1,3})")


def _decode_literal(raw: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == 0x5C and i + 1 < len(raw):  # backslash
            nxt = raw[i + 1]
            if nxt in b"nrtbf":
                out.append({ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}[nxt])
                i += 2
            elif nxt in b"()\\":
                out.append(nxt)
                i += 2
            elif 48 <= nxt <= 55:
                m = OCTAL.match(raw, i + 1)
                if m:
                    out.append(int(m.group(1), 8) & 0xFF)
                    i = m.end()
                else:
                    i += 2
            else:
                i += 2
        else:
            out.append(c)
            i += 1
    return bytes(out)


def _streams(data: bytes) -> list[bytes]:
    out = []
    for m in re.finditer(rb"stream\r?\n", data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        raw = data[start:end].rstrip(b"\r\n")
        if not raw:
            continue
        try:
            decoded = zlib.decompress(raw)
        except Exception:
            decoded = raw
        if b"Tj" in decoded or b"TJ" in decoded:
            out.append(decoded)
    return out


def _cmap(text: str) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            src = int(a, 16)
            try:
                mapping[src] = bytes.fromhex(b).decode("utf-16-be", "replace")
            except Exception:
                pass
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for m in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            lo, hi, dst = int(m.group(1), 16), int(m.group(2), 16), m.group(3)
            try:
                base = int(dst, 16)
                width = max(2, (len(dst) + 1) // 2 * 2)
                for k in range(min(hi - lo + 1, 65536)):
                    mapping[lo + k] = (base + k).to_bytes(width, "big").decode("utf-16-be", "replace")
            except Exception:
                pass
    return mapping


def _decode_string(raw: bytes, cmap: dict[int, str]) -> str:
    if raw.startswith(b"<") and raw.endswith(b">"):
        try:
            raw = bytes.fromhex(raw[1:-1].decode("ascii"))
        except Exception:
            raw = raw[1:-1]
    else:
        raw = _decode_literal(raw[1:-1] if raw.startswith(b"(") else raw)
    if not raw:
        return ""
    if cmap and len(raw) % 2 == 0:
        codes = [int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2)]
        if any(c in cmap for c in codes):
            return "".join(cmap.get(c, "") for c in codes)
    return raw.decode("latin-1", "replace")


def extract(path: str | Path) -> dict:
    """Return {'text','status','note'} with explicit limits."""
    data = Path(path).read_bytes()
    if not data.startswith(b"%PDF"):
        return {"text": "", "status": "unavailable", "note": "not a PDF file"}
    streams = _streams(data)
    if not streams:
        return {"text": "", "status": "empty",
                "note": "pdfmini found no show-text streams; scanned PDF needs vision, content NOT guessed"}
    all_latin = data.decode("latin-1", "replace") + "".join(s.decode("latin-1", "replace") for s in streams)
    cmap = _cmap(all_latin)
    blocks = []
    for i, stream in enumerate(streams, start=1):
        pieces = []
        for m in re.finditer(rb"((?:\\.|[^\\)])*)\)\s*Tj", stream, re.S):
            pieces.append(_decode_string(b"(" + m.group(1) + b")", cmap))
        for m in re.finditer(rb"\[((?:\\.|[^\]])*)\]\s*TJ", stream, re.S):
            for s in re.findall(rb"((?:\\.|[^\\)])*)\)", m.group(1), re.S):
                pieces.append(_decode_string(b"(" + s + b")", cmap))
        text = "".join(pieces).strip()
        if text:
            blocks.append("[[PDF TEXT BLOCK %d]]\n%s" % (i, text))
    if not blocks:
        return {"text": "", "status": "empty",
                "note": "pdfmini decoded no show-text strings; scanned PDF needs vision, content NOT guessed"}
    note = "pdfmini stdlib extraction; block order follows content streams, page attribution approximate"
    if not cmap:
        note += "; no ToUnicode CMap found, non-Latin glyphs may be garbled"
    return {"text": "\n".join(blocks), "status": "ok-partial", "note": note}
