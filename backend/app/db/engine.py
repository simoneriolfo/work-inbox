import os
import sqlite3
from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.engine import Engine

from app.domain.dates import local_day


def create_sqlite_engine(database_path: Path) -> Engine:
    path = database_path.resolve()
    engine = create_engine(
        URL.create("sqlite+pysqlite", database=str(path)), hide_parameters=True
    )

    @event.listens_for(engine, "do_connect")
    def ensure_private_file(_dialect, _record, _args, _params):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            return
        except OSError:
            raise sqlite3.OperationalError("Database locale indisponibile") from None
        os.close(fd)

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.create_function("local_day", 2, local_day, deterministic=True)
        connection.create_function("casefold", 1, str.casefold, deterministic=True)

    return engine
