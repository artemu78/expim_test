import pytest

from app.db import connect
from test_catalog import create
from test_inventory import balances, line, receipt, setup_catalog
from test_sales import sale, sale_line
from test_finance import expense, report
from test_transfers import transfer_line, transfer_payload


def close(client, boundary):
    response = client.post('/api/accounting/close', json={'close_date': boundary})
    assert response.status_code == 200, response.text
    return response.json()


def test_closure_guards_all_manual_postings_and_open_correction(client):
    a, b, warehouse = setup_catalog(client)
    other = create(client, 'warehouses', {'name': 'ПВЗ'})['id']
    received = create(client, 'receipts', receipt(warehouse, [line(a, 10, 80000)]))
    unused = create(client, 'receipts', receipt(warehouse, [line(b, 2, 100000)]))
    sold = create(client, 'sales', sale(warehouse, [sale_line(a, 2)]))
    another = create(client, 'sales', sale(warehouse, [sale_line(a, 1)]))
    original_expense = create(client, 'expenses', expense(sold['lines'][0]['id'], '2026-12-03', amount=1000))
    transfer = create(client, 'transfers', transfer_payload(warehouse, other, [transfer_line(a, 1)]))
    assert client.get('/api/accounting').json() == {'last_closed_date': None}
    assert close(client, '2026-12-31') == {'last_closed_date': '2026-12-31'}
    before = report(client)
    stock = balances(client, warehouse, '2026-12-31')
    closed = '2026-12-31'
    assert client.post('/api/accounting/close', json={'close_date': closed}).status_code == 409
    assert client.post('/api/accounting/close', json={'close_date': '2026-12-01'}).status_code == 409
    expense_payload = {**expense(sold['lines'][0]['id'], '2026-12-03'), 'posting_date': closed}
    sale_payload = {**sale(warehouse, [sale_line(a, 3)]), 'posting_date': closed}
    receipt_payload = receipt(warehouse, [line(b, 4, 100)], posting_date=closed)
    return_payload = {'sale_line_id': another['lines'][0]['id'], 'warehouse_id': other,
                      'source_date': closed, 'posting_date': closed}
    for path, payload in [
        ('receipts', receipt_payload),
        ('sales', sale_payload),
        ('expenses', expense_payload),
        ('transfers', transfer_payload(warehouse, other, [transfer_line(a, 1)], closed)),
        (f"transfers/{transfer['operation_id']}/reverse", {'posting_date': closed}),
        ('returns', return_payload),
        (f"receipts/{unused['id']}/correct", receipt_payload),
        (f"sales/{sold['id']}/correct", sale_payload),
        (f"expenses/{original_expense['id']}/correct", expense_payload),
    ]:
        response = client.post('/api/' + path, json=payload)
        assert response.status_code == 409, (path, response.text)
        assert 'Период закрыт' in response.json()['detail'], path
    assert report(client) == before
    assert balances(client, warehouse, closed) == stock
    assert client.get('/api/corrections').json() == []
    assert client.get('/api/receipts').json() == [unused, received]
    # The source date remains in December while both new postings are January.
    sale_payload['posting_date'] = '2027-01-02'
    sale_payload['lines'][0]['quantity'] = 999
    assert client.post(f"/api/sales/{sold['id']}/correct", json=sale_payload).status_code == 409
    assert client.get('/api/corrections').json() == []
    assert report(client, '2027-01-01', '2027-01-31')['totals']['revenue_kopecks'] == 0
    sale_payload['lines'][0]['quantity'] = 3
    correction = create(client, f"sales/{sold['id']}/correct", sale_payload)
    replacement = client.get(f"/api/sales/{correction['replacement_id']}").json()
    assert replacement['source_date'] == sold['source_date']
    assert replacement['posting_date'] == '2027-01-02'
    assert client.get(f"/api/sales/{another['id']}").json() == another
    assert client.get(f"/api/sales/{sold['id']}").json() == sold
    assert report(client) == before
    assert balances(client, warehouse, closed) == stock
    assert client.post(f"/api/sales/{sold['id']}/correct", json=sale_payload).status_code == 409
    create(client, 'returns', {**return_payload, 'posting_date': '2027-01-03'})
    assert close(client, '2027-01-31') == {'last_closed_date': '2027-01-31'}


@pytest.mark.parametrize('damage, message', [
    ("UPDATE stock_movements SET quantity_delta = -10 WHERE id = 1", "отрицательный остаток"),
    ("UPDATE sale_allocations SET quantity = quantity - 1", "распределение"),
    ("UPDATE financial_operations SET amount_kopecks = 0 WHERE operation_type = 'cogs'", "Себестоимость"),
    ("DELETE FROM financial_operations WHERE operation_type = 'cogs'", "Себестоимость"),
])
def test_validation_prevents_closing_damaged_ledger(client, damage, message):
    a, _, warehouse = setup_catalog(client)
    create(client, 'receipts', receipt(warehouse, [line(a, 10, 80000)]))
    create(client, 'sales', sale(warehouse, [sale_line(a, 2)]))
    # Only fixture corruption uses direct SQL; the closing and all normal postings use the API.
    with connect(client.app.state.db_path) as db:
        db.execute(damage)
    failed = client.post('/api/accounting/close', json={'close_date': '2026-12-31'})
    assert failed.status_code == 409
    assert message in failed.json()['detail']
    assert client.get('/api/accounting').json() == {'last_closed_date': None}


def test_negative_on_intermediate_day_blocks_closure_even_if_end_positive(client):
    a, _, warehouse = setup_catalog(client)
    create(client, 'receipts', receipt(warehouse, [line(a, 10, 80000)]))
    with connect(client.app.state.db_path) as db:
        db.execute("INSERT INTO stock_movements(batch_id, warehouse_id, posting_date, quantity_delta, operation_id) VALUES (1, ?, '2026-12-02', -11, 'test-out'), (1, ?, '2026-12-03', 11, 'test-in')", (warehouse, warehouse))
    assert balances(client, warehouse, '2026-12-31')['total_value_kopecks'] == 800000
    assert client.post('/api/accounting/close', json={'close_date': '2026-12-31'}).status_code == 409


@pytest.mark.parametrize('damage', [
    "DELETE FROM financial_operations WHERE operation_type = 'cogs' AND reversal_of_id IS NOT NULL",
    "UPDATE financial_operations SET amount_kopecks = 0 WHERE operation_type = 'cogs' AND reversal_of_id IS NOT NULL",
    "DELETE FROM stock_movements WHERE reversal_of_id IS NOT NULL",
])
def test_accounting_rejects_damaged_sale_reversal(client, damage):
    a, _, warehouse = setup_catalog(client)
    create(client, 'receipts', receipt(warehouse, [line(a, 10, 80000)]))
    sold = create(client, 'sales', sale(warehouse, [sale_line(a, 2)]))
    close(client, '2026-12-31')
    payload = {**sale(warehouse, [sale_line(a, 1)]), 'posting_date': '2027-01-02'}
    create(client, f"sales/{sold['id']}/correct", payload)
    with connect(client.app.state.db_path) as db:
        db.execute(damage)
    failed = client.post('/api/accounting/close', json={'close_date': '2027-01-31'})
    assert failed.status_code == 409, failed.text
    assert client.get('/api/accounting').json() == {'last_closed_date': '2026-12-31'}
