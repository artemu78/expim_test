from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from .accounting import router as accounting_router
from .catalog import router as catalog_router
from .corrections import router as corrections_router
from .db import database_path, migrate
from .finance import router as finance_router
from .imports import router as imports_router
from .inventory import router as inventory_router
from .returns import router as returns_router
from .sales import router as sales_router
from .transfers import router as transfers_router


def create_app(path: Path | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        migrate(app.state.db_path)
        yield

    app = FastAPI(title="Expim API", version="0.1.0", lifespan=lifespan)
    app.state.db_path = path if path is not None else database_path()
    app.include_router(catalog_router)
    app.include_router(inventory_router)
    app.include_router(sales_router)
    app.include_router(finance_router)
    app.include_router(transfers_router)
    app.include_router(returns_router)
    app.include_router(corrections_router)
    app.include_router(accounting_router)
    app.include_router(imports_router)
    return app


app = create_app()
