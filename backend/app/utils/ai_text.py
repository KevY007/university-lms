"""Best-effort short LLM helpers (sentiment, summaries) with a tiny in-memory cache.

These power optional extras (feedback summaries, review sentiment). They never raise:
on any AI failure they return ``None`` so the page still loads. Results are cached for a
while because summaries are rebuilt on every page view and the free tiers are small.
"""
from __future__ import annotations

import hashlib
import logging
import re
import time
from typing import Dict, Optional, Tuple

from app.core import llm

logger = logging.getLogger(__name__)

_cache: Dict[str, Tuple[float, str]] = {}
_CACHE_TTL_S = 900.0
_CACHE_MAX = 500
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")


def clear_cache() -> None:
    _cache.clear()


def short_completion(prompt: str, max_tokens: int = 300, temperature: float = 0.3, task: str = "fast") -> Optional[str]:
    """One-shot completion; ``None`` when no model could answer."""
    key = hashlib.sha1(f"{task}|{max_tokens}|{prompt}".encode("utf-8")).hexdigest()
    hit = _cache.get(key)
    now = time.monotonic()
    if hit and now - hit[0] < _CACHE_TTL_S:
        return hit[1]
    try:
        # gpt-oss style models spend tokens reasoning first, so keep a floor on the budget.
        result = llm.complete(
            task,
            [{"role": "user", "content": prompt}],
            max_tokens=max(max_tokens, 256),
            temperature=temperature,
            timeout=30,
            deadline_s=40,
        )
    except llm.LLMError as e:
        logger.info("[AI] short completion unavailable (%s)", type(e).__name__)
        return None
    text = result.text.strip()
    if len(_cache) >= _CACHE_MAX:
        _cache.clear()
    _cache[key] = (now, text)
    return text


def sentiment_score(subject: str, text: str) -> Optional[float]:
    """Sentiment of ``text`` in [-1, 1], or ``None`` if the AI is unavailable."""
    raw = short_completion(
        f"Rate the sentiment of this {subject} from -1.0 (very negative) to 1.0 (very positive). "
        f"Reply with only a decimal number.\n\nText: {text[:800]}",
        max_tokens=256,
        temperature=0.0,
    )
    if raw is None:
        return None
    m = _NUM_RE.search(raw)
    if not m:
        return None
    return max(-1.0, min(1.0, float(m.group(0))))
