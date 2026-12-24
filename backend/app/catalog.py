import sqlite3
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, StringConstraints, PositiveInt

from .db import connect

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class NamedCreate(BaseModel):
    name: Name


class NamedItem(NamedCreate):
    id: int


class Marketplace(NamedItem):
    code: str


class MappingCreate(BaseModel):
    product_id: PositiveInt
    marketplace_id: PositiveInt
    external_product_id: Name


class Mapping(MappingCreate):
    id: int


class Error(BaseModel):
    detail: str


router = APIRouter(prefix="/api", tags=["Справочники"])


def read_items(request: Request, table: str):
    with connect(request.app.state.db_path) as db:
        return [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY id")]


def create_named(request: Request, table: str, item: NamedCreate):
    with connect(request.app.state.db_path) as db:
        cursor = db.execute(f"INSERT INTO {table} (name) VALUES (?)", (item.name,))
        return {"id": cursor.lastrowid, "name": item.name}


@router.get("/products", response_model=list[NamedItem])
def products(request: Request):
    return read_items(request, "products")


@router.post("/products", response_model=NamedItem, status_code=201)
def create_product(request: Request, item: NamedCreate):
    return create_named(request, "products", item)


@router.get("/warehouses", response_model=list[NamedItem])
def warehouses(request: Request):
    return read_items(request, "warehouses")


@router.post("/warehouses", response_model=NamedItem, status_code=201)
def create_warehouse(request: Request, item: NamedCreate):
    return create_named(request, "warehouses", item)


@router.get("/marketplaces", response_model=list[Marketplace])
def marketplaces(request: Request):
    return read_items(request, "marketplaces")


@router.get("/product-marketplace-mappings", response_model=list[Mapping])
def mappings(request: Request):
    return read_items(request, "product_marketplace_mappings")


@router.post(
    "/product-marketplace-mappings", response_model=Mapping, status_code=201,
    responses={409: {"model": Error}, 404: {"model": Error}},
)
def create_mapping(request: Request, item: MappingCreate):
    try:
        with connect(request.app.state.db_path) as db:
            cursor = db.execute(
                """INSERT INTO product_marketplace_mappings
                (product_id, marketplace_id, external_product_id) VALUES (?, ?, ?)""",
                (item.product_id, item.marketplace_id, item.external_product_id),
            )
            return {"id": cursor.lastrowid, **item.model_dump()}
    except sqlite3.IntegrityError as exc:
        if exc.sqlite_errorname == "SQLITE_CONSTRAINT_FOREIGNKEY":
            raise HTTPException(404, "Товар или площадка не найдены.") from exc
        raise HTTPException(
            409, "У товара уже есть соответствие на этой площадке или внешний идентификатор занят."
        ) from exc
