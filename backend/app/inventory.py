import sqlite3
from datetime import date
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, model_validator

from .accounting import require_open_period
from .catalog import Error
from .db import connect

Quantity = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
Money = Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]


class ReceiptLineCreate(BaseModel):
    product_id: Quantity
    quantity: Quantity
    unit_cost_kopecks: Money


class ReceiptCreate(BaseModel):
    source_date: date
    posting_date: date
    warehouse_id: Quantity
    lines: Annotated[list[ReceiptLineCreate], Field(min_length=1)]

    @model_validator(mode="after")
    def check_dates(self):
        if self.posting_date < self.source_date:
            raise ValueError("Дата проводки не может быть раньше исходной даты.")
        return self


class ReceiptLine(ReceiptLineCreate):
    id: int


class Receipt(ReceiptCreate):
    id: int
    imported_operation_id: int | None = None
    lines: list[ReceiptLine]


class BatchBalance(BaseModel):
    batch_id: int
    receipt_id: int
    product_id: int
    source_date: date
    quantity: int
    unit_cost_kopecks: int
    value_kopecks: int


class ProductBalance(BaseModel):
    product_id: int
    quantity: int
    value_kopecks: int
    batches: list[BatchBalance]


class StockBalance(BaseModel):
    warehouse_id: int
    as_of: date
    total_value_kopecks: int
    products: list[ProductBalance]


router = APIRouter(prefix="/api", tags=["Складской учёт"])


def read_receipt(db, receipt_id: int):
    receipt = db.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,)).fetchone()
    if receipt is None:
        raise HTTPException(404, "Поступление не найдено.")
    lines = db.execute(
        """SELECT id, product_id, quantity, unit_cost_kopecks
           FROM receipt_lines WHERE receipt_id = ? ORDER BY id""", (receipt_id,),
    )
    return {**dict(receipt), "lines": [dict(line) for line in lines]}


def post_receipt(db, item: ReceiptCreate):
    require_open_period(db, item.posting_date)
    receipt_id = db.execute(
        """INSERT INTO receipts (source_date, posting_date, warehouse_id)
           VALUES (?, ?, ?)""",
        (item.source_date.isoformat(), item.posting_date.isoformat(), item.warehouse_id),
    ).lastrowid
    operation_id = uuid4().hex
    for line in item.lines:
        batch_id = db.execute(
            """INSERT INTO receipt_lines (receipt_id, product_id, quantity, unit_cost_kopecks)
               VALUES (?, ?, ?, ?)""",
            (receipt_id, line.product_id, line.quantity, line.unit_cost_kopecks),
        ).lastrowid
        db.execute(
            """INSERT INTO stock_movements
               (batch_id, warehouse_id, posting_date, quantity_delta, operation_id, receipt_line_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (batch_id, item.warehouse_id, item.posting_date.isoformat(), line.quantity, operation_id, batch_id),
        )
    return read_receipt(db, receipt_id)


def batch_balances(db, warehouse_id: int, as_of: date, product_id: int | None = None):
    """Available inventory ordered by FIFO: source date, then immutable receipt line ID."""
    query = """
        SELECT l.id AS batch_id, l.receipt_id, l.product_id, r.source_date,
               l.unit_cost_kopecks, SUM(m.quantity_delta) AS quantity
        FROM stock_movements m
        JOIN receipt_lines l ON l.id = m.batch_id
        JOIN receipts r ON r.id = l.receipt_id
        WHERE m.warehouse_id = ? AND m.posting_date <= ?
    """
    params = [warehouse_id, as_of.isoformat()]
    if product_id is not None:
        query += " AND l.product_id = ?"
        params.append(product_id)
    query += """
        GROUP BY l.id
        HAVING SUM(m.quantity_delta) != 0
        ORDER BY r.source_date, l.id
    """
    return [dict(row) for row in db.execute(query, params)]


@router.post("/receipts", response_model=Receipt, status_code=201, responses={404: {"model": Error}, 409: {"model": Error}})
def create_receipt(request: Request, item: ReceiptCreate):
    try:
        with connect(request.app.state.db_path) as db:
            return post_receipt(db, item)
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY":
            raise HTTPException(404, "Товар или склад не найдены.") from exc
        raise


@router.get("/receipts", response_model=list[Receipt])
def receipts(request: Request):
    with connect(request.app.state.db_path) as db:
        return [
            read_receipt(db, row["id"])
            for row in db.execute("SELECT id FROM receipts ORDER BY posting_date DESC, id DESC")
        ]


@router.get("/receipts/{receipt_id}", response_model=Receipt, responses={404: {"model": Error}})
def receipt(request: Request, receipt_id: int):
    with connect(request.app.state.db_path) as db:
        return read_receipt(db, receipt_id)


@router.get("/stock-balances", response_model=StockBalance, responses={404: {"model": Error}})
def stock_balances(request: Request, warehouse_id: Annotated[int, Query(gt=0)], as_of: date):
    with connect(request.app.state.db_path) as db:
        if db.execute("SELECT 1 FROM warehouses WHERE id = ?", (warehouse_id,)).fetchone() is None:
            raise HTTPException(404, "Склад не найден.")
        products = {}
        for batch in batch_balances(db, warehouse_id, as_of):
            batch["value_kopecks"] = batch["quantity"] * batch["unit_cost_kopecks"]
            product = products.setdefault(batch["product_id"], {
                "product_id": batch["product_id"], "quantity": 0, "value_kopecks": 0, "batches": [],
            })
            product["quantity"] += batch["quantity"]
            product["value_kopecks"] += batch["value_kopecks"]
            product["batches"].append(batch)
        return {
            "warehouse_id": warehouse_id,
            "as_of": as_of,
            "total_value_kopecks": sum(product["value_kopecks"] for product in products.values()),
            "products": [products[key] for key in sorted(products)],
        }
