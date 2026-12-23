import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy.exc import DataError, IntegrityError

from app.api import (
    acquisition, admin, auth, billing, demo, health, intel, inventory, market, overview, products, purchases, releases, scanner, settings,
    sets, shops, simple, team, whatnot, platforms, legal, feedback, waitlist, search, follow,
)
from app.core.config import get_settings, production_problems
from app.core.form_errors import explain
from app.core.middleware import BodyLimitMiddleware, SecurityMiddleware
from app.core.logging import setup_logging
from app.core.rate_limit import limiter
from app.database.session import SessionLocal
from app.services.bootstrap import ensure_builtin_data
from app.services.known_shops import translate_starter_notes
from app.services.scheduler import start_scheduler, stop_scheduler

log = logging.getLogger("pokemon_sniper")


@asynccontextmanager
async def lifespan(_: FastAPI):
    cfg = get_settings()
    setup_logging(cfg.log_level)
    if cfg.secret_key == "change-me":
        log.warning("SECRET_KEY is still the default value. Set it in backend/.env before going live.")
    if cfg.environment.lower() != "production" and cfg.cookie_secure is False:
        log.info("Development mode (ENVIRONMENT=development). Use ENVIRONMENT=production when deploying.")
    with SessionLocal() as db:
        ensure_builtin_data(db)
        translate_starter_notes(db)
    if cfg.scheduler_enabled:
        start_scheduler()
    log.info("LootTracker API started")
    yield
    stop_scheduler()


def too_many(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return JSONResponse(status_code=429, content={"detail": "Dat waren even te veel pogingen. Wacht een paar minuten en probeer het opnieuw."})


def create_app() -> FastAPI:
    cfg = get_settings()
    production = cfg.environment.lower() == "production"
    if production and (problems := production_problems(cfg)):
        raise RuntimeError("Refusing to start in production: " + "; ".join(problems))
    # No interactive API docs in production: less to attack, nothing to discover.
    app = FastAPI(title=cfg.app_name, lifespan=lifespan, docs_url=None if production else "/docs",
                  redoc_url=None, openapi_url=None if production else "/openapi.json")
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, too_many)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(SecurityMiddleware, allowed_origins=cfg.allowed_origins, hsts=production)
    app.add_middleware(
        CORSMiddleware, allow_origins=cfg.allowed_origins, allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type"],
    )
    app.add_middleware(BodyLimitMiddleware)   # added last = runs first

    @app.exception_handler(RequestValidationError)
    async def wrong_input(request: Request, exc: RequestValidationError):
        """Says in Dutch which field is wrong, instead of the library's English text. What was typed
        is left out of the answer (it can be a password)."""
        return JSONResponse(status_code=422, content={"detail": explain(exc.errors())})

    @app.exception_handler(DataError)
    @app.exception_handler(OverflowError)
    async def impossible_value(request: Request, exc: Exception):
        """A number, date or text the database can't store (too large, too long, a NUL character)."""
        log.info("Refused a value on %s %s: %s", request.method, request.url.path, type(exc).__name__)
        return JSONResponse(status_code=422, content={"detail": "Een van de ingevulde waarden kan niet (te groot, te lang of een vreemd teken)."})

    @app.exception_handler(IntegrityError)
    async def conflicting_value(request: Request, exc: Exception):
        """Two people did the same thing at the same moment, or something else still uses this row."""
        log.warning("Conflict on %s %s: %s", request.method, request.url.path, type(getattr(exc, "orig", exc)).__name__)
        return JSONResponse(status_code=409, content={"detail": "Dit bestaat al of wordt nog ergens gebruikt. Vernieuw de pagina en probeer het opnieuw."})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Er ging iets mis aan onze kant. Probeer het zo nog eens."})

    for module in (health, auth, settings, overview, demo, sets, products, shops, releases, scanner, market,
                   purchases, acquisition, inventory, intel, team, simple, whatnot, platforms, billing, admin, legal, feedback, waitlist, search, follow):
        app.include_router(module.router)
    return app


app = create_app()
