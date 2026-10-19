"""No network or synthetic production data: capture rejection and atomic worker contracts."""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from app.core.errors import ApplicationError
from app.services.research_capture import ResearchCaptureService

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def capture(monkeypatch):
    stock = SimpleNamespace(list_date=date(2026, 1, 5))
    stock_repository = Mock()
    stock_repository.get.return_value = stock
    repository = Mock()
    repository.append.return_value = ("fixture-version", True)
    monkeypatch.setattr("app.services.research_capture.StockRepository", lambda _: stock_repository)
    monkeypatch.setattr("app.services.research_capture.ResearchRepository", lambda _: repository)
    provider = Mock()
    provider.source = "tencent"
    provider.source_interface = "stock_zh_a_hist_tx"
    points = [(date(2026, 1, d), Decimal(10)) for d in (5, 6, 7)]
    provider.closes.return_value = points, datetime(2026, 1, 8, tzinfo=UTC), "a" * 64
    service = ResearchCaptureService(
        MagicMock(),
        provider=provider,
        calendar_path=ROOT / "config/calendars/sse_szse_2026.json",
        halts_path=ROOT / "config/calendars/stock_halts.json",
        clock=lambda: datetime(2026, 1, 8, 1, tzinfo=UTC),
    )
    return service, provider, repository, stock


def test_capture_whole_listing_history_and_publish_one_snapshot(capture):
    service, provider, repository, stock = capture
    result = service.capture("000001.SZ")
    provider.closes.assert_called_once_with("000001.SZ", stock.list_date, date(2026, 1, 7))
    assert result["version"] == "fixture-version"
    assert repository.append.call_count == 1
    assert repository.append.call_args.kwargs["end"] == date(2026, 1, 7)
    assert repository.append.call_args.kwargs["source"] == "tencent"
    assert repository.append.call_args.kwargs["source_interface"] == "stock_zh_a_hist_tx"


@pytest.mark.parametrize("kind", ["trailing", "internal", "halt_conflict", "listing", "calendar"])
def test_incomplete_or_unverified_capture_never_publishes(capture, kind):
    service, provider, repository, stock = capture
    if kind == "trailing":
        provider.closes.return_value[0].pop()
    if kind == "internal":
        provider.closes.return_value[0].pop(1)
    if kind == "halt_conflict":
        service.context = Mock(
            return_value=(
                service.context()[0],
                SimpleNamespace(
                    records=[
                        SimpleNamespace(
                            symbol="000001.SZ",
                            start=date(2026, 1, 6),
                            confirmed_through=date(2026, 1, 6),
                        )
                    ],
                    expected_day=lambda *args: date(2026, 1, 7),
                ),
                [],
            )
        )
    if kind == "listing":
        stock.list_date = None
    if kind == "calendar":
        service.calendar_path = None
    with pytest.raises(ApplicationError):
        service.capture("000001.SZ")
    repository.append.assert_not_called()


def test_listing_preserves_independent_provenance_and_uses_one_write(capture):
    service, provider, repository, _ = capture
    fetched = datetime(2026, 1, 8, tzinfo=UTC)
    provider.listing.return_value = date(1991, 4, 3), fetched
    assert service.listing("000001.SZ")["list_date"] == date(1991, 4, 3)
    repository.listing.assert_called_once_with("000001.SZ", date(1991, 4, 3), fetched)
    repository.append.assert_not_called()
