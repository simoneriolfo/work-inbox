from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.github import Base


class TeamsSync(Base):
    __tablename__ = "teams_sync"

    scope: Mapped[str] = mapped_column(String(12), primary_key=True)
    seed_at: Mapped[str] = mapped_column(String(32))
    edited_at: Mapped[str | None] = mapped_column(String(32))
    last_attempt: Mapped[str] = mapped_column(String(32))
    cursor: Mapped[str | None] = mapped_column(String(32))
    retry_at: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(String(40))
    scanned: Mapped[int] = mapped_column(default=0)
    proposals: Mapped[int] = mapped_column(default=0)
