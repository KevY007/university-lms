"""
Course outline parser — uses Groq LLM to extract CLOs and weekly roadmap
from a plain-text course outline (PDF/DOCX pre-extracted by the router).
"""
import json
import logging
import os
import re
from typing import Optional

from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

_PARSE_PROMPT = """\
You are an academic curriculum assistant. A course outline document is provided below.

Your job:
1. Extract all **CLOs** (Course Learning Outcomes / Objectives). Each CLO must have:
   - "code": sequential label like "CLO-1", "CLO-2", …
   - "description": the full text of that outcome (one sentence)
   - "weight": default 1.0 unless the outline specifies otherwise

2. Build a **weekly roadmap** covering every week of the course. For each week:
   - "week_number": integer starting at 1
   - "topic": the main topic title for that week (concise, ≤ 60 chars)
   - "objectives": 2–4 bullet points joined with the literal two-character sequence backslash-n (\\n). Do NOT use actual newline characters — the value must be a single JSON string on one line.
   - "notes": any exam, quiz, lab, or assignment info for that week (empty string if none)

If the outline does not specify an explicit week count, infer a reasonable semester length (16 weeks).
If CLOs are not explicitly listed, infer them from the objectives/topics.

Return ONLY a single raw JSON object. No markdown, no code fences, no explanation — just the JSON.
The JSON must use EXACTLY these key names (lowercase, no variations):
{
  "clos": [
    {"code": "CLO-1", "description": "...", "weight": 1.0}
  ],
  "roadmap": [
    {"week_number": 1, "topic": "...", "objectives": "...", "notes": ""}
  ]
}
Do NOT use "CLOs", "learning_outcomes", "title", "schedule", or any other key names.

Course outline:
---
{outline_text}
---
"""


def _fix_control_chars(s: str) -> str:
    """Escape literal control characters that appear inside JSON string values."""
    result = []
    in_string = False
    escape_next = False
    for ch in s:
        if escape_next:
            result.append(ch)
            escape_next = False
        elif ch == "\\" and in_string:
            result.append(ch)
            escape_next = True
        elif ch == '"':
            in_string = not in_string
            result.append(ch)
        elif in_string and ch == "\n":
            result.append("\\n")
        elif in_string and ch == "\r":
            result.append("\\r")
        elif in_string and ch == "\t":
            result.append("\\t")
        else:
            result.append(ch)
    return "".join(result)


def _extract_json(text: str) -> dict:
    """Strip markdown fences and parse the first JSON object found."""
    text = text.strip()
    # Aggressively strip all ``` fences (with or without language tag)
    text = re.sub(r"```[a-zA-Z]*", "", text)
    text = re.sub(r"```", "", text)
    text = text.strip()

    # Find outermost { … }
    start = text.find("{")
    end   = text.rfind("}") + 1
    if start == -1 or end == 0:
        raise ValueError(f"No JSON object in LLM response (first 200 chars): {text[:200]!r}")

    json_str = text[start:end]

    # Strategy 1: direct parse
    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        pass

    # Strategy 2: fix literal control chars inside string values then retry
    try:
        return json.loads(_fix_control_chars(json_str))
    except json.JSONDecodeError as e:
        raise ValueError(
            f"JSON parse failed (pos {e.pos}): {e.msg}. "
            f"First 300 chars of extracted JSON: {json_str[:300]!r}"
        )


