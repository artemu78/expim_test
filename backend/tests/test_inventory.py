import pytest

from test_catalog import create


def setup_catalog(client):
    a = create(client, "products", {"name": "А"})
    b = create(client, "products", {"name": "Б"})
    warehouse = create(client, "warehouses", {"name": "Склад"})
    return a["id"], b["id"], warehouse["id"]


def line(product, quantity, unit_cost):
    return {"product_id": product, "quantity": quantity, "unit_cost_kopecks": unit_cost}


def receipt(warehouse, lines, source_date="2026-12-01", posting_date="2026-12-01"):
    return {"warehouse_id": warehouse, "source_date": source_date, "posting_date": posting_date, "lines": lines}


def balances(client, warehouse, as_of):
    response = client.get("/api/stock-balances", params={"warehouse_id": warehouse, "as_of": as_of})
    assert response.status_code == 200, response.text
    return response.json()


def test_receipts_and_historical_balances(client):
    a, b, warehouse = setup_catalog(client)
    other_warehouse = create(client, "warehouses", {"name": "Другой склад"})["id"]
    first = create(client, "receipts", receipt(warehouse, [line(a, 1, 80000)]))
    second = create(client, "receipts", receipt(warehouse, [line(a, 3, 100000), line(b, 5, 60000)], posting_date="2026-12-02"))
    assert client.get(f"/api/receipts/{second['id']}").json() == second
    assert client.get("/api/receipts").json() == [second, first]
    assert balances(client, warehouse, "2026-11-30")["total_value_kopecks"] == 0
    early = balances(client, warehouse, "2026-12-01")
    assert early["total_value_kopecks"] == 80000
    assert early["products"][0]["quantity"] == 1
    full = balances(client, warehouse, "2026-12-02")
    assert full["total_value_kopecks"] == 680000
    product_a, product_b = full["products"]
    assert (product_a["quantity"], product_a["value_kopecks"]) == (4, 380000)
    assert (product_b["quantity"], product_b["value_kopecks"]) == (5, 300000)
    assert [batch["batch_id"] for batch in product_a["batches"]] == [first["lines"][0]["id"], second["lines"][0]["id"]]
    assert balances(client, other_warehouse, "2026-12-02")["products"] == []
    assert client.get("/api/receipts/999").status_code == 404


@pytest.mark.parametrize("invalid", [
    {"product_id": 999, "quantity": 1, "unit_cost_kopecks": 100},
    {"quantity": 1.5}, {"quantity": 1.0}, {"quantity": 0}, {"quantity": -1},
    {"quantity": True}, {"unit_cost_kopecks": -1}, {"unit_cost_kopecks": 12.5},
])
def test_receipt_rejection_is_atomic(client, invalid):
    a, _, warehouse = setup_catalog(client)
    original = create(client, "receipts", receipt(warehouse, [line(a, 1, 123)]))
    before = balances(client, warehouse, "2026-12-01")
    response = client.post("/api/receipts", json=receipt(warehouse, [line(a, 3, 100), {**line(a, 1, 100), **invalid}]))
    assert response.status_code in (404, 422)
    assert client.get("/api/receipts").json() == [original]
    assert balances(client, warehouse, "2026-12-01") == before
    assert client.post("/api/receipts", json=receipt(999, [line(a, 1, 100)])).status_code == 404
    assert client.post("/api/receipts", json=receipt(warehouse, [])).status_code == 422
