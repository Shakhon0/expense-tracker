"""The quick button: POST /hooks/say (iPhone shortcut), the shortcut file and Android icon shortcuts."""

import json
import plistlib
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.dates import today
from app.main import app
from scripts.build_shortcut import OUT, URL, shortcut
from tests.helpers import make_cat, new_client

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


def say(client, text, **extra):
    """Like the shortcut does it: only the personal key, no login."""
    key = client.post("/api-keys", json={"name": "Быстрая кнопка"}).json()["key"]
    return TestClient(app).post("/hooks/say", json={"text": text, **extra}, headers={"X-Api-Key": key})


def rows(client):
    return client.get("/transactions").json()["items"]


def test_a_phrase_is_recorded_and_read_back(client):
    make_cat(client, "Кафе и рестораны", "expense")
    r = say(client, "Купил кофе в Старбаксе 150 крон")
    assert r.status_code == 200, r.text
    assert r.json()["message"] == "Записано: −150\u00a0Kč · Кафе и рестораны · Кофе в Старбаксе"
    (tx,) = rows(client)
    assert tx["id"] == r.json()["transaction_id"]
    assert (float(tx["amount"]), tx["type"], tx["category"]["name"]) == (150, "expense", "Кафе и рестораны")


def test_income_thousands_and_another_day(client):
    day = today() - timedelta(days=1)
    message = say(client, "вчера зарплата 30 000").json()["message"]
    assert message.startswith("Записано: +30\u00a0000\u00a0Kč") and message.endswith(f"{day:%d.%m.%Y}")
    assert rows(client)[0]["date"] == day.isoformat()


@pytest.mark.parametrize("text", ["купил кофе", "", "   "])
def test_nothing_is_saved_without_an_amount(client, text):
    r = say(client, text)
    assert r.status_code == 200 and r.json()["status"] == "not_understood"
    assert "кофе 79" in r.json()["message"] and rows(client) == []


def test_answers_in_the_users_language():
    c = new_client("en@example.com", lang="en")
    assert say(c, "coffee 79").json()["message"].startswith("Saved: −79")


def test_a_wrong_key_still_gets_a_message_to_show():
    c = TestClient(app)
    for headers in ({}, {"X-Api-Key": "md_wrong"}):
        r = c.post("/hooks/say", json={"text": "кофе 79"}, headers=headers)
        assert r.status_code == 401 and "Ключ не подходит" in r.json()["message"]


def test_an_absurd_amount_is_a_message_not_a_crash(client):
    r = say(client, "кофе 99999999999999")
    assert r.status_code == 422 and r.json()["message"] and rows(client) == []


def test_the_shortcut_file_matches_the_hook():
    assert plistlib.loads(OUT.read_bytes()) == shortcut()  # rebuilt after the last change
    assert URL.endswith("/hooks/say")
    actions = [a["WFWorkflowActionIdentifier"].rsplit(".", 1)[1] for a in shortcut()["WFWorkflowActions"]]
    assert actions == ["gettext", "dictatetext", "downloadurl", "getvalueforkey", "showresult"]
    question = shortcut()["WFWorkflowImportQuestions"][0]
    assert question["ActionIndex"] == 0 and b"md_" not in OUT.read_bytes()  # no key inside


def test_android_icon_shortcuts():
    manifest = json.loads((STATIC / "manifest.webmanifest").read_text(encoding="utf-8"))
    script = (STATIC / "js" / "fast.js").read_text(encoding="utf-8")
    c = TestClient(app)
    for s in manifest["shortcuts"]:
        go = s["url"].removeprefix("/?go=")
        assert f'goTo === "{go}"' in script
        assert c.get(s["url"]).status_code == 200 and c.get(s["icons"][0]["src"]).status_code == 200


def test_icon_shortcuts_are_in_the_interface_language():
    c = TestClient(app)
    ru, en = (c.get("/manifest.webmanifest", params=p).json() for p in ({}, {"lang": "en"}))
    assert [s["short_name"] for s in ru["shortcuts"]] == ["Сказать", "Расход", "Помощник"]
    assert en["name"] == "My Money" and [s["short_name"] for s in en["shortcuts"]] == ["Say it", "Expense", "Assistant"]
    assert ru["id"] == en["id"] == "/"  # the same installed app whatever the language


def test_config_tells_whether_the_assistant_is_on(monkeypatch):
    c = TestClient(app)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert c.get("/auth/config").json()["assistant"] is False
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    r = c.get("/auth/config")
    assert r.json()["assistant"] is True and "sk-secret" not in r.text
