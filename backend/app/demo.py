"""Load the December 2026 control example once, using the accounting services."""
from datetime import date

from .db import connect, database_path, migrate
from .finance import ExpenseCreate, post_expense
from .inventory import ReceiptCreate, post_receipt
from .sales import SaleCreate, post_sale

DATASET = 'control-example-2026-v1'
YEAR = 2026


def load_demo(path):
    migrate(path)
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM demo_datasets WHERE name = ?', (DATASET,)).fetchone():
            return False

        a, b = [db.execute('INSERT INTO products (name) VALUES (?)', (name,)).lastrowid
                for name in ('Товар А', 'Товар Б')]
        warehouse = db.execute('INSERT INTO warehouses (name) VALUES (?)', ('Основной склад (демо)',)).lastrowid
        platforms = {row['code']: row['id'] for row in db.execute('SELECT id, code FROM marketplaces')}
        for product, suffix in ((a, 'A'), (b, 'B')):
            for code, platform_id in platforms.items():
                db.execute('''INSERT INTO product_marketplace_mappings
                    (product_id, marketplace_id, external_product_id) VALUES (?, ?, ?)''',
                    (product, platform_id, f'EXPIM-DEMO-{code.upper()}-{suffix}'))

        for day, product, quantity, cost in ((1, a, 1, 80000), (3, a, 3, 100000), (4, b, 5, 60000)):
            day = date(YEAR, 12, day)
            post_receipt(db, ReceiptCreate(source_date=day, posting_date=day, warehouse_id=warehouse,
                lines=[{'product_id': product, 'quantity': quantity, 'unit_cost_kopecks': cost}]))

        for day, product, platform, quantity, price, expenses in (
            (5, a, 'ozon', 2, 150000, (30000, 10000, 15000)),
            (6, a, 'wb', 1, 150000, (15000, 5000, 10000)),
            (7, b, 'ozon', 2, 120000, (24000, 12000, 8000)),
        ):
            day = date(YEAR, 12, day)
            sale = post_sale(db, SaleCreate(source_date=day, posting_date=day, warehouse_id=warehouse,
                marketplace_id=platforms[platform],
                lines=[{'product_id': product, 'quantity': quantity, 'unit_price_kopecks': price}]))
            for kind, amount in zip(('commission', 'logistics', 'advertising'), expenses):
                post_expense(db, ExpenseCreate(operation_type=kind, source_date=day, posting_date=day,
                    sale_line_id=sale['lines'][0]['id'], amount_kopecks=amount))

        db.execute('INSERT INTO demo_datasets (name) VALUES (?)', (DATASET,))
    return True


if __name__ == '__main__':
    path = database_path()
    inserted = load_demo(path)
    print(f'{DATASET}: {"loaded" if inserted else "already loaded"} ({path})')
