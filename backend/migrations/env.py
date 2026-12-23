from alembic import context

from app.core.config import Settings
from app.db.engine import create_sqlite_engine
from app.db.models import Base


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

    database_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
