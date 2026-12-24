from fastapi.testclient import TestClient

from app.db import connect
from app.demo import load_demo
from app.main import create_app


def test_demo_is_persistent_and_idempotent(tmp_path):
    path = tmp_path / 'demo.sqlite'
    assert load_demo(path)
    with TestClient(create_app(path)) as client:
        endpoints = ('products', 'warehouses', 'product-marketplace-mappings', 'receipts', 'sales', 'financial-operations')
        snapshot = {name: client.get('/api/' + name).json() for name in endpoints}
        assert len(snapshot['receipts']) == len(snapshot['sales']) == 3
        assert len(snapshot['financial-operations']) == 15
        assert len(snapshot['product-marketplace-mappings']) == 4
        report = client.get('/api/financial-report?date_from=2026-12-01&date_to=2026-12-31').json()
        assert report['totals']['profit_kopecks'] == 161000
        assert report['stock_value_kopecks'] == 280000
        added = client.post('/api/products', json={'name': 'Пользовательский товар'}).json()
        snapshot['products'].append(added)
        warehouse = snapshot['warehouses'][0]['id']
        receipt = client.post('/api/receipts', json={'warehouse_id': warehouse, 'source_date': '2027-01-01',
            'posting_date': '2027-01-01', 'lines': [{'product_id': added['id'], 'quantity': 1, 'unit_cost_kopecks': 100}]}).json()
        assert 'id' in receipt
        snapshot['receipts'].insert(0, receipt)
    with connect(path) as db:
        movements = [dict(row) for row in db.execute('SELECT * FROM stock_movements ORDER BY id')]
        assert len(movements) == 8  # Three receipts, four FIFO allocations and a user receipt.
    assert not load_demo(path)
    with connect(path) as db:
        assert [dict(row) for row in db.execute('SELECT * FROM stock_movements ORDER BY id')] == movements
    with TestClient(create_app(path)) as client:
        for name in endpoints:
            assert client.get('/api/' + name).json() == snapshot[name]
        assert client.get('/api/financial-report?date_from=2026-12-01&date_to=2026-12-31').json() == report
