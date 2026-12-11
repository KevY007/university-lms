"""
Provider-agnostic LLM access for UniLMS (free-tier friendly).

Every LLM call in the backend goes through :func:`complete` / :func:`complete_json`.
A *task* (``chat``, ``generation``, ``fast``) maps to an ordered list of
``provider:model`` entries; the first model that answers wins. A rate limit,
5xx, timeout, blocked or empty answer moves on to the next entry, and a model
that was rate limited is skipped for a short cooldown.

Providers (plain REST via httpx, no SDK):
    groq:<model>    https://api.groq.com/openai/v1  (GROQ_API_KEY)
    gemini:<model>  Google AI Studio generateContent (GEMINI_API_KEY)

Environment (all optional):
    LLM_CHAT_MODELS, LLM_GENERATION_MODELS, LLM_FAST_MODELS, LLM_VISION_MODELS
        comma separated ``provider:model`` lists overriding the defaults below.

Logs contain provider, model, latency and an error summary only; never keys,
prompts or completions.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from contextvars import ContextVar
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException

logger = logging.getLogger(__name__)

# ── Defaults (chosen from live measurements on the free tiers) ────────────────
#  chat:       qwen is fastest (~0.4s) but capped at ~1000 output tokens/min, so it
#              is used for short tutor answers and falls back to Gemini flash-lite.
#  generation: Gemini flash handles long structured output; Groq gpt-oss-120b backs it up.
#  fast:       tiny classification / short JSON.
DEFAULT_MODELS: Dict[str, str] = {
    "chat": "groq:qwen/qwen3.8-27b,gemini:gemini-3.5-flash-lite,groq:openai/gpt-oss-20b",
    "generation": "gemini:gemini-3.5-flash,groq:openai/gpt-oss-120b,gemini:gemini-3.5-flash-lite",
    "fast": "groq:openai/gpt-oss-20b,gemini:gemini-3.5-flash-lite,groq:qwen/qwen3.8-27b",
}
TASKS = tuple(DEFAULT_MODELS)

# Vision (image -> text, used by handwriting OCR). Only Gemini models take image input here.
# flash-lite reads handwriting in ~3s on the free tier; the full flash models are 40-50s.
DEFAULT_VISION_MODELS = "gemini:gemini-3.5-flash-lite,gemini:gemini-3.1-flash-lite,gemini:gemini-3.5-flash"

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Groq's free tier allows ~8000 tokens per minute per model (input + requested output).
GROQ_TPM = 7500
# qwen3.8-27b rejects requests that would exceed ~1000 output tokens per minute.
MODEL_OUTPUT_CAPS = {("groq", "qwen/qwen3.8-27b"): 800}

DEFAULT_COOLDOWN_S = 20.0


class LLMError(Exception):
    """Base class for LLM layer errors."""


class LLMNotConfigured(LLMError):
    """No provider key is configured for any model of the task."""


class LLMUnavailable(LLMError):
    """Every configured model failed (rate limited, down, blocked or empty)."""

    def __init__(self, message: str, retry_after: Optional[int] = None, attempts: Optional[list] = None):
        super().__init__(message)
        self.retry_after = retry_after
        self.attempts = attempts or []


class _Retryable(Exception):
    def __init__(self, status: Optional[int], message: str, retry_after: Optional[float] = None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    latency_s: float
    attempts: List[dict] = field(default_factory=list)

    @property
    def model_id(self) -> str:
        return f"{self.provider}:{self.model}"


# ── Usage attribution (per institution) ───────────────────────────────────────

_usage_ctx: ContextVar[Optional[Tuple[int, int]]] = ContextVar("llm_usage_ctx", default=None)


def set_usage_context(institution_id: int, user_id: Optional[int]) -> None:
    """Attribute subsequent LLM calls in this request to an institution (for quotas/usage)."""
    _usage_ctx.set((institution_id, user_id or 0))


def clear_usage_context() -> None:
    _usage_ctx.set(None)


def _record_usage(task: str, model_id: str) -> None:
    ctx = _usage_ctx.get()
    if not ctx:
        return
    try:
        from app.core import database
        from app.models.institution import AiUsage

        db = database.SessionLocal()
        try:
            db.add(AiUsage(institution_id=ctx[0], user_id=ctx[1] or None, task=task, model=model_id))
            db.commit()
        finally:
            db.close()
    except Exception as exc:  # never fail an AI answer because accounting failed
        logger.warning("[LLM] could not record usage: %s", exc)


# ── Token helpers ─────────────────────────────────────────────────────────────

def estimate_tokens(text: str) -> int:
    """Cheap token estimate (~3.5 chars per token, safe for mixed English/Urdu)."""
    return int(len(text) / 3.5) + 1


def trim_text_to_tokens(text: str, max_tokens: int, keep_tail: bool = False) -> str:
    """Trim ``text`` to roughly ``max_tokens`` tokens, marking the cut."""
    if max_tokens <= 0:
        return ""
    limit = int(max_tokens * 3.5)
    if len(text) <= limit:
        return text
    if keep_tail:
        return "…[trimmed]…\n" + text[-limit:]
    return text[:limit] + "\n…[trimmed]…"


def _shrink_middle(text: str, max_tokens: int) -> str:
    """Keep head and tail (instructions are usually at both ends), cut the middle."""
    limit = max(int(max_tokens * 3.5), 200)
    if len(text) <= limit:
        return text
    head = int(limit * 0.6)
    tail = limit - head
    return text[:head] + "\n…[trimmed to fit model budget]…\n" + text[-tail:]


def fit_chunks(chunks: List[str], max_tokens: int) -> List[str]:
    """Keep leading chunks (best first) until the token budget is used."""
    out, used = [], 0
    for c in chunks:
        t = estimate_tokens(c)
        if used + t > max_tokens and out:
            break
        out.append(c)
        used += t
    return out


# ── Config ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ModelRef:
    provider: str
    model: str

    @property
    def id(self) -> str:
        return f"{self.provider}:{self.model}"


def _key(provider: str) -> Optional[str]:
    name = {"groq": "GROQ_API_KEY", "gemini": "GEMINI_API_KEY"}.get(provider)
    v = os.environ.get(name, "").strip() if name else ""
    return v or None


def parse_model_list(spec: str) -> List[ModelRef]:
    refs: List[ModelRef] = []
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            logger.warning("[LLM] Ignoring malformed model entry %r (expected provider:model)", part)
            continue
        provider, model = part.split(":", 1)
        provider = provider.strip().lower()
        if provider not in ("groq", "gemini"):
            logger.warning("[LLM] Ignoring unknown provider %r", provider)
            continue
        refs.append(ModelRef(provider, model.strip()))
    return refs


def configured_models(task: str) -> List[ModelRef]:
    if task not in DEFAULT_MODELS:
        raise ValueError(f"Unknown LLM task {task!r}")
    spec = os.environ.get(f"LLM_{task.upper()}_MODELS") or DEFAULT_MODELS[task]
    return parse_model_list(spec)


def llm_available(task: str = "chat") -> bool:
    return any(_key(m.provider) for m in configured_models(task))


# ── Cooldowns (in-memory, per process) ────────────────────────────────────────

_cooldown_until: Dict[str, float] = {}


def reset_state() -> None:
    """Clear cooldowns (used by tests)."""
    _cooldown_until.clear()


def _cooling(ref: ModelRef) -> float:
    return max(0.0, _cooldown_until.get(ref.id, 0.0) - time.monotonic())


def _set_cooldown(ref: ModelRef, seconds: float) -> None:
    _cooldown_until[ref.id] = time.monotonic() + max(1.0, min(seconds, 300.0))


# ── Provider calls ────────────────────────────────────────────────────────────

def _err_summary(resp: httpx.Response) -> str:
    try:
        j = resp.json()
        err = j.get("error", j)
        msg = err.get("message") if isinstance(err, dict) else str(err)
    except Exception:
        msg = resp.text
    return (msg or "")[:200].replace("\n", " ")


def _retry_after(resp: httpx.Response) -> Optional[float]:
    v = resp.headers.get("retry-after")
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


def _call_groq(ref: ModelRef, messages, max_tokens, temperature, json_mode, timeout) -> str:
    body: Dict[str, Any] = {
        "model": ref.model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if ref.model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {_key('groq')}", "Content-Type": "application/json"}
    resp = httpx.post(GROQ_URL, json=body, headers=headers, timeout=timeout)
    if resp.status_code == 400 and json_mode:
        # Some models reject response_format; retry once as plain text.
        body.pop("response_format", None)
        resp = httpx.post(GROQ_URL, json=body, headers=headers, timeout=timeout)
    if resp.status_code != 200:
        raise _Retryable(resp.status_code, _err_summary(resp), _retry_after(resp))
    try:
        choice = resp.json()["choices"][0]
        text = choice["message"].get("content") or ""
    except Exception:
        raise _Retryable(None, "malformed Groq response")
    if choice.get("finish_reason") == "length" and json_mode:
        raise _Retryable(None, "output truncated (max_tokens)")
    return text


def _gemini_payload(messages, max_tokens, temperature, json_mode) -> Dict[str, Any]:
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    contents = []
    for m in messages:
        if m["role"] == "system":
            continue
        role = "model" if m["role"] == "assistant" else "user"
        if contents and contents[-1]["role"] == role:
            contents[-1]["parts"][0]["text"] += "\n\n" + m["content"]
        else:
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
    if not contents:
        contents = [{"role": "user", "parts": [{"text": system or "Hello"}]}]
        system = ""
    cfg: Dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_tokens}
    if json_mode:
        cfg["responseMimeType"] = "application/json"
    payload: Dict[str, Any] = {"contents": contents, "generationConfig": cfg}
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    return payload


def _call_gemini(ref: ModelRef, messages, max_tokens, temperature, json_mode, timeout) -> str:
    # Thinking tokens count against maxOutputTokens, so leave headroom.
    payload = _gemini_payload(messages, max_tokens + 1500, temperature, json_mode)
    headers = {"x-goog-api-key": _key("gemini") or "", "Content-Type": "application/json"}
    resp = httpx.post(GEMINI_URL.format(model=ref.model), json=payload, headers=headers, timeout=timeout)
    if resp.status_code != 200:
        raise _Retryable(resp.status_code, _err_summary(resp), _retry_after(resp))
    try:
        data = resp.json()
    except Exception:
        raise _Retryable(None, "malformed Gemini response")
    block = (data.get("promptFeedback") or {}).get("blockReason")
    if block:
        raise _Retryable(None, f"prompt blocked ({block})")
    cands = data.get("candidates") or []
    if not cands:
        raise _Retryable(None, "no candidates")
    cand = cands[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if cand.get("finishReason") == "MAX_TOKENS" and json_mode:
        raise _Retryable(None, "output truncated (max tokens)")
    return text


_PROVIDERS = {"groq": _call_groq, "gemini": _call_gemini}


# ── Public API ────────────────────────────────────────────────────────────────

def _prepare_messages(ref: ModelRef, messages: List[dict], max_tokens: int):
    """Apply per-model budgets. Returns (messages, max_tokens)."""
    cap = MODEL_OUTPUT_CAPS.get((ref.provider, ref.model))
    if cap:
        max_tokens = min(max_tokens, cap)
    if ref.provider == "groq":
        in_tokens = sum(estimate_tokens(m["content"]) for m in messages)
        budget_in = GROQ_TPM - max_tokens
        if in_tokens > budget_in:
            budget_in = max(budget_in, 1500)
            excess = in_tokens - budget_in
            messages = [dict(m) for m in messages]
            big = max(messages, key=lambda m: len(m["content"]))
            target = max(estimate_tokens(big["content"]) - excess, 300)
            big["content"] = _shrink_middle(big["content"], target)
            logger.info("[LLM] Trimmed prompt for %s: ~%d -> ~%d input tokens", ref.id, in_tokens, budget_in)
    return messages, max_tokens


def complete(
    task: str,
    messages: List[dict],
    *,
    max_tokens: int = 1024,
    temperature: float = 0.3,
    json_mode: bool = False,
    strict_output: bool = False,
    models: Optional[List[str]] = None,
    timeout: float = 60.0,
    deadline_s: Optional[float] = None,
) -> LLMResult:
    """
    Run ``messages`` through the task's models in order, with fallback.

    ``strict_output`` skips models whose per-minute output cap is below
    ``max_tokens`` (use it for long structured output); otherwise such models
    answer with a clamped ``max_tokens``.
    """
    refs = parse_model_list(",".join(models)) if models else configured_models(task)
    if not refs:
        raise LLMNotConfigured("No LLM models configured")
    usable = [r for r in refs if _key(r.provider)]
    if not usable:
        names = sorted({r.provider for r in refs})
        raise LLMNotConfigured(
            "No API key configured for the AI provider(s): " + ", ".join(names)
        )

    start = time.monotonic()
    deadline = start + (deadline_s if deadline_s else (150.0 if task == "generation" else 60.0))
    attempts: List[dict] = []
    soonest_retry: Optional[float] = None

    for ref in usable:
        cap = MODEL_OUTPUT_CAPS.get((ref.provider, ref.model))
        if strict_output and cap and cap < max_tokens:
            attempts.append({"model": ref.id, "status": "skipped", "error": "output cap too low"})
            continue
        cool = _cooling(ref)
        if cool > 0:
            attempts.append({"model": ref.id, "status": "cooldown", "error": f"{cool:.0f}s left"})
            soonest_retry = cool if soonest_retry is None else min(soonest_retry, cool)
            continue
        if time.monotonic() > deadline:
            attempts.append({"model": ref.id, "status": "skipped", "error": "deadline"})
            break

        msgs, mt = _prepare_messages(ref, messages, max_tokens)
        remaining = max(5.0, deadline - time.monotonic())
        for attempt in (1, 2):
            t0 = time.monotonic()
            try:
                text = _PROVIDERS[ref.provider](ref, msgs, mt, temperature, json_mode, min(timeout, remaining))
                if not text or not text.strip():
                    raise _Retryable(None, "empty completion")
                latency = time.monotonic() - t0
                attempts.append({"model": ref.id, "status": "ok", "latency_s": round(latency, 2)})
                logger.info("[LLM] task=%s model=%s ok in %.1fs (attempts=%d)", task, ref.id, latency, len(attempts))
                _record_usage(task, ref.id)
                return LLMResult(text=text, provider=ref.provider, model=ref.model, latency_s=latency, attempts=attempts)
            except _Retryable as e:
                status = e.status
                msg = str(e)
                logger.warning("[LLM] task=%s model=%s failed: status=%s %s", task, ref.id, status, msg[:160])
                if status == 429:
                    wait = e.retry_after if e.retry_after is not None else DEFAULT_COOLDOWN_S
                    # Short waits are worth one in-place retry; longer ones cool the model down.
                    if attempt == 1 and wait <= 2.0 and time.monotonic() + wait < deadline:
                        time.sleep(wait + 0.2)
                        continue
                    _set_cooldown(ref, wait if e.retry_after is not None else DEFAULT_COOLDOWN_S)
                    soonest_retry = wait if soonest_retry is None else min(soonest_retry, wait)
                elif status in (401, 403):
                    _set_cooldown(ref, 300.0)
                elif status is not None and status >= 500:
                    if attempt == 1 and time.monotonic() + 0.6 < deadline:
                        time.sleep(0.6)
                        continue
                    _set_cooldown(ref, 10.0)
                elif status == 400 or status == 404:
                    _set_cooldown(ref, 60.0)
                attempts.append({"model": ref.id, "status": status or "error", "error": msg[:120]})
                break
            except (httpx.TimeoutException, httpx.TransportError) as e:
                logger.warning("[LLM] task=%s model=%s transport error: %s", task, ref.id, type(e).__name__)
                if attempt == 1 and time.monotonic() + 0.6 < deadline:
                    time.sleep(0.6)
                    continue
                _set_cooldown(ref, 10.0)
                attempts.append({"model": ref.id, "status": "timeout", "error": type(e).__name__})
                break

    retry = int(soonest_retry) + 1 if soonest_retry else None
    raise LLMUnavailable(
        "The AI service is busy or unavailable right now. Please try again shortly.",
        retry_after=retry,
        attempts=attempts,
    )


def complete_vision(
    prompt: str,
    image_bytes: bytes,
    mime_type: str = "image/png",
    *,
    max_tokens: int = 4096,
    temperature: float = 0.0,
    models: Optional[List[str]] = None,
    timeout: float = 90.0,
    deadline_s: float = 150.0,
) -> LLMResult:
    """Image + prompt -> text through the vision model chain (``LLM_VISION_MODELS``), with the
    same cooldown / fallback behaviour and usage accounting as :func:`complete` (task ``vision``)."""
    import base64

    spec = ",".join(models) if models else (os.environ.get("LLM_VISION_MODELS") or DEFAULT_VISION_MODELS)
    refs = [r for r in parse_model_list(spec) if r.provider == "gemini"]
    if not refs:
        raise LLMNotConfigured("No vision model configured")
    usable = [r for r in refs if _key(r.provider)]
    if not usable:
        raise LLMNotConfigured("No API key configured for the AI provider(s): gemini")

    b64 = base64.b64encode(image_bytes).decode("ascii")
    payload_base = {
        "contents": [{"role": "user", "parts": [{"text": prompt}, {"inlineData": {"mimeType": mime_type, "data": b64}}]}],
    }
    start = time.monotonic()
    deadline = start + deadline_s
    attempts: List[dict] = []
    soonest_retry: Optional[float] = None

    for ref in usable:
        cool = _cooling(ref)
        if cool > 0:
            attempts.append({"model": ref.id, "status": "cooldown", "error": f"{cool:.0f}s left"})
            soonest_retry = cool if soonest_retry is None else min(soonest_retry, cool)
            continue
        if time.monotonic() > deadline:
            attempts.append({"model": ref.id, "status": "skipped", "error": "deadline"})
            break
        # Thinking tokens count against maxOutputTokens, so leave headroom.
        payload = {
            **payload_base,
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens + 1500},
        }
        headers = {"x-goog-api-key": _key("gemini") or "", "Content-Type": "application/json"}
        remaining = max(5.0, deadline - time.monotonic())
        for attempt in (1, 2):
            t0 = time.monotonic()
            try:
                resp = httpx.post(GEMINI_URL.format(model=ref.model), json=payload, headers=headers, timeout=min(timeout, remaining))
                if resp.status_code != 200:
                    raise _Retryable(resp.status_code, _err_summary(resp), _retry_after(resp))
                data = resp.json()
                block = (data.get("promptFeedback") or {}).get("blockReason")
                if block:
                    raise _Retryable(None, f"prompt blocked ({block})")
                cands = data.get("candidates") or []
                parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                if not text.strip():
                    raise _Retryable(None, "empty completion")
                latency = time.monotonic() - t0
                attempts.append({"model": ref.id, "status": "ok", "latency_s": round(latency, 2)})
                logger.info("[LLM] task=vision model=%s ok in %.1fs", ref.id, latency)
                _record_usage("vision", ref.id)
                return LLMResult(text=text, provider=ref.provider, model=ref.model, latency_s=latency, attempts=attempts)
            except _Retryable as e:
                logger.warning("[LLM] task=vision model=%s failed: status=%s %s", ref.id, e.status, str(e)[:160])
                if e.status == 429:
                    wait = e.retry_after if e.retry_after is not None else DEFAULT_COOLDOWN_S
                    _set_cooldown(ref, wait)
                    soonest_retry = wait if soonest_retry is None else min(soonest_retry, wait)
                elif e.status in (401, 403):
                    _set_cooldown(ref, 300.0)
                elif e.status is not None and e.status >= 500:
                    if attempt == 1 and time.monotonic() + 0.6 < deadline:
                        time.sleep(0.6)
                        continue
                    _set_cooldown(ref, 10.0)
                elif e.status in (400, 404):
                    _set_cooldown(ref, 60.0)
                attempts.append({"model": ref.id, "status": e.status or "error", "error": str(e)[:120]})
                break
            except (httpx.TimeoutException, httpx.TransportError) as e:
                logger.warning("[LLM] task=vision model=%s transport error: %s", ref.id, type(e).__name__)
                if attempt == 1 and time.monotonic() + 0.6 < deadline:
                    time.sleep(0.6)
                    continue
                _set_cooldown(ref, 10.0)
                attempts.append({"model": ref.id, "status": "timeout", "error": type(e).__name__})
                break

    retry = int(soonest_retry) + 1 if soonest_retry else None
    raise LLMUnavailable(
        "The AI service is busy or unavailable right now. Please try again shortly.",
        retry_after=retry,
        attempts=attempts,
    )


# ── JSON helpers ──────────────────────────────────────────────────────────────

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)


def extract_json(text: str) -> Any:
    """Parse JSON from model output that may have fences or surrounding prose."""
    if text is None:
        raise ValueError("empty output")
    s = text.strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    m = _FENCE_RE.search(s)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except Exception:
            s = m.group(1).strip()
    for open_c, close_c in (("{", "}"), ("[", "]")):
        i, j = s.find(open_c), s.rfind(close_c)
        if i != -1 and j > i:
            try:
                return json.loads(s[i : j + 1])
            except Exception:
                continue
    raise ValueError("no valid JSON found in model output")


def complete_json(task: str, messages: List[dict], **kwargs) -> Any:
    """Like :func:`complete` but returns parsed JSON; re-asks once on a parse failure."""
    kwargs["json_mode"] = True
    result = complete(task, messages, **kwargs)
    try:
        return extract_json(result.text)
    except ValueError:
        logger.warning("[LLM] %s returned unparsable JSON, retrying once", result.model_id)
        retry_msgs = list(messages) + [
            {"role": "assistant", "content": result.text[:2000]},
            {"role": "user", "content": "That was not valid JSON. Reply again with ONLY the JSON, no commentary."},
        ]
        result = complete(task, retry_msgs, **kwargs)
        try:
            return extract_json(result.text)
        except ValueError as e:
            raise LLMUnavailable("The AI returned an unreadable answer. Please try again.") from e


def to_http_exception(exc: Exception) -> HTTPException:
    """Map an LLM layer error to a clean HTTP error (never a stack trace)."""
    if isinstance(exc, LLMNotConfigured):
        return HTTPException(status_code=503, detail="AI features are not configured on this server.")
    if isinstance(exc, LLMUnavailable):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return HTTPException(
            status_code=503,
            detail="The AI service is busy right now. Please try again in a moment.",
            headers=headers,
        )
    return HTTPException(status_code=500, detail="AI request failed.")
