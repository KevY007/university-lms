"""Ungraded AI practice quizzes for students, grounded only in a course's own material."""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.core import llm
from app.utils.embedding_store import load_course_retriever, source_info

logger = logging.getLogger(__name__)

CONTEXT_TOKEN_BUDGET = 3000
LABELS = ["A", "B", "C", "D"]


class NoCourseMaterial(ValueError):
    """The course has no indexed PDF material to build a quiz from."""


def _build_prompt(course_name: str, topic: str, n: int, excerpts: str) -> str:
    return f"""You write practice quizzes for students of the course "{course_name}".
Using ONLY the numbered course excerpts below, write {n} multiple-choice questions about: {topic}.

Rules:
- Each question has exactly 4 options and exactly one correct option.
- Test understanding, not trivia. Wrong options must be plausible.
- "explanation" is one or two sentences saying why the correct option is right, based on the excerpt.
- "source" is the number of the excerpt the question is based on.
- Do not use knowledge from outside the excerpts.

Reply with ONLY this JSON (no markdown):
{{"questions": [{{"question": "...", "options": ["...", "...", "...", "..."], "correct_index": 0, "explanation": "...", "source": 1}}]}}

Course excerpts:
{excerpts}"""


def generate_practice_quiz(
    upload_ids_and_paths: List[tuple],
    course_name: str,
    num_questions: int = 5,
    topic: Optional[str] = None,
) -> Dict[str, Any]:
    """Build an ungraded quiz; nothing is stored. Returns questions with answers and sources."""
    if not llm.llm_available("generation"):
        raise llm.LLMNotConfigured("No API key configured for the AI generation models")
    if not upload_ids_and_paths:
        raise NoCourseMaterial("This course has no PDF material to build a quiz from yet.")

    topic_text = (topic or "").strip() or "the main ideas of the course material"
    retriever = load_course_retriever(upload_ids_and_paths, k=8)
    docs = list(retriever.invoke(topic_text)) if retriever else []
    if not docs:
        raise NoCourseMaterial("No course material was found for that topic.")

    infos = [source_info(d) for d in docs]
    blocks = []
    for n, (d, info) in enumerate(zip(docs, infos), 1):
        where = info["file_name"] + (f", p.{info['page']}" if info.get("page") else "")
        blocks.append(f"[{n}] ({where})\n{d.page_content.strip()}")
    kept = llm.fit_chunks(blocks, CONTEXT_TOKEN_BUDGET)
    infos = infos[: len(kept)]

    prompt = _build_prompt(course_name, topic_text, num_questions, "\n\n".join(kept))
    data = llm.complete_json(
        "generation",
        [{"role": "user", "content": prompt}],
        max_tokens=min(6000, 500 + 330 * num_questions),
        temperature=0.5,
        strict_output=True,
    )
    raw_questions = data.get("questions") if isinstance(data, dict) else data
    questions: List[Dict[str, Any]] = []
    used: Dict[int, dict] = {}
    for q in raw_questions or []:
        try:
            options = [str(o).strip() for o in q["options"]]
            correct = int(q["correct_index"])
            text = str(q["question"]).strip()
        except (KeyError, TypeError, ValueError):
            continue
        if len(options) != 4 or not text or not all(options) or not 0 <= correct <= 3:
            continue
        if len(set(o.lower() for o in options)) != 4:
            continue
        try:
            ref = int(q.get("source"))
        except (TypeError, ValueError):
            ref = None
        source = infos[ref - 1] if ref and 1 <= ref <= len(infos) else None
        if source is not None:
            used[ref] = source
        questions.append({
            "question_text": text,
            "options": [{"label": LABELS[i], "text": o} for i, o in enumerate(options)],
            "correct_label": LABELS[correct],
            "explanation": str(q.get("explanation", "")).strip(),
            "source": ({"file_name": source["file_name"], "page": source["page"]} if source else None),
        })
        if len(questions) >= num_questions:
            break

    if not questions:
        raise llm.LLMUnavailable("The AI returned an unusable quiz. Please try again.")
    return {
        "topic": topic_text,
        "questions": questions,
        "sources": [{"ref": r, **s} for r, s in sorted(used.items())],
    }
