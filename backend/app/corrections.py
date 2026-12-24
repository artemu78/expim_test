import sqlite3
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .accounting import require_open_period
from .catalog import Error
from .db import connect
from .finance import ExpenseCreate, post_expense
from .inventory import ReceiptCreate, post_receipt, read_receipt
from .sales import FinancialOperation, SaleCreate, post_sale, read_sale


class ReverseMovement(BaseModel):
    id: int
    batch_id: int
    warehouse_id: int
    posting_date: date
    quantity_delta: int
    operation_id: str
    reversal_of_id: int


class Correction(BaseModel):
    id: int
    kind: Literal['sales', 'receipts', 'expenses']
    original_id: int
    replacement_id: int
    posting_date: date
    stock_reversals: list[ReverseMovement]
    financial_reversals: list[FinancialOperation]


router = APIRouter(prefix='/api', tags=['Исправления'])
errors = {404: {'model': Error}, 409: {'model': Error}}


def start_correction(db, kind, original_id, original, item):
    if db.execute('SELECT 1 FROM corrections WHERE kind = ? AND original_id = ?', (kind, original_id)).fetchone():
        raise HTTPException(409, 'Операция уже исправлена.')
    if item.source_date.isoformat() != original['source_date']:
        raise HTTPException(422, 'Исправление сохраняет исходную дату.')
    if item.posting_date.isoformat() < original['posting_date']:
        raise HTTPException(422, 'Дата исправления не может быть раньше исходной проводки.')


