import hashlib
import json
from datetime import date
from typing import Any, Literal
import sqlite3

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ValidationError

from .catalog import Name, Error
from .corrections import Correction, correct_sale, read_correction
from .db import connect
from .finance import ExpenseCreate, post_expense
from .import_adapters import ozon, wb
from .sales import FinancialOperation, Sale, SaleCreate, SaleLineCreate, post_sale, read_sale

ADAPTERS = {'ozon': ozon, 'wb': wb}
MarketplaceCode = Literal['ozon', 'wb']


class ImportCreate(BaseModel):
    marketplace: MarketplaceCode
    external_operation_id: Name
    posting_date: date
    payload: dict[str, Any]


class ImportRetry(BaseModel):
    posting_date: date


class ImportMovement(BaseModel):
    id: int
    batch_id: int
    warehouse_id: int
    posting_date: date
    quantity_delta: int
    reversal_of_id: int | None


class ImportVersion(ImportCreate):
    id: int
    marketplace_id: int
    version: int
    payload_checksum: str
    status: Literal['pending', 'processed', 'error']
    error: str | None
    can_retry: bool
    sale: Sale | None
    correction: Correction | None
    stock_movements: list[ImportMovement]
    financial_operations: list[FinancialOperation]


class ImportExample(BaseModel):
    marketplace: MarketplaceCode
    payload: dict[str, Any]


router = APIRouter(prefix='/api/imports', tags=['Имитационный импорт'])


def latest_version(db, row):
    return db.execute('''SELECT MAX(version) FROM imported_operations
        WHERE marketplace_id = ? AND external_operation_id = ?''',
        (row['marketplace_id'], row['external_operation_id'])).fetchone()[0]


def read_version(db, version_id):
    row = db.execute('''SELECT i.*, m.code AS marketplace FROM imported_operations i
        JOIN marketplaces m ON m.id = i.marketplace_id WHERE i.id = ?''', (version_id,)).fetchone()
    if row is None:
        raise HTTPException(404, 'Версия импорта не найдена.')
    sale_row = db.execute('SELECT id FROM sales WHERE imported_operation_id = ?', (version_id,)).fetchone()
    sale = None
    correction = None
    movements = []
    if sale_row:
        sale = read_sale(db, sale_row['id'])
        correction_row = db.execute("SELECT id FROM corrections WHERE kind = 'sales' AND replacement_id = ?", (sale['id'],)).fetchone()
        if correction_row:
            correction = read_correction(db, correction_row['id'])
        movements = [dict(m) for m in db.execute('''SELECT m.* FROM stock_movements m JOIN sale_allocations a
            ON a.id = m.sale_allocation_id JOIN sale_lines l ON l.id = a.sale_line_id
            WHERE l.sale_id = ? AND m.reversal_of_id IS NULL ORDER BY m.id''', (sale['id'],))]
        if correction:
            movements = correction['stock_reversals'] + movements
    finance = [dict(op) for op in db.execute('SELECT * FROM financial_operations WHERE imported_operation_id = ? ORDER BY id', (version_id,))]
    return {**dict(row), 'payload': json.loads(row['payload']),
            'can_retry': row['status'] == 'error' and row['version'] == latest_version(db, row),
            'sale': sale, 'correction': correction, 'stock_movements': movements, 'financial_operations': finance}


