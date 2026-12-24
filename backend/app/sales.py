import sqlite3
from datetime import date
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from .accounting import require_open_period
from .catalog import Error
from .db import connect
from .inventory import Money, Quantity, batch_balances


class SaleLineCreate(BaseModel):
    product_id: Quantity
    quantity: Quantity
    unit_price_kopecks: Money


class SaleCreate(BaseModel):
    source_date: date
    posting_date: date
    warehouse_id: Quantity
    marketplace_id: Quantity
    lines: Annotated[list[SaleLineCreate], Field(min_length=1)]

    @model_validator(mode="after")
    def check_dates(self):
        if self.posting_date < self.source_date:
            raise ValueError("Дата проводки не может быть раньше исходной даты.")
        return self


class SaleAllocation(BaseModel):
    id: int
    batch_id: int
    quantity: int
    cost_kopecks: int


class SaleLine(SaleLineCreate):
    id: int
    revenue_kopecks: int
    cost_kopecks: int
    allocations: list[SaleAllocation]


class Sale(SaleCreate):
    id: int
    imported_operation_id: int | None = None
    revenue_kopecks: int
    cost_kopecks: int
    lines: list[SaleLine]


class FinancialOperation(BaseModel):
    id: int
    operation_type: str
    posting_date: date
    source_date: date
    sale_line_id: int
    amount_kopecks: int
    reversal_of_id: int | None
    return_id: int | None
    imported_operation_id: int | None = None
    carried_from_id: int | None = None


router = APIRouter(prefix="/api", tags=["Продажи и финансовые проводки"])


def read_sale(db, sale_id: int):
    sale = db.execute("SELECT id, source_date, posting_date, warehouse_id, marketplace_id, imported_operation_id FROM sales WHERE id = ?", (sale_id,)).fetchone()
    if sale is None:
        raise HTTPException(404, "Продажа не найдена.")
    lines = []
    for row in db.execute("SELECT id, product_id, quantity, unit_price_kopecks FROM sale_lines WHERE sale_id = ? ORDER BY id", (sale_id,)):
        line = dict(row)
        allocations = [dict(allocation) for allocation in db.execute(
            "SELECT id, batch_id, quantity, cost_kopecks FROM sale_allocations WHERE sale_line_id = ? ORDER BY id", (line["id"],)
        )]
        lines.append({
            **line, "allocations": allocations,
            "revenue_kopecks": line["quantity"] * line["unit_price_kopecks"],
            "cost_kopecks": sum(allocation["cost_kopecks"] for allocation in allocations),
        })
    return {
        **dict(sale), "lines": lines,
        "revenue_kopecks": sum(line["revenue_kopecks"] for line in lines),
        "cost_kopecks": sum(line["cost_kopecks"] for line in lines),
    }


def check_future_balance(db, warehouse_id, batch_id, posting_date, future_balance):
    # Existing later movements must retain nonnegative balances after a backdated posting.
    later_rows = db.execute(
        """SELECT SUM(quantity_delta) AS delta FROM stock_movements
           WHERE warehouse_id = ? AND batch_id = ? AND posting_date > ?
           GROUP BY posting_date ORDER BY posting_date""",
        (warehouse_id, batch_id, posting_date.isoformat()),
    )
    for row in later_rows:
        future_balance += row["delta"]
        if future_balance < 0:
            raise HTTPException(409, "Списание нарушает остатки последующих операций. Выберите более позднюю дату проводки.")


def fifo_allocations(db, warehouse_id: int, product_id: int, posting_date: date, quantity: int):
    remaining = quantity
    allocations = []
    for batch in batch_balances(db, warehouse_id, posting_date, product_id):
        available = batch["quantity"]
        if available <= 0:
            continue
        consumed = min(remaining, available)
        check_future_balance(db, warehouse_id, batch["batch_id"], posting_date, available - consumed)
        allocations.append((batch["batch_id"], consumed, consumed * batch["unit_cost_kopecks"]))
        remaining -= consumed
        if remaining == 0:
            return allocations
    raise HTTPException(409, f"Недостаточно товара № {product_id} на складе: не хватает {remaining} ед.")


