"""The application entry point: creates the FastAPI app, connects the routers,
adds security headers and compression, serves the web app and runs startup tasks."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.database import SessionLocal, engine
from app.core.db_upgrade import upgrade_database
from app.routers import (
    accounts,
    auth,
    automation,
    budgets,
    categories,
    goals,
    import_export,
    notifications,
    recurring,
    stats,
    transactions,
)
from app.services import money, monitoring, texts

log = logging.getLogger("uvicorn.error")
monitoring.init_sentry()  # no-op unless SENTRY_DSN is set
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    upgrade_database(engine)  # Alembic: create or update tables, existing data is kept
    with SessionLocal() as db:
        money.backfill(db)  # every user gets an account; old operations go to the main one
        recurring.apply_recurring(db)  # catch up on payments that came due while the server was off
    yield


app = FastAPI(
    title="Expense Tracker API",
    description=(
        "Income and expenses, multi-currency accounts, transfers, budgets, savings goals, "
        "recurring payments, statistics and automatic Apple Pay expenses.\n\n"
        "To try the endpoints here: call **POST /auth/login**, copy the "
        "`access_token` and paste it into **Authorize** at the top right."
    ),
    version="3.0.0",
    lifespan=lifespan,
)


# Only scripts from our own server may run: no inline <script>, no third-party code.
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "  # style="" attributes are everywhere; styles can't run code
    "img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; "
    "manifest-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'self'"
)
NO_CSP = ("/docs", "/redoc")  # Swagger pages load their scripts from a CDN


# Text files (page, translations, API JSON) travel compressed: a 60 KB dictionary becomes ~12 KB.
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.exception_handler(Exception)
async def crash(request: Request, exc: Exception):
    """Any unexpected error: tell the owner, give the visitor a calm message."""
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    monitoring.notify(type(exc).__name__, f"{request.method} {request.url.path}")
    return JSONResponse({"detail": "Что-то пошло не так на сервере. Мы уже знаем и починим."}, status_code=500)


@app.middleware("http")
async def security_headers(request, call_next):
    """Browser protections: no MIME sniffing, no framing by other sites, no referrer leaks."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")  # /phone embeds the app itself
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if response.headers.get("content-type", "").startswith("text/html") and not request.url.path.startswith(NO_CSP):
        response.headers.setdefault("Content-Security-Policy", CSP)
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(transactions.router)
app.include_router(stats.router)
app.include_router(budgets.router)
app.include_router(recurring.router)
app.include_router(import_export.router)
app.include_router(accounts.router)
app.include_router(goals.router)
app.include_router(automation.router)
app.include_router(notifications.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


# ---------- Web app (PWA) ----------
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/phone", include_in_schema=False)
def phone_preview():
    """The site inside an iPhone frame next to the desktop version, for checking the design."""
    return FileResponse(STATIC_DIR / "phone.html")


@app.get("/privacy", include_in_schema=False)
def privacy(request: Request, lang: str | None = None):
    """Privacy policy (GDPR) in the interface language: ?lang=en, otherwise the browser's language."""
    if lang not in texts.LANGS:
        lang = _browser_lang(request.headers.get("accept-language", ""))
    return FileResponse(STATIC_DIR / "privacy" / f"{lang}.html")


def _browser_lang(header: str) -> str:
    """The first of the browser's preferred languages that we have; English otherwise."""
    for part in header.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in texts.LANGS:
            return code
    return "en"


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Served from the root so it may control the whole site.
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")
