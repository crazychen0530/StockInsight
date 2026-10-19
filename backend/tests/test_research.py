"""Fixed synthetic research examples; never real market data."""

import json
from datetime import date
from decimal import Decimal, localcontext
from unittest.mock import Mock

import pytest

from app.analysis.research import statistics, validate_points
from app.collectors.errors import ProviderContractError, ProviderError
from app.collectors.research import ResearchProvider


def points(values):
    return [(date(2026, 1, i + 1), Decimal(str(v))) for i, v in enumerate(values)]


@pytest.mark.parametrize(
    "values,change,drawdown",
    [
        ([10, 10, 10], "0", "0"),
        ([10, 20, 30], "2", "0"),
        ([20, 10, 5], "-0.75", "-0.75"),
        ([10, 20, 10, 30, 12], "0.2", "-0.6"),
    ],
)
def test_hand_calculated_change_and_drawdown(values, change, drawdown):
    result = statistics(points(values))
    assert result["price_change"] == Decimal(change)
    assert result["max_drawdown"] == Decimal(drawdown)
    assert result["return_count"] == len(values) - 1


def test_sample_volatility_and_peak_dates_are_independently_known():
    result = statistics(points([100, 200, 100]))
    # Returns ln(2), -ln(2): sample stdev sqrt(2)*ln(2), annualized sqrt(504)*ln(2).
    expected = (Decimal(504).sqrt() * Decimal(2).ln()).quantize(Decimal("0.00000001"))
    assert result["annualized_volatility"] == expected
    assert result["peak_date"] == date(2026, 1, 2)
    assert result["trough_date"] == date(2026, 1, 3)
    assert statistics(points([10, 10, 10]))["annualized_volatility"] == 0


def test_no_future_peak_and_ambient_decimal_context_does_not_affect_results():
    expected = statistics(points([10, 5, 100]))
    assert expected["max_drawdown"] == Decimal("-0.5")
    assert expected["peak_date"] == date(2026, 1, 1)
    with localcontext() as context:
        context.prec = 6
        assert statistics(points([10, 5, 100])) == expected


def test_small_sample_and_extreme_valid_values():
    assert statistics(points([10]))["annualized_volatility"] is None
    assert statistics(points([10, 20]))["annualized_volatility"] is None
    assert statistics(points(["0.00000001", "9999999999999999", "0.00000001"]))[
        "annualized_volatility"
    ].is_finite()


@pytest.mark.parametrize(
    "values", [[], [0], [-1], ["NaN"], ["Infinity"], ["1e16"], ["0.000000001"]]
)
def test_invalid_prices_rejected(values):
    with pytest.raises(ValueError):
        validate_points(points(values))


def test_duplicate_or_unordered_dates_rejected():
    sample = points([1, 2])
    for rows in [sample[::-1], [sample[0], sample[0]]]:
        with pytest.raises(ValueError):
            validate_points(rows)


def test_adapter_requests_qfq_entire_listing_history_and_rejects_truncation():
    transport = Mock()
    transport.call.return_value = json.dumps(
        {
            "columns": ["日期", "股票代码", "收盘"],
            "data": [["2026-01-01", "000001", "10"], ["2026-01-02", "000001", "11"]],
        }
    )
    provider = ResearchProvider(transport=transport)
    rows, fetched, digest = provider.closes("000001.SZ", date(2026, 1, 1), date(2026, 1, 2))
    assert rows == points([10, 11]) and fetched.utcoffset().total_seconds() == 0
    assert len(digest) == 64
    assert transport.call.call_args.args[1]["adjust"] == "qfq"
    with pytest.raises(ProviderContractError):
        provider.closes("000001.SZ", date(2025, 1, 1), date(2026, 1, 2))


def test_listing_identity_and_future_date_checked():
    transport = Mock()
    provider = ResearchProvider(transport=transport)

    def payload(code, listed):
        return json.dumps({"columns": ["SECURITY_CODE", "LISTING_DATE"], "data": [[code, listed]]})

    transport.call.return_value = payload("000001", "1991-04-03 00:00:00")
    assert provider.listing("000001.SZ")[0] == date(1991, 4, 3)
    for code, day in [
        ("000002", "1991-04-03 00:00:00"),
        ("000001", "2999-01-01 00:00:00"),
        ("000001", None),
    ]:
        transport.call.return_value = payload(code, day)
        with pytest.raises(ProviderContractError):
            provider.listing("000001.SZ")


def test_tencent_full_history_has_explicit_source_and_a_distinct_hash():
    transport = Mock()
    transport.call.return_value = json.dumps(
        {"columns": ["date", "close"], "data": [["2026-01-01", "10"], ["2026-01-02", "11"]]}
    )
    provider = ResearchProvider(source="tencent", transport=transport)
    rows, _, digest = provider.closes("000001.SZ", date(2026, 1, 1), date(2026, 1, 2))
    assert rows == points([10, 11])
    interface, parameters, _ = transport.call.call_args.args
    assert interface == provider.source_interface == "stock_zh_a_hist_tx"
    assert parameters["symbol"] == "sz000001" and parameters["adjust"] == "qfq"
    assert "period" not in parameters
    transport.call.return_value = json.dumps(
        {
            "columns": ["日期", "股票代码", "收盘"],
            "data": [["2026-01-01", "000001", "10"], ["2026-01-02", "000001", "11"]],
        }
    )
    eastmoney = ResearchProvider(transport=transport)
    assert eastmoney.closes("000001.SZ", date(2026, 1, 1), date(2026, 1, 2))[2] != digest


@pytest.mark.parametrize("bad", ["0", "-1", "NaN", "Infinity"])
def test_tencent_invalid_history_rejected_without_fallback_or_truncation(bad):
    transport = Mock()
    transport.call.return_value = json.dumps(
        {"columns": ["date", "close"], "data": [["2026-01-01", bad], ["2026-01-02", "11"]]}
    )
    provider = ResearchProvider(source="tencent", transport=transport)
    with pytest.raises(ProviderError) as error:
        provider.closes("000001.SZ", date(2026, 1, 1), date(2026, 1, 2))
    assert error.value.code == (
        "research_non_positive_history" if bad in {"0", "-1"} else "provider_contract_error"
    )
    assert transport.call.call_count == 1


def test_tencent_truncated_or_duplicate_history_rejected():
    transport = Mock()
    provider = ResearchProvider(source="tencent", transport=transport)
    for data in [[["2026-01-02", "11"]], [["2026-01-01", "10"], ["2026-01-01", "11"]]]:
        transport.call.return_value = json.dumps({"columns": ["date", "close"], "data": data})
        with pytest.raises(ProviderContractError):
            provider.closes("000001.SZ", date(2026, 1, 1), date(2026, 1, 2))