def reverse_stock(db, movements, posting_date):
    operation_id = uuid4().hex
    for row in movements:
        db.execute('''INSERT INTO stock_movements
            (batch_id, warehouse_id, posting_date, quantity_delta, operation_id, reversal_of_id,
             receipt_line_id, sale_allocation_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            (row['batch_id'], row['warehouse_id'], posting_date.isoformat(), -row['quantity_delta'],
             operation_id, row['id'], row['receipt_line_id'], row['sale_allocation_id']))


def reverse_finance(db, row, posting_date, imported_operation_id=None):
    if posting_date.isoformat() < row['posting_date']:
        raise HTTPException(409, 'Выберите дату исправления не раньше связанных финансовых проводок.')
    db.execute('''INSERT INTO financial_operations
        (operation_type, source_date, posting_date, sale_line_id, amount_kopecks, reversal_of_id, imported_operation_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)''',
        (row['operation_type'], row['source_date'], posting_date.isoformat(), row['sale_line_id'],
         -row['amount_kopecks'], row['id'], imported_operation_id))


def movement_basis(kind):
    if kind == 'sales':
        return '''m.sale_allocation_id IN (SELECT a.id FROM sale_allocations a
                  JOIN sale_lines l ON l.id = a.sale_line_id WHERE l.sale_id = ?)'''
    return 'm.receipt_line_id IN (SELECT id FROM receipt_lines WHERE receipt_id = ?)'


def read_correction(db, correction_id):
    correction = dict(db.execute('SELECT * FROM corrections WHERE id = ?', (correction_id,)).fetchone())
    kind, original = correction['kind'], correction['original_id']
    stock = []
    finance = []
    if kind != 'expenses':
        stock = [dict(row) for row in db.execute('''SELECT r.* FROM stock_movements r JOIN stock_movements m
              ON r.reversal_of_id = m.id WHERE m.reversal_of_id IS NULL AND ''' + movement_basis(kind) + ' ORDER BY r.id', (original,))]
    if kind == 'sales':
        # Exclude expense corrections made before the sale correction; select the
        # reversals of still-active original postings made as part of this pair.
        finance = [dict(row) for row in db.execute('''SELECT r.* FROM financial_operations r
            JOIN financial_operations f ON r.reversal_of_id = f.id
            JOIN sale_lines l ON f.sale_line_id = l.id WHERE l.sale_id = ?
            AND NOT EXISTS (SELECT 1 FROM corrections c WHERE c.kind = 'expenses' AND c.original_id = f.id)
            ORDER BY r.id''', (original,))]
    elif kind == 'expenses':
        finance = [dict(row) for row in db.execute('SELECT * FROM financial_operations WHERE reversal_of_id = ?', (original,))]
    return {**correction, 'stock_reversals': stock, 'financial_reversals': finance}


def finish_correction(db, kind, original, replacement, posting_date):
    correction_id = db.execute('INSERT INTO corrections(kind, original_id, replacement_id, posting_date) VALUES (?, ?, ?, ?)',
        (kind, original, replacement, posting_date.isoformat())).lastrowid
    return read_correction(db, correction_id)


def correct_sale(db, sale_id, item: SaleCreate, imported_operation_id=None):
    require_open_period(db, item.posting_date)
    original = read_sale(db, sale_id)
    start_correction(db, 'sales', sale_id, original, item)
    if db.execute('SELECT 1 FROM returns r JOIN sale_lines l ON l.id = r.sale_line_id WHERE l.sale_id = ?', (sale_id,)).fetchone():
        raise HTTPException(409, 'Продажа имеет зависимые возвраты; исправление не поддерживается.')
    active_finance = list(db.execute('''SELECT f.* FROM financial_operations f JOIN sale_lines l ON l.id = f.sale_line_id
        WHERE l.sale_id = ? AND f.reversal_of_id IS NULL AND NOT EXISTS
        (SELECT 1 FROM financial_operations r WHERE r.reversal_of_id = f.id) ORDER BY f.id''', (sale_id,)))
    # Costs and revenue are recalculated by normal posting. Carry active expenses
    # over to corresponding original product lines, rejecting ambiguous remapping.
    old_line_indexes = {line['id']: index for index, line in enumerate(original['lines'])}
    expenses = [row for row in active_finance if row['operation_type'] not in ('revenue', 'cogs')]
    if imported_operation_id is not None:
        if db.execute('''SELECT 1 FROM corrections c JOIN financial_operations f ON f.id = c.original_id
            JOIN sale_lines l ON l.id = f.sale_line_id WHERE c.kind = 'expenses' AND l.sale_id = ?
            AND f.imported_operation_id IS NOT NULL AND f.carried_from_id IS NULL''', (sale_id,)).fetchone():
            raise HTTPException(409, 'Импортированный расход исправлен вручную; повторный импорт не поддерживается.')
        # The new input supplies its own expenses; keep independently posted manual expenses.
        expenses = [row for row in expenses if row['imported_operation_id'] is None or row['carried_from_id'] is not None]
    for row in expenses:
        index = old_line_indexes[row['sale_line_id']]
        if index >= len(item.lines) or item.lines[index].product_id != original['lines'][index]['product_id']:
            raise HTTPException(409, 'Нельзя сопоставить зависимый расход с исправленной строкой продажи.')
    movements = list(db.execute('SELECT m.* FROM stock_movements m WHERE m.reversal_of_id IS NULL AND ' + movement_basis('sales'), (sale_id,)))
    reverse_stock(db, movements, item.posting_date)
    for row in active_finance:
        reverse_finance(db, row, item.posting_date, imported_operation_id)
    replacement = post_sale(db, item, imported_operation_id)
    for row in expenses:
        index = old_line_indexes[row['sale_line_id']]
        post_expense(db, ExpenseCreate(operation_type=row['operation_type'], source_date=row['source_date'],
            posting_date=item.posting_date, sale_line_id=replacement['lines'][index]['id'], amount_kopecks=-row['amount_kopecks']), imported_operation_id, row['id'])
    return finish_correction(db, 'sales', sale_id, replacement['id'], item.posting_date)


def correct_receipt(db, receipt_id, item: ReceiptCreate):
    require_open_period(db, item.posting_date)
    original = read_receipt(db, receipt_id)
    start_correction(db, 'receipts', receipt_id, original, item)
    if db.execute('''SELECT 1 FROM stock_movements WHERE batch_id IN
        (SELECT id FROM receipt_lines WHERE receipt_id = ?) AND receipt_line_id IS NULL''', (receipt_id,)).fetchone():
        raise HTTPException(409, 'Партия уже использована; исправление поступления не поддерживается.')
    movements = list(db.execute('SELECT m.* FROM stock_movements m WHERE m.reversal_of_id IS NULL AND ' + movement_basis('receipts'), (receipt_id,)))
    reverse_stock(db, movements, item.posting_date)
    replacement = post_receipt(db, item)
    return finish_correction(db, 'receipts', receipt_id, replacement['id'], item.posting_date)


def correct_expense(db, expense_id, item: ExpenseCreate):
    require_open_period(db, item.posting_date)
    original = db.execute('SELECT * FROM financial_operations WHERE id = ?', (expense_id,)).fetchone()
    if original is None:
        raise HTTPException(404, 'Расход не найден.')
    if original['operation_type'] not in ('commission', 'logistics', 'advertising') or original['reversal_of_id'] is not None:
        raise HTTPException(409, 'Исправлять можно только действующие расходы.')
    start_correction(db, 'expenses', expense_id, original, item)
    if db.execute('SELECT 1 FROM financial_operations WHERE reversal_of_id = ?', (expense_id,)).fetchone():
        raise HTTPException(409, 'Расход уже сторнирован.')
    if original['sale_line_id'] != item.sale_line_id:
        raise HTTPException(409, 'Исправление сохраняет ссылку на строку продажи.')
    reverse_finance(db, original, item.posting_date)
    replacement = post_expense(db, item)
    return finish_correction(db, 'expenses', expense_id, replacement['id'], item.posting_date)


def execute_correction(request, service, original_id, item):
    try:
        with connect(request.app.state.db_path) as db:
            return service(db, original_id, item)
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorname == 'SQLITE_CONSTRAINT_FOREIGNKEY':
            raise HTTPException(404, 'Товар, склад или площадка не найдены.') from exc
        raise


@router.post('/sales/{original_id}/correct', response_model=Correction, status_code=201, responses=errors)
def sale_correction(request: Request, original_id: int, item: SaleCreate):
    return execute_correction(request, correct_sale, original_id, item)


@router.post('/receipts/{original_id}/correct', response_model=Correction, status_code=201, responses=errors)
def receipt_correction(request: Request, original_id: int, item: ReceiptCreate):
    return execute_correction(request, correct_receipt, original_id, item)


@router.post('/expenses/{original_id}/correct', response_model=Correction, status_code=201, responses=errors)
def expense_correction(request: Request, original_id: int, item: ExpenseCreate):
    return execute_correction(request, correct_expense, original_id, item)


@router.get('/corrections', response_model=list[Correction])
def corrections(request: Request):
    with connect(request.app.state.db_path) as db:
        return [read_correction(db, row['id']) for row in db.execute('SELECT id FROM corrections ORDER BY id DESC')]
