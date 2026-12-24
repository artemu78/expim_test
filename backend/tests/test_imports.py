from test_catalog import create
from test_inventory import balances, line, receipt, setup_catalog
from test_finance import report
from test_accounting import close


def import_payload(warehouse, marketplace='ozon', external_id='same', posting_date='2026-12-05', **changes):
    common = {'warehouse_id': warehouse}
    if marketplace == 'ozon':
        payload = {**common, 'operation_date': '2026-12-05', 'sku': 'OZ-DEMO', 'quantity': 1,
                   'price_kopecks': 150000, 'commission_kopecks': 20000, 'delivery_kopecks': 10000}
    else:
        payload = {**common, 'sale_dt': '2026-12-05', 'nm_id': 'WB-DEMO', 'qty': 1,
                   'retail_price_kopecks': 170000, 'acquiring_kopecks': 22000, 'logistics_kopecks': 12000}
    return {'marketplace': marketplace, 'external_operation_id': external_id, 'posting_date': posting_date,
            'payload': {**payload, **changes}}


def submit(client, item):
    response = client.post('/api/imports', json=item)
    assert response.status_code == 200, response.text
    return response.json()


def setup_import(client, stock=10, map_oz=True):
    product, _, warehouse = setup_catalog(client)
    if map_oz:
        create(client, 'product-marketplace-mappings', {'product_id': product, 'marketplace_id': 1, 'external_product_id': 'OZ-DEMO'})
    create(client, 'product-marketplace-mappings', {'product_id': product, 'marketplace_id': 2, 'external_product_id': 'WB-DEMO'})
    document = create(client, 'receipts', receipt(warehouse, [line(product, stock, 80000)]))
    assert document['imported_operation_id'] is None
    return product, warehouse


def test_two_adapters_repeat_and_changed_version_after_close(client):
    product, warehouse = setup_import(client)
    payload = import_payload(warehouse)
    oz = submit(client, payload)
    assert oz['status'] == 'processed', oz
    assert oz['version'] == 1 and len(oz['payload_checksum']) == 64
    assert oz['sale']['imported_operation_id'] == oz['id']
    assert len(oz['stock_movements']) == 1
    assert len(oz['financial_operations']) == 4
    assert all(f['imported_operation_id'] == oz['id'] for f in oz['financial_operations'])
    assert submit(client, {**payload, 'posting_date': '2026-12-07'}) == oz
    wb = submit(client, import_payload(warehouse, 'wb'))
    assert wb['status'] == 'processed' and wb['version'] == 1
    assert wb['sale']['marketplace_id'] == 2
    assert wb['sale']['lines'][0]['product_id'] == product
    assert len(client.get('/api/sales').json()) == 2
    assert balances(client, warehouse, '2026-12-31')['products'][0]['quantity'] == 8
    close(client, '2026-12-31')
    december = report(client)
    december_stock = balances(client, warehouse, '2026-12-31')
    changed = import_payload(warehouse, posting_date='2027-01-02', quantity=2, commission_kopecks=40000)
    v2 = submit(client, changed)
    assert v2['status'] == 'processed', v2
    assert v2['version'] == 2 and v2['payload_checksum'] != oz['payload_checksum']
    assert v2['correction']['original_id'] == oz['sale']['id']
    assert [(m['quantity_delta']) for m in v2['stock_movements']] == [1, -2]
    assert len(v2['financial_operations']) == 8
    assert all(f['imported_operation_id'] == v2['id'] for f in v2['financial_operations'])
    assert report(client) == december
    assert balances(client, warehouse, '2026-12-31') == december_stock
    assert balances(client, warehouse, '2027-01-31')['products'][0]['quantity'] == 7
    january = report(client, '2027-01-01', '2027-01-31')['totals']
    assert january['revenue_kopecks'] == 150000 and january['commission_kopecks'] == 20000
    assert submit(client, payload) == oz  # late old content cannot undo v2
    assert submit(client, changed) == v2
    assert len(client.get('/api/imports').json()) == 3
    assert len(client.get('/api/sales').json()) == 3
    close(client, '2027-01-31')


