from yoyo import step

__depends__ = {"005_transfers"}

steps = [
    step("""CREATE TABLE returns (
        id INTEGER PRIMARY KEY,
        sale_line_id INTEGER NOT NULL REFERENCES sale_lines(id),
        warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
        source_date TEXT NOT NULL,
        posting_date TEXT NOT NULL
    )""", "DROP TABLE returns"),
    step("CREATE INDEX returns_sale_line ON returns (sale_line_id)", "DROP INDEX returns_sale_line"),
    step("ALTER TABLE stock_movements ADD COLUMN return_id INTEGER REFERENCES returns(id)",
         "ALTER TABLE stock_movements DROP COLUMN return_id"),
    step("ALTER TABLE financial_operations ADD COLUMN return_id INTEGER REFERENCES returns(id)",
         "ALTER TABLE financial_operations DROP COLUMN return_id"),
]
