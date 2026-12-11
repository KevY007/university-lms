"""Multi-institution ("tenant") isolation.

Design
------
Every tenant-owned table carries an ``institution_id`` column (via ``TenantMixin``).
This module makes that column authoritative:

* **Reads / bulk writes** - a ``do_orm_execute`` hook adds
  ``with_loader_criteria(TenantScoped, institution_id == <tenant>)`` to every ORM
  statement on a scoped session (SELECT, relationship lazy loads, eager joins,
  ORM-enabled UPDATE/DELETE). A forgotten ``.filter(...)`` in a router therefore
  cannot leak another institution's rows.
* **Inserts** - a ``before_flush`` hook stamps ``institution_id`` from the session's
  tenant and refuses to persist an object that belongs to a *different* tenant.
* **Scope state** lives in ``session.info['tenant']``:
    - an ``int``  : scoped to that institution
    - ``DENY``    : request session before authentication; tenant tables read as empty
    - ``ALL``     : explicitly unscoped (login lookups, platform console, trusted jobs)
    - missing     : plain ``SessionLocal()`` (seeders, scripts, tests); behaves as ``ALL``
  Request sessions created by ``get_db`` start as ``DENY`` (fail closed) and become
  scoped inside ``verify_token`` once the caller is authenticated.

Association tables without an ORM class (``quiz_clos`` / ``assignment_clos``) cannot be
auto-scoped; they are only ever reached through a scoped parent (see the CLO router and
the table-coverage test).
"""
from __future__ import annotations

import contextlib
import logging
from contextvars import ContextVar
from typing import Iterator, Optional, Union

from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria

logger = logging.getLogger(__name__)

TENANT_KEY = "tenant"
DEFAULT_TENANT_KEY = "default_tenant"  # test helper: stamp rows created on bare sessions

ALL = "ALL"
DENY = -1  # no institution has id -1, so scoped queries match nothing

Tenant = Union[int, str]


class TenantScoped:
    """Marker base class for every model that has an ``institution_id`` column."""


class TenantContextError(RuntimeError):
    """Raised when a row would be written into the wrong institution."""


# Set by the request middleware when a platform admin acts inside an institution.
IMPERSONATOR_ID: ContextVar[Optional[int]] = ContextVar("impersonator_id", default=None)


# ── scope helpers ─────────────────────────────────────────────────────────────

def get_tenant(db: Session) -> Optional[Tenant]:
    return db.info.get(TENANT_KEY)


def set_tenant(db: Session, tenant: Optional[Tenant]) -> Session:
    if tenant is None:
        db.info.pop(TENANT_KEY, None)
    else:
        db.info[TENANT_KEY] = tenant
    return db


def deny_all(db: Session) -> Session:
    return set_tenant(db, DENY)


@contextlib.contextmanager
def unscoped(db: Session) -> Iterator[Session]:
    """Temporarily lift scoping on ``db`` (trusted code only: login, platform console)."""
    previous = db.info.get(TENANT_KEY)
    db.info[TENANT_KEY] = ALL
    try:
        yield db
    finally:
        if previous is None:
            db.info.pop(TENANT_KEY, None)
        else:
            db.info[TENANT_KEY] = previous


@contextlib.contextmanager
def scoped_to(db: Session, institution_id: int) -> Iterator[Session]:
    previous = db.info.get(TENANT_KEY)
    db.info[TENANT_KEY] = int(institution_id)
    try:
        yield db
    finally:
        if previous is None:
            db.info.pop(TENANT_KEY, None)
        else:
            db.info[TENANT_KEY] = previous


def tenant_session(institution_id: int):
    """A new ``SessionLocal`` scoped to one institution (background jobs)."""
    from app.core import database

    db = database.SessionLocal()
    set_tenant(db, int(institution_id))
    return db


# ── ORM hooks ─────────────────────────────────────────────────────────────────

def _tenant_id(session: Session) -> Optional[int]:
    tenant = session.info.get(TENANT_KEY)
    if isinstance(tenant, int):
        return tenant
    return None