def write_financial_operation(db, operation_type, source_date, posting_date, sale_line_id, amount_kopecks, return_id=None, imported_operation_id=None, carried_from_id=None):
    if not -(2**63) <= amount_kopecks <= 2**63 - 1:
        raise HTTPException(422, "Сумма превышает допустимый диапазон.")
    return db.execute(
        """INSERT INTO financial_operations
           (operation_type, source_date, posting_date, sale_line_id, amount_kopecks, return_id, imported_operation_id, carried_from_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (operation_type, source_date.isoformat(), posting_date.isoformat(), sale_line_id, amount_kopecks, return_id, imported_operation_id, carried_from_id),
    ).lastrowid


def post_sale(db, item: SaleCreate, imported_operation_id=None):
    require_open_period(db, item.posting_date)
    sale_id = db.execute(
        "INSERT INTO sales (source_date, posting_date, warehouse_id, marketplace_id, imported_operation_id) VALUES (?, ?, ?, ?, ?)",
        (item.source_date.isoformat(), item.posting_date.isoformat(), item.warehouse_id, item.marketplace_id, imported_operation_id),
    ).lastrowid
    operation_id = uuid4().hex
    for line in item.lines:
        line_id = db.execute(
            "INSERT INTO sale_lines (sale_id, product_id, quantity, unit_price_kopecks) VALUES (?, ?, ?, ?)",
            (sale_id, line.product_id, line.quantity, line.unit_price_kopecks),
        ).lastrowid
        allocations = fifo_allocations(db, item.warehouse_id, line.product_id, item.posting_date, line.quantity)
        cost = sum(allocation[2] for allocation in allocations)
        if cost > 2**63 - 1:
            raise HTTPException(422, "Сумма превышает допустимый диапазон.")
        for batch_id, quantity, cost_kopecks in allocations:
            allocation_id = db.execute(
                "INSERT INTO sale_allocations (sale_line_id, batch_id, quantity, cost_kopecks) VALUES (?, ?, ?, ?)",
                (line_id, batch_id, quantity, cost_kopecks),
            ).lastrowid
            db.execute(
                """INSERT INTO stock_movements
                   (batch_id, warehouse_id, posting_date, quantity_delta, operation_id, sale_allocation_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (batch_id, item.warehouse_id, item.posting_date.isoformat(), -quantity, operation_id, allocation_id),
            )
        write_financial_operation(db, "revenue", item.source_date, item.posting_date, line_id, line.quantity * line.unit_price_kopecks, imported_operation_id=imported_operation_id)
        write_financial_operation(db, "cogs", item.source_date, item.posting_date, line_id, -cost, imported_operation_id=imported_operation_id)
    return read_sale(db, sale_id)


@router.post("/sales", response_model=Sale, status_code=201, responses={404: {"model": Error}, 409: {"model": Error}})
def create_sale(request: Request, item: SaleCreate):
    try:
        with connect(request.app.state.db_path) as db:
            return post_sale(db, item)
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY":
            raise HTTPException(404, "Товар, склад или площадка не найдены.") from exc
        raise


@router.get("/sales", response_model=list[Sale])
def sales(request: Request):
    with connect(request.app.state.db_path) as db:
        return [read_sale(db, row["id"]) for row in db.execute("SELECT id FROM sales ORDER BY posting_date DESC, id DESC")]


@router.get("/sales/{sale_id}", response_model=Sale, responses={404: {"model": Error}})
def sale(request: Request, sale_id: int):
    with connect(request.app.state.db_path) as db:
        return read_sale(db, sale_id)


@router.get("/financial-operations", response_model=list[FinancialOperation])
def financial_operations(request: Request):
    with connect(request.app.state.db_path) as db:
        return [dict(row) for row in db.execute("SELECT * FROM financial_operations ORDER BY posting_date, id")]
