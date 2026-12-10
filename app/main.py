import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .database import SessionLocal, engine
from .db_setup import upgrade_database
from .routers import accounts, auth, budgets, categories, data_io, goals, hooks, recurring, stats, transactions

log = logging.getLogger("uvicorn.error")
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

@app.middleware("http")
async def security_headers(request, call_next):
    """Browser protections: no MIME sniffing, no framing by other sites, no referrer leaks."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")  # /phone embeds the app itself
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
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
def privacy():
    """Политика конфиденциальности (GDPR)."""
    return FileResponse(STATIC_DIR / "privacy.html")


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Served from the root so it may control the whole site.
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")