_scoped_classes: Optional[tuple] = None


def scoped_classes() -> tuple:
    """Every mapped class that carries ``institution_id`` (resolved lazily, once)."""
    global _scoped_classes
    if _scoped_classes is None:
        from app.core.database import Base

        _scoped_classes = tuple(
            m.class_ for m in Base.registry.mappers if issubclass(m.class_, TenantScoped)
        )
    return _scoped_classes


@event.listens_for(Session, "do_orm_execute")
def _scope_statement(state) -> None:
    if state.is_column_load:
        return
    tenant_id = _tenant_id(state.session)
    if tenant_id is None:
        return
    state.statement = state.statement.options(
        *[
            with_loader_criteria(
                cls,
                cls.institution_id == tenant_id,
                include_aliases=True,
                propagate_to_loaders=True,
            )
            for cls in scoped_classes()
        ]
    )


@event.listens_for(Session, "before_flush")
def _stamp_and_guard(session: Session, flush_context, instances) -> None:
    tenant_id = _tenant_id(session)
    default = session.info.get(DEFAULT_TENANT_KEY)
    if tenant_id == DENY:
        # An unauthenticated request session must never write tenant data.
        for obj in list(session.new) + list(session.dirty) + list(session.deleted):
            if isinstance(obj, TenantScoped):
                raise TenantContextError(
                    f"Refusing to write {type(obj).__name__} without an authenticated institution scope"
                )
        return
    for obj in list(session.new):
        if not isinstance(obj, TenantScoped):
            continue
        current = getattr(obj, "institution_id", None)
        if current is None:
            if tenant_id is not None:
                obj.institution_id = tenant_id
            elif default is not None:
                obj.institution_id = default
            # otherwise: leave None; NOT NULL columns fail loudly, nullable ones
            # (users of platform admins, platform audit rows) are intentionally NULL.
        elif tenant_id is not None and current != tenant_id:
            raise TenantContextError(
                f"Refusing to create {type(obj).__name__} for institution {current} "
                f"from a session scoped to institution {tenant_id}"
            )
        _check_foreign_keys(session, obj)
    if tenant_id is not None:
        for obj in list(session.dirty) + list(session.deleted):
            if isinstance(obj, TenantScoped):
                current = getattr(obj, "institution_id", None)
                if current is not None and current != tenant_id:
                    raise TenantContextError(
                        f"Refusing to modify {type(obj).__name__} of institution {current} "
                        f"from a session scoped to institution {tenant_id}"
                    )


_fk_cache: dict = {}


def _tenant_fks(table) -> list:
    """(attribute key, parent table) for foreign keys of ``table`` that point at tenant tables."""
    if table.name not in _fk_cache:
        refs = []
        for col in table.c:
            if col.name == "institution_id":
                continue
            for fk in col.foreign_keys:
                parent = fk.column.table
                if "institution_id" in parent.c and fk.column.name == "id":
                    refs.append((col, parent))
        _fk_cache[table.name] = refs
    return _fk_cache[table.name]


def _check_foreign_keys(session: Session, obj: TenantScoped) -> None:
    """New rows may only reference parents that belong to the same institution."""
    from sqlalchemy import inspect as sa_inspect, select

    own = getattr(obj, "institution_id", None)
    if own is None:
        return
    mapper = sa_inspect(type(obj))
    for col, parent in _tenant_fks(mapper.local_table):
        key = mapper.get_property_by_column(col).key
        value = getattr(obj, key, None)
        if value is None:
            continue
        row = session.execute(select(parent.c.institution_id).where(parent.c.id == value)).first()
        if row is None:
            continue  # dangling/pending parent: the database's own FK check applies
        if row[0] is not None and row[0] != own:
            raise TenantContextError(
                f"{type(obj).__name__}.{key}={value} points at another institution's {parent.name} row"
            )


def tenant_tables() -> list[str]:
    """Names of all tables that carry an ``institution_id`` column."""
    from app.core.database import Base

    return sorted(t.name for t in Base.metadata.tables.values() if "institution_id" in t.c)
