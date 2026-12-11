# fastapi
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
import logging

from app.core.modules import init_routers, make_middleware
from app.core.settings import config
from app.core.tenancy import TenantContextError
from app.seeders.database_seeder import DatabaseSeeder

# Configure logging to show INFO level messages with immediate output
import sys
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    stream=sys.stdout,  # Use stdout for immediate output
    force=True  # Force reconfiguration if already configured
)

# Ensure immediate console output (no buffering)
sys.stdout.reconfigure(line_buffering=True) if hasattr(sys.stdout, 'reconfigure') else None


def create_app() -> FastAPI:
    app_ = FastAPI(
        title="UniLMS Backend API",
        description="Backend API for UniLMS.",
        version="1.0.0",
        # docs_url=None if config.ENVIRONMENT == "production" else "/docs",
        # redoc_url=None if config.ENVIRONMENT == "production" else "/redoc",
        middleware=make_middleware(),
    )
    init_routers(app_=app_)
    
    # Add exception handlers to ensure CORS headers on errors
    @app_.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        # Keep headers set by the endpoint (Retry-After on 429/503, WWW-Authenticate on 401).
        headers = dict(getattr(exc, "headers", None) or {})
        headers["Access-Control-Allow-Origin"] = request.headers.get("origin", "*")
        headers["Access-Control-Allow-Credentials"] = "true"
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
            headers=headers,
        )
    
    @app_.exception_handler(TenantContextError)
    async def tenant_exception_handler(request: Request, exc: TenantContextError):
        # A request tried to touch another institution's data. To the caller that data does not
        # exist, so answer exactly like a missing row.
        logging.getLogger(__name__).warning("Tenant boundary violation on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content={"detail": "Not found"},
            headers={
                "Access-Control-Allow-Origin": request.headers.get("origin", "*"),
                "Access-Control-Allow-Credentials": "true",
            },
        )

    @app_.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        # Validators that raise ValueError leave the exception object in ``ctx``; it must be turned
        # into text or the 422 itself fails to serialise (and becomes a 500).
        errors = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={"detail": errors},
            headers={
                "Access-Control-Allow-Origin": request.headers.get("origin", "*"),
                "Access-Control-Allow-Credentials": "true",
            }
        )
    
    @app_.exception_handler(Exception)
    async def general_exception_handler(request: Request, exc: Exception):
        logging.getLogger(__name__).error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
        content = {"detail": "Internal server error"}
        if config.ENVIRONMENT == "development":
            content["error"] = str(exc)  # never leak internals in production
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=content,
            headers={
                "Access-Control-Allow-Origin": request.headers.get("origin", "*"),
                "Access-Control-Allow-Credentials": "true",
            }
        )
    
    # init_listeners(app_=app_)
    # init_cache()

    # Run database seeders
    DatabaseSeeder.run()

    return app_


app = create_app()
