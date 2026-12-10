import csv
import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from tests.test_api import client, fresh_db, new_client  # noqa: F401


@pytest.fixture
def anon_client():
    return TestClient(app)


@pytest.fixture
def other_client():
    return new_client("other@example.com")


def _cat(client, name, type_):
    r = client.post("/categories", json={"name": name, "type": type_})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _tx(client, **kw):
    r = client.post("/transactions", json=kw)
    assert r.status_code == 201, r.text


def _seed(client):
    food = _cat(client, "Еда", "expense")
    salary = _cat(client, "Зарплата", "income")
    _tx(client, amount="250.50", type="expense", date="2026-11-03", category_id=food, description="Обед, с другом")
    _tx(client, amount="30000", type="income", date="2026-11-01", category_id=salary)
    _tx(client, amount="99.90", type="expense", date="2026-12-01", description="Без категории")


def test_export_csv(client):
    _seed(client)
    r = client.get("/export/transactions.csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert 'filename="moi-dengi_all.csv"' in r.headers["content-disposition"]
    assert r.content.startswith("﻿".encode())
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0] == ["date", "type", "amount", "currency", "account", "category", "description", "amount_main", "main_currency"]
    assert rows[1] == ["2026-11-01", "income", "30000.00", "CZK", "Основной", "Зарплата", "", "30000.00", "CZK"]
    assert rows[2] == ["2026-11-03", "expense", "250.50", "CZK", "Основной", "Еда", "Обед, с другом", "250.50", "CZK"]
    assert len(rows) == 4

    r = client.get("/export/transactions.csv", params={"date_from": "2026-11-01", "date_to": "2026-11-30"})
    assert 'moi-dengi_2026-11-01_2026-11-30.csv' in r.headers["content-disposition"]
    assert len(list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))) == 3


def test_export_xlsx(client):
    _seed(client)
    r = client.get("/export/transactions.xlsx", params={"type": "expense"})
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    ws = wb["Операции"]
    assert [c.value for c in ws[1]] == ["Дата", "Тип", "Сумма", "Валюта", "Счёт", "Категория", "Описание", "Сумма в Kč"]
    assert ws["C2"].value == -250.5 and ws["B2"].value == "Расход" and ws["H2"].value == -250.5
    assert ws["F3"].value == "Без категории" and ws["E3"].value == "Основной"
    assert ws["H5"].value == "=SUM(H2:H3)"
    summary = wb["Итоги"]
    assert [summary.cell(r, 1).value for r in (2, 3)] == ["Без категории", "Еда"]


def test_export_requires_login(anon_client):
    assert anon_client.get("/export/transactions.csv").status_code == 401


def test_roundtrip_skips_duplicates(client):
    _seed(client)
    exported = client.get("/export/transactions.csv").content
    r = client.post("/import/transactions", content=exported, headers={"Content-Type": "text/csv"})
    assert r.status_code == 200, r.text
    assert r.json()["imported"] == 0 and r.json()["duplicates"] == 3


def test_import_flexible_formats(client):
    _cat(client, "Еда", "expense")
    text = (
        "Дата;Сумма;Категория;Комментарий\n"
        "01.12.2026;-1 250,50 Kč;еда;Продукты\n"        # minus → expense, existing category (case-insensitive)
        "02.12.2026;30000;Стипендия;\n"                  # no minus → income, new category
        "2026-12-03;-80;Транспорт;Метро\n"
        "32.12.2026;-10;;\n"                             # bad date
        "04.12.2026;abc;;\n"                             # bad amount
    )
    preview = client.post("/import/transactions?dry_run=true", content=text.replace(" Kč", "").encode("cp1251"))
    assert preview.status_code == 200, preview.text
    assert preview.json()["imported"] == 3 and preview.json()["error_count"] == 2
    assert client.get("/transactions").json()["total"] == 0

    r = client.post("/import/transactions", content=text.encode("utf-8"))
    body = r.json()
    assert body["imported"] == 3 and body["duplicates"] == 0
    assert [e["row"] for e in body["errors"]] == [5, 6]
    assert sorted(body["created_categories"]) == ["Стипендия", "Транспорт"]
    items = client.get("/transactions", params={"sort": "date"}).json()["items"]
    assert [(i["type"], i["amount"]) for i in items] == [("expense", "1250.50"), ("income", "30000.00"), ("expense", "80.00")]
    assert items[0]["category"]["name"] == "Еда"


def test_import_with_type_column(client):
    text = "date,type,amount,category,description\n2026-12-01,Расход,100,Кафе,\n2026-12-02,доход,5,,\n2026-12-03,что-то,5,,\n"
    body = client.post("/import/transactions", content=text.encode()).json()
    assert body["imported"] == 2 and body["error_count"] == 1
    assert "непонятный тип" in body["errors"][0]["error"]


def test_import_rejects_bad_files(client):
    assert client.post("/import/transactions", content=b"").status_code == 422
    r = client.post("/import/transactions", content="name,value\na,1\n".encode())
    assert r.status_code == 422 and "date and amount" in r.json()["detail"]


def test_import_is_per_user(client, other_client):
    client.post("/import/transactions", content="date,amount\n2026-12-01,-5\n".encode())
    assert other_client.get("/transactions").json()["total"] == 0
    assert client.get("/transactions").json()["total"] == 1


def test_import_to_named_account(client):
    card = client.post("/accounts", json={"name": "Карта Fio"}).json()
    text = "date,amount,account\n2026-12-01,-5,карта fio\n2026-12-02,-7,\n2026-12-03,-9,Нет такого\n"
    body = client.post("/import/transactions", content=text.encode()).json()
    assert body["imported"] == 2 and body["error_count"] == 1 and "нет счёта" in body["errors"][0]["error"]
    on_card = client.get("/transactions", params={"account_id": card["id"]}).json()["items"]
    assert [i["amount"] for i in on_card] == ["5.00"] and on_card[0]["source"] == "import"
