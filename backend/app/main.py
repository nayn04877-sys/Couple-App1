from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api.v1.router import api_router
from app.core.bootstrap import init_database
from app.core.config import get_settings
from app.core.rate_limit import client_ip, limiter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("forgelab")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    logger.info("%s v%s started in %s mode", settings.app_name, settings.app_version, settings.environment)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Consent-based couple and family monitoring backend. "
        "Built by ForgeLab Team - @RED_M00N_LIG4T. "
        "VIP activation is verified server-side only."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if settings.rate_limit_enabled:
        path = request.url.path
        if path not in {"/health", "/docs", "/redoc", "/openapi.json"}:
            try:
                limiter.check(f"global:{client_ip(request)}", settings.rate_limit_per_minute)
            except Exception as exc:  # HTTPException carries the 429 response
                from fastapi import HTTPException

                if isinstance(exc, HTTPException):
                    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
                raise
    started = time.perf_counter()
    response = await call_next(request)
    response.headers["X-Process-Time"] = f"{(time.perf_counter() - started) * 1000:.1f}ms"
    return response


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "Validation failed", "errors": jsonable_encoder(exc.errors())},
    )


@app.exception_handler(IntegrityError)
async def integrity_handler(request: Request, exc: IntegrityError):
    logger.warning("Database integrity error: %s", exc)
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": "Conflicting data"})


@app.get("/health", tags=["system"])
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "version": settings.app_version}


@app.get("/", tags=["system"])
def root() -> dict:
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "api": settings.api_prefix,
        "owner": "ForgeLab Team",
        "developer": "@RED_M00N_LIG4T",
    }


app.include_router(api_router, prefix=settings.api_prefix)
