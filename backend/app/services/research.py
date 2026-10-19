"""Read one immutable version and check its calendar evidence before statistics."""

from datetime import date

from sqlalchemy.exc import SQLAlchemyError

from app.analysis.data_health import expected_day
from app.analysis.research import FORMULAS, VERSION, statistics, validate_points
from app.collectors.validator import MarketDataValidationError, validate_date_range
from app.core.errors import ApplicationError
from app.repositories.research import ResearchRepository
from app.repositories.stocks import StockRepository
from app.schemas.research import ResearchResponse, SnapshotEvidence
from app.services.stock_analysis import StockAnalysisService
from app.services.stock_queries import _missing, _symbol, _unavailable


class ResearchService(StockAnalysisService):
    def analyze(self, symbol, start: date, end: date, *, version=None):
        canonical = _symbol(symbol)
        try:
            validate_date_range(start, end)
        except MarketDataValidationError:
            raise ApplicationError("invalid_date_range", "Invalid research range", 422) from None
        calendar, halts, reasons = self.context()
        target = expected_day(calendar, self.clock())
        result = dict(
            symbol=canonical,
            start_date=start,
            end_date=end,
            status="pending",
            algorithm_version=VERSION,
            formulas=FORMULAS,
            reasons=reasons,
            calendar_source=calendar.source if calendar else None,
        )
        try:
            with self.session_factory() as session, session.begin():
                session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
                stock = StockRepository(session).get(canonical)
                if stock is None:
                    raise _missing()
                repository = ResearchRepository(session)
                snapshot = repository.snapshot(canonical, version)
                if snapshot is None:
                    result.update(status="no_data", reasons=[*reasons, "snapshot_unavailable"])
                    return ResearchResponse(**result)
                result["snapshot"] = SnapshotEvidence.model_validate(snapshot, from_attributes=True)
                all_points = repository.points(snapshot.id)
                points = [(d, p) for d, p in all_points if start <= d <= end]
                if stock.list_date is None:
                    reasons.append("listing_date_unknown")
                if not calendar or target is None or start < calendar.start or end > calendar.end:
                    reasons.append("calendar_coverage_missing")
                else:
                    checked_start = max(start, stock.list_date or start)
                    checked_end = min(end, target)
                    sessions = {d for d in calendar.days if checked_start <= d <= checked_end}
                    records = [r for r in halts.records if r.symbol == canonical] if halts else []
                    halted = {
                        d
                        for d in sessions
                        if any(r.start <= d <= r.confirmed_through for r in records)
                    }
                    observed = {d for d, _ in points}
                    missing = sorted(sessions - halted - observed)
                    result.update(
                        missing_dates=missing,
                        halt_dates=sorted(halted),
                        halt_sources=sorted(
                            {
                                r.source_url
                                for r in records
                                if any(r.start <= d <= r.confirmed_through for d in halted)
                            }
                        ),
                    )
                    if missing:
                        reasons.append("unexplained_missing_dates")
                    if observed - (sessions - halted):
                        reasons.append("unexpected_trading_dates")
                if not points:
                    reasons.append("no_observations")
                if snapshot.requested_start > start or snapshot.requested_end < min(
                    end, target or end
                ):
                    # Listing clips the left boundary; it does not waive missing observations.
                    if snapshot.requested_start != stock.list_date or snapshot.requested_end < min(
                        end, target or end
                    ):
                        reasons.append("snapshot_range_incomplete")
                try:
                    validate_points(all_points)
                    if len(all_points) != snapshot.point_count:
                        raise ValueError()
                except ValueError:
                    reasons.append("snapshot_integrity_invalid")
                if not reasons:
                    result.update(status="complete", statistics=statistics(points))
                return ResearchResponse(**result)
        except SQLAlchemyError:
            raise _unavailable() from None
