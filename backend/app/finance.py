from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from .accounting import require_open_period
from .catalog import Error
from .db import connect
from .inventory import Quantity, BatchBalance, batch_balances
from .sales import FinancialOperation, write_financial_operation

ExpenseType = Literal["commission", "logistics", "advertising"]
ExpenseAmount = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]


class ExpenseCreate(BaseModel):
    operation_type: ExpenseType
    source_date: date
    posting_date: date
    sale_line_id: Quantity
    amount_kopecks: ExpenseAmount

    @model_validator(mode="after")
    def check_dates(self):
        if self.posting_date < self.source_date:
            raise ValueError("Дата проводки не может быть раньше исходной даты.")
        return self


class Totals(BaseModel):
    revenue_kopecks: int
    cost_kopecks: int
    commission_kopecks: int
    logistics_kopecks: int
    advertising_kopecks: int
    expenses_kopecks: int
    profit_kopecks: int
    margin_percent: float | None


class GroupTotals(Totals):
    id: int
    name: str


class ReportOperation(FinancialOperation):
    sale_id: int
    product_id: int
    product_name: str
    marketplace_id: int
    marketplace_name: str


class ReportBatch(BatchBalance):
    warehouse_id: int
    warehouse_name: str
    product_name: str


class FinancialReport(BaseModel):
    date_from: date
    date_to: date
    totals: Totals
    stock_value_kopecks: int
    by_product: list[GroupTotals]
    by_marketplace: list[GroupTotals]
    operations: list[ReportOperation]
    stock_batches: list[ReportBatch]


router = APIRouter(prefix="/api", tags=["Расходы и отчётность"])


def post_expense(db, item: ExpenseCreate, imported_operation_id=None, carried_from_id=None):
    require_open_period(db, item.posting_date)
    if db.execute("SELECT 1 FROM sale_lines WHERE id = ?", (item.sale_line_id,)).fetchone() is None:
        raise HTTPException(404, "Строка продажи не найдена.")
    if db.execute("""SELECT 1 FROM corrections c JOIN sale_lines l ON l.sale_id = c.original_id
        WHERE c.kind = 'sales' AND l.id = ?""", (item.sale_line_id,)).fetchone():
        raise HTTPException(409, "Продажа исправлена; используйте действующую строку продажи.")
    operation_id = write_financial_operation(
        db, item.operation_type, item.source_date, item.posting_date,
        item.sale_line_id, -item.amount_kopecks, imported_operation_id=imported_operation_id, carried_from_id=carried_from_id,
    )
    return dict(db.execute("SELECT * FROM financial_operations WHERE id = ?", (operation_id,)).fetchone())


@router.post("/expenses", response_model=FinancialOperation, status_code=201, responses={404: {"model": Error}, 409: {"model": Error}})
def create_expense(request: Request, item: ExpenseCreate):
    with connect(request.app.state.db_path) as db:
        return post_expense(db, item)


@router.get("/expenses", response_model=list[FinancialOperation])
def expenses(request: Request, sale_line_id: int | None = None):
    with connect(request.app.state.db_path) as db:
        return [dict(row) for row in db.execute(
            """SELECT * FROM financial_operations
               WHERE operation_type IN ('commission', 'logistics', 'advertising')
               AND (? IS NULL OR sale_line_id = ?) ORDER BY posting_date, id""",
            (sale_line_id, sale_line_id),
        )]


# Report source query: every posting retains its line, product and marketplace.
# Fetch once within a read transaction; both groupings and details use the same rows.
REPORT_SQL = """
    SELECT f.*, s.id AS sale_id, p.id AS product_id, p.name AS product_name,
           m.id AS marketplace_id, m.name AS marketplace_name
    FROM financial_operations f
    JOIN sale_lines l ON l.id = f.sale_line_id
    JOIN sales s ON s.id = l.sale_id
    JOIN products p ON p.id = l.product_id
    JOIN marketplaces m ON m.id = s.marketplace_id
    WHERE f.posting_date BETWEEN ? AND ?
    ORDER BY f.posting_date, f.id
"""


def totals(operations):
    amounts = dict.fromkeys(("revenue", "cogs", "commission", "logistics", "advertising"), 0)
    for operation in operations:
        amounts[operation["operation_type"]] += operation["amount_kopecks"]
    revenue = amounts["revenue"]
    profit = sum(amounts.values())
    return {
        "revenue_kopecks": revenue, "cost_kopecks": -amounts["cogs"],
        "commission_kopecks": -amounts["commission"], "logistics_kopecks": -amounts["logistics"],
        "advertising_kopecks": -amounts["advertising"],
        "expenses_kopecks": -sum(amounts[key] for key in ("commission", "logistics", "advertising")),
        "profit_kopecks": profit, "margin_percent": profit / revenue * 100 if revenue else None,
    }


def group_totals(operations, dimension):
    groups = {}
    for operation in operations:
        key = (operation[dimension + "_id"], operation[dimension + "_name"])
        groups.setdefault(key, []).append(operation)
    return [{"id": key[0], "name": key[1], **totals(rows)} for key, rows in sorted(groups.items())]


@router.get("/financial-report", response_model=FinancialReport, responses={422: {"model": Error}})
def financial_report(request: Request, date_from: date, date_to: date):
    if date_from > date_to:
        raise HTTPException(422, "Начало периода не может быть позже окончания.")
    with connect(request.app.state.db_path) as db:
        db.execute("BEGIN")
        operations = [dict(row) for row in db.execute(REPORT_SQL, (date_from.isoformat(), date_to.isoformat()))]
        products = {row["id"]: row["name"] for row in db.execute("SELECT id, name FROM products")}
        batches = []
        for warehouse in db.execute("SELECT id, name FROM warehouses ORDER BY id"):
            for batch in batch_balances(db, warehouse["id"], date_to):
                batches.append({
                    **batch, "warehouse_id": warehouse["id"], "warehouse_name": warehouse["name"],
                    "product_name": products[batch["product_id"]],
                    "value_kopecks": batch["quantity"] * batch["unit_cost_kopecks"],
                })
        return {
            "date_from": date_from, "date_to": date_to, "totals": totals(operations),
            "stock_value_kopecks": sum(batch["value_kopecks"] for batch in batches),
            "by_product": group_totals(operations, "product"),
            "by_marketplace": group_totals(operations, "marketplace"),
            "operations": operations, "stock_batches": batches,
        }
