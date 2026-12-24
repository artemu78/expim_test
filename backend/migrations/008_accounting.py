from yoyo import step

__depends__ = {"007_corrections"}

steps = [
    step("""CREATE TABLE accounting_settings (
        id INTEGER PRIMARY KEY CHECK(id = 1),
        last_closed_date TEXT
    )""", "DROP TABLE accounting_settings"),
    step("INSERT INTO accounting_settings(id, last_closed_date) VALUES (1, NULL)",
         "DELETE FROM accounting_settings WHERE id = 1"),
]
