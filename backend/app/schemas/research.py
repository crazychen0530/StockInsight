"""Research ratios are Decimal JSON strings, never implicit percentages."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, field_serializer


class ResearchStatistics(BaseModel):
    price_change: Decimal
    max_drawdown: Decimal
    peak_date: date
    trough_date: date
    annualized_volatility: Decimal | None
    annualization_days: int
    price_count: int
    return_count: int
    first_date: date
    last_date: date

    @field_serializer("price_change", "max_drawdown", "annualized_volatility")
    def decimal_string(self, value):
        return format(value, "f") if value is not None else None


class SnapshotEvidence(BaseModel):
    id: str
    content_hash: str
    source: str
    source_interface: str
    adjustment: Literal["qfq"]
    fetched_at: datetime
    requested_start: date
    requested_end: date
    point_count: int


class ResearchResponse(BaseModel):
    symbol: str
    start_date: date
    end_date: date
    status: Literal["complete", "pending", "no_data"]
    snapshot: SnapshotEvidence | None = None
    reasons: list[str]
    missing_dates: list[date] = []
    halt_dates: list[date] = []
    halt_sources: list[str] = []
    calendar_source: str | None = None
    statistics: ResearchStatistics | None = None
    algorithm_version: str
    formulas: dict[str, str]
    value_unit: Literal["ratio"] = "ratio"
    disclosure: str = "前复权价格变化不是投资总回报；年化假设252。停牌跨期按相邻观察收益计，不能代表停牌期间逐日波动。"
