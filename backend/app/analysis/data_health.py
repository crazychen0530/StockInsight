"""Pure, conservative calendar coverage and Decimal observation rules."""

from datetime import time as daytime
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext

from app.analysis.moving_averages import calculate_moving_averages
from app.core.errors import ApplicationError
from app.schemas.analysis import DataHealth, Observation


def expected_day(calendar, now):
    if calendar is None:
        return None
    try:
        # A closed session differs from the scheduler's later provider-readiness time.
        return calendar.target_day(now, daytime(15), catch_up=True)
    except ApplicationError:
        return None


def inspect_data(
    *,
    symbol,
    list_date,
    start,
    end,
    now,
    calendar,
    halts,
    points,
    prices,
    indicators,
    truncated=False,
    configuration_reasons=(),
):
    target = expected_day(calendar, now)
    dates = {point.trade_date for point in points}
    latest = max(dates, default=None)
    reasons = list(configuration_reasons)
    if calendar is None:
        reasons.append("calendar_unavailable")
    elif target is None or start < calendar.start or end > calendar.end:
        reasons.append("calendar_coverage_missing")
    if list_date is None:
        reasons.append("listing_date_unknown")
    if target and start > target:
        reasons.append("no_closed_sessions_in_range")
    if truncated:
        reasons.append("range_truncated")
    checked_start = max(start, list_date) if list_date else start
    checked_end = min(end, target) if target else end
    expected = None
    missing, unexpected, halt_dates, halt_sources = [], [], [], []
    if calendar is not None and "calendar_coverage_missing" not in reasons and target:
        sessions = {day for day in calendar.days if checked_start <= day <= checked_end}
        if not sessions:
            reasons.append("no_closed_sessions_in_range")
        records = [row for row in halts.records if row.symbol == symbol] if halts else []
        halted = {
            day
            for day in sessions
            if any(row.start <= day <= row.confirmed_through for row in records)
        }
        halt_dates = sorted(halted)
        halt_sources = sorted(
            {
                row.source_url
                for row in records
                if any(row.start <= day <= row.confirmed_through for day in halted)
            }
        )
        expected = sessions - halted
        missing = sorted(expected - dates)
        # A price during a reviewed halt is also a conflict requiring review.
        unexpected = sorted(
            day
            for day in dates
            if start <= day <= end
            and (
                day not in calendar.days
                or day > target
                or (list_date and day < list_date)
                or day in halted
            )
        )
    if missing:
        reasons.append("unexplained_missing_dates")
    if unexpected:
        reasons.append("unexpected_trading_dates")
    # Check the predecessors used by every displayed MA, including outside the viewport.
    if calendar and target and points and prices:
        selected_dates = {row.trade_date for row in prices}
        ordered = sorted(points, key=lambda row: row.trade_date)
        first_index = next(i for i, row in enumerate(ordered) if row.trade_date in selected_dates)
        dependency_start = ordered[max(0, first_index - 59)].trade_date
        # Observed rows alone cannot establish that the beginning of history is present.
        # Check up to 59 eligible predecessors even when fewer rows were collected.
        predecessors = sorted(
            day
            for day in calendar.days
            if day < ordered[first_index].trade_date
            and (list_date is None or day >= list_date)
            and not (
                halts
                and any(
                    row.symbol == symbol and row.start <= day <= row.confirmed_through
                    for row in halts.records
                )
            )
        )
        if predecessors:
            dependency_start = min(dependency_start, predecessors[-59:][0])
        if first_index < 59 and (list_date is None or list_date < calendar.start):
            reasons.append("indicator_input_coverage_unknown")
        dependency_end = prices[-1].trade_date
        if dependency_start < calendar.start or dependency_end > calendar.end:
            reasons.append("indicator_input_coverage_unknown")
        else:
            dependency_days = {
                day for day in calendar.days if dependency_start <= day <= dependency_end
            }
            exempt = {
                day
                for day in dependency_days
                if halts
                and any(
                    row.symbol == symbol and row.start <= day <= row.confirmed_through
                    for row in halts.records
                )
            }
            dependency_observed = {
                day for day in dates if dependency_start <= day <= dependency_end
            }
            if dependency_days - exempt - dates:
                reasons.append("indicator_input_gap")
            if dependency_observed - (dependency_days - exempt) or (
                list_date and any(day < list_date for day in dependency_observed)
            ):
                reasons.append("indicator_input_conflict")
    computed = {row.trade_date: row for row in calculate_moving_averages(points)}
    persisted = {row.trade_date: row for row in indicators}
    shown = [row for row in prices]
    indicator_status = "unavailable"
    if shown:
        matches = all(
            row.trade_date in persisted
            and persisted[row.trade_date].calculation_version
            == computed[row.trade_date].calculation_version
            and all(
                getattr(persisted[row.trade_date], key) == getattr(computed[row.trade_date], key)
                for key in ("ma5", "ma20", "ma60")
            )
            for row in shown
        )
        indicator_status = (
            "out_of_sync"
            if not matches
            else (
                "insufficient_history"
                if computed[shown[-1].trade_date].ma20 is None
                else "verified"
            )
        )
        if not matches:
            reasons.append("indicators_out_of_sync")
    status = (
        "no_data"
        if not dates
        else "incomplete"
        if missing or unexpected
        else ("pending" if reasons else "complete")
    )
    changes = [
        right.trade_date
        for left, right in zip(shown, shown[1:], strict=False)
        if left.source != right.source
    ]
    health = DataHealth(
        status=status,
        latest_trade_date=latest,
        expected_trade_date=target,
        checked_start=checked_start,
        checked_end=max(checked_start, checked_end),
        expected_count=len(expected) if expected is not None else None,
        observed_count=sum(checked_start <= day <= checked_end for day in dates),
        missing_dates=missing,
        unexpected_dates=unexpected,
        halt_dates=halt_dates,
        halt_sources=halt_sources,
        calendar_source=calendar.source if calendar else None,
        reasons=list(dict.fromkeys(reasons)),
        source_changes=changes,
        indicator_status=indicator_status,
    )
    observations = []
    if status == "complete" and indicator_status == "verified" and shown:
        last = shown[-1]
        average = persisted[last.trade_date].ma20
        with localcontext(Context(prec=40, rounding=ROUND_HALF_UP)):
            if average != 0:
                deviation = ((last.close - average) / average * 100).quantize(Decimal("0.0001"))
                position = "高于" if deviation > 0 else "低于" if deviation < 0 else "等于"
                observations.append(
                    Observation(
                        kind="close_vs_ma20",
                        trade_date=last.trade_date,
                        close=last.close,
                        ma20=average,
                        value=deviation,
                        formula="(close - ma20) / ma20 * 100",
                        text=f"收盘价{position}MA20，偏离 {deviation}%；仅描述历史价格位置。",
                    )
                )
            if len(shown) > 1:
                previous = persisted[shown[-2].trade_date]
                if previous.ma20 is not None:
                    change = (average - previous.ma20).quantize(Decimal("0.0001"))
                    observations.append(
                        Observation(
                            kind="ma20_change",
                            trade_date=last.trade_date,
                            previous_date=previous.trade_date,
                            close=last.close,
                            ma20=average,
                            previous_ma20=previous.ma20,
                            value=change,
                            formula="ma20 - previous_ma20",
                            text=f"MA20较前一条行情变化 {change} 元；不代表未来方向。",
                        )
                    )
    return health, observations
