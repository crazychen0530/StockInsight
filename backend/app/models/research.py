"""Append-only front-adjusted close snapshots, separate from raw OHLCV."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class ResearchSnapshot(Base):
    __tablename__ = "research_snapshots"
    __table_args__ = (
        UniqueConstraint("symbol", "content_hash", name="uq_research_content"),
        CheckConstraint("adjustment = 'qfq'", name="ck_research_adjustment"),
        CheckConstraint(
            "point_count > 0 AND requested_start <= requested_end", name="ck_research_scope"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    symbol: Mapped[str] = mapped_column(ForeignKey("stocks.symbol"), index=True)
    source: Mapped[str] = mapped_column(String(32))
    source_interface: Mapped[str] = mapped_column(String(64))
    adjustment: Mapped[str] = mapped_column(String(16))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    requested_start: Mapped[date] = mapped_column(Date)
    requested_end: Mapped[date] = mapped_column(Date)
    content_hash: Mapped[str] = mapped_column(String(64))
    point_count: Mapped[int] = mapped_column(Integer)


class ResearchClose(Base):
    __tablename__ = "research_closes"
    __table_args__ = (CheckConstraint("close > 0", name="ck_research_positive_close"),)
    snapshot_id: Mapped[str] = mapped_column(ForeignKey("research_snapshots.id"), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    close: Mapped[Decimal] = mapped_column(Numeric(24, 8))
