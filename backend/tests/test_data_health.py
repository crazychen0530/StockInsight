"""Explicit simulated data; verify calendar boundaries and independent numeric results."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.analysis.data_health import inspect_data
from app.analysis.moving_averages import ClosePoint, calculate_moving_averages
from app.jobs.scheduler import TradingCalendar
from app.jobs.trading_halts import TradingHalt, TradingHalts

DAYS = tuple(
    date(2026, 6, 1) + timedelta(days=i)
    for i in range(100)
    if (date(2026, 6, 1) + timedelta(days=i)).weekday() < 5
)
CALENDAR = TradingCalendar(
    "fixture_simulated", date(2026, 6, 1), date(2026, 12, 31), frozenset(DAYS)
)
SYMBOL = "000001.SZ"
POINTS = tuple(ClosePoint(SYMBOL, day, Decimal(i + 1)) for i, day in enumerate(DAYS))


def inspect(**changes):
    points = changes.pop("points", POINTS)
    shown_days = changes.pop("shown_days", DAYS)
    rows = [
        SimpleNamespace(trade_date=p.trade_date, close=p.close, source="fixture_simulated")
        for p in points
        if p.trade_date in shown_days
    ]
    inputs = dict(
        symbol=SYMBOL,
        list_date=DAYS[0],
        start=DAYS[0],
        end=DAYS[-1],
        now=datetime.combine(DAYS[-1], datetime.min.time(), UTC).replace(hour=8),
        calendar=CALENDAR,
        halts=TradingHalts(()),
        points=points,
        prices=rows,
        indicators=calculate_moving_averages(points),
    )
    inputs.update(changes)
    return inspect_data(**inputs)


def test_complete_and_independent_decimal_observations():
    health, observations = inspect()
    assert health.status == "complete" and health.expected_count == len(DAYS)
    assert health.indicator_status == "verified"
    # Final 20 values are 53..72: mean=62.5, close=72, deviation=15.2%.
    assert len(DAYS) == 72
    assert observations[0].ma20 == Decimal("62.5000")
    assert observations[0].value == Decimal("15.2000")
    assert observations[1].value == Decimal("1.0000")
    assert observations[1].previous_date == DAYS[-2]


def test_missing_is_never_inferred_as_halt():
    health, observations = inspect(points=POINTS[:30] + POINTS[31:])
    assert health.status == "incomplete" and health.missing_dates == [DAYS[30]]
    assert not observations and not health.halt_dates


def halt(through):
    return TradingHalts(
        (
            TradingHalt(
                SYMBOL,
                DAYS[30],
                through,
                "https://www.szse.cn/fixture-simulated",
                DAYS[29],
                DAYS[29],
            ),
        )
    )


def test_reviewed_halt_exempts_only_finite_dates():
    health, _ = inspect(points=POINTS[:30] + POINTS[31:], halts=halt(DAYS[30]))
    assert health.status == "complete" and health.halt_dates == [DAYS[30]]
    health, observations = inspect(points=POINTS[:30] + POINTS[32:], halts=halt(DAYS[30]))
    assert health.missing_dates == [DAYS[31]] and not observations


def test_halt_with_price_is_conflict():
    health, observations = inspect(halts=halt(DAYS[30]))
    assert health.unexpected_dates == [DAYS[30]] and not observations


def test_prelisting_and_holiday_not_missing():
    calendar = replace(CALENDAR, days=CALENDAR.days - {DAYS[25]})
    health, _ = inspect(points=POINTS[10:25] + POINTS[26:], list_date=DAYS[10], calendar=calendar)
    assert not health.missing_dates and health.status == "complete"


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"list_date": None}, "listing_date_unknown"),
        ({"calendar": None}, "calendar_unavailable"),
        ({"start": date(2025, 12, 1)}, "calendar_coverage_missing"),
        ({"end": date(2027, 1, 1)}, "calendar_coverage_missing"),
        ({"now": datetime(2027, 1, 1, tzinfo=UTC)}, "calendar_coverage_missing"),
        ({"truncated": True}, "range_truncated"),
        ({"configuration_reasons": ["halt_registry_invalid"]}, "halt_registry_invalid"),
    ],
)
def test_uncertainty_suppresses_observations(changes, reason):
    health, observations = inspect(**changes)
    assert reason in health.reasons and health.status != "complete" and not observations


def test_before_close_does_not_count_open_session_as_missing():
    now = datetime.combine(DAYS[-1], datetime.min.time(), UTC).replace(hour=6)
    health, _ = inspect(points=POINTS[:-1], now=now)
    assert health.expected_trade_date == DAYS[-2] and health.status == "complete"
    assert not health.missing_dates
    after, _ = inspect(points=POINTS[:-1])
    assert after.missing_dates == [DAYS[-1]]


def test_nontrading_weekend_uses_last_closed_session():
    friday = next(day for day in reversed(DAYS) if day.weekday() == 4)
    health, _ = inspect(
        end=friday, now=datetime.combine(friday + timedelta(days=1), datetime.min.time(), UTC)
    )
    assert health.expected_trade_date == friday


def test_unknown_calendar_input_before_selected_window_is_not_complete():
    calendar = replace(CALENDAR, start=DAYS[20], days=frozenset(DAYS[20:]))
    health, observations = inspect(calendar=calendar, start=DAYS[-2], shown_days=DAYS[-2:])
    assert "indicator_input_coverage_unknown" in health.reasons and not observations


def test_gap_before_viewport_suppresses_moving_average_summary():
    health, observations = inspect(
        points=POINTS[:30] + POINTS[31:], start=DAYS[-2], shown_days=DAYS[-2:]
    )
    assert not health.missing_dates
    assert "indicator_input_gap" in health.reasons and not observations


def test_outdated_persisted_indicators_suppresses_summary():
    rows = list(calculate_moving_averages(POINTS))
    rows[-1] = replace(rows[-1], ma20=Decimal("999"))
    health, observations = inspect(indicators=rows)
    assert health.indicator_status == "out_of_sync" and not observations


def test_empty_and_insufficient_history():
    health, observations = inspect(points=())
    assert health.status == "no_data" and not observations
    health, observations = inspect(points=POINTS[:5], end=DAYS[4])
    assert health.indicator_status == "insufficient_history" and not observations


def test_zero_denominator_does_not_emit_percentage():
    points = tuple(replace(point, close=Decimal(0)) for point in POINTS)
    health, observations = inspect(points=points)
    assert health.status == "complete"
    assert [row.kind for row in observations] == ["ma20_change"]


def test_source_transition_reported():
    rows = [
        SimpleNamespace(
            trade_date=p.trade_date, close=p.close, source="fixture_a" if i < 20 else "fixture_b"
        )
        for i, p in enumerate(POINTS)
    ]
    health, _ = inspect(prices=rows)
    assert health.source_changes == [DAYS[20]]


def test_nontrading_predecessor_prevents_summary_even_outside_viewport():
    weekend = next(day + timedelta(days=1) for day in DAYS[20:40] if day.weekday() == 4)
    points = tuple(
        sorted((*POINTS, ClosePoint(SYMBOL, weekend, Decimal("2"))), key=lambda row: row.trade_date)
    )
    health, observations = inspect(points=points, start=DAYS[-2], shown_days=DAYS[-2:])
    assert "indicator_input_conflict" in health.reasons and not observations


def test_prelisting_predecessors_do_not_enter_verified_summary():
    health, observations = inspect(list_date=DAYS[40], start=DAYS[-2], shown_days=DAYS[-2:])
    assert "indicator_input_conflict" in health.reasons and not observations


def test_missing_history_before_first_collected_row_suppresses_summary():
    health, observations = inspect(
        points=POINTS[10:35], start=DAYS[34], end=DAYS[34], shown_days=DAYS[34:35]
    )
    assert not health.missing_dates  # The selected date itself is present.
    assert health.status == "pending"
    assert "indicator_input_gap" in health.reasons and not observations


def test_history_before_calendar_cannot_prove_short_window_complete():
    health, observations = inspect(
        points=POINTS[:25],
        list_date=DAYS[0] - timedelta(days=100),
        start=DAYS[24],
        end=DAYS[24],
        shown_days=DAYS[24:25],
    )
    assert "indicator_input_coverage_unknown" in health.reasons and not observations


def test_new_listing_with_twenty_complete_sessions_can_emit_observation():
    health, observations = inspect(
        points=POINTS[10:30],
        list_date=DAYS[10],
        start=DAYS[29],
        end=DAYS[29],
        shown_days=DAYS[29:30],
    )
    assert health.status == "complete" and health.indicator_status == "verified"
    assert [row.kind for row in observations] == ["close_vs_ma20"]


def test_gap_older_than_required_windows_does_not_block_current_summary():
    health, observations = inspect(points=POINTS[1:], start=DAYS[-1], shown_days=DAYS[-1:])
    assert health.status == "complete" and observations


def test_different_indicator_version_never_passes_by_value_alone():
    indicators = [
        replace(row, calculation_version="obsolete-v0") for row in calculate_moving_averages(POINTS)
    ]
    health, observations = inspect(indicators=indicators)
    assert health.indicator_status == "out_of_sync" and not observations


@pytest.mark.parametrize("before_listing", [False, True])
def test_range_without_eligible_sessions_is_not_verified(before_listing):
    friday = next(day for day in DAYS[20:] if day.weekday() == 4)
    start = friday if before_listing else friday + timedelta(days=1)
    end = start if before_listing else start + timedelta(days=1)
    list_date = end + timedelta(days=3) if before_listing else DAYS[0]
    health, observations = inspect(
        start=start,
        end=end,
        shown_days=(),
        list_date=list_date,
        points=tuple(point for point in POINTS if point.trade_date >= list_date),
    )
    assert health.status == "pending" and health.expected_count == 0
    assert "no_closed_sessions_in_range" in health.reasons and not observations
