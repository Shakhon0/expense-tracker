import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import migrations
from .database import Base, SessionLocal, engine
from .routers import auth, budgets, categories, recurring, stats, transactions

log = logging.getLogger("uvicorn.error")
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)  # creates only missing tables, existing data is kept
    for change in migrations.upgrade(engine):
        log.info("DB upgrade: %s", change)
    with SessionLocal() as db:
        recurring.apply_recurring(db)  # catch up on payments that came due while the server was off
    yield


app = FastAPI(
    title="Expense Tracker API",
    description=(
        "Доходы, расходы, категории, бюджеты, регулярные платежи и статистика.\n\n"
        "Чтобы пробовать эндпоинты здесь: вызовите **POST /auth/login**, скопируйте "
        "`access_token` и вставьте его в кнопку **Authorize** справа вверху."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(transactions.router)
app.include_router(stats.router)
app.include_router(budgets.router)
app.include_router(recurring.router)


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


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC_DIR / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Served from the root so it may control the whole site.
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")
