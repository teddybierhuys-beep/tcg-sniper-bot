import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api import (
    acquisition, auth, demo, health, intel, inventory, market, overview, products, purchases, releases, scanner, settings, sets, shops,
)
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.core.rate_limit import limiter
from app.database.session import SessionLocal
from app.services.bootstrap import ensure_builtin_data
from app.services.scheduler import start_scheduler, stop_scheduler

log = logging.getLogger("pokemon_sniper")


@asynccontextmanager
async def lifespan(_: FastAPI):
    cfg = get_settings()
    setup_logging(cfg.log_level)
    if cfg.secret_key == "change-me":
        log.warning("SECRET_KEY is still the default value. Set it in backend/.env before going live.")
    with SessionLocal() as db:
        ensure_builtin_data(db)
    if cfg.scheduler_enabled:
        start_scheduler()
    log.info("Pokémon Sniper API started")
    yield
    stop_scheduler()


def create_app() -> FastAPI:
    cfg = get_settings()
    app = FastAPI(title=cfg.app_name, lifespan=lifespan)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(
        CORSMiddleware, allow_origins=[cfg.frontend_origin], allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type"],
    )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal error. Check the server log."})

    for module in (health, auth, settings, overview, demo, sets, products, shops, releases, scanner, market,
                   purchases, acquisition, inventory, intel):
        app.include_router(module.router)
    return app


app = create_app()
