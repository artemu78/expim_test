from datetime import date
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

from .catalog import Error
from .db import connect
from .inventory import Quantity, batch_balances
from .sales import fifo_allocations, check_future_balance


class TransferLine(BaseModel):
    product_id: Quantity
    quantity: Quantity


class TransferCreate(BaseModel):
    source_warehouse_id: Quantity
    destination_warehouse_id: Quantity
    posting_date: date
    lines: Annotated[list[TransferLine], Field(min_length=1)]

    @model_validator(mode="after")
    def different_warehouses(self):
        if self.source_warehouse_id == self.destination_warehouse_id:
            raise ValueError("Склады источника и назначения должны различаться.")
        return self


class TransferReverse(BaseModel):
    posting_date: date


class TransferMovement(BaseModel):
    id: int
    batch_id: int
    product_id: int
    warehouse_id: int
    posting_date: date
    source_date: date
    quantity_delta: int
    unit_cost_kopecks: int
    operation_id: str
    reversal_of_id: int | None


class Transfer(BaseModel):
    operation_id: str
    source_warehouse_id: int
    destination_warehouse_id: int
    posting_date: date
    movements: list[TransferMovement]
    reversal_movements: list[TransferMovement]


router = APIRouter(prefix="/api/transfers", tags=["Перемещения"])

# Transfer movements have no document basis and are paired by operation_id.
MOVEMENT_QUERY = """
    SELECT m.id, m.batch_id, l.product_id, m.warehouse_id, m.posting_date,
           r.source_date, m.quantity_delta, l.unit_cost_kopecks, m.operation_id, m.reversal_of_id
    FROM stock_movements m
    JOIN receipt_lines l ON l.id = m.batch_id
    JOIN receipts r ON r.id = l.receipt_id
"""


def read_transfer(db, operation_id: str):
    movements = [dict(row) for row in db.execute(
        MOVEMENT_QUERY + """ WHERE m.operation_id = ? AND m.receipt_line_id IS NULL
            AND m.sale_allocation_id IS NULL AND m.return_id IS NULL AND m.reversal_of_id IS NULL ORDER BY m.id""",
        (operation_id,),
    )]
    if not any(row["quantity_delta"] < 0 for row in movements) or not any(row["quantity_delta"] > 0 for row in movements):
        raise HTTPException(404, "Перемещение не найдено.")
    reversal_movements = [dict(row) for row in db.execute(
        MOVEMENT_QUERY + """ WHERE m.reversal_of_id IN
            (SELECT id FROM stock_movements WHERE operation_id = ?) ORDER BY m.id""",
        (operation_id,),
    )]
    return {
        "operation_id": operation_id,
        "source_warehouse_id": next(row["warehouse_id"] for row in movements if row["quantity_delta"] < 0),
        "destination_warehouse_id": next(row["warehouse_id"] for row in movements if row["quantity_delta"] > 0),
        "posting_date": movements[0]["posting_date"],
        "movements": movements,
        "reversal_movements": reversal_movements,
    }


def write_transfer_movement(db, batch_id, warehouse_id, posting_date, quantity, operation_id, reversal_of_id=None):
    db.execute(
        """INSERT INTO stock_movements
           (batch_id, warehouse_id, posting_date, quantity_delta, operation_id, reversal_of_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (batch_id, warehouse_id, posting_date.isoformat(), quantity, operation_id, reversal_of_id),
    )


def post_transfer(db, item: TransferCreate):
    # No transfer document exists to acquire the write lock; acquire it explicitly.
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for warehouse in (item.source_warehouse_id, item.destination_warehouse_id):
        if db.execute("SELECT 1 FROM warehouses WHERE id = ?", (warehouse,)).fetchone() is None:
            raise HTTPException(404, "Склад не найден.")
    operation_id = uuid4().hex
    for line in item.lines:
        if db.execute("SELECT 1 FROM products WHERE id = ?", (line.product_id,)).fetchone() is None:
            raise HTTPException(404, "Товар не найден.")
        for batch_id, quantity, _ in fifo_allocations(db, item.source_warehouse_id, line.product_id, item.posting_date, line.quantity):
            write_transfer_movement(db, batch_id, item.source_warehouse_id, item.posting_date, -quantity, operation_id)
            write_transfer_movement(db, batch_id, item.destination_warehouse_id, item.posting_date, quantity, operation_id)
    return read_transfer(db, operation_id)


def reverse_transfer(db, operation_id: str, item: TransferReverse):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    transfer = read_transfer(db, operation_id)
    if transfer["reversal_movements"]:
        raise HTTPException(409, "Перемещение уже сторнировано.")
    if item.posting_date.isoformat() < transfer["posting_date"]:
        raise HTTPException(422, "Дата сторно не может быть раньше даты перемещения.")
    reversal_id = uuid4().hex
    for movement in transfer["movements"]:
        quantity = -movement["quantity_delta"]
        if quantity < 0:
            batches = batch_balances(db, movement["warehouse_id"], item.posting_date, movement["product_id"])
            available = next((batch["quantity"] for batch in batches if batch["batch_id"] == movement["batch_id"]), 0)
            if available < -quantity:
                raise HTTPException(409, "Недостаточно товара исходной партии на складе назначения для сторно.")
            check_future_balance(db, movement["warehouse_id"], movement["batch_id"], item.posting_date, available + quantity)
        write_transfer_movement(db, movement["batch_id"], movement["warehouse_id"], item.posting_date,
                                quantity, reversal_id, movement["id"])
    return read_transfer(db, operation_id)


@router.post("", response_model=Transfer, status_code=201, responses={404: {"model": Error}, 409: {"model": Error}})
def create_transfer(request: Request, item: TransferCreate):
    with connect(request.app.state.db_path) as db:
        return post_transfer(db, item)


@router.get("", response_model=list[Transfer])
def transfers(request: Request):
    with connect(request.app.state.db_path) as db:
        rows = db.execute(
            """SELECT operation_id FROM stock_movements WHERE receipt_line_id IS NULL
               AND sale_allocation_id IS NULL AND return_id IS NULL AND reversal_of_id IS NULL
               GROUP BY operation_id HAVING MIN(quantity_delta) < 0 AND MAX(quantity_delta) > 0
               ORDER BY MAX(posting_date) DESC, MAX(id) DESC"""
        )
        return [read_transfer(db, row["operation_id"]) for row in rows]


@router.get("/{operation_id}", response_model=Transfer, responses={404: {"model": Error}})
def transfer(request: Request, operation_id: str):
    with connect(request.app.state.db_path) as db:
        return read_transfer(db, operation_id)


@router.post("/{operation_id}/reverse", response_model=Transfer, responses={404: {"model": Error}, 409: {"model": Error}})
def reverse(request: Request, operation_id: str, item: TransferReverse):
    with connect(request.app.state.db_path) as db:
        return reverse_transfer(db, operation_id, item)
