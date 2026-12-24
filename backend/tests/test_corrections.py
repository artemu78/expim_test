from test_catalog import create
from test_inventory import balances, line, receipt, setup_catalog
from test_sales import sale, sale_line
from test_finance import expense, report


def test_sale_correction_exact_reversal_and_new_fifo(client):
    a, _, warehouse = setup_catalog(client)
    early = create(client, 'receipts', receipt(warehouse, [line(a, 2, 80000)]))
    late = create(client, 'receipts', receipt(warehouse, [line(a, 4, 100000)], '2026-12-02', '2026-12-02'))
    original = create(client, 'sales', sale(warehouse, [sale_line(a, 3)]))
    other = create(client, 'sales', sale(warehouse, [sale_line(a, 1)], posting_date='2026-12-04'))
    cost = create(client, 'expenses', expense(original['lines'][0]['id'], '2026-12-03', amount=1000))
    before = report(client)
    # A previously unavailable older batch joins FIFO on the correction date.
    older = create(client, 'receipts', receipt(warehouse, [line(a, 1, 70000)], '2026-11-30', '2027-01-01'))
    payload = {**sale(warehouse, [sale_line(a, 2, 200000)]), 'posting_date': '2027-01-02'}
    correction = create(client, f"sales/{original['id']}/correct", payload)
    assert correction['original_id'] == original['id']
    assert [(row['batch_id'], row['quantity_delta']) for row in correction['stock_reversals']] == [
        (early['lines'][0]['id'], 2), (late['lines'][0]['id'], 1)]
    assert all(row['reversal_of_id'] for row in correction['stock_reversals'])
    ledger = client.get('/api/financial-operations').json()
    for reversed_row in correction['financial_reversals']:
        initial = next(row for row in ledger if row['id'] == reversed_row['reversal_of_id'])
        assert reversed_row['amount_kopecks'] == -initial['amount_kopecks']
        assert reversed_row['operation_type'] == initial['operation_type']
        assert reversed_row['source_date'] == initial['source_date']
    assert cost['id'] in [row['reversal_of_id'] for row in correction['financial_reversals']]
    replacement = client.get(f"/api/sales/{correction['replacement_id']}").json()
    assert replacement['source_date'] == original['source_date']
    assert [(row['batch_id'], row['quantity']) for row in replacement['lines'][0]['allocations']] == [
        (older['lines'][0]['id'], 1), (early['lines'][0]['id'], 1)]
    assert client.get(f"/api/sales/{original['id']}").json() == original
    assert client.get(f"/api/sales/{other['id']}").json() == other
    assert report(client) == before
    january = report(client, '2027-01-01', '2027-01-31')['totals']
    assert january['revenue_kopecks'] == -50000
    assert january['cost_kopecks'] == -110000
    assert january['expenses_kopecks'] == 0
    assert client.post(f"/api/sales/{original['id']}/correct", json=payload).status_code == 409
    assert client.get('/api/corrections').json() == [correction]
    assert client.get('/api/financial-operations').json() == ledger
    assert client.post('/api/returns', json={'sale_line_id': original['lines'][0]['id'], 'warehouse_id': warehouse,
        'source_date': '2027-01-03', 'posting_date': '2027-01-03'}).status_code == 409
    assert client.post('/api/expenses', json=expense(original['lines'][0]['id'], '2027-01-03')).status_code == 409


def test_sale_correction_failure_rolls_back_both_parts(client):
    a, _, warehouse = setup_catalog(client)
    create(client, 'receipts', receipt(warehouse, [line(a, 2, 100)]))
    original = create(client, 'sales', sale(warehouse, [sale_line(a, 1)]))
    before = report(client)
    payload = {**sale(warehouse, [sale_line(a, 3)]), 'posting_date': '2026-12-04'}
    assert client.post(f"/api/sales/{original['id']}/correct", json=payload).status_code == 409
    assert report(client) == before
    assert client.get('/api/sales').json() == [original]
    assert client.get('/api/corrections').json() == []


def test_expense_correction_and_receipt_dependency(client):
    a, b, warehouse = setup_catalog(client)
    original = create(client, 'receipts', receipt(warehouse, [line(a, 2, 100)]))
    payload = receipt(warehouse, [line(a, 3, 200)], posting_date='2026-12-02')
    corrected = create(client, f"receipts/{original['id']}/correct", payload)
    assert corrected['stock_reversals'][0]['quantity_delta'] == -2
    assert balances(client, warehouse, '2026-12-01')['total_value_kopecks'] == 200
    assert balances(client, warehouse, '2026-12-02')['total_value_kopecks'] == 600
    sold = create(client, 'sales', sale(warehouse, [sale_line(a, 1)]))
    before = report(client)
    assert client.post(f"/api/receipts/{corrected['replacement_id']}/correct", json=payload).status_code == 409
    assert report(client) == before
    original_expense = create(client, 'expenses', expense(sold['lines'][0]['id'], '2026-12-03', amount=6000))
    payload = {**expense(sold['lines'][0]['id'], '2026-12-03', amount=5000), 'posting_date': '2026-12-04'}
    corrected_expense = create(client, f"expenses/{original_expense['id']}/correct", payload)
    reversal = corrected_expense['financial_reversals'][0]
    assert reversal['amount_kopecks'] == 6000 and reversal['reversal_of_id'] == original_expense['id']
    assert report(client)['totals']['expenses_kopecks'] == 5000
    assert client.post(f"/api/expenses/{original_expense['id']}/correct", json=payload).status_code == 409
    assert client.get('/api/financial-operations').json()[2] == original_expense
