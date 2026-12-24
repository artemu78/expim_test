from datetime import date
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, model_validator

from .accounting import require_open_period
from .catalog import Error
from .db import connect
from .inventory import Quantity
from .sales import FinancialOperation, read_sale, write_financial_operation


class ReturnCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sale_line_id: Quantity
    warehouse_id: Quantity
    source_date: date
    posting_date: date

    @model_validator(mode="after")
    def check_dates(self):
        if self.posting_date < self.source_date:
            raise ValueError("Дата проводки не может быть раньше исходной даты.")
        return self


class ReturnMovement(BaseModel):
    id: int
    batch_id: int
    quantity_delta: int
    posting_date: date
    warehouse_id: int
    operation_id: str
    return_id: int
    unit_cost_kopecks: int


class Return(ReturnCreate):
    id: int
    imported_operation_id: int | None = None
    sale_id: int
    product_id: int
    quantity: int
    revenue_kopecks: int
    cost_kopecks: int
    movements: list[ReturnMovement]
    financial_operations: list[FinancialOperation]


router = APIRouter(prefix="/api/returns", tags=["Возвраты"])


def read_return(db, return_id: int):
    row = db.execute(
        """SELECT r.*, l.sale_id, l.product_id, l.quantity,
                  l.quantity * l.unit_price_kopecks AS revenue_kopecks,
                  (SELECT SUM(cost_kopecks) FROM sale_allocations WHERE sale_line_id = l.id) AS cost_kopecks
           FROM returns r JOIN sale_lines l ON l.id = r.sale_line_id WHERE r.id = ?""",
        (return_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Возврат не найден.")
    movements = [dict(movement) for movement in db.execute(
        """SELECT m.id, m.batch_id, m.quantity_delta, m.posting_date,
                  m.warehouse_id, m.operation_id, m.return_id, l.unit_cost_kopecks
           FROM stock_movements m JOIN receipt_lines l ON l.id = m.batch_id
           WHERE m.return_id = ? ORDER BY m.id""", (return_id,)
    )]
    operations = [dict(operation) for operation in db.execute(
        "SELECT * FROM financial_operations WHERE return_id = ? ORDER BY id", (return_id,)
    )]
    return {**dict(row), "movements": movements, "financial_operations": operations}


def post_return(db, item: ReturnCreate):
    require_open_period(db, item.posting_date)
    row = db.execute("SELECT sale_id FROM sale_lines WHERE id = ?", (item.sale_line_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Строка продажи не найдена.")
    if db.execute("SELECT 1 FROM warehouses WHERE id = ?", (item.warehouse_id,)).fetchone() is None:
        raise HTTPException(404, "Склад не найден.")
    if db.execute("SELECT 1 FROM returns WHERE sale_line_id = ?", (item.sale_line_id,)).fetchone():
        raise HTTPException(409, "Строка продажи уже полностью возвращена.")
    if db.execute("SELECT 1 FROM corrections WHERE kind = 'sales' AND original_id = ?", (row['sale_id'],)).fetchone():
        raise HTTPException(409, "Продажа исправлена; используйте действующую строку продажи.")
    sale = read_sale(db, row["sale_id"])
    if item.source_date.isoformat() < sale["source_date"] or item.posting_date.isoformat() < sale["posting_date"]:
        raise HTTPException(422, "Дата возврата не может быть раньше соответствующей даты продажи.")
    line = next(line for line in sale["lines"] if line["id"] == item.sale_line_id)
    return_id = db.execute(
        """INSERT INTO returns (sale_line_id, warehouse_id, source_date, posting_date)
           VALUES (?, ?, ?, ?)""",
        (item.sale_line_id, item.warehouse_id, item.source_date.isoformat(), item.posting_date.isoformat()),
    ).lastrowid
    operation_id = uuid4().hex
    for allocation in line["allocations"]:
        db.execute(
            """INSERT INTO stock_movements
               (batch_id, warehouse_id, posting_date, quantity_delta, operation_id, return_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (allocation["batch_id"], item.warehouse_id, item.posting_date.isoformat(),
             allocation["quantity"], operation_id, return_id),
        )
    for operation_type, amount in (("revenue", -line["revenue_kopecks"]), ("cogs", line["cost_kopecks"])):
        write_financial_operation(db, operation_type, item.source_date, item.posting_date,
                                  item.sale_line_id, amount, return_id=return_id)
    return read_return(db, return_id)


@router.post("", response_model=Return, status_code=201, responses={404: {"model": Error}, 409: {"model": Error}})
def create_return(request: Request, item: ReturnCreate):
    with connect(request.app.state.db_path) as db:
        return post_return(db, item)


@router.get("", response_model=list[Return])
def returns(request: Request):
    with connect(request.app.state.db_path) as db:
        return [read_return(db, row["id"]) for row in db.execute("SELECT id FROM returns ORDER BY posting_date DESC, id DESC")]


@router.get("/{return_id}", response_model=Return, responses={404: {"model": Error}})
def get_return(request: Request, return_id: int):
    with connect(request.app.state.db_path) as db:
        return read_return(db, return_id)
