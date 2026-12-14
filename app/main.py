import base64
import hashlib
import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import alerts, i18n
from .database import SessionLocal, engine
from .db_setup import upgrade_database
from .routers import accounts, auth, budgets, categories, data_io, goals, hooks, push, recurring, stats, transactions

log = logging.getLogger("uvicorn.error")
alerts.init_sentry()  # no-op unless SENTRY_DSN is set
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    upgrade_database(engine)  # Alembic: create or update tables, existing data is kept
    with SessionLocal() as db:
        accounts.backfill(db)  # every user gets an account; old operations go to «Основной»
        recurring.apply_recurring(db)  # catch up on payments that came due while the server was off
    yield


app = FastAPI(
    title="Expense Tracker API",
    description=(
        "Доходы, расходы, счета в разных валютах, переводы, бюджеты, цели накоплений, "
        "регулярные платежи, статистика и приём оплат из Apple Pay.\n\n"
        "Чтобы пробовать эндпоинты здесь: вызовите **POST /auth/login**, скопируйте "
        "`access_token` и вставьте его в кнопку **Authorize** справа вверху."
    ),
    version="3.0.0",
    lifespan=lifespan,
)

def _inline_script_hashes() -> str:
    """CSP hashes of the <script> blocks inside our own pages: only these may run."""
    hashes = set()
    for page in STATIC_DIR.glob("*.html"):
        for body in re.findall(rb"<script>(.*?)</script>", page.read_bytes(), re.S):
            hashes.add("'sha256-" + base64.b64encode(hashlib.sha256(body).digest()).decode() + "'")
    return " ".join(sorted(hashes))


CSP = (
    "default-src 'self'; "
    f"script-src 'self' {_inline_script_hashes()}; "
    "style-src 'self' 'unsafe-inline'; "   # style="" attributes are everywhere; styles can't run code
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
    alerts.notify(type(exc).__name__, f"{request.method} {request.url.path}")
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
app.include_router(data_io.router)
app.include_router(accounts.router)
app.include_router(goals.router)
app.include_router(hooks.router)
app.include_router(push.router)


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
    """Сайт в рамке iPhone рядом с компьютерной версией — для проверки дизайна."""
    return FileResponse(STATIC_DIR / "phone.html")


@app.get("/privacy", include_in_schema=False)
def privacy(request: Request, lang: str | None = None):
    """Политика конфиденциальности (GDPR) на языке интерфейса: ?lang=en, иначе по языку браузера."""
    if lang not in i18n.LANGS:
        lang = _browser_lang(request.headers.get("accept-language", ""))
    return FileResponse(STATIC_DIR / "privacy" / f"{lang}.html")


def _browser_lang(header: str) -> str:
    """The first of the browser's preferred languages that we have; English otherwise."""
    for part in header.split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in i18n.LANGS:
            return code
    return "en"


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Served from the root so it may control the whole site.
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")