def test_retry_after_mapping_and_failed_change_rollback(client):
    product, warehouse = setup_import(client, stock=3, map_oz=False)
    payload = import_payload(warehouse)
    failed = submit(client, payload)
    assert failed['status'] == 'error' and failed['can_retry'] and 'соответствия' in failed['error']
    assert client.get('/api/sales').json() == []
    create(client, 'product-marketplace-mappings', {'product_id': product, 'marketplace_id': 1, 'external_product_id': 'OZ-DEMO'})
    response = client.post(f"/api/imports/{failed['id']}/retry", json={'posting_date': '2026-12-05'})
    original = response.json()
    assert original['id'] == failed['id'] and original['status'] == 'processed'
    assert submit(client, payload) == original
    before = client.get('/api/financial-operations').json()
    stocks = balances(client, warehouse, '2026-12-31')
    change = import_payload(warehouse, quantity=5)
    failure = submit(client, change)
    assert failure['status'] == 'error' and 'Недостаточно товара' in failure['error']
    assert client.get('/api/financial-operations').json() == before
    assert balances(client, warehouse, '2026-12-31') == stocks
    assert client.get('/api/corrections').json() == []
    create(client, 'receipts', receipt(warehouse, [line(product, 4, 80000)]))
    changed = submit(client, change)
    assert changed['id'] == failure['id'] and changed['status'] == 'processed'
    assert len(client.get('/api/corrections').json()) == 1
    assert len(client.get('/api/imports').json()) == 2
    assert submit(client, change) == changed


def test_invalid_stale_version_and_closed_first_posting(client):
    _, warehouse = setup_import(client)
    bad = submit(client, import_payload(warehouse, quantity=0))
    assert bad['status'] == 'error' and 'quantity' in bad['error']
    close(client, '2026-12-31')
    item = import_payload(warehouse)
    closed = submit(client, item)
    assert closed['status'] == 'error' and 'Период закрыт' in closed['error']
    assert not submit(client, import_payload(warehouse, quantity=0))['can_retry']
    assert client.post(f"/api/imports/{bad['id']}/retry", json={'posting_date': '2027-01-02'}).status_code == 409
    current = submit(client, {**item, 'posting_date': '2027-01-02'})
    assert current['id'] == closed['id'] and current['status'] == 'processed'
    assert report(client)['totals']['revenue_kopecks'] == 0


def test_return_dependent_import_correction_is_visible_error(client):
    _, warehouse = setup_import(client)
    original = submit(client, import_payload(warehouse))
    create(client, 'returns', {'warehouse_id': warehouse, 'sale_line_id': original['sale']['lines'][0]['id'],
        'source_date': '2026-12-06', 'posting_date': '2026-12-06'})
    before = client.get('/api/financial-operations').json()
    failed = submit(client, import_payload(warehouse, posting_date='2026-12-07', quantity=2))
    assert failed['status'] == 'error' and 'зависимые возвраты' in failed['error']
    assert client.get('/api/financial-operations').json() == before
    assert client.get('/api/corrections').json() == []


def test_manual_expense_survives_multiple_import_corrections(client):
    _, warehouse = setup_import(client)
    original = submit(client, import_payload(warehouse))
    manual = create(client, 'expenses', {'operation_type': 'advertising', 'source_date': '2026-12-05',
        'posting_date': '2026-12-05', 'sale_line_id': original['sale']['lines'][0]['id'], 'amount_kopecks': 1000})
    assert manual['imported_operation_id'] is None
    for qty in (2, 3):
        current = submit(client, import_payload(warehouse, quantity=qty, commission_kopecks=qty*20000))
        assert current['status'] == 'processed', current
        assert all(row['imported_operation_id'] == current['id'] for row in current['financial_operations'])
        kept = [row for row in current['financial_operations'] if row['carried_from_id'] is not None]
        assert len(kept) == 1 and kept[0]['amount_kopecks'] == -1000
        assert report(client)['totals']['advertising_kopecks'] == 1000
        assert report(client)['totals']['commission_kopecks'] == qty*20000
