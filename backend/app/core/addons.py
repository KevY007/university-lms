"""Per-institution add-ons (entitlements the platform administrator switches on).

An add-on is a capability that is OFF unless the platform administrator enables it for a given
institution (``institutions.addons`` holds the enabled keys). Institution admins and members can
read their institution's add-ons but cannot change them. New add-ons are registered in
``ADDONS`` and then gated with :func:`require_addon` (routers) or :func:`ensure_addon` (code that
already has a session).
"""
from __future__ import annotations

from typing import Callable, Dict, Iterable, List, Optional

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

HANDWRITING_VERIFICATION = "handwriting_verification"

ADDONS: Dict[str, Dict[str, str]] = {
    HANDWRITING_VERIFICATION: {
        "label": "Handwriting verification",
        "description": (
            "Students enrol handwriting samples and handwritten submissions are checked against "
            "them, with OCR, a writer-authenticity score and a teacher review queue."
        ),
    },
}

_DISABLED_MESSAGES: Dict[str, str] = {
    HANDWRITING_VERIFICATION: (
        "Handwriting verification isn't enabled for your institution. Ask the platform administrator."
    ),
}


def disabled_message(key: str) -> str:
    return _DISABLED_MESSAGES.get(key, "This add-on isn't enabled for your institution. Ask the platform administrator.")


def known_keys() -> List[str]:
    return list(ADDONS)


def normalize_addons(values: Optional[Iterable[str]]) -> List[str]:
    """Validate a list of add-on keys: unknown key -> ValueError; de-duplicated, registry order."""
    if values is None:
        return []
    seen = set()
    for raw in values:
        key = str(raw).strip()
        if key not in ADDONS:
            raise ValueError(f"Unknown add-on '{key}'. Known add-ons: {', '.join(ADDONS)}.")
        seen.add(key)
    return [k for k in ADDONS if k in seen]


def institution_addons(inst) -> List[str]:
    raw = getattr(inst, "addons", None) or []
    return [k for k in ADDONS if k in raw]


def institution_has_addon(inst, key: str) -> bool:
    return inst is not None and key in (getattr(inst, "addons", None) or [])


def _load_institution(db: Session, institution_id: Optional[int]):
    from app.core.tenancy import unscoped
    from app.models.institution import Institution

    if institution_id is None:
        return None
    with unscoped(db):
        return db.query(Institution).filter(Institution.id == institution_id).first()


def ensure_addon(db: Session, institution_id: Optional[int], key: str) -> None:
    """Raise 403 unless ``institution_id`` has the add-on."""
    if not institution_has_addon(_load_institution(db, institution_id), key):
        raise HTTPException(status_code=403, detail=disabled_message(key))


def addon_enabled(db: Session, institution_id: Optional[int], key: str) -> bool:
    return institution_has_addon(_load_institution(db, institution_id), key)


def require_addon(key: str) -> Callable:
    """FastAPI dependency factory: every route under it needs the add-on enabled for the caller's
    institution (403 with a clear message otherwise)."""
    from app.api.functions import auth as auth_functions
    from app.core.dependencies import get_db

    async def _dependency(
        db: Session = Depends(get_db),
        current_user=Depends(auth_functions.get_current_user),
    ) -> None:
        ensure_addon(db, getattr(current_user, "institution_id", None), key)

    return _dependency
