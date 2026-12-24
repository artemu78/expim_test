import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from yoyo import get_backend, read_migrations

BASE_DIR = Path(__file__).resolve().parents[1]


def database_path() -> Path:
    return Path(os.environ.get("EXPIM_DB", BASE_DIR / "expim.sqlite")).resolve()


def migrate(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    backend = get_backend(f"sqlite:///{path}")
    migrations = read_migrations(str(BASE_DIR / "migrations"))
    with backend.lock():
        backend.apply_migrations(backend.to_apply(migrations))
    backend.connection.close()


@contextmanager
def connect(path: Path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()
