"""One read snapshot for health, chart inputs and reproducible observations."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.schemas.indicators import IndicatorListResponse
from app.schemas.stocks import DailyPriceListResponse


class DataHealth(BaseModel):
    status: Literal["no_data", "pending", "incomplete", "complete"]
    latest_trade_date: date | None
    expected_trade_date: date | None
    checked_start: date
    checked_end: date
    expected_count: int | None
    observed_count: int
    missing_dates: list[date]
    unexpected_dates: list[date]
    halt_dates: list[date]
    halt_sources: list[str]
    calendar_source: str | None
    reasons: list[str]
    source_changes: list[date]
    indicator_status: Literal["verified", "insufficient_history", "out_of_sync", "unavailable"]


class Observation(BaseModel):
    kind: Literal["close_vs_ma20", "ma20_change"]
    trade_date: date
    previous_date: date | None = None
    close: Decimal
    ma20: Decimal
    previous_ma20: Decimal | None = None
    value: Decimal
    formula: str
    text: str


class StockAnalysis(BaseModel):
    symbol: str
    as_of: datetime
    data_revision: str
    calculation_version: str
    observation_version: str = "ma-observation-v1"
    health: DataHealth
    observations: list[Observation]
    prices: DailyPriceListResponse
    indicators: IndicatorListResponse


class MarketCoverage(BaseModel):
    symbol: str
    latest_trade_date: date | None
    price_count: int
    status: Literal["no_data", "pending", "stale", "available"]


class CoverageResponse(BaseModel):
    covered_stocks: int
    items: list[MarketCoverage]
    expected_trade_date: date | None
    calendar_source: str | None
