import pytest

from test_catalog import create
from test_inventory import balances, line, receipt, setup_catalog
from test_sales import sale, sale_line


def transfer_payload(source, destination, lines, posting_date="2026-12-03"):
    return {"source_warehouse_id": source, "destination_warehouse_id": destination,
            "posting_date": posting_date, "lines": lines}


def transfer_line(product, quantity):
    return {"product_id": product, "quantity": quantity}


def setup_transfer(client):
    a, b, source = setup_catalog(client)
    destination = create(client, "warehouses", {"name": "Назначение"})["id"]
    early = create(client, "receipts", receipt(source, [line(a, 2, 80000)]))
    late = create(client, "receipts", receipt(source, [line(a, 4, 100000), line(b, 3, 50000)],
                                              "2026-12-02", "2026-12-02"))
    return a, b, source, destination, early, late


def test_transfer_preserves_value_and_fifo(client):
    a, b, source, destination, early, late = setup_transfer(client)
    own = create(client, "receipts", receipt(destination, [line(a, 5, 120000)], "2026-12-02", "2026-12-02"))
    def total(day):
        return sum(balances(client, warehouse, day)["total_value_kopecks"] for warehouse in (source, destination))
    before = total("2026-12-02")
    document = create(client, "transfers", transfer_payload(source, destination, [transfer_line(a, 3), transfer_line(b, 2)]))
    assert total("2026-12-03") == before
    movement_rows = document["movements"]
    assert [(row["batch_id"], row["warehouse_id"], row["quantity_delta"], row["unit_cost_kopecks"]) for row in movement_rows] == [
        (early["lines"][0]["id"], source, -2, 80000),
        (early["lines"][0]["id"], destination, 2, 80000),
        (late["lines"][0]["id"], source, -1, 100000),
        (late["lines"][0]["id"], destination, 1, 100000),
        (late["lines"][1]["id"], source, -2, 50000),
        (late["lines"][1]["id"], destination, 2, 50000),
    ]
    assert {row["operation_id"] for row in movement_rows} == {document["operation_id"]}
    assert movement_rows[1]["source_date"] == "2026-12-01"
    assert client.get("/api/transfers").json() == [document]
    assert client.get("/api/transfers/" + document["operation_id"]).json() == document
    assert client.get("/api/financial-operations").json() == []
    sold = create(client, "sales", sale(destination, [sale_line(a, 4)]))
    assert [(allocation["batch_id"], allocation["quantity"]) for allocation in sold["lines"][0]["allocations"]] == [
        (early["lines"][0]["id"], 2), (late["lines"][0]["id"], 1), (own["lines"][0]["id"], 1)]
    assert sold["cost_kopecks"] == 380000
    assert balances(client, source, "2026-12-03")["products"][0]["quantity"] == 3


@pytest.mark.parametrize("invalid", [
    {"quantity": 4}, {"quantity": 0}, {"quantity": 1.5}, {"product_id": 999},
])
def test_transfer_atomic_rejection(client, invalid):
    a, b, source, destination, _, _ = setup_transfer(client)
    before = [balances(client, warehouse, "2026-12-03") for warehouse in (source, destination)]
    payload = transfer_payload(source, destination, [transfer_line(a, 3), {**transfer_line(b, 1), **invalid}])
    response = client.post("/api/transfers", json=payload)
    assert response.status_code in (404, 409, 422)
    assert client.post("/api/transfers", json={**payload, "destination_warehouse_id": source}).status_code == 422
    assert client.post("/api/transfers", json=transfer_payload(source, 999, [transfer_line(a, 1)])).status_code == 404
    assert client.get("/api/transfers").json() == []
    assert [balances(client, warehouse, "2026-12-03") for warehouse in (source, destination)] == before


def test_transfer_reversal_links_and_repeated_reversal(client):
    a, b, source, destination, _, _ = setup_transfer(client)
    before = [balances(client, warehouse, "2026-12-04") for warehouse in (source, destination)]
    document = create(client, "transfers", transfer_payload(source, destination, [transfer_line(a, 3), transfer_line(b, 1)]))
    url = "/api/transfers/" + document["operation_id"] + "/reverse"
    assert client.post(url, json={"posting_date": "2026-12-02"}).status_code == 422
    result = client.post(url, json={"posting_date": "2026-12-04"})
    assert result.status_code == 200, result.text
    reversed_document = result.json()
    assert reversed_document["movements"] == document["movements"]
    reversal = reversed_document["reversal_movements"]
    assert len({row["operation_id"] for row in reversal}) == 1
    assert reversal[0]["operation_id"] != document["operation_id"]
    assert [(row["reversal_of_id"], row["quantity_delta"], row["batch_id"], row["warehouse_id"]) for row in reversal] == [
        (row["id"], -row["quantity_delta"], row["batch_id"], row["warehouse_id"]) for row in document["movements"]]
    assert [balances(client, warehouse, "2026-12-04") for warehouse in (source, destination)] == before
    assert client.post(url, json={"posting_date": "2026-12-04"}).status_code == 409
    assert client.get("/api/transfers").json() == [reversed_document]
    assert client.get("/api/financial-operations").json() == []


@pytest.mark.parametrize("sale_date", ["2026-12-03", "2026-12-05"])
def test_failed_reversal_is_atomic_even_when_backdated(client, sale_date):
    a, b, source, destination, _, _ = setup_transfer(client)
    document = create(client, "transfers", transfer_payload(source, destination, [transfer_line(a, 3), transfer_line(b, 2)]))
    create(client, "sales", sale(destination, [sale_line(b, 1)], posting_date=sale_date))
    before = [balances(client, warehouse, "2026-12-05") for warehouse in (source, destination)]
    response = client.post("/api/transfers/" + document["operation_id"] + "/reverse", json={"posting_date": "2026-12-04"})
    assert response.status_code == 409
    assert client.get("/api/transfers").json() == [document]
    assert [balances(client, warehouse, "2026-12-05") for warehouse in (source, destination)] == before


def test_backdated_transfer_does_not_invalidate_later_sale(client):
    a, _, source, destination, _, _ = setup_transfer(client)
    create(client, "sales", sale(source, [sale_line(a, 2)], posting_date="2026-12-05"))
    assert client.post("/api/transfers", json=transfer_payload(source, destination, [transfer_line(a, 1)])).status_code == 409
    assert client.get("/api/transfers").json() == []
