"""The assistant: read-only tools scoped to one user, the conversation loop, limits and errors.
Claude itself is replaced by a scripted fake, so the tests run offline and cost nothing."""

import json
from types import SimpleNamespace as NS

import anthropic
import httpx
import pytest

from app.core.dates import today
from app.main import app
from app.models import AssistantUsage, User
from app.routers import assistant as assistant_router
from app.services import assistant
from tests.helpers import TestingSession, make_cat, make_tx, new_client


def text_reply(text):
    return NS(stop_reason="end_turn", content=[NS(type="text", text=text)])


def tool_reply(name, args, tool_id="t1"):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", id=tool_id, name=name, input=args)])


class FakeClaude:
    """Plays back `script`: each item is a reply, or a function(messages) -> reply."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step(kwargs["messages"]) if callable(step) else step


def last_tool_result(messages) -> dict:
    block = messages[-1]["content"][0]
    assert block["type"] == "tool_result"
    return json.loads(block["content"])


@pytest.fixture
def fake():
    holder = {}

    def use(*script):
        holder["client"] = FakeClaude(*script)
        app.dependency_overrides[assistant_router.get_client] = lambda: holder["client"]
        return holder["client"]

    yield use
    app.dependency_overrides.pop(assistant_router.get_client, None)


def ask(client, question, history=()):
    msgs = [*history, {"role": "user", "content": question}]
    return client.post("/assistant/ask", json={"messages": msgs})


def user_row(email="me@example.com") -> User:
    db = TestingSession()
    return db.query(User).filter_by(email=email).one(), db


# ---------------------------------------------------------------- on / off


def test_off_without_a_key(client):
    app.dependency_overrides[assistant_router.get_client] = lambda: None
    try:
        status = client.get("/assistant").json()
        assert status["enabled"] is False
        r = ask(client, "Сколько я потратил?")
        assert r.status_code == 503
        assert r.json()["detail"] == "Assistant is off on this server"
    finally:
        app.dependency_overrides.pop(assistant_router.get_client, None)


def test_needs_login(fake):
    fake(text_reply("hi"))
    from fastapi.testclient import TestClient

    assert (
        TestClient(app).post("/assistant/ask", json={"messages": [{"role": "user", "content": "x"}]}).status_code == 401
    )


# ---------------------------------------------------------------- the loop


def test_answers_from_the_users_own_operations(client, fake):
    cafe = make_cat(client, "Кафе и рестораны", "expense")
    d = today().isoformat()
    make_tx(client, 150, "expense", d, cafe, "Кофе в Старбаксе")
    make_tx(client, 90, "expense", d, cafe, "Старбакс")
    make_tx(client, 500, "expense", d, cafe, "Ресторан")
    other = new_client("other@example.com")
    make_tx(other, 9999, "expense", d, None, "Старбакс")  # someone else's: must never show up

    seen = {}

    def answer(messages):
        seen.update(last_tool_result(messages))
        return text_reply(f"В Старбаксе вы потратили **{seen['total_expense']} Kč**.")

    claude = fake(tool_reply("find_operations", {"text": "старбакс", "type": "expense"}), answer)
    r = ask(client, "Сколько я потратил в Старбаксе?")
    assert r.status_code == 200, r.text
    assert r.json()["answer"] == "В Старбаксе вы потратили **240.00 Kč**."
    assert seen["matched"] == 2 and {o["comment"] for o in seen["operations"]} == {"Кофе в Старбаксе", "Старбакс"}
    assert r.json()["left_today"] == assistant_router.DAILY_LIMIT - 1

    first = claude.calls[0]
    assert first["model"] == assistant.MODEL
    assert {t["name"] for t in first["tools"]} == set(assistant.RUNNERS)
    assert today().isoformat() in first["system"] and "Кафе и рестораны" in first["system"]
    # the tool call goes back to the model exactly as it made it
    assert claude.calls[1]["messages"][1]["content"][0]["name"] == "find_operations"


def test_history_is_sent_and_trimmed(client, fake):
    claude = fake(text_reply("ok"))
    history = [{"role": "assistant", "content": "Привет!"}]  # must not start the conversation
    for i in range(12):
        history += [{"role": "user", "content": f"q{i}"}, {"role": "assistant", "content": f"a{i}"}]
    r = ask(client, "последний вопрос", history)
    assert r.status_code == 200
    sent = claude.calls[0]["messages"]
    assert len(sent) <= assistant_router.HISTORY and sent[0]["role"] == "user"
    assert sent[-1]["content"] == "последний вопрос"


def test_last_message_must_be_a_question(client, fake):
    fake(text_reply("x"))
    r = client.post("/assistant/ask", json={"messages": [{"role": "assistant", "content": "x"}]})
    assert r.status_code == 422


def test_a_model_that_never_stops_calling_tools_gives_up(client, fake):
    fake(*[tool_reply("accounts", {}, f"t{i}") for i in range(assistant.MAX_ROUNDS)])
    r = ask(client, "?")
    assert r.status_code == 503 and r.json()["detail"] == "Assistant could not answer"
    # the calls were paid for, so the question counts: otherwise it could be repeated without end
    assert client.get("/assistant").json()["left_today"] == assistant_router.DAILY_LIMIT - 1


# ---------------------------------------------------------------- limits and errors


def test_daily_limit(client, fake, monkeypatch):
    monkeypatch.setattr(assistant_router, "DAILY_LIMIT", 2)
    fake(text_reply("1"), text_reply("2"))
    assert ask(client, "a").json()["left_today"] == 1
    assert ask(client, "b").json()["left_today"] == 0
    r = ask(client, "c")
    assert r.status_code == 429 and r.json()["detail"] == "Assistant daily limit reached"
    # another user has their own counter
    assert new_client("two@example.com").get("/assistant").json()["left_today"] == 2


@pytest.mark.parametrize(
    "error, detail",
    [
        (anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com")), "Assistant is busy"),
        (
            anthropic.AuthenticationError(
                "bad key", response=httpx.Response(401, request=httpx.Request("POST", "https://x")), body=None
            ),
            "Assistant is unavailable",
        ),
        (
            anthropic.BadRequestError(
                "Your credit balance is too low",
                response=httpx.Response(400, request=httpx.Request("POST", "https://x")),
                body=None,
            ),
            "Assistant is unavailable",
        ),
    ],
)
def test_claude_errors_become_a_clear_503(client, fake, error, detail):
    fake(error)
    r = ask(client, "Сколько я потратил?")
    assert r.status_code == 503 and r.json()["detail"] == detail
    assert client.get("/assistant").json()["left_today"] == assistant_router.DAILY_LIMIT


def test_deleting_the_account_removes_the_counter(client, fake):
    fake(text_reply("ok"))
    ask(client, "?")
    _, db = user_row()
    assert db.query(AssistantUsage).count() == 1
    db.close()
    assert client.request("DELETE", "/auth/me", json={"password": "secret123"}).status_code == 204
    db = TestingSession()
    assert db.query(AssistantUsage).count() == 0
    db.close()


# ---------------------------------------------------------------- every tool


def test_every_tool_runs_and_sees_only_this_user(client):
    food = make_cat(client, "Еда", "expense")
    salary = make_cat(client, "Зарплата", "income")
    d = today()
    make_tx(client, 30000, "income", d.isoformat(), salary)
    make_tx(client, 1200, "expense", d.isoformat(), food, "Albert")
    make_tx(new_client("other@example.com"), 777, "expense", d.isoformat(), None, "чужое")
    client.put(f"/budgets/{food}", json={"amount": 5000})
    client.post("/goals", json={"name": "Ноутбук", "target_amount": 30000})
    client.post("/recurring", json={"amount": 300, "type": "expense", "category_id": food, "day_of_month": 1})

    user, db = user_row()
    month_start = d.replace(day=1).isoformat()

    def run(name, args=None):
        out, is_error = assistant.run_tool(db, user, name, args or {})
        assert not is_error, out
        return json.loads(out)

    s = run("period_summary", {"date_from": month_start, "date_to": d.isoformat()})
    assert (s["income"], s["expense"], s["balance"]) == ("30000.00", "1200.00", "28800.00")
    assert s["expenses_by_category"][0]["category"] == "Еда"
    assert run("monthly_trend", {"months": 3})["months"][-1]["expense"] == "1200.00"
    biggest = run("find_operations", {"sort": "largest", "limit": 1})
    assert biggest["matched"] == 2 and biggest["operations"][0]["amount"] == "30000.00"
    assert run("find_operations", {"category": "еда"})["total_expense"] == "1200.00"
    assert run("accounts")["total_main"] == "28800.00"
    b = run("budgets", {"year": d.year, "month": d.month})["budgets"][0]
    assert (b["category"], b["limit"], b["spent"]) == ("Еда", "5000.00", "1200.00")
    assert run("goals")["goals"][0]["name"] == "Ноутбук"
    assert run("recurring_payments")["recurring"][0]["amount"] == "300.00"
    assert "777" not in json.dumps(
        [run("find_operations"), run("period_summary", {"date_from": "2000-01-01", "date_to": "2100-01-01"})]
    )

    out, is_error = assistant.run_tool(db, user, "period_summary", {"date_from": "вчера"})
    assert is_error and "bad arguments" in out
    assert assistant.run_tool(db, user, "drop_tables", {})[1] is True
    db.close()
