import pytest

from test_catalog import create
from test_inventory import balances, line, receipt, setup_catalog
from test_sales import sale, sale_line


def setup_return(client):
    a, _, source = setup_catalog(client)
    destination = create(client, "warehouses", {"name": "Склад возврата"})["id"]
    early = create(client, "receipts", receipt(source, [line(a, 2, 80000)]))
    late = create(client, "receipts", receipt(source, [line(a, 3, 100000)], "2026-12-02", "2026-12-02"))
    sold = create(client, "sales", sale(source, [sale_line(a, 3)]))
    sold_line = sold["lines"][0]
    for expense_type in ("commission", "logistics", "advertising"):
        create(client, "expenses", {"operation_type": expense_type, "sale_line_id": sold_line["id"],
                                    "amount_kopecks": 1000, "source_date": "2026-12-03", "posting_date": "2026-12-03"})
    payload = {"sale_line_id": sold_line["id"], "warehouse_id": destination,
               "source_date": "2026-12-04", "posting_date": "2026-12-05"}
    return a, source, destination, early, late, sold_line, payload


def test_return_restores_original_fifo_and_finances(client):
    a, source, destination, early, late, sold_line, payload = setup_return(client)
    own = create(client, "receipts", receipt(destination, [line(a, 4, 120000)], "2026-12-02", "2026-12-02"))
    source_before = balances(client, source, "2026-12-05")
    document = create(client, "returns", payload)
    assert document["quantity"] == 3 and document["cost_kopecks"] == 260000
    assert [(row["batch_id"], row["quantity_delta"], row["unit_cost_kopecks"]) for row in document["movements"]] == [
        (early["lines"][0]["id"], 2, 80000), (late["lines"][0]["id"], 1, 100000)]
    assert {row["return_id"] for row in document["movements"]} == {document["id"]}
    assert len({row["operation_id"] for row in document["movements"]}) == 1
    assert client.get("/api/transfers").json() == []
    assert balances(client, source, "2026-12-05") == source_before
    assert balances(client, destination, "2026-12-04")["total_value_kopecks"] == 480000
    assert balances(client, destination, "2026-12-05")["total_value_kopecks"] == 740000
    assert [(operation["operation_type"], operation["amount_kopecks"]) for operation in document["financial_operations"]] == [
        ("revenue", -450000), ("cogs", 260000)]
    assert {operation["return_id"] for operation in document["financial_operations"]} == {document["id"]}
    assert len(client.get("/api/expenses").json()) == 3
    report = client.get("/api/financial-report?date_from=2026-12-01&date_to=2026-12-05").json()
    assert report["totals"]["revenue_kopecks"] == report["totals"]["cost_kopecks"] == 0
    assert report["totals"]["expenses_kopecks"] == 3000
    assert report["totals"]["profit_kopecks"] == -3000
    assert client.get("/api/returns").json() == [document]
    assert client.get(f"/api/returns/{document['id']}").json() == document
    assert client.post("/api/returns", json=payload).status_code == 409
    assert client.get("/api/returns").json() == [document]
    assert balances(client, destination, "2026-12-05")["total_value_kopecks"] == 740000
    sold_again = create(client, "sales", sale(destination, [sale_line(a, 4)], posting_date="2026-12-05"))
    assert [row["batch_id"] for row in sold_again["lines"][0]["allocations"]] == [
        early["lines"][0]["id"], late["lines"][0]["id"], own["lines"][0]["id"]]


@pytest.mark.parametrize("changes,status", [
    ({"quantity": 1}, 422),
    ({"warehouse_id": 999}, 404),
    ({"sale_line_id": 999}, 404),
    ({"source_date": "2026-12-02"}, 422),
    ({"posting_date": "2026-12-02"}, 422),
])
def test_return_invalid_requests_have_no_effect(client, changes, status):
    _, source, destination, _, _, _, payload = setup_return(client)
    before = [balances(client, warehouse, "2026-12-05") for warehouse in (source, destination)]
    ledger = client.get("/api/financial-operations").json()
    response = client.post("/api/returns", json={**payload, **changes})
    assert response.status_code == status, response.text
    assert client.get("/api/returns").json() == []
    assert [balances(client, warehouse, "2026-12-05") for warehouse in (source, destination)] == before
    assert client.get("/api/financial-operations").json() == ledger
