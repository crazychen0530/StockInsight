"""Read every analysis input in one repeatable-read transaction; no provider calls."""

import hashlib
import json
from datetime import UTC, date, datetime

from sqlalchemy.exc import SQLAlchemyError

from app.analysis.data_health import expected_day, inspect_data
from app.analysis.moving_averages import CALCULATION_VERSION
from app.collectors.validator import MarketDataValidationError, validate_date_range
from app.core.errors import ApplicationError
from app.jobs.scheduler import TradingCalendar
from app.jobs.trading_halts import TradingHalts
from app.repositories.coverage import CoverageRepository
from app.repositories.daily_prices import DailyPriceRepository
from app.repositories.indicators import IndicatorRepository
from app.repositories.stocks import StockRepository
from app.schemas.analysis import CoverageResponse, MarketCoverage, StockAnalysis
from app.schemas.indicators import IndicatorListResponse, IndicatorResponse
from app.schemas.stocks import DailyPriceListResponse, DailyPriceResponse
from app.services.stock_queries import _missing, _symbol, _unavailable


class StockAnalysisService:
    def __init__(self, session_factory, *, calendar_path=None, halts_path=None, clock=None):
        self.session_factory = session_factory
        self.calendar_path, self.halts_path = calendar_path, halts_path
        self.clock = clock or (lambda: datetime.now(UTC))

    def context(self):
        reasons = []
        calendar, halts = None, None
        for path, loader, code in (
            (self.calendar_path, TradingCalendar, "calendar_invalid"),
            (self.halts_path, TradingHalts, "halt_registry_invalid"),
        ):
            if path:
                try:
                    loaded = loader.load(path)
                    if loader is TradingCalendar:
                        calendar = loaded
                    else:
                        halts = loaded
                except (OSError, ValueError, KeyError, TypeError, AttributeError):
                    reasons.append(code)
        if not self.halts_path:
            reasons.append("halt_registry_unavailable")
        return calendar, halts, reasons

    def coverage(self, symbols):
        canonical = tuple(_symbol(value) for value in symbols)
        if len(canonical) > 100:
            raise ApplicationError("too_many_symbols", "At most 100 symbols", 422)
        calendar, halts, reasons = self.context()
        target = expected_day(calendar, self.clock())
        try:
            with self.session_factory() as session, session.begin():
                session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
                repository = CoverageRepository(session)
                values = {row[0]: row[1:] for row in repository.counts(canonical)}
                items = []
                for symbol in canonical:
                    latest, count = values.get(symbol, (None, 0))
                    expected = (
                        halts.expected_day(symbol, target, calendar.days)
                        if (halts and target)
                        else target
                    )
                    status = (
                        "no_data"
                        if not count
                        else "pending"
                        if expected is None or reasons
                        else (
                            "stale"
                            if latest < expected
                            else "available"
                            if latest == expected
                            else "pending"
                        )
                    )
                    items.append(
                        MarketCoverage(
                            symbol=symbol,
                            latest_trade_date=latest,
                            price_count=count,
                            status=status,
                        )
                    )
                return CoverageResponse(
                    covered_stocks=repository.total(),
                    items=items,
                    expected_trade_date=target,
                    calendar_source=calendar.source if calendar else None,
                )
        except SQLAlchemyError:
            raise _unavailable() from None

    def analyze(self, symbol, start: date, end: date, *, limit=1000):
        canonical = _symbol(symbol)
        try:
            validate_date_range(start, end)
        except MarketDataValidationError:
            raise ApplicationError(
                "invalid_date_range", "Invalid analysis date range", 422
            ) from None
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ApplicationError("invalid_price_limit", "Invalid analysis limit", 422)
        calendar, halts, reasons = self.context()
        now = self.clock()
        try:
            with self.session_factory() as session, session.begin():
                session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
                stock = StockRepository(session).get(canonical)
                if stock is None:
                    raise _missing()
                points = IndicatorRepository(session).closes(canonical)
                rows = DailyPriceRepository(session).query(canonical, start, end, limit + 1)
                prices = DailyPriceListResponse(
                    symbol=canonical,
                    start_date=start,
                    end_date=end,
                    limit=limit,
                    has_more=len(rows) > limit,
                    items=[DailyPriceResponse.model_validate(row) for row in rows[:limit]],
                )
                indicator_rows = IndicatorRepository(session).query(
                    canonical, start, end, CALCULATION_VERSION, limit + 1
                )
                indicators = IndicatorListResponse(
                    symbol=canonical,
                    start_date=start,
                    end_date=end,
                    limit=limit,
                    has_more=len(indicator_rows) > limit,
                    calculation_version=CALCULATION_VERSION,
                    items=[IndicatorResponse.model_validate(row) for row in indicator_rows[:limit]],
                )
                health, observations = inspect_data(
                    symbol=canonical,
                    list_date=stock.list_date,
                    start=start,
                    end=end,
                    now=now,
                    calendar=calendar,
                    halts=halts,
                    points=points,
                    prices=prices.items,
                    indicators=indicators.items,
                    truncated=prices.has_more or indicators.has_more,
                    configuration_reasons=reasons,
                )
                # Include all historical closes: a changed predecessor affects rolling windows.
                evidence = json.dumps(
                    {
                        "stock": repr(stock),
                        "points": [repr(row) for row in points],
                        "prices": prices.model_dump(mode="json"),
                        "indicators": indicators.model_dump(mode="json"),
                        "health": health.model_dump(mode="json"),
                        "calendar": sorted(str(day) for day in calendar.days) if calendar else None,
                        "halts": repr(halts),
                    },
                    sort_keys=True,
                )
                revision = hashlib.sha256(evidence.encode()).hexdigest()
                return StockAnalysis(
                    symbol=canonical,
                    as_of=now,
                    data_revision=revision,
                    calculation_version=CALCULATION_VERSION,
                    health=health,
                    observations=observations,
                    prices=prices,
                    indicators=indicators,
                )
        except SQLAlchemyError:
            raise _unavailable() from None
