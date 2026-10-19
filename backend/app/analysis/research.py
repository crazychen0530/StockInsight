"""Deterministic historical statistics, Decimal ratios (one means 100%)."""

from decimal import ROUND_HALF_UP, Context, Decimal, localcontext

VERSION = "qfq-close-statistics-v1"
FORMULAS = {
    "price_change": "last_close / first_close - 1",
    "max_drawdown": "min(close_t / max(close_0..t) - 1)",
    "annualized_volatility": "sample_std(ln(close_t / close_previous), ddof=1) * sqrt(252)",
}


def validate_points(points):
    if not points or any(a[0] >= b[0] for a, b in zip(points, points[1:], strict=False)):
        raise ValueError("Empty, duplicate or unordered research dates")
    if any(
        not p.is_finite() or p <= 0 or p >= Decimal("1e16") or p.as_tuple().exponent < -8
        for _, p in points
    ):
        raise ValueError("Invalid research close")


def statistics(points):
    validate_points(points)
    with localcontext(Context(prec=50, rounding=ROUND_HALF_UP)):
        peak_day, peak = points[0]
        peak_at, trough_at, drawdown = peak_day, peak_day, Decimal(0)
        returns = []
        for index, (day, close) in enumerate(points):
            if close > peak:
                peak_day, peak = day, close
            loss = close / peak - 1
            if loss < drawdown:
                peak_at, trough_at, drawdown = peak_day, day, loss
            if index:
                returns.append((close / points[index - 1][1]).ln())
        volatility = None
        if len(returns) >= 2:
            mean = sum(returns) / len(returns)
            volatility = (
                sum((x - mean) ** 2 for x in returns) / (len(returns) - 1)
            ).sqrt() * Decimal(252).sqrt()

        def rounded(value):
            return value.quantize(Decimal("0.00000001")) if value is not None else None

        return {
            "price_change": rounded(points[-1][1] / points[0][1] - 1),
            "max_drawdown": rounded(drawdown),
            "peak_date": peak_at,
            "trough_date": trough_at,
            "annualized_volatility": rounded(volatility),
            "annualization_days": 252,
            "price_count": len(points),
            "return_count": len(returns),
            "first_date": points[0][0],
            "last_date": points[-1][0],
        }
