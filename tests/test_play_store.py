"""What Google Play needs from the site: Digital Asset Links and a public account deletion page."""

from fastapi.testclient import TestClient

from app.main import app
from app.services.texts import LANGS

FP1 = ":".join(["AB"] * 32)
FP2 = ":".join(["0f"] * 32)  # lower case is accepted and served upper case


def test_assetlinks_is_empty_until_the_app_is_configured(monkeypatch):
    monkeypatch.delenv("ANDROID_PACKAGE", raising=False)
    monkeypatch.delenv("ANDROID_CERT_SHA256", raising=False)
    r = TestClient(app).get("/.well-known/assetlinks.json")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert r.json() == []


def test_assetlinks_lists_the_package_and_fingerprints(monkeypatch):
    monkeypatch.setenv("ANDROID_PACKAGE", "com.onrender.moi_dengi.twa")
    monkeypatch.setenv("ANDROID_CERT_SHA256", f"{FP1}, {FP2}")
    [link] = TestClient(app).get("/.well-known/assetlinks.json").json()
    assert link["relation"] == ["delegate_permission/common.handle_all_urls"]
    assert link["target"] == {
        "namespace": "android_app",
        "package_name": "com.onrender.moi_dengi.twa",
        "sha256_cert_fingerprints": [FP1, FP2.upper()],
    }


def test_assetlinks_skips_a_mistyped_fingerprint(monkeypatch):
    monkeypatch.setenv("ANDROID_PACKAGE", "com.onrender.moi_dengi.twa")
    monkeypatch.setenv("ANDROID_CERT_SHA256", "not-a-fingerprint," + FP1[:-3])
    assert TestClient(app).get("/.well-known/assetlinks.json").json() == []


def test_delete_account_page_exists_in_every_language():
    c = TestClient(app)
    for lang in LANGS:
        r = c.get(f"/delete-account?lang={lang}")
        assert r.status_code == 200, lang
        assert f'<html lang="{lang}"' in r.text
        assert "<script>" not in r.text  # strict CSP: no inline scripts
        assert "/auth/me" not in r.text  # it explains, it does not delete by itself


def test_delete_account_page_follows_the_browser_language():
    c = TestClient(app)
    assert '<html lang="fr"' in c.get("/delete-account", headers={"Accept-Language": "fr-FR,fr;q=0.9"}).text
    assert '<html lang="en"' in c.get("/delete-account", headers={"Accept-Language": "ja"}).text


def test_static_images_and_fonts_have_real_content_types():
    c = TestClient(app)
    r = c.get("/static/screenshots/home.webp")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    font = c.get("/static/fonts/ibm-plex-sans-latin-wght-normal.woff2")
    assert font.headers["content-type"] == "font/woff2"


def test_manifest_screenshots_exist():
    import json

    c = TestClient(app)
    manifest = json.loads(c.get("/manifest.webmanifest").text)
    assert manifest["id"] == "/"
    for shot in manifest["screenshots"]:
        assert c.get(shot["src"]).status_code == 200, shot["src"]


def test_site_files_are_revalidated_and_api_is_left_alone():
    c = TestClient(app)
    for path in ("/", "/static/css/app.css", "/static/js/core.js", "/static/fonts/plex.css", "/sw.js", "/privacy"):
        assert c.get(path).headers.get("cache-control") == "no-cache", path
    assert c.get("/health").headers["cache-control"] == "no-store"  # data never lands in a cache
