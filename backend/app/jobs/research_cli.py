"""Scoped local listing/research collection. No API collection or fallback source."""

import argparse
import json

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.collectors.errors import ProviderError
from app.collectors.research import ResearchProvider
from app.core.config import ConfigurationError, load_settings
from app.core.database import create_configured_database_engine, create_session_factory
from app.core.errors import ApplicationError
from app.models import DailyPrice
from app.services.research_capture import ResearchCaptureService
from app.services.stock_queries import _symbol


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("listing", "snapshot"))
    parser.add_argument("--source", choices=("eastmoney", "tencent"), default="eastmoney")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--symbol", action="append")
    scope.add_argument(
        "--covered", action="store_true", help="Only stocks with existing raw prices (max 100)"
    )
    args = parser.parse_args(argv)
    engine = None
    try:
        symbols = [_symbol(s) for s in args.symbol or []]
        settings = load_settings()
        engine = create_configured_database_engine(settings)
        sessions = create_session_factory(engine)
        if args.covered:
            with sessions() as session:
                symbols = list(
                    session.scalars(
                        select(DailyPrice.symbol).distinct().order_by(DailyPrice.symbol).limit(101)
                    )
                )
        if not symbols or len(symbols) > 100 or len(set(symbols)) != len(symbols):
            raise ApplicationError(
                "invalid_research_scope", "Select 1 to 100 distinct symbols", 422
            )
        service = ResearchCaptureService(
            sessions,
            provider=ResearchProvider(
                source=args.source, timeout=180 if args.source == "tencent" else 30
            ),
            calendar_path=settings.analysis_calendar_path,
            halts_path=settings.analysis_halts_path,
        )
        failed = 0
        for symbol in symbols:
            try:
                result = (
                    service.listing(symbol)
                    if args.operation == "listing"
                    else service.capture(symbol)
                )
                print(json.dumps({"status": "succeeded", **result}, default=str), flush=True)
            except (ApplicationError, ProviderError, SQLAlchemyError) as error:
                failed += 1
                print(
                    json.dumps(
                        {
                            "symbol": symbol,
                            "status": "failed",
                            "code": getattr(error, "code", "research_storage_error"),
                        }
                    ),
                    flush=True,
                )
        return int(failed > 0)
    except (ConfigurationError, ApplicationError, SQLAlchemyError) as error:
        print(
            json.dumps(
                {"status": "failed", "code": getattr(error, "code", "research_configuration_error")}
            )
        )
        return 2
    finally:
        if engine:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
