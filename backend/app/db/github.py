from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.mvp import Base


class GithubSync(Base):
    __tablename__ = "github_sync"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    mode: Mapped[str] = mapped_column(String(8), index=True)
    repository: Mapped[str] = mapped_column(String(140))
    criterion: Mapped[str] = mapped_column(String(12))
    last_attempt: Mapped[str] = mapped_column(String(32))
    cursor: Mapped[str | None] = mapped_column(String(32))
    retry_at: Mapped[str | None] = mapped_column(String(32))
    error: Mapped[str | None] = mapped_column(String(40))
    scanned: Mapped[int] = mapped_column(default=0)
    proposals: Mapped[int] = mapped_column(default=0)
    demo_seed: Mapped[str | None] = mapped_column(String(32))
    demo_closed: Mapped[str | None] = mapped_column(String(32))