def apply_version(db, row, posting_date):
    # The DB write lock serializes version selection and normal accounting services.
    # A savepoint preserves the received version even when posting fails.
    version_id = row['id']
    db.execute('SAVEPOINT import_posting')
    try:
        payload = ADAPTERS[row['marketplace']].adapt(json.loads(row['payload']))
        mapping = db.execute('''SELECT product_id FROM product_marketplace_mappings
            WHERE marketplace_id = ? AND external_product_id = ?''',
            (row['marketplace_id'], payload.line.external_product_id)).fetchone()
        if mapping is None:
            raise HTTPException(404, f'Нет соответствия товара {payload.line.external_product_id}. Добавьте его в справочнике.')
        item = SaleCreate(source_date=payload.source_date, posting_date=posting_date,
            warehouse_id=payload.warehouse_id, marketplace_id=row['marketplace_id'],
            lines=[SaleLineCreate(product_id=mapping['product_id'], quantity=payload.line.quantity,
                                  unit_price_kopecks=payload.line.unit_price_kopecks)])
        prior = db.execute('''SELECT s.id FROM imported_operations i JOIN sales s ON s.imported_operation_id = i.id
            WHERE i.marketplace_id = ? AND i.external_operation_id = ? AND i.status = 'processed'
            AND i.version < ? ORDER BY i.version DESC LIMIT 1''',
            (row['marketplace_id'], row['external_operation_id'], row['version'])).fetchone()
        if prior:
            correction = correct_sale(db, prior['id'], item, version_id)
            sale = read_sale(db, correction['replacement_id'])
        else:
            sale = post_sale(db, item, version_id)
        for kind in ('commission', 'logistics', 'advertising'):
            amount = getattr(payload.line, f'{kind}_kopecks')
            if amount:
                post_expense(db, ExpenseCreate(operation_type=kind, source_date=payload.source_date,
                    posting_date=posting_date, sale_line_id=sale['lines'][0]['id'], amount_kopecks=amount), version_id)
    except (HTTPException, ValidationError, sqlite3.IntegrityError, OverflowError) as exc:
        db.execute('ROLLBACK TO import_posting')
        db.execute('RELEASE import_posting')
        if isinstance(exc, HTTPException):
            reason = str(exc.detail)
        elif isinstance(exc, ValidationError):
            reason = '; '.join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        elif isinstance(exc, sqlite3.IntegrityError) and exc.sqlite_errorname == 'SQLITE_CONSTRAINT_FOREIGNKEY':
            reason = 'Не найден товар или склад. Проверьте справочники.'
        else:
            reason = 'Некорректные данные или сумма превышает допустимый диапазон.'
        db.execute("UPDATE imported_operations SET status = 'error', error = ?, posting_date = ? WHERE id = ?",
                   (reason, posting_date.isoformat(), version_id))
    else:
        db.execute('RELEASE import_posting')
        db.execute("UPDATE imported_operations SET status = 'processed', error = NULL, posting_date = ? WHERE id = ?",
                   (posting_date.isoformat(), version_id))
    return read_version(db, version_id)


def stored_version(db, version_id):
    return db.execute('''SELECT i.*, m.code AS marketplace FROM imported_operations i
        JOIN marketplaces m ON m.id = i.marketplace_id WHERE i.id = ?''', (version_id,)).fetchone()


@router.get('/examples', response_model=list[ImportExample])
def examples():
    return [{'marketplace': code, 'payload': adapter.EXAMPLE} for code, adapter in ADAPTERS.items()]


@router.get('', response_model=list[ImportVersion])
def versions(request: Request):
    with connect(request.app.state.db_path) as db:
        db.execute('BEGIN')
        return [read_version(db, row['id']) for row in db.execute('SELECT id FROM imported_operations ORDER BY id DESC')]


@router.post('', response_model=ImportVersion)
def submit(request: Request, item: ImportCreate):
    # Canonical JSON ignores field order but preserves values; the operator's posting
    # date is deliberately outside the source content and its checksum.
    payload = json.dumps(item.payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    checksum = hashlib.sha256(payload.encode()).hexdigest()
    with connect(request.app.state.db_path) as db:
        db.execute('BEGIN IMMEDIATE')
        marketplace_id = db.execute('SELECT id FROM marketplaces WHERE code = ?', (item.marketplace,)).fetchone()['id']
        row = db.execute('''SELECT id FROM imported_operations
            WHERE marketplace_id = ? AND external_operation_id = ? AND payload_checksum = ?''',
            (marketplace_id, item.external_operation_id, checksum)).fetchone()
        if row:
            old = stored_version(db, row['id'])
            if old['status'] == 'error' and old['version'] == latest_version(db, old):
                return apply_version(db, old, item.posting_date)
            return read_version(db, old['id'])
        latest = db.execute('''SELECT COALESCE(MAX(version), 0) FROM imported_operations
            WHERE marketplace_id = ? AND external_operation_id = ?''', (marketplace_id, item.external_operation_id)).fetchone()[0]
        version_id = db.execute('''INSERT INTO imported_operations
            (marketplace_id, external_operation_id, version, payload, payload_checksum, status, posting_date)
            VALUES (?, ?, ?, ?, ?, 'pending', ?)''',
            (marketplace_id, item.external_operation_id, latest + 1, payload, checksum, item.posting_date.isoformat())).lastrowid
        return apply_version(db, stored_version(db, version_id), item.posting_date)


@router.post('/{version_id}/retry', response_model=ImportVersion, responses={404: {'model': Error}, 409: {'model': Error}})
def retry(request: Request, version_id: int, item: ImportRetry):
    with connect(request.app.state.db_path) as db:
        db.execute('BEGIN IMMEDIATE')
        row = stored_version(db, version_id)
        if row is None:
            raise HTTPException(404, 'Версия импорта не найдена.')
        if row['status'] == 'processed':
            return read_version(db, version_id)
        if row['version'] != latest_version(db, row):
            raise HTTPException(409, 'Устаревшая версия. Повторите последнюю версию операции.')
        return apply_version(db, row, item.posting_date)
