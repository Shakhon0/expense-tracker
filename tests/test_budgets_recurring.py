from datetime import date

from app.models import RecurringRule, TransactionType, User
from app.routers.recurring import apply_recurring
from tests.helpers import TestingSession, make_cat, make_tx


def test_budget_status(client):
    food = make_cat(client, "Еда", "expense")
    fun = make_cat(client, "Развлечения", "expense")
    salary = make_cat(client, "Зарплата", "income")
    assert client.put(f"/budgets/{food}", json={"amount": 5000}).status_code == 200
    assert client.put(f"/budgets/{fun}", json={"amount": 1000}).status_code == 200
    # can't budget an income category
    assert client.put(f"/budgets/{salary}", json={"amount": 100}).status_code == 422

    make_tx(client, 4200, "expense", "2026-11-03", food)
    make_tx(client, 1500, "expense", "2026-11-10", fun)
    make_tx(client, 999, "expense", "2026-10-31", food)  # other month

    res = client.get("/budgets?year=2026&month=11").json()
    assert [b["category_name"] for b in res] == ["Развлечения", "Еда"]  # most overspent first
    fun_b, food_b = res
    assert fun_b["status"] == "over" and fun_b["remaining"] == "-500.00"
    assert food_b["status"] == "warning" and food_b["spent"] == "4200.00" and food_b["percent"] == 84.0

    # update limit, then delete
    client.put(f"/budgets/{food}", json={"amount": 10000})
    food_b = [b for b in client.get("/budgets?year=2026&month=11").json() if b["category_id"] == food][0]
    assert food_b["status"] == "ok"
    assert client.delete(f"/budgets/{food}").status_code == 204
    assert len(client.get("/budgets?year=2026&month=11").json()) == 1


def test_recurring_catch_up_no_duplicates_and_clamping():
    db = TestingSession()
    db.add(User(id=1, email="u@x.cz", password_hash="x"))
    db.commit()
    rule = RecurringRule(
        user_id=1,
        amount=12500,
        type=TransactionType.expense,
        description="Аренда",
        day_of_month=31,
        start_date=date(2026, 1, 10),
        active=True,
    )
    db.add(rule)
    db.commit()

    # 10 Jan -> 31 Jan, Feb(28), Mar(31), Apr(30) are due by 30 Apr
    assert apply_recurring(db, today=date(2026, 4, 30)) == 4
    assert apply_recurring(db, today=date(2026, 4, 30)) == 0  # idempotent
    assert apply_recurring(db, today=date(2026, 5, 30)) == 0  # 31 May not reached yet
    assert apply_recurring(db, today=date(2026, 5, 31)) == 1
    db.close()


def test_recurring_api(client):
    rent = make_cat(client, "Жильё", "expense")
    today = date.today()
    r = client.post(
        "/recurring",
        json={
            "amount": 12500,
            "type": "expense",
            "category_id": rent,
            "description": "Аренда",
            "day_of_month": today.day,
        },
    )
    assert r.status_code == 201
    rule = r.json()
    assert rule["category"]["name"] == "Жильё"
    # due today -> created immediately
    txs = client.get("/transactions").json()
    assert txs["total"] == 1 and txs["items"][0]["description"] == "Аренда"

    # calling apply again creates nothing new
    assert client.post("/recurring/apply").json() == {"created": 0}

    # pause, change amount, delete
    r = client.patch(f"/recurring/{rule['id']}", json={"active": False, "amount": 13000})
    assert r.json()["active"] is False and r.json()["next_date"] is None
    assert client.delete(f"/recurring/{rule['id']}").status_code == 204
    assert client.get("/recurring").json() == []
    assert client.get("/transactions").json()["total"] == 1  # history kept

    # category type must match
    salary = make_cat(client, "Зарплата", "income")
    bad = {"amount": 1, "type": "expense", "category_id": salary, "day_of_month": 1}
    assert client.post("/recurring", json=bad).status_code == 422


def test_deleting_category_removes_its_budget(client):
    food = make_cat(client, "Еда", "expense")
    client.put(f"/budgets/{food}", json={"amount": 1000})
    assert client.delete(f"/categories/{food}").status_code == 204
    r = client.get("/budgets?year=2026&month=11")
    assert r.status_code == 200 and r.json() == []
