from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.inbox import Base


class ImapSync(Base):
    __tablename__ = "imap_sync"

    id: Mapped[int] = mapped_column(primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    validity: Mapped[int | None]
    last_uid: Mapped[int] = mapped_column(default=0)
    seed_at: Mapped[str | None] = mapped_column(String(32))
    last_attempt: Mapped[str | None] = mapped_column(String(32))
    last_success: Mapped[str | None] = mapped_column(String(32))
    retry_at: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(String(32))
    failures: Mapped[int] = mapped_column(default=0)
    scanned: Mapped[int] = mapped_column(default=0)
    imported: Mapped[int] = mapped_column(default=0)
    proposals: Mapped[int] = mapped_column(default=0)
    more: Mapped[bool] = mapped_column(Boolean, default=False)


class RealImapSync(Base):
    __tablename__ = "real_imap_sync"

    account_key: Mapped[str] = mapped_column(String(80), primary_key=True)
    validity: Mapped[int | None]
    last_uid: Mapped[int] = mapped_column(default=0)
    last_attempt: Mapped[str] = mapped_column(String(32))
    last_success: Mapped[str | None] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(16))
    scanned: Mapped[int] = mapped_column(default=0)
    imported: Mapped[int] = mapped_column(default=0)
    proposals: Mapped[int] = mapped_column(default=0)
