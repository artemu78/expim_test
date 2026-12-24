from yoyo import step

__depends__ = {"001_catalog"}

steps = [
    step("""CREATE TABLE receipts (
        id INTEGER PRIMARY KEY,
        source_date TEXT NOT NULL,
        posting_date TEXT NOT NULL,
        warehouse_id INTEGER NOT NULL REFERENCES warehouses(id)
    )""", "DROP TABLE receipts"),
    step("""CREATE TABLE receipt_lines (
        id INTEGER PRIMARY KEY,
        receipt_id INTEGER NOT NULL REFERENCES receipts(id),
        product_id INTEGER NOT NULL REFERENCES products(id),
        quantity INTEGER NOT NULL CHECK(typeof(quantity) = 'integer' AND quantity > 0),
        unit_cost_kopecks INTEGER NOT NULL CHECK(typeof(unit_cost_kopecks) = 'integer' AND unit_cost_kopecks >= 0)
    )""", "DROP TABLE receipt_lines"),
    step("""CREATE TABLE stock_movements (
        id INTEGER PRIMARY KEY,
        batch_id INTEGER NOT NULL REFERENCES receipt_lines(id),
        warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
        posting_date TEXT NOT NULL,
        quantity_delta INTEGER NOT NULL CHECK(typeof(quantity_delta) = 'integer' AND quantity_delta != 0),
        operation_id TEXT NOT NULL,
        receipt_line_id INTEGER REFERENCES receipt_lines(id),
        reversal_of_id INTEGER REFERENCES stock_movements(id)
    )""", "DROP TABLE stock_movements"),
    step("""CREATE INDEX stock_movements_warehouse_date_batch
        ON stock_movements (warehouse_id, posting_date, batch_id)""",
        "DROP INDEX stock_movements_warehouse_date_batch"),
]
