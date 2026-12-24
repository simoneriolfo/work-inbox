import argparse
import getpass
import sys
import warnings
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.health import REQUIRED_REVISION
from app.core.config import Settings
from app.db.engine import create_sqlite_engine
from app.github.adapter import GithubError, RestReader, Scope, entries
from app.github.sync import sync_repository


def main():
    parser = argparse.ArgumentParser(
        description="Importazione GitHub locale di sola lettura"
    )
    parser.add_argument("--repo", required=True, metavar="OWNER/REPO")
    parser.add_argument(
        "--criterion", choices=("repo", "assigned", "mentioned"), default="repo"
    )
    parser.add_argument("--login", default="")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()
    if not args.approved or not sys.stdin.isatty():
        parser.error("Servono approvazione esplicita e un terminale interattivo.")
    try:
        scope = Scope(args.repo, args.criterion, args.login)
    except ValueError as error:
        parser.error(str(error))
    settings = Settings()
    if not settings.database_path.is_file():
        print("Prepara il database locale con alembic upgrade head.")
        return 1
    engine = create_sqlite_engine(settings.database_path)
    try:
        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
        if revision != REQUIRED_REVISION:
            print("Aggiorna il database locale con alembic upgrade head.")
            return 1
        if input("Conferma la lettura del repository digitando GITHUB. ") != "GITHUB":
            return 1
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            reader = RestReader(getpass.getpass("Token fine-grained di sola lettura: "))
        if args.dry_run:
            now = datetime.now(UTC)
            count = sum(1 for _ in entries(reader, scope, now - timedelta(days=7), now))
            print(f"Lettura riuscita. Elementi pertinenti nella finestra {count}.")
            return 0
        result = sync_repository(
            engine, ZoneInfo(settings.timezone), scope, reader=reader
        )
        print(
            f"Elementi esaminati {result['scanned']}"
            f" · nuove proposte {result['proposals']}."
        )
    except GithubError as error:
        print(f"Sincronizzazione sospesa · {error.code}")
        return 1
    except (
        ValueError,
        EOFError,
        KeyboardInterrupt,
        OSError,
        getpass.GetPassWarning,
        SQLAlchemyError,
    ):
        print(
            "Sincronizzazione non completata. Il cursore precedente resta disponibile."
        )
        return 1
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
