"""Safe degradation of local evidence inputs and service error boundaries."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import ApplicationError
from app.jobs.scheduler import TradingCalendar
from app.jobs.trading_halts import TradingHalts
from app.services.stock_analysis import StockAnalysisService


@pytest.mark.parametrize(
    "contents", ["[]", "null", "{}", "not json", '{"version": 1, "records": [null]}']
)
def test_invalid_local_context_degrades_without_exposing_paths(tmp_path, contents):
    path = tmp_path / "private-name.json"
    path.write_text(contents)
    service = StockAnalysisService(None, calendar_path=str(path), halts_path=str(path))
    calendar, halts, reasons = service.context()
    assert calendar is None and halts is None
    assert reasons == ["calendar_invalid", "halt_registry_invalid"]
    assert "private-name" not in str(reasons)


def test_missing_context_is_explicit():
    calendar, halts, reasons = StockAnalysisService(None).context()
    assert calendar is None and halts is None
    assert reasons == ["halt_registry_unavailable"]


def test_coverage_bounds_and_storage_errors_are_safe():
    service = StockAnalysisService(MagicMock(side_effect=SQLAlchemyError("private-password")))
    with pytest.raises(ApplicationError) as error:
        service.coverage(["000001.SZ"] * 101)
    assert error.value.status_code == 422
    with pytest.raises(ApplicationError) as error:
        service.coverage(["000001.SZ"])
    assert error.value.code == "stock_query_unavailable"
    assert "private-password" not in str(error.value)


@pytest.mark.parametrize("reason", ["halt_registry_unavailable", "halt_registry_invalid"])
def test_coverage_with_untrusted_halts_stays_pending(monkeypatch, reason):
    day = date(2026, 10, 19)
    calendar = TradingCalendar("fixture_simulated", day, day, frozenset({day}))
    service = StockAnalysisService(MagicMock(), clock=lambda: datetime(2026, 10, 19, 8, tzinfo=UTC))
    monkeypatch.setattr(service, "context", lambda: (calendar, None, [reason]))
    repository = MagicMock()
    repository.counts.return_value = [("000001.SZ", day, 1)]
    repository.total.return_value = 1
    monkeypatch.setattr("app.services.stock_analysis.CoverageRepository", lambda _: repository)
    result = service.coverage(["000001.SZ", "000002.SZ"])
    assert [row.status for row in result.items] == ["pending", "no_data"]
    monkeypatch.setattr(service, "context", lambda: (calendar, TradingHalts(()), []))
    assert service.coverage(["000001.SZ"]).items[0].status == "available"
