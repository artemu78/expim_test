from fastapi.testclient import TestClient

from app.main import create_app


def create(client, endpoint, payload):
    response = client.post(f"/api/{endpoint}", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_catalog_survives_restart(tmp_path):
    path = tmp_path / "test.sqlite"
    with TestClient(create_app(path)) as client:
        product = create(client, "products", {"name": "Товар А"})
        warehouse = create(client, "warehouses", {"name": "Склад"})
        marketplaces = client.get("/api/marketplaces").json()
        assert {item["code"] for item in marketplaces} == {"ozon", "wb"}
        mappings = [create(client, "product-marketplace-mappings", {
            "product_id": product["id"], "marketplace_id": market["id"],
            "external_product_id": market["code"] + "-001",
        }) for market in marketplaces]
    with TestClient(create_app(path)) as client:
        assert client.get("/api/products").json() == [product]
        assert client.get("/api/warehouses").json() == [warehouse]
        assert set(warehouse) == {"id", "name"}
        assert client.get("/api/marketplaces").json() == marketplaces
        assert client.get("/api/product-marketplace-mappings").json() == mappings


def test_mapping_uniqueness_and_validation(client):
    endpoint = "product-marketplace-mappings"
    product = create(client, "products", {"name": "A"})
    other = create(client, "products", {"name": "B"})
    market = client.get("/api/marketplaces").json()[0]
    payload = {"product_id": product["id"], "marketplace_id": market["id"], "external_product_id": "sku"}
    mapping = create(client, endpoint, payload)
    for conflict in (
        {**payload, "external_product_id": "different"},
        {**payload, "product_id": other["id"]},
    ):
        response = client.post("/api/" + endpoint, json=conflict)
        assert response.status_code == 409
        assert response.json()["detail"]
    assert client.post("/api/" + endpoint, json={**payload, "product_id": 999, "external_product_id": "missing"}).status_code == 404
    assert client.post("/api/products", json={"name": " "}).status_code == 422
    assert client.get("/api/" + endpoint).json() == [mapping]
