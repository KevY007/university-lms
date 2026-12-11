from fastapi.security import OAuth2PasswordBearer

from app.core import database
from app.core.tenancy import deny_all


# db connection
def get_db():
    """Request-scoped session. It starts fail-closed (tenant tables read as empty); the
    authentication dependencies scope it to the caller's institution, and the few public
    routes that need cross-tenant lookups lift the scope explicitly with ``unscoped()``."""
    db = database.SessionLocal()
    deny_all(db)
    try:
        yield db
    finally:
        db.close()


# authorization
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")
