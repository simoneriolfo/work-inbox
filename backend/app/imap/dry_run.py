import argparse
import getpass
import re
import sys
from datetime import UTC, datetime

from app.imap.client import BATCH_LIMIT, ImapError, connect, read_page


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnostica IMAP di sola lettura")
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=993)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()
    if not args.approved or not sys.stdin.isatty():
        parser.error("Servono approvazione esplicita e un terminale interattivo.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", args.host):
        parser.error("Indicare il nome DNS del server approvato.")
    if not 1 <= args.port <= 65535 or not 1 <= args.limit <= BATCH_LIMIT:
        parser.error("Porta o limite non valido.")
    if (
        input(
            "Conferma la lettura delle sole intestazioni di INBOX digitando LETTURA: "
        )
        != "LETTURA"
    ):
        return 1
    try:
        username = getpass.getpass("Account IMAP: ")
        password = getpass.getpass("Password IMAP: ")
        with connect(args.host, args.port, username, password) as mailbox:
            page = read_page(mailbox, None, 0, datetime.now(UTC), args.limit)
    except ImapError:
        print("Diagnostica non riuscita. Controlla TLS e accesso al server.")
        return 1
    print(f"Diagnostica riuscita. Intestazioni nella finestra: {len(page.sources)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
