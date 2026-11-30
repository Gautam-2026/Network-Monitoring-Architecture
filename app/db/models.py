"""SQLAlchemy models for devices and alerts."""

from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.db.database import Base


class SQLiteDateTimeWithTimezone(TypeDecorator[datetime]):
    """Preserve datetime offsets in SQLite's text-backed DATETIME values."""

    impl = DateTime
    cache_ok = True

    def bind_processor(self, dialect: Dialect):
        if dialect.name != "sqlite":
            return super().bind_processor(dialect)

        def process(value: datetime | None) -> str | None:
            return value.isoformat(sep=" ") if value is not None else None

        return process

    def result_processor(self, dialect: Dialect, coltype: object):
        if dialect.name != "sqlite":
            return super().result_processor(dialect, coltype)

        def process(value: str | None) -> datetime | None:
            return datetime.fromisoformat(value) if value is not None else None

        return process


class DeviceRow(Base):
    __tablename__ = "devices"

    device_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    device_type: Mapped[str]
    ip_address: Mapped[str]
    status: Mapped[str]


class AlertRow(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[str]
    message: Mapped[str]
    timestamp: Mapped[datetime] = mapped_column(SQLiteDateTimeWithTimezone(timezone=True))
