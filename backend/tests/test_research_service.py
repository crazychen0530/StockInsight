"""Calendar, immutable version selection and guarded read statistics using synthetic closes."""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import ApplicationError
from app.services.research import ResearchService

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def scenario(monkeypatch):
    snapshot = SimpleNamespace(
        id="12345678-1234-1234-1234-123456789abc",
        symbol="000001.SZ",
        source="fixture",
        source_interface="fixture",
        adjustment="qfq",
        fetched_at=datetime(2026, 1, 8, tzinfo=UTC),
        requested_start=date(2026, 1, 5),
        requested_end=date(2026, 1, 7),
        content_hash="a" * 64,
        point_count=3,
    )
    stock = SimpleNamespace(list_date=date(2026, 1, 5))
    repository = Mock()
    repository.snapshot.return_value = snapshot
    repository.points.return_value = [
        (date(2026, 1, d), Decimal(v)) for d, v in [(5, 10), (6, 20), (7, 10)]
    ]
    stocks = Mock()
    stocks.get.return_value = stock
    monkeypatch.setattr("app.services.research.ResearchRepository", lambda _: repository)
    monkeypatch.setattr("app.services.research.StockRepository", lambda _: stocks)
    service = ResearchService(
        MagicMock(),
        calendar_path=ROOT / "config/calendars/sse_szse_2026.json",
        halts_path=ROOT / "config/calendars/stock_halts.json",
        clock=lambda: datetime(2026, 1, 8, 1, tzinfo=UTC),
    )
    return service, repository, stock, snapshot


def test_complete_read_uses_one_requested_version_and_decimal_strings(scenario):
    service, repository, _, snapshot = scenario
    response = service.analyze("000001.SZ", date(2026, 1, 5), date(2026, 1, 7), version=snapshot.id)
    assert response.status == "complete"
    assert response.statistics.max_drawdown == Decimal("-0.5")
    assert response.model_dump(mode="json")["statistics"]["price_change"] == "0.00000000"
    repository.snapshot.assert_called_once_with("000001.SZ", snapshot.id)
    repository.points.assert_called_once_with(snapshot.id)


@pytest.mark.parametrize(
    "failure",
    ["listing", "gap", "duplicate", "future", "count", "range", "zero", "empty", "calendar"],
)
def test_uncertain_or_invalid_evidence_never_emits_statistics(scenario, failure):
    service, repository, stock, snapshot = scenario
    if failure == "listing":
        stock.list_date = None
    if failure == "gap":
        repository.points.return_value.pop(1)
    if failure == "duplicate":
        repository.points.return_value[1] = repository.points.return_value[0]
    if failure == "future":
        repository.points.return_value.append((date(2026, 1, 8), Decimal(1)))
    if failure == "count":
        snapshot.point_count = 4
    if failure == "range":
        snapshot.requested_end = date(2026, 1, 6)
    if failure == "zero":
        repository.points.return_value[1] = (date(2026, 1, 6), Decimal(0))
    if failure == "empty":
        repository.points.return_value = []
    if failure == "calendar":
        service.calendar_path = None
    result = service.analyze(
        "000001.SZ", date(2026, 1, 5), date(2026, 1, 8) if failure == "future" else date(2026, 1, 7)
    )
    assert result.status == "pending" and result.statistics is None and result.reasons


def test_missing_snapshot_is_explicit_without_upstream_fetch(scenario):
    service, repository, _, _ = scenario
    repository.snapshot.return_value = None
    response = service.analyze("000001.SZ", date(2026, 1, 5), date(2026, 1, 7))
    assert (
        response.status == "no_data" and response.snapshot is None and response.statistics is None
    )


def test_invalid_ranges_and_storage_errors_are_safe(scenario):
    service = scenario[0]
    with pytest.raises(ApplicationError) as error:
        service.analyze("000001.SZ", date(2026, 1, 7), date(2026, 1, 5))
    assert error.value.status_code == 422
    service.session_factory = Mock(side_effect=SQLAlchemyError("private-secret"))
    with pytest.raises(ApplicationError) as error:
        service.analyze("000001.SZ", date(2026, 1, 5), date(2026, 1, 7))
    assert "private-secret" not in str(error.value)