def parse_outline(outline_text: str) -> dict:
    """
    Send outline_text to the LLM layer and return a dict:
      { "clos": [...], "roadmap": [...] }
    Raises on failure.
    """
    from app.core import llm

    # ~12k chars keeps the prompt inside Groq's free-tier budget if Gemini is rate limited
    prompt = _PARSE_PROMPT.replace("{outline_text}", outline_text[:12000])  # avoid KeyError from { } in PDF

    logger.info("[OutlineParser] Sending %d chars to the LLM…", len(outline_text))
    result = llm.complete(
        "generation",
        [{"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=4096,
        strict_output=True,
    )
    raw = result.text or ""
    logger.info("[OutlineParser] Received %d chars from %s", len(raw), result.model_id)
    logger.info("[OutlineParser] Raw response (first 800 chars):\n%s", raw[:800])

    parsed = _extract_json(raw)
    logger.info("[OutlineParser] Parsed top-level keys: %s", list(parsed.keys()) if isinstance(parsed, dict) else type(parsed))

    if not isinstance(parsed, dict):
        raise ValueError(f"LLM returned {type(parsed).__name__}, expected dict")

    # ── Normalize CLO key ─────────────────────────────────────────────────────
    raw_clos = None
    for k in ("clos", "CLOs", "CLO", "learning_outcomes", "course_learning_outcomes",
               "learningOutcomes", "outcomes"):
        if k in parsed:
            raw_clos = parsed[k]
            break
    raw_clos = raw_clos if isinstance(raw_clos, list) else []

    # ── Normalize roadmap key ─────────────────────────────────────────────────
    raw_roadmap = None
    for k in ("roadmap", "weekly_roadmap", "schedule", "weeks", "weekly_schedule"):
        if k in parsed:
            raw_roadmap = parsed[k]
            break
    raw_roadmap = raw_roadmap if isinstance(raw_roadmap, list) else []

    # ── Normalize per-week dict ───────────────────────────────────────────────
    roadmap = []
    for i, week in enumerate(raw_roadmap):
        if not isinstance(week, dict):
            logger.warning("[OutlineParser] Week %d is not a dict: %r", i, week)
            continue
        topic = (
            week.get("topic") or week.get("title") or week.get("name") or
            week.get("heading") or week.get("week_title") or ""
        )
        roadmap.append({
            "week_number": int(week.get("week_number") or i + 1),
            "topic": str(topic),
            "objectives": str(week.get("objectives") or ""),
            "notes": str(week.get("notes") or ""),
        })

    # ── Normalize per-CLO dict ────────────────────────────────────────────────
    clos = []
    for i, clo in enumerate(raw_clos, start=1):
        if not isinstance(clo, dict):
            logger.warning("[OutlineParser] CLO %d is not a dict: %r", i, clo)
            continue
        code = (clo.get("code") or clo.get("id") or clo.get("label") or f"CLO-{i}")
        desc = (clo.get("description") or clo.get("text") or clo.get("outcome") or "")
        clos.append({
            "code": str(code),
            "description": str(desc),
            "weight": float(clo.get("weight") or 1.0),
        })

    logger.info("[OutlineParser] Final: %d CLOs, %d weeks", len(clos), len(roadmap))
    if roadmap:
        logger.info("[OutlineParser] First week: %s", roadmap[0])
    if clos:
        logger.info("[OutlineParser] First CLO: %s", clos[0])
    return {"clos": clos, "roadmap": roadmap}


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract plain text from PDF bytes. Tries PyMuPDF → pypdf → pdfplumber."""
    import io
    text = ""

    # 1. PyMuPDF — best general-purpose extractor
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        text = "\n".join(page.get_text() for page in doc)
        doc.close()
    except Exception as e:
        logger.warning("[PDF] PyMuPDF failed: %s", e)

    # 2. pypdf fallback
    if len(text.strip()) < 200:
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(file_bytes))
            text = "\n".join(p.extract_text() or "" for p in reader.pages)
        except Exception as e:
            logger.warning("[PDF] pypdf failed: %s", e)

    # 3. pdfplumber fallback
    if len(text.strip()) < 200:
        try:
            import pdfplumber
            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        except Exception as e:
            logger.warning("[PDF] pdfplumber failed: %s", e)

    if len(text.strip()) < 100:
        raise RuntimeError(
            "PDF appears to be image-based (scanned) — no text could be extracted. "
            "Use 'Paste Text' mode instead and copy-paste the outline text manually."
        )
    logger.info("[PDF] Extracted %d chars from PDF", len(text))
    return text


def extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract plain text from DOCX bytes."""
    try:
        import io
        from docx import Document
        doc = Document(io.BytesIO(file_bytes))
        return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    except Exception as e:
        raise RuntimeError(f"DOCX extraction error: {e}")
