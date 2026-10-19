"""Explicit Eastmoney listing and qfq close adapters; bounded SDK isolation."""

import hashlib
import json
from datetime import UTC, date, datetime
from decimal import Context, Decimal, localcontext

from app.analysis.research import validate_points
from app.collectors.akshare import _number, _rows
from app.collectors.akshare_transport import SubprocessAkShareTransport
from app.collectors.errors import ProviderContractError
from app.collectors.validator import normalize_symbol


class ResearchProvider:
    def __init__(self, *, transport=None, timeout=30):
        self.transport = transport or SubprocessAkShareTransport()
        self.timeout = timeout

    def listing(self, symbol):
        symbol = normalize_symbol(symbol)
        rows = _rows(
            self.transport.call(
                "eastmoney_listing_date",
                {"symbol": symbol[:6], "timeout": self.timeout},
                self.timeout,
            ),
            {"SECURITY_CODE", "LISTING_DATE"},
        )
        try:
            if len(rows) != 1 or rows[0]["SECURITY_CODE"] != symbol[:6]:
                raise ValueError()
            listed = datetime.strptime(rows[0]["LISTING_DATE"], "%Y-%m-%d %H:%M:%S").date()
            now = datetime.now(UTC)
            if listed > now.date():
                raise ValueError()
            return listed, now
        except (KeyError, TypeError, ValueError):
            raise ProviderContractError() from None

    def closes(self, symbol, start, end):
        symbol = normalize_symbol(symbol)
        if start > end:
            raise ProviderContractError()
        rows = _rows(
            self.transport.call(
                "stock_zh_a_hist",
                {
                    "symbol": symbol[:6],
                    "period": "daily",
                    "start_date": start.strftime("%Y%m%d"),
                    "end_date": end.strftime("%Y%m%d"),
                    "adjust": "qfq",
                    "timeout": self.timeout,
                },
                self.timeout,
            ),
            {"日期", "股票代码", "收盘"},
        )
        try:
            points = [(date.fromisoformat(r["日期"]), _number(r["收盘"])) for r in rows]
            validate_points(points)
            if any(r["股票代码"] != symbol[:6] for r in rows) or any(
                not start <= d <= end for d, _ in points
            ):
                raise ValueError()
            # A full-history request may be truncated upstream: require the listing session.
            if points[0][0] != start:
                raise ValueError()
        except (ValueError, TypeError):
            raise ProviderContractError() from None
        with localcontext(Context(prec=50)):
            content = json.dumps(
                {
                    "symbol": symbol,
                    "adjustment": "qfq",
                    "source": "eastmoney",
                    "interface": "stock_zh_a_hist",
                    "start": str(start),
                    "end": str(end),
                    "closes": [(str(d), str(p.quantize(Decimal("0.00000001")))) for d, p in points],
                },
                sort_keys=True,
            )
        return points, datetime.now(UTC), hashlib.sha256(content.encode()).hexdigest()
