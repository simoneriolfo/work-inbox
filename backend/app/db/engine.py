from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.engine import Engine

from app.domain.dates import local_day


def create_sqlite_engine(database_path: Path) -> Engine:
    engine = create_engine(
        URL.create("sqlite+pysqlite", database=str(database_path.resolve()))
    )

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.create_function("local_day", 2, local_day, deterministic=True)
        connection.create_function("casefold", 1, str.casefold, deterministic=True)

    return engine
