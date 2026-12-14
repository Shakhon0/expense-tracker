from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.core import legacy_schema as migrations
from app.main import app
from tests.helpers import make_cat, make_tx, new_client


def test_register_login_me():
    anon = TestClient(app)
    assert anon.get("/transactions").status_code == 401
    assert anon.post("/auth/register", json={"email": "bad", "password": "secret123"}).status_code == 422
    assert anon.post("/auth/register", json={"email": "a@b.cz", "password": "short"}).status_code == 422

    r = anon.post("/auth/register", json={"email": "A@B.cz", "password": "secret123"})
    assert r.status_code == 201 and r.json()["email"] == "a@b.cz"
    assert anon.post("/auth/register", json={"email": "a@b.cz", "password": "secret123"}).status_code == 409

    assert anon.post("/auth/login", json={"email": "a@b.cz", "password": "wrong-pass"}).status_code == 401
    token = anon.post("/auth/login", json={"email": "a@b.cz", "password": "secret123"}).json()["access_token"]
    me = anon.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["email"] == "a@b.cz"
    assert anon.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_users_see_only_their_data():
    alice, bob = new_client("alice@x.cz"), new_client("bob@x.cz")
    food_a = make_cat(alice, "Еда", "expense")
    make_cat(bob, "Еда", "expense")  # same name is fine for another user
    tx = make_tx(alice, 500, "expense", "2026-11-01", food_a)
    alice.put(f"/budgets/{food_a}", json={"amount": 1000})

    assert bob.get("/transactions").json()["total"] == 0
    assert bob.get("/stats/balance").json()["balance"] == "0.00"
    assert bob.get("/budgets?year=2026&month=11").json() == []
    assert len(bob.get("/categories").json()) == 1
    # Bob can't read, change or use Alice's things
    assert bob.get(f"/transactions/{tx['id']}").status_code == 404
    assert bob.delete(f"/transactions/{tx['id']}").status_code == 404
    assert bob.put(f"/budgets/{food_a}", json={"amount": 1}).status_code == 404
    r = bob.post("/transactions", json={"amount": 1, "type": "expense", "date": "2026-11-01", "category_id": food_a})
    assert r.status_code == 422
    assert alice.get("/transactions").json()["total"] == 1


def test_old_database_is_upgraded_and_claimed(tmp_path):
    """A DB from the previous version (no users, UNIQUE(name,type)) keeps every row."""
    path = tmp_path / "old.db"
    eng = create_engine(f"sqlite:///{path}")
    with eng.begin() as c:
        c.execute(
            text("""CREATE TABLE categories (id INTEGER PRIMARY KEY, name VARCHAR(50) NOT NULL,
                          type VARCHAR(7) NOT NULL, CONSTRAINT uq_category_name_type UNIQUE (name, type))""")
        )
        c.execute(
            text("""CREATE TABLE transactions (id INTEGER PRIMARY KEY, amount NUMERIC(12,2), type VARCHAR(7),
                          date DATE, description VARCHAR(255), category_id INTEGER REFERENCES categories(id),
                          created_at DATETIME)""")
        )
        c.execute(text("INSERT INTO categories VALUES (1,'Еда','expense'),(2,'Зарплата','income')"))
        c.execute(text("INSERT INTO transactions VALUES (1,300,'expense','2026-11-01','Lidl',1,NULL)"))

    from app.core.database import Base

    Base.metadata.create_all(eng)
    changes = migrations.upgrade(eng)
    assert "categories: unique per user" in changes
    assert migrations.upgrade(eng) == []  # second run does nothing

    insp = inspect(eng)
    assert "user_id" in {c["name"] for c in insp.get_columns("transactions")}
    with eng.begin() as c:
        assert c.execute(text("SELECT count(*) FROM categories")).scalar() == 2
        assert c.execute(text("SELECT category_id FROM transactions")).scalar() == 1
        c.execute(text("INSERT INTO users (id, email, password_hash) VALUES (7, 'me@x.cz', 'x')"))
        migrations.claim_orphans(c, 7)
        assert c.execute(text("SELECT count(*) FROM transactions WHERE user_id = 7")).scalar() == 1
        # now two different users may own a category with the same name
        c.execute(text("INSERT INTO users (id, email, password_hash) VALUES (8, 'b@x.cz', 'x')"))
        c.execute(text("INSERT INTO categories (user_id, name, type) VALUES (8, 'Еда', 'expense')"))


def test_first_user_gets_existing_data():
    from datetime import date

    from app.models import Transaction
    from tests.helpers import TestingSession

    db = TestingSession()
    db.add(Transaction(amount=100, type="expense", date=date(2026, 11, 1)))  # pre-accounts data
    db.commit()
    db.close()
    first = new_client("first@x.cz")
    second = new_client("second@x.cz")
    assert first.get("/transactions").json()["total"] == 1
    assert second.get("/transactions").json()["total"] == 0
