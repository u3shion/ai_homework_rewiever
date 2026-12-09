from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import close_job_broker
from app.api.errors import (
    conflict_handler,
    not_found_handler,
    permission_denied_handler,
    validation_handler,
)
from app.api.router import api_router
from app.core.config import settings
from app.core.exceptions import (
    ConflictError,
    DomainValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)


@asynccontextmanager
async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
    yield
    await close_job_broker()


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )
    if settings.allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "X-Requested-With"],
        )
    application.add_exception_handler(ResourceNotFoundError, not_found_handler)
    application.add_exception_handler(PermissionDeniedError, permission_denied_handler)
    application.add_exception_handler(ConflictError, conflict_handler)
    application.add_exception_handler(DomainValidationError, validation_handler)
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
