# fastapi 
from fastapi import FastAPI
from fastapi.middleware import Middleware
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from typing import List
import os

# sqlalchemy
from sqladmin import Admin, ModelView

# import 
from app.core.database import engine
from app.models.admin import UserAdmin
from app.api.routers.main_router import router
from app.core.settings import config
from app.utils.env import SECRET_KEY
from app.core.impersonation import ImpersonationAuditMiddleware

def init_routers(app_: FastAPI) -> None:
    app_.include_router(router)
    # SQLAdmin has no authentication of its own and shows every institution's rows, so it is
    # only mounted in development.
    if config.ENVIRONMENT == "development":
        admin = Admin(app_, engine)
        admin.add_view(UserAdmin)

# CORS origins - when allow_credentials=True, we cannot use "*"
# We need to specify actual origins. For development, we allow common localhost ports
# and can be extended via environment variable

# Get allowed origins from environment or use defaults
ALLOWED_ORIGINS_ENV = os.getenv("ALLOWED_ORIGINS", "")
if ALLOWED_ORIGINS_ENV:
    # Parse comma-separated origins from environment
    origins = [origin.strip() for origin in ALLOWED_ORIGINS_ENV.split(",") if origin.strip()]
    print(f"Using allowed origins from environment: {origins}")
else:
    # Default origins for development
    origins = [
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:8080",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "http://127.0.0.1:8080",
        # Add common local network IPs (you may need to adjust these)
        # "http://192.168.1.100:3000",  # Example: replace with your actual IP
    ]

def make_middleware() -> List[Middleware]:
    middleware = [
        Middleware(ImpersonationAuditMiddleware),
        Middleware(
            SessionMiddleware,
            secret_key=SECRET_KEY
        ),
        Middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
            allow_headers=["*"],
            expose_headers=["*"],
            max_age=3600,  # Cache preflight requests for 1 hour
        ),
        # Middleware(SQLAlchemyMiddleware),
    ]
    return middleware


# def init_cache() -> None:
#     Cache.init(backend=RedisBackend(), key_maker=CustomKeyMaker())

# def init_listeners(app_: FastAPI) -> None:
#     @app_.exception_handler(CustomException)
#     async def custom_exception_handler(request: Request, exc: CustomException):
#         return JSONResponse(
#             status_code=exc.code,
#             content={"error_code": exc.error_code, "message": exc.message},
#         )
