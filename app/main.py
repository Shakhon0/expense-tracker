"""The application entry point: creates the FastAPI app, connects the routers,
adds security headers and compression, serves the web app and runs startup tasks."""

import json
import logging
import mimetypes
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.bodylimit import BodyLimit
from app.core.database import SessionLocal, engine
from app.core.db_upgrade import upgrade_database
from app.routers import (
    accounts,
    assistant,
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
from app.services import demo, money, monitoring, texts

# Slim Docker images lack a full MIME table: without this, .webp and .woff2 are served as
# application/octet-stream, browsers download them and app stores reject the screenshots.
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("font/woff2", ".woff2")

log = logging.getLogger("uvicorn.error")
monitoring.init_sentry()  # no-op unless SENTRY_DSN is set
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    upgrade_database(engine)  # Alembic: create or update tables, existing data is kept
    with SessionLocal() as db:
        demo.remove_expired(db)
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
    docs_url=None,  # our own page below
    redoc_url=None,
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
# The API page also loads Swagger from a CDN: a fixed version, and the browser checks its hash
# (integrity), because a script on this site could read the visitor's login key.
SWAGGER = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.36.0"
DOCS_CSP = CSP.replace("script-src 'self'", f"script-src 'self' {SWAGGER}/").replace(
    "style-src 'self'", f"style-src 'self' {SWAGGER}/"
)


# Text files (page, translations, API JSON) travel compressed: a 60 KB dictionary becomes ~12 KB.
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(BodyLimit)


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
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=()")
    if response.headers.get("content-type", "").startswith("text/html"):
        response.headers.setdefault("Content-Security-Policy", DOCS_CSP if request.url.path == "/docs" else CSP)
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if _is_site_file(request.url.path, response.headers.get("content-type", "")):
        # Revalidate on every use (a cheap 304 when unchanged). Without this, browsers guess a lifetime
        # and keep showing the old styles and scripts for a while after a release.
        response.headers.setdefault("Cache-Control", "no-cache")
    else:
        response.headers.setdefault("Cache-Control", "no-store")  # personal data stays out of every cache
    return response


def _is_site_file(path: str, content_type: str) -> bool:
    """Pages, styles, scripts, fonts and images of the web app; not API data."""
    return (
        path.startswith("/static/")
        or path in ("/sw.js", "/manifest.webmanifest")
        or content_type.startswith("text/html")
    )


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
app.include_router(assistant.router)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


# ---------- Web app (PWA) ----------
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/docs", include_in_schema=False)
def api_docs():
    """Swagger UI: the interactive description of the API."""
    return HTMLResponse(
        f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{app.title}</title>
<link rel="icon" href="/static/icons/icon-192.png">
<link rel="stylesheet" href="{SWAGGER}/swagger-ui.css" crossorigin="anonymous"
  integrity="sha384-z/AtSaOHGn5MJ5auAHXUypohywlIWLBZo1jeGmhdpVIbCnFhxAH92cwdV41oyINc">
</head>
<body>
<div id="swagger-ui"></div>
<script src="{SWAGGER}/swagger-ui-bundle.js" crossorigin="anonymous"
  integrity="sha384-fUpRgC19yPykTqzdrUbdAg8NTiu16NEKf9U12J+IJWCg8/1mEI8f2+PEIz60Wyd+"></script>
<script src="/static/js/docs.js"></script>
</body>
</html>"""
    )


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


@app.get("/delete-account", include_in_schema=False)
def delete_account_page(request: Request, lang: str | None = None):
    """How to delete the account and its data, reachable without the app (required by Google Play)."""
    if lang not in texts.LANGS:
        lang = _browser_lang(request.headers.get("accept-language", ""))
    return FileResponse(STATIC_DIR / "delete-account" / f"{lang}.html")


# ---------- Android app (Google Play, Trusted Web Activity) ----------
_FINGERPRINT = re.compile(r"^([0-9A-F]{2}:){31}[0-9A-F]{2}$")


def android_fingerprints() -> list[str]:
    """SHA-256 fingerprints of the Android signing certificates, from ANDROID_CERT_SHA256 (comma-separated).
    Play Console → Test and release → App integrity shows them; a bad value is skipped, not served."""
    found = []
    for raw in os.getenv("ANDROID_CERT_SHA256", "").split(","):
        value = raw.strip().upper()
        if not value:
            continue
        if _FINGERPRINT.match(value):
            found.append(value)
        else:
            log.warning("ANDROID_CERT_SHA256: skipped a value that is not a SHA-256 fingerprint")
    return found


@app.get("/.well-known/assetlinks.json", include_in_schema=False)
def assetlinks():
    """Digital Asset Links: proves the Android app and this site have one owner, so the app
    opens the site full screen without a browser bar. Empty list until the app is configured."""
    package = os.getenv("ANDROID_PACKAGE", "").strip()
    fingerprints = android_fingerprints()
    if not (package and fingerprints):
        return JSONResponse([])
    return JSONResponse(
        [
            {
                "relation": ["delegate_permission/common.handle_all_urls"],
                "target": {
                    "namespace": "android_app",
                    "package_name": package,
                    "sha256_cert_fingerprints": fingerprints,
                },
            }
        ]
    )


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest(lang: str = "ru"):
    """The installed app's description. The page asks for it in the interface language, so the name
    under the icon and the icon shortcuts (hold the icon on Android) are in that language too."""
    data = json.loads((STATIC_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
    data["lang"] = texts.pick(lang)
    data["name"] = data["short_name"] = texts.tr(lang, "app_name")
    for item in data["shortcuts"]:
        item["name"] = item["short_name"] = texts.tr(lang, "go_" + item["url"].removeprefix("/?go="))
    return JSONResponse(data, media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Served from the root so it may control the whole site.
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")
