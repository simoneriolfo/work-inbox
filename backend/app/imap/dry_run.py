from datetime import UTC, datetime

from app.imap.client import BATCH_LIMIT, ImapError, connect, read_page, read_pages
from app.imap.terminal import arguments, credentials


def main() -> int:
    args = arguments("Diagnostica IMAP di sola lettura", preview=True)
    login = credentials("LETTURA")
    if login is None:
        return 1
    try:
        with connect(args.host, args.port, *login) as mailbox:
            now = datetime.now(UTC)
            if args.limit is None:
                count = sum(
                    len(page.sources)
                    for page in read_pages(mailbox, None, 0, now, BATCH_LIMIT)
                )
            else:
                count = len(read_page(mailbox, None, 0, now, args.limit).sources)
    except ImapError:
        print("Diagnostica non riuscita. Controlla TLS e accesso al server.")
        return 1
    print(f"Diagnostica riuscita. Intestazioni nella finestra: {count}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
