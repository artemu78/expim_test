from yoyo import step

__depends__ = {"002_receipts"}

steps = [
    step("""CREATE TABLE sales (
        id INTEGER PRIMARY KEY,
        source_date TEXT NOT NULL,
        posting_date TEXT NOT NULL,
        marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
        warehouse_id INTEGER NOT NULL REFERENCES warehouses(id)
    )""", "DROP TABLE sales"),
    step("""CREATE TABLE sale_lines (
        id INTEGER PRIMARY KEY,
        sale_id INTEGER NOT NULL REFERENCES sales(id),
        product_id INTEGER NOT NULL REFERENCES products(id),
        quantity INTEGER NOT NULL CHECK(typeof(quantity) = 'integer' AND quantity > 0),
        unit_price_kopecks INTEGER NOT NULL CHECK(typeof(unit_price_kopecks) = 'integer' AND unit_price_kopecks >= 0)
    )""", "DROP TABLE sale_lines"),
    step("""CREATE TABLE sale_allocations (
        id INTEGER PRIMARY KEY,
        sale_line_id INTEGER NOT NULL REFERENCES sale_lines(id),
        batch_id INTEGER NOT NULL REFERENCES receipt_lines(id),
        quantity INTEGER NOT NULL CHECK(typeof(quantity) = 'integer' AND quantity > 0),
        cost_kopecks INTEGER NOT NULL CHECK(typeof(cost_kopecks) = 'integer' AND cost_kopecks >= 0)
    )""", "DROP TABLE sale_allocations"),
    step("ALTER TABLE stock_movements ADD COLUMN sale_allocation_id INTEGER REFERENCES sale_allocations(id)",
         "ALTER TABLE stock_movements DROP COLUMN sale_allocation_id"),
    step("""CREATE TABLE financial_operations (
        id INTEGER PRIMARY KEY,
        operation_type TEXT NOT NULL CHECK(operation_type IN ('revenue', 'cogs', 'commission', 'logistics', 'advertising')),
        posting_date TEXT NOT NULL,
        source_date TEXT NOT NULL,
        sale_line_id INTEGER NOT NULL REFERENCES sale_lines(id),
        amount_kopecks INTEGER NOT NULL CHECK(typeof(amount_kopecks) = 'integer'),
        reversal_of_id INTEGER REFERENCES financial_operations(id)
    )""", "DROP TABLE financial_operations"),
]
