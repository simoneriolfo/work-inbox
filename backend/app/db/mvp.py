from sqlalchemy import JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.imap import Base


class MvpSettings(Base):
    __tablename__ = "mvp_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    enabled: Mapped[bool] = mapped_column(default=False)
    morning: Mapped[str] = mapped_column(String(5), default="09:00")
    evening: Mapped[str] = mapped_column(String(5), default="18:00")
    sync_minutes: Mapped[int | None]
    briefing_days: Mapped[int | None]
    backup_days: Mapped[int | None]


class BriefingRun(Base):
    __tablename__ = "briefing_run"
    __table_args__ = (UniqueConstraint("day", "slot", name="uq_briefing_day_slot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[str] = mapped_column(String(10), index=True)
    slot: Mapped[str] = mapped_column(String(7))
    created_at: Mapped[str] = mapped_column(String(32))
    snapshot: Mapped[dict] = mapped_column(JSON)
