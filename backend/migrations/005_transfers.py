from yoyo import step

__depends__ = {"004_finance_reporting"}

steps = [
    step("CREATE INDEX stock_movements_operation ON stock_movements (operation_id)",
         "DROP INDEX stock_movements_operation"),
    step("CREATE UNIQUE INDEX stock_movements_reversal ON stock_movements (reversal_of_id) WHERE reversal_of_id IS NOT NULL",
         "DROP INDEX stock_movements_reversal"),
]
