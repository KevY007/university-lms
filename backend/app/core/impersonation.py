"""ASGI middleware for platform-admin "enter institution" sessions.

Every request authenticated with an impersonation token (claim ``impersonator_id``) is tagged
with the real platform admin's id in a ContextVar, so ``log_audit`` stamps ``impersonated_by``
on audit rows, and every write (non-GET) additionally gets an explicit PLATFORM_ACTION audit row
in the institution's log. The token itself is validated again by the auth dependencies; this
middleware only reads the claims to attribute the action.
"""
from __future__ import annotations

import logging
from typing import Optional

from jose import JWTError, jwt
from starlette.concurrency import run_in_threadpool

from app.core.tenancy import IMPERSONATOR_ID
from app.utils.env import ALGORITHM, SECRET_KEY

logger = logging.getLogger(__name__)

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _claims(scope) -> Optional[dict]:
    for name, value in scope.get("headers", []):
        if name == b"authorization":
            parts = value.decode("latin-1").split(" ", 1)
            if len(parts) == 2 and parts[0].lower() == "bearer":
                try:
                    payload = jwt.decode(parts[1], SECRET_KEY, algorithms=[ALGORITHM])
                except JWTError:
                    return None
                return payload if payload.get("impersonator_id") is not None else None
    return None


class ImpersonationAuditMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        claims = _claims(scope)
        if claims is None:
            return await self.app(scope, receive, send)

        token = IMPERSONATOR_ID.set(int(claims["impersonator_id"]))
        status_holder = {"status": None}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            method = scope.get("method", "GET")
            path = scope.get("path", "")
            try:
                if method not in SAFE_METHODS:
                    from app.utils.audit import log_audit

                    await run_in_threadpool(
                        lambda: log_audit(
                            user_id=claims.get("id"),
                            user_email=claims.get("email"),
                            user_role="Admin",
                            action="PLATFORM_ACTION",
                            resource_type="REQUEST",
                            resource_name=f"{method} {path}",
                            institution_id=claims.get("institution_id"),
                            details={
                                "method": method,
                                "path": path,
                                "status": status_holder["status"],
                                "platform_admin_id": int(claims["impersonator_id"]),
                            },
                        )
                    )
            except Exception as exc:  # accounting must never break the response
                logger.warning("[Impersonation] audit failed: %s", exc)
            finally:
                IMPERSONATOR_ID.reset(token)
