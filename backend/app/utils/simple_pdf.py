"""A tiny dependency-free text PDF writer.

Produces valid PDF 1.4 files (Helvetica / Helvetica-Bold, WinAnsi) with wrapped paragraphs over as
many A4 pages as needed. Text is extractable by pypdf, so documents generated here can be indexed by
the tutor like any uploaded PDF. Used by the demo-data command; not meant for rich layouts.
"""
from __future__ import annotations

from typing import List, Sequence

PAGE_W, PAGE_H = 595, 842
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 62, 72, 64
BODY_SIZE, BODY_LEADING = 11, 15.5
TITLE_SIZE, HEADING_SIZE = 18, 13
_AVG_CHAR = 0.5            # average Helvetica glyph width in em (a safe underestimate keeps lines inside the margin)


def _escape(text: str) -> bytes:
    raw = text.encode("cp1252", errors="replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _wrap(text: str, size: float, width: float) -> List[str]:
    max_chars = max(10, int(width / (size * _AVG_CHAR)))
    lines: List[str] = []
    for raw_line in text.split("\n"):
        words, current = raw_line.split(), ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    lines.append(current)
                current = word
        lines.append(current)
    return lines


def build_pdf(title: str, sections: Sequence[tuple[str, Sequence[str]]], footer: str = "") -> bytes:
    """``sections`` is a list of ``(heading, [paragraph, ...])`` pairs."""
    width = PAGE_W - 2 * MARGIN_X
    pages: List[List[tuple]] = [[]]          # each op: (font, size, x, y, text)
    y = PAGE_H - MARGIN_TOP

    def new_page():
        nonlocal y
        pages.append([])
        y = PAGE_H - MARGIN_TOP

    def put(font: str, size: float, text: str, leading: float, extra_before: float = 0):
        nonlocal y
        y -= extra_before
        if y - leading < MARGIN_BOTTOM:
            new_page()
        pages[-1].append((font, size, MARGIN_X, y, text))
        y -= leading

    for line in _wrap(title, TITLE_SIZE, width):
        put("F2", TITLE_SIZE, line, TITLE_SIZE + 6)
    y -= 6
    for heading, paragraphs in sections:
        if heading:
            put("F2", HEADING_SIZE, heading, HEADING_SIZE + 5, extra_before=8)
        for paragraph in paragraphs:
            lines = _wrap(paragraph, BODY_SIZE, width)
            for i, line in enumerate(lines):
                put("F1", BODY_SIZE, line, BODY_LEADING)
            y -= 6

    objects: List[bytes] = []                 # objects[i] is object number i + 1

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")                       # placeholders, filled once page ids are known
    pages_root = add(b"")
    font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    page_ids: List[int] = []
    total = len(pages)
    for n, ops in enumerate(pages, start=1):
        stream = bytearray()
        for font, size, x, ypos, text in ops:
            stream += f"BT /{font} {size} Tf 1 0 0 1 {x:.2f} {ypos:.2f} Tm (".encode("latin-1") + _escape(text) + b") Tj ET\n"
        label = footer or title
        stream += f"BT /F1 8 Tf 1 0 0 1 {MARGIN_X} 36 Tm (".encode("latin-1") + _escape(f"{label}  |  page {n} of {total}") + b") Tj ET\n"
        content_id = add(b"<< /Length %d >>\nstream\n" % len(stream) + bytes(stream) + b"\nendstream")
        page_ids.append(
            add(
                f"<< /Type /Page /Parent {pages_root} 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> /Contents {content_id} 0 R >>".encode()
            )
        )
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_root - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_root} 0 R >>".encode()

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: List[int] = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
