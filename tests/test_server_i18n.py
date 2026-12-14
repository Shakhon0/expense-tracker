"""Exports, import errors and the privacy page come in the user's interface language."""

import io

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from tests.helpers import lang_client


def test_language_is_remembered_at_sign_up_and_changed_in_settings():
    c = lang_client("en")
    assert c.get("/auth/me").json()["lang"] == "en"
    r = c.patch("/auth/settings", json={"lang": "fr"})
    assert r.status_code == 200 and r.json()["lang"] == "fr"
    assert c.get("/auth/me").json()["lang"] == "fr"
    assert c.patch("/auth/settings", json={"lang": "xx"}).status_code == 422


def test_old_users_and_the_currency_switch_keep_working(client):
    assert client.get("/auth/me").json()["lang"] == "ru"  # people from before languages: Russian
    r = client.patch("/auth/settings", json={"base_currency": "EUR"})
    assert r.status_code == 200 and r.json()["base_currency"] == "EUR" and r.json()["lang"] == "ru"


def _seed(c):
    food = c.post("/categories", json={"name": "Food", "type": "expense"}).json()["id"]
    for kw in (
        dict(amount="250", type="expense", date="2026-11-03", category_id=food),
        dict(amount="99.90", type="expense", date="2026-11-04"),
        dict(amount="30000", type="income", date="2026-11-01"),
    ):
        assert c.post("/transactions", json=kw).status_code == 201


def test_excel_export_in_english():
    c = lang_client("en")
    _seed(c)
    wb = load_workbook(io.BytesIO(c.get("/export/transactions.xlsx").content))
    assert wb.sheetnames == ["Transactions", "Totals"]
    ws = wb["Transactions"]
    assert [cell.value for cell in ws[1]][:3] == ["Date", "Type", "Amount"]
    assert ws["H1"].value == "Amount in Kč"
    kinds = {ws.cell(r, 2).value for r in range(2, 5)}
    assert kinds == {"Income", "Expense"}
    assert "No category" in {ws.cell(r, 6).value for r in range(2, 5)}
    totals = wb["Totals"]
    assert [cell.value for cell in totals[1]] == ["Category", "Type", "Total, Kč", "Transactions"]
    assert totals["C2"].value.startswith("=ABS(SUMIFS('Transactions'!$H$2")
    assert totals["A2"].value == "Food"  # expenses first


def test_excel_export_in_arabic_names_the_sheets_in_arabic():
    c = lang_client("ar")
    _seed(c)
    wb = load_workbook(io.BytesIO(c.get("/export/transactions.xlsx").content))
    assert wb.sheetnames == ["العمليات", "الإجماليات"]
    assert wb["الإجماليات"]["C2"].value.startswith("=ABS(SUMIFS('العمليات'!")


def test_import_errors_in_the_users_language():
    c = lang_client("es")
    body = c.post("/import/transactions", content=b"date,amount,type\n2026-12-01,5,maybe\nxx,5,\n").json()
    errors = [e["error"] for e in body["errors"]]
    assert errors[0].startswith("tipo no válido «maybe»")
    assert errors[1].startswith("fecha no válida «xx»")
    r = c.post("/import/transactions", content=b"name,value\na,1\n")
    assert r.status_code == 422 and "date y amount" in r.json()["detail"]


def test_an_export_in_another_language_imports_back():
    """Headers and type words of our own export (saved as CSV) are recognised in every language."""
    c = lang_client("fr")
    text = "Date;Type;Montant;Catégorie\n01.12.2026;Dépense;12,50;Sans catégorie\n02.12.2026;Revenu;100;Prime\n"
    body = c.post("/import/transactions", content=text.encode()).json()
    assert body["imported"] == 2 and body["error_count"] == 0
    assert body["created_categories"] == ["Prime"]  # «Sans catégorie» is not a new category
    items = c.get("/transactions").json()["items"]
    assert {(i["type"], i["amount"]) for i in items} == {("expense", "12.50"), ("income", "100.00")}


def test_privacy_page_language():
    anon = TestClient(app)
    zh = anon.get("/privacy?lang=zh")
    assert zh.status_code == 200 and '<html lang="zh">' in zh.text
    es = anon.get("/privacy", headers={"Accept-Language": "es-ES,es;q=0.9,en;q=0.5"})
    assert '<html lang="es">' in es.text
    assert '<html lang="en">' in anon.get("/privacy", headers={"Accept-Language": "de-DE"}).text
    ar = anon.get("/privacy?lang=ar")
    assert 'dir="rtl"' in ar.text
    # no inline script: the page runs under the same strict Content-Security-Policy
    assert "<script>" not in ar.text and "/static/privacy.js" in ar.text


def test_every_privacy_page_has_the_same_sections():
    import re

    from scripts.build_privacy import T

    keys = set(T["ru"])
    for lang, t in T.items():
        assert set(t) == keys, lang
        assert len(t["rows"]) == len(T["ru"]["rows"]) and len(t["vendors"]) == len(T["ru"]["vendors"]), lang
        assert "{OP}" in t["who1"] and "{LINK}" in t["who2"] and "{SHORT}" in t["rights"][3], lang
    page = TestClient(app).get("/privacy?lang=hi").text
    assert len(re.findall(r"<h2>", page)) == 10


def test_uncategorized_spending_is_named_in_the_users_language():
    from datetime import date

    c = lang_client("en")
    assert (
        c.post("/transactions", json={"amount": "50", "type": "expense", "date": date.today().isoformat()}).status_code
        == 201
    )
    today = date.today()
    stats = c.get(f"/stats/monthly?year={today.year}&month={today.month}").json()
    assert [x["category_name"] for x in stats["expenses_by_category"]] == ["No category"]
