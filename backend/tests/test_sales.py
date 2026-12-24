import pytest

from test_catalog import create
from test_inventory import balances, line, receipt, setup_catalog


def sale(warehouse, lines, marketplace=1, posting_date="2026-12-03"):
    return {"warehouse_id": warehouse, "marketplace_id": marketplace, "source_date": posting_date,
            "posting_date": posting_date, "lines": lines}


def sale_line(product, quantity, unit_price=150000):
    return {"product_id": product, "quantity": quantity, "unit_price_kopecks": unit_price}


def test_fifo_sale_and_financial_register(client):
    a, b, warehouse = setup_catalog(client)
    other = create(client, "warehouses", {"name": "Другой склад"})["id"]
    create(client, "receipts", receipt(other, [line(a, 10, 100)], "2026-11-01", "2026-11-01"))
    later = create(client, "receipts", receipt(warehouse, [line(a, 3, 100000)], "2026-12-02", "2026-12-02"))
    earlier = create(client, "receipts", receipt(warehouse, [line(a, 1, 80000)], "2026-12-01", "2026-12-02"))
    same_date = create(client, "receipts", receipt(warehouse, [line(a, 3, 110000), line(b, 5, 60000)], "2026-12-02", "2026-12-02"))
    create(client, "receipts", receipt(warehouse, [line(a, 5, 50)], "2026-12-01", "2026-12-04"))
    document = create(client, "sales", sale(warehouse, [sale_line(a, 2)]))
    sold = document["lines"][0]
    assert document["revenue_kopecks"] == 300000
    assert document["cost_kopecks"] == 180000
    assert [(item["batch_id"], item["quantity"], item["cost_kopecks"]) for item in sold["allocations"]] == [
        (earlier["lines"][0]["id"], 1, 80000), (later["lines"][0]["id"], 1, 100000)]
    assert client.get(f"/api/sales/{document['id']}").json() == document
    assert client.get("/api/sales").json() == [document]
    assert [(op["operation_type"], op["amount_kopecks"], op["sale_line_id"]) for op in client.get("/api/financial-operations").json()] == [
        ("revenue", 300000, sold["id"]), ("cogs", -180000, sold["id"])]
    assert balances(client, warehouse, "2026-12-02")["products"][0]["quantity"] == 7
    assert balances(client, warehouse, "2026-12-03")["products"][0]["quantity"] == 5
    second = create(client, "sales", sale(warehouse, [sale_line(a, 3), sale_line(b, 2)], marketplace=2))
    assert [(item["batch_id"], item["quantity"]) for item in second["lines"][0]["allocations"]] == [
        (later["lines"][0]["id"], 2), (same_date["lines"][0]["id"], 1)]
    assert balances(client, other, "2026-12-03")["products"][0]["quantity"] == 10


@pytest.mark.parametrize("invalid", [
    {"quantity": 3}, {"product_id": 999}, {"quantity": 0}, {"quantity": 1.5},
    {"quantity": 1.0}, {"unit_price_kopecks": -1}, {"unit_price_kopecks": 2**63 - 1, "quantity": 2},
])
def test_sale_rejection_is_atomic(client, invalid):
    a, b, warehouse = setup_catalog(client)
    create(client, "receipts", receipt(warehouse, [line(a, 2, 80000), line(b, 2, 100)]))
    create(client, "receipts", receipt(warehouse, [line(b, 10, 100)], "2026-12-04", "2026-12-04"))
    before = balances(client, warehouse, "2026-12-03")
    finance = client.get("/api/financial-operations").json()
    response = client.post("/api/sales", json=sale(warehouse, [sale_line(a, 1), {**sale_line(b, 1), **invalid}]))
    assert response.status_code in (404, 409, 422), response.text
    assert client.get("/api/sales").json() == []
    assert client.get("/api/financial-operations").json() == finance
    assert balances(client, warehouse, "2026-12-03") == before


def test_repeated_product_and_backdated_stock_cannot_be_oversold(client):
    a, _, warehouse = setup_catalog(client)
    create(client, "receipts", receipt(warehouse, [line(a, 3, 80000)]))
    response = client.post("/api/sales", json=sale(warehouse, [sale_line(a, 2), sale_line(a, 2)]))
    assert response.status_code == 409
    create(client, "sales", sale(warehouse, [sale_line(a, 2)]))
    before = client.get("/api/financial-operations").json()
    response = client.post("/api/sales", json=sale(warehouse, [sale_line(a, 2)], posting_date="2026-12-02"))
    assert response.status_code == 409
    assert client.get("/api/financial-operations").json() == before
    assert balances(client, warehouse, "2026-12-03")["products"][0]["quantity"] == 1
