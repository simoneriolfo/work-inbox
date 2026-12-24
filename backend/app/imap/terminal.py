import argparse
import getpass
import re
import sys
import warnings


def arguments(description: str, *, preview: bool = False):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=993)
    parser.add_argument("--approved", action="store_true")
    if preview:
        parser.add_argument("--limit", type=int, choices=range(1, 101), metavar="1–100")
    args = parser.parse_args()
    if not args.approved or not sys.stdin.isatty():
        parser.error("Servono approvazione esplicita e un terminale interattivo.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", args.host):
        parser.error("Indicare il nome DNS del server approvato.")
    if not 1 <= args.port <= 65535:
        parser.error("Porta non valida.")
    return args


def credentials(action: str) -> tuple[str, str] | None:
    try:
        if input(f"Conferma digitando {action} e premi Invio. ") != action:
            return None
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            username = getpass.getpass("Account IMAP: ")
            password = getpass.getpass("Password IMAP: ")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        return None
    if not username or not password:
        return None
    return username, password
