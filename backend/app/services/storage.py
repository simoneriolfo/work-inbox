import argparse
import csv
import json
import os
import re
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.api.health import REQUIRED_REVISION
from app.core.config import Settings

FIELDS = ("id", "title", "status", "priority", "due_at", "project")
MANAGED = re.compile(r"work-inbox-[0-9]{8}T[0-9]{12}Z\.sqlite3")


def readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def verify(connection: sqlite3.Connection) -> None:
    revision = connection.execute("SELECT version_num FROM alembic_version").fetchall()
    if revision != [(REQUIRED_REVISION,)]:
        raise ValueError("schema")
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("integrity")
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("foreign keys")


@contextmanager
def output_file(destination: Path):
    # Publish a complete file exclusively, without replacing an existing path.
    if destination.exists() or destination.is_symlink():
        raise FileExistsError
    with tempfile.TemporaryDirectory(
        dir=destination.parent, prefix=".work-inbox-"
    ) as root:
        temporary = Path(root) / "output"
        temporary.touch(mode=0o600)
        yield temporary
        os.link(temporary, destination)


def copy_database(source: Path, destination: Path) -> None:
    with closing(readonly(source)) as origin, output_file(destination) as temporary:
        origin.execute("BEGIN")
        # A restore never trusts an external file's schema or integrity.
        verify(origin)
        with closing(sqlite3.connect(temporary)) as copy:
            origin.backup(copy)
            verify(copy)


def export_tasks(source: Path, destination: Path, kind: str) -> int:
    with closing(readonly(source)) as origin, output_file(destination) as temporary:
        origin.row_factory = sqlite3.Row
        rows = [
            dict(row)
            for row in origin.execute("""
            SELECT task.id, task.title, task.status, task.priority, task.due_at,
                   project.name AS project
            FROM task LEFT JOIN project ON project.id = task.project_id
            WHERE task.deleted_at IS NULL ORDER BY task.id
        """)
        ]
        with temporary.open("w", encoding="utf-8", newline="") as output:
            if kind == "json":
                json.dump(rows, output, ensure_ascii=False, indent=2)
            else:
                writer = csv.DictWriter(output, fieldnames=FIELDS)
                writer.writeheader()
                for row in rows:
                    writer.writerow(
                        {
                            key: "'" + value
                            if isinstance(value, str)
                            and (
                                value.lstrip().startswith(("=", "+", "-", "@"))
                                or value.startswith(("\t", "\r", "\n"))
                            )
                            else value
                            for key, value in row.items()
                        }
                    )
        return len(rows)


def backup_directory(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise PermissionError
    return path


def prune_backups(source: Path, directory: Path, now: datetime, apply: bool) -> int:
    with closing(readonly(source)) as db:
        row = db.execute("SELECT backup_days FROM mvp_settings WHERE id=1").fetchone()
    if row is None or row[0] is None:
        return 0
    cutoff = now - timedelta(days=row[0])
    candidates = []
    for path in directory.iterdir():
        if MANAGED.fullmatch(path.name) and not path.is_symlink() and path.is_file():
            try:
                stamp = datetime.strptime(
                    path.name, "work-inbox-%Y%m%dT%H%M%S%fZ.sqlite3"
                )
            except ValueError:
                continue
            if stamp.replace(tzinfo=UTC) < cutoff:
                candidates.append(path)
    if apply:
        for path in candidates:
            path.unlink()
    return len(candidates)


def main() -> int:
    parser = argparse.ArgumentParser(description="Backup, ripristino ed export locali")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("preview")
    sub.add_parser("backup").add_argument(
        "--directory", type=Path, default=Path("backups")
    )
    restore = sub.add_parser("restore")
    restore.add_argument("backup", type=Path)
    restore.add_argument("destination", type=Path)
    export = sub.add_parser("export")
    export.add_argument("kind", choices=("json", "csv"))
    export.add_argument("destination", type=Path)
    prune = sub.add_parser("prune")
    prune.add_argument("--directory", type=Path, default=Path("backups"))
    prune.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    source = Settings().database_path
    now = datetime.now(UTC)
    try:
        if args.action == "backup":
            directory = backup_directory(args.directory)
            destination = directory / f"work-inbox-{now:%Y%m%dT%H%M%S%fZ}.sqlite3"
            copy_database(source, destination)
            print(f"Backup verificato in {destination}")
        elif args.action == "restore":
            copy_database(args.backup, args.destination)
            print(f"Copia verificata in {args.destination}")
        elif args.action == "export":
            count = export_tasks(source, args.destination, args.kind)
            print(f"Esportate {count} attività. I titoli possono essere sensibili.")
        elif args.action == "prune":
            count = prune_backups(
                source, backup_directory(args.directory), now, args.apply
            )
            print(
                f"Backup scaduti {'rimossi' if args.apply else 'individuati'}: {count}"
            )
        else:
            with closing(readonly(source)) as db:
                count = db.execute(
                    "SELECT COUNT(*) FROM task WHERE deleted_at IS NULL"
                ).fetchone()[0]
            print(f"Attività da esportare: {count}. Campi: {', '.join(FIELDS)}.")
            print("I titoli possono contenere dati sensibili.")
    except (OSError, sqlite3.Error, ValueError):
        print("Operazione non riuscita. Controlla schema, percorso e permessi.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
