import pytest

from test_catalog import create
from test_inventory import line, receipt, setup_catalog
from test_sales import sale, sale_line


def expense(line_id, date, category="commission", amount=30000):
    return {"sale_line_id": line_id, "source_date": date, "posting_date": date,
            "operation_type": category, "amount_kopecks": amount}


def report(client, start="2026-12-01", end="2026-12-31"):
    response = client.get("/api/financial-report", params={"date_from": start, "date_to": end})
    assert response.status_code == 200, response.text
    return response.json()


def test_control_example_report_period_groups_and_drilldown(client):
    a, b, warehouse = setup_catalog(client)
    batches = []
    for day, product, quantity, cost in [(1, a, 1, 80000), (3, a, 3, 100000), (4, b, 5, 60000)]:
        day = f"2026-12-{day:02}"
        batches.append(create(client, "receipts", receipt(warehouse, [line(product, quantity, cost)], day, day))["lines"][0]["id"])
    documents = []
    for day, product, platform, quantity, price, expenses in [
        (5, a, 1, 2, 150000, [30000, 10000, 15000]),
        (6, a, 2, 1, 150000, [15000, 5000, 10000]),
        (7, b, 1, 2, 120000, [24000, 12000, 8000]),
    ]:
        day = f"2026-12-{day:02}"
        document = create(client, "sales", sale(warehouse, [sale_line(product, quantity, price)], platform, day))
        documents.append(document)
        line_id = document["lines"][0]["id"]
        for category, amount in zip(("commission", "logistics", "advertising"), expenses):
            result = create(client, "expenses", expense(line_id, day, category, amount))
            assert result["amount_kopecks"] == -amount
        assert len(client.get("/api/expenses", params={"sale_line_id": line_id}).json()) == 3

    full = report(client)
    assert full["totals"] == {
        "revenue_kopecks": 690000, "cost_kopecks": 400000, "expenses_kopecks": 129000,
        "commission_kopecks": 69000, "logistics_kopecks": 27000, "advertising_kopecks": 33000,
        "profit_kopecks": 161000, "margin_percent": pytest.approx(161000 / 690000 * 100),
    }
    assert full["stock_value_kopecks"] == 280000
    assert {row["id"]: row["profit_kopecks"] for row in full["by_product"]} == {a: 85000, b: 76000}
    assert {row["id"]: row["profit_kopecks"] for row in full["by_marketplace"]} == {1: 141000, 2: 20000}
    assert len(full["operations"]) == 15
    assert sum(row["amount_kopecks"] for row in full["operations"]) == 161000
    for dimension in ("by_product", "by_marketplace"):
        for key in full["totals"]:
            if key != "margin_percent":
                assert sum(row[key] for row in full[dimension]) == full["totals"][key]
    assert [(row["batch_id"], row["quantity"]) for row in full["stock_batches"]] == [(batches[1], 1), (batches[2], 3)]
    first_cost = next(op for op in full["operations"] if op["operation_type"] == "cogs")
    assert first_cost["sale_id"] == documents[0]["id"]
    first = client.get(f"/api/sales/{first_cost['sale_id']}").json()
    assert first["lines"][0]["id"] == first_cost["sale_line_id"]
    assert [(row["batch_id"], row["cost_kopecks"]) for row in first["lines"][0]["allocations"]] == [(batches[0], 80000), (batches[1], 100000)]

    one_day = report(client, "2026-12-06", "2026-12-06")
    assert one_day["totals"]["revenue_kopecks"] == 150000
    assert one_day["totals"]["cost_kopecks"] == 100000
    assert one_day["totals"]["expenses_kopecks"] == 30000
    assert one_day["totals"]["profit_kopecks"] == 20000
    assert one_day["stock_value_kopecks"] == 400000
    assert len(one_day["operations"]) == 5
    assert all(row["posting_date"] == "2026-12-06" for row in one_day["operations"])
    empty = report(client, "2026-12-08", "2026-12-08")
    assert empty["totals"]["margin_percent"] is None
    assert empty["operations"] == []
    assert empty["stock_value_kopecks"] == 280000


def test_expense_date_and_validation(client):
    a, _, warehouse = setup_catalog(client)
    create(client, "receipts", receipt(warehouse, [line(a, 2, 100)]))
    document = create(client, "sales", sale(warehouse, [sale_line(a, 1)]))
    line_id = document["lines"][0]["id"]
    payload = expense(line_id, "2026-12-03")
    saved = create(client, "expenses", {**payload, "posting_date": "2026-12-04"})
    assert saved["source_date"] == "2026-12-03"
    assert report(client, "2026-12-04", "2026-12-04")["totals"]["profit_kopecks"] == -30000
    assert report(client, "2026-12-04", "2026-12-04")["totals"]["margin_percent"] is None
    before = client.get("/api/financial-operations").json()
    for changes, status in [
        ({"sale_line_id": 999}, 404), ({"amount_kopecks": -1}, 422),
        ({"amount_kopecks": 3.5}, 422), ({"amount_kopecks": 0}, 422),
        ({"operation_type": "cogs"}, 422), ({"posting_date": "2026-12-02"}, 422),
    ]:
        assert client.post("/api/expenses", json={**payload, **changes}).status_code == status
    assert client.get("/api/financial-operations").json() == before
    assert client.get("/api/financial-report?date_from=2026-12-04&date_to=2026-12-03").status_code == 422
