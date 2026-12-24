from yoyo import step

__depends__ = {"003_sales"}

steps = [
    step("CREATE INDEX financial_operations_by_date ON financial_operations (posting_date, id)",
         "DROP INDEX financial_operations_by_date"),
    step("CREATE INDEX financial_operations_by_line ON financial_operations (sale_line_id)",
         "DROP INDEX financial_operations_by_line"),
]
