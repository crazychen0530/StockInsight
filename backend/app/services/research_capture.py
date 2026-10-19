"""Explicit worker operations, one stock per atomic transaction."""

from app.analysis.data_health import expected_day
from app.collectors.research import ResearchProvider
from app.core.errors import ApplicationError
from app.repositories.research import ResearchRepository
from app.repositories.stocks import StockRepository
from app.services.stock_analysis import StockAnalysisService
from app.services.stock_queries import _missing, _symbol


class ResearchCaptureService(StockAnalysisService):
    def __init__(self, *args, provider=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.provider = provider or ResearchProvider()

    def listing(self, symbol):
        symbol = _symbol(symbol)
        listed, fetched = self.provider.listing(symbol)
        with self.session_factory() as session, session.begin():
            if StockRepository(session).get(symbol) is None:
                raise _missing()
            ResearchRepository(session).listing(symbol, listed, fetched)
        return {"symbol": symbol, "list_date": listed, "fetched_at": fetched}

    def capture(self, symbol):
        symbol = _symbol(symbol)
        calendar, halts, reasons = self.context()
        target = expected_day(calendar, self.clock())
        if reasons or not calendar or not target:
            raise ApplicationError(
                "research_calendar_unavailable", "Reviewed calendar required", 422
            )
        with self.session_factory() as session, session.begin():
            stock = StockRepository(session).get(symbol)
        if stock is None:
            raise _missing()
        if stock.list_date is None:
            raise ApplicationError("listing_date_unknown", "Collect listing date first", 422)
        points, fetched, digest = self.provider.closes(symbol, stock.list_date, target)
        expected = halts.expected_day(symbol, target, calendar.days)
        # Detect trailing truncation as well as internal gaps in the reviewed calendar.
        observed = {d for d, _ in points}
        wanted = {
            d
            for d in calendar.days
            if max(stock.list_date, calendar.start) <= d <= target
            and not any(
                r.symbol == symbol and r.start <= d <= r.confirmed_through for r in halts.records
            )
        }
        if (
            points[-1][0] != expected
            or wanted - observed
            or any(d not in wanted for d in observed if calendar.start <= d <= calendar.end)
        ):
            raise ApplicationError(
                "research_history_incomplete", "Research history requires review", 422
            )
        with self.session_factory() as session, session.begin():
            version, created = ResearchRepository(session).append(
                symbol=symbol,
                points=points,
                content_hash=digest,
                fetched_at=fetched,
                start=stock.list_date,
                end=target,
                source=self.provider.source,
                source_interface=self.provider.source_interface,
            )
        return {
            "symbol": symbol,
            "version": version,
            "created": created,
            "point_count": len(points),
            "source": self.provider.source,
            "source_interface": self.provider.source_interface,
        }
