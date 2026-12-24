from yoyo import step

__depends__ = {"006_returns"}

steps = [
    step("""CREATE TABLE corrections (
        id INTEGER PRIMARY KEY,
        kind TEXT NOT NULL CHECK(kind IN ('sales', 'receipts', 'expenses')),
        original_id INTEGER NOT NULL,
        replacement_id INTEGER NOT NULL,
        posting_date TEXT NOT NULL,
        UNIQUE(kind, original_id), UNIQUE(kind, replacement_id)
    )""", "DROP TABLE corrections"),
    step("CREATE UNIQUE INDEX financial_operations_reversal ON financial_operations(reversal_of_id) WHERE reversal_of_id IS NOT NULL",
         "DROP INDEX financial_operations_reversal"),
]
