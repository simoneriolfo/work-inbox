from alembic import context

from app.core.config import Settings
from app.db.engine import create_sqlite_engine
from app.db.teams import Base


def run_migrations() -> None:
    database_path = (
        context.config.attributes.get("database_path") or Settings().database_path
    )
    engine = create_sqlite_engine(database_path)

    if context.is_offline_mode():
        context.configure(
            url=engine.url, literal_binds=True, target_metadata=Base.metadata
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    database_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with engine.connect() as connection:
            # SQLite requires checks to be disabled outside the transaction
            # while Alembic rebuilds a table referenced by foreign keys.
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
            try:
                with connection.begin():
                    connection.exec_driver_sql("BEGIN IMMEDIATE")
                    context.configure(
                        connection=connection, target_metadata=Base.metadata
                    )
                    with context.begin_transaction():
                        context.run_migrations()
                    if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
                        raise RuntimeError(
                            "La migrazione violerebbe una chiave esterna."
                        )
            finally:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    finally:
        engine.dispose()


run_migrations()
