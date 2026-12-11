"""Per-institution AI controls: platform switch, institution admin switch, daily quota,
plus the per-user rate limit and usage attribution for the LLM layer."""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core import llm
from app.core.throttle import enforce_ai_limit
from app.core.tenancy import unscoped
from app.models.institution import Institution


def enforce_ai_access(db: Session, user, bucket: str) -> None:
    """Gate an AI request: rate limit, institution switches, daily quota. On success the LLM
    layer is told which institution/user to attribute the call(s) to."""
    enforce_ai_limit(user.id, bucket)

    institution_id = getattr(user, "institution_id", None)
    if institution_id is None:
        raise HTTPException(status_code=403, detail="AI features are only available inside an institution.")

    with unscoped(db):
        inst = db.query(Institution).filter(Institution.id == institution_id).first()
    if inst is None or not inst.ai_enabled:
        raise HTTPException(
            status_code=403, detail="AI features are not enabled for this institution. Contact the platform administrator."
        )
    if not inst.ai_admin_enabled:
        raise HTTPException(
            status_code=403, detail="AI features are turned off for your institution. An administrator can enable them in Settings."
        )
    if inst.ai_daily_quota is not None:
        from app.api.functions.institution import ai_calls_since, utc_day_start

        used = ai_calls_since(db, inst.id, utc_day_start())
        if used >= inst.ai_daily_quota:
            raise HTTPException(
                status_code=429,
                detail=f"Your institution has used its daily AI allowance ({inst.ai_daily_quota} calls). It resets at 00:00 UTC.",
                headers={"Retry-After": "3600"},
            )
    llm.set_usage_context(inst.id, user.id)


def ai_block_reason(db: Session, institution_id: Optional[int]) -> Optional[str]:
    """Why AI calls are currently not allowed for an institution (None = allowed).

    Non-raising twin of :func:`enforce_ai_access` for background jobs (no per-user throttle).
    On success the LLM layer is told which institution to attribute the call(s) to; ``user_id``
    attribution is added by the caller via ``llm.set_usage_context`` when it knows the user.
    """
    if institution_id is None:
        return "AI features are only available inside an institution."
    with unscoped(db):
        inst = db.query(Institution).filter(Institution.id == institution_id).first()
    if inst is None or not inst.ai_enabled:
        return "AI features are not enabled for this institution."
    if not inst.ai_admin_enabled:
        return "AI features are turned off for this institution."
    if inst.ai_daily_quota is not None:
        from app.api.functions.institution import ai_calls_since, utc_day_start

        if ai_calls_since(db, inst.id, utc_day_start()) >= inst.ai_daily_quota:
            return f"The institution's daily AI allowance ({inst.ai_daily_quota} calls) is used up."
    return None
