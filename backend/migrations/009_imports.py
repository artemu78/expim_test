from yoyo import step

__depends__ = {'008_accounting'}

steps = [
    step('''CREATE TABLE imported_operations (
        id INTEGER PRIMARY KEY,
        marketplace_id INTEGER NOT NULL REFERENCES marketplaces(id),
        external_operation_id TEXT NOT NULL,
        version INTEGER NOT NULL CHECK(version > 0),
        payload TEXT NOT NULL,
        payload_checksum TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('pending', 'processed', 'error')),
        posting_date TEXT NOT NULL,
        error TEXT,
        UNIQUE(marketplace_id, external_operation_id, version),
        UNIQUE(marketplace_id, external_operation_id, payload_checksum)
    )''', 'DROP TABLE imported_operations'),
    *[step(f'ALTER TABLE {table} ADD COLUMN imported_operation_id INTEGER REFERENCES imported_operations(id)',
           f'ALTER TABLE {table} DROP COLUMN imported_operation_id')
      for table in ('receipts', 'sales', 'returns', 'financial_operations')],
    step('ALTER TABLE financial_operations ADD COLUMN carried_from_id INTEGER REFERENCES financial_operations(id)',
         'ALTER TABLE financial_operations DROP COLUMN carried_from_id'),
    step('CREATE INDEX sales_import_idx ON sales(imported_operation_id)', 'DROP INDEX sales_import_idx'),
    step('CREATE INDEX finance_import_idx ON financial_operations(imported_operation_id)', 'DROP INDEX finance_import_idx'),
]
