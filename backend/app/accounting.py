from datetime import date

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .catalog import Error
from .db import connect


class AccountingSettings(BaseModel):
    last_closed_date: date | None


class ClosePeriod(BaseModel):
    close_date: date


router = APIRouter(prefix="/api/accounting", tags=["Учёт"])


def settings(db):
    return dict(db.execute("SELECT last_closed_date FROM accounting_settings WHERE id = 1").fetchone())


def require_open_period(db, posting_date: date):
    # Read the boundary under the same write lock as the posting and closure.
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    boundary = settings(db)["last_closed_date"]
    if boundary is not None and posting_date.isoformat() <= boundary:
        raise HTTPException(409, f"Период закрыт по {boundary} включительно. Выберите более позднюю дату проводки.")


# Check daily cumulative balances, including any previous negative balance
# recovered before the requested boundary. Dates are the ledger's time unit.
NEGATIVE_BALANCE = """
    WITH daily AS (
        SELECT warehouse_id, batch_id, posting_date, SUM(quantity_delta) AS change
        FROM stock_movements WHERE posting_date <= :boundary
        GROUP BY warehouse_id, batch_id, posting_date
    ), balances AS (
        SELECT SUM(change) OVER (
            PARTITION BY warehouse_id, batch_id ORDER BY posting_date
        ) AS balance FROM daily
    )
    SELECT 1 FROM balances WHERE balance < 0 LIMIT 1
"""

INCOMPLETE_ALLOCATIONS = """
    SELECT 1 FROM sale_lines l JOIN sales s ON l.sale_id = s.id
    WHERE s.posting_date <= :boundary AND (
        l.quantity != (SELECT COALESCE(SUM(a.quantity), 0)
                       FROM sale_allocations a WHERE a.sale_line_id = l.id)
        OR EXISTS (
            SELECT 1 FROM sale_allocations a
            JOIN receipt_lines b ON b.id = a.batch_id
            WHERE a.sale_line_id = l.id AND (
                b.product_id != l.product_id OR a.cost_kopecks != a.quantity * b.unit_cost_kopecks
                OR 1 != (SELECT COUNT(*) FROM stock_movements m
                         WHERE m.sale_allocation_id = a.id AND m.reversal_of_id IS NULL)
                OR NOT EXISTS (
                    SELECT 1 FROM stock_movements m
                    WHERE m.sale_allocation_id = a.id AND m.reversal_of_id IS NULL
                    AND m.batch_id = a.batch_id AND m.warehouse_id = s.warehouse_id
                    AND m.posting_date = s.posting_date AND m.quantity_delta = -a.quantity
                )
            )
        )
    ) LIMIT 1
"""

# The expected COGS ledger has one posting per original sale line, one per
# return, and one exact opposite posting per sale correction in the period.
# Grouping by origin and reversal basis detects missing, duplicate and stray rows.
INCONSISTENT_COST = """
    WITH costs AS (
        SELECT l.id AS sale_line_id, s.id AS sale_id, s.posting_date, s.source_date,
               COALESCE(SUM(a.cost_kopecks), 0) AS cost
        FROM sale_lines l JOIN sales s ON s.id = l.sale_id
        LEFT JOIN sale_allocations a ON a.sale_line_id = l.id
        GROUP BY l.id
    ), expected AS (
        SELECT sale_line_id, NULL AS return_id, NULL AS reversal_of_id,
               posting_date, source_date, -cost AS amount_kopecks FROM costs
        UNION ALL
        SELECT c.sale_line_id, r.id, NULL, r.posting_date, r.source_date, c.cost
        FROM returns r JOIN costs c ON c.sale_line_id = r.sale_line_id
        UNION ALL
        SELECT c.sale_line_id, NULL, f.id, correction.posting_date, c.source_date, c.cost
        FROM corrections correction JOIN costs c ON c.sale_id = correction.original_id
        JOIN financial_operations f ON f.sale_line_id = c.sale_line_id
            AND f.operation_type = 'cogs' AND f.return_id IS NULL AND f.reversal_of_id IS NULL
        WHERE correction.kind = 'sales'
    ), actual AS (
        SELECT sale_line_id, return_id, reversal_of_id, posting_date, source_date,
               amount_kopecks FROM financial_operations WHERE operation_type = 'cogs'
    ), differences AS (
        SELECT *, SUM(delta) AS difference FROM (
            SELECT *, 1 AS delta FROM expected WHERE posting_date <= :boundary
            UNION ALL
            SELECT *, -1 AS delta FROM actual WHERE posting_date <= :boundary
        ) GROUP BY sale_line_id, return_id, reversal_of_id, posting_date, source_date, amount_kopecks
    )
    SELECT 1 FROM differences WHERE difference != 0 LIMIT 1
"""

INCONSISTENT_STOCK_REVERSAL = """
    SELECT 1 FROM stock_movements r JOIN stock_movements m ON m.id = r.reversal_of_id
    WHERE r.posting_date <= :boundary AND (
        r.batch_id != m.batch_id OR r.warehouse_id != m.warehouse_id
        OR r.quantity_delta != -m.quantity_delta OR r.posting_date < m.posting_date
    ) LIMIT 1
"""

MISSING_SALE_REVERSAL = """
    SELECT 1 FROM corrections c JOIN sale_lines l ON l.sale_id = c.original_id
    JOIN sale_allocations a ON a.sale_line_id = l.id
    JOIN stock_movements m ON m.sale_allocation_id = a.id AND m.reversal_of_id IS NULL
    WHERE c.kind = 'sales' AND c.posting_date <= :boundary AND NOT EXISTS (
        SELECT 1 FROM stock_movements r WHERE r.reversal_of_id = m.id
        AND r.posting_date = c.posting_date
    ) LIMIT 1
"""


def close_period(db, close_date: date):
    require_open_period(db, close_date)
    boundary = close_date.isoformat()
    checks = [
        (NEGATIVE_BALANCE, "Обнаружен отрицательный остаток партии на складе."),
        (INCOMPLETE_ALLOCATIONS, "Неполное или неверное распределение продажи по партиям FIFO."),
        (INCONSISTENT_COST, "Себестоимость не соответствует распределениям и сторно."),
        (INCONSISTENT_STOCK_REVERSAL, "Складское сторно не соответствует исходному движению."),
        (MISSING_SALE_REVERSAL, "Отсутствует складское сторно продажи."),
    ]
    for query, message in checks:
        if db.execute(query, {"boundary": boundary}).fetchone():
            raise HTTPException(409, f"Закрытие периода невозможно. {message}")
    db.execute("UPDATE accounting_settings SET last_closed_date = ? WHERE id = 1", (boundary,))
    return settings(db)


@router.get("", response_model=AccountingSettings)
def get_accounting(request: Request):
    with connect(request.app.state.db_path) as db:
        return settings(db)


@router.post("/close", response_model=AccountingSettings, responses={409: {"model": Error}})
def close_accounting(request: Request, item: ClosePeriod):
    with connect(request.app.state.db_path) as db:
        return close_period(db, item.close_date)
