"""Stock read routes; all storage and query logic lives below the router."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.analysis.moving_averages import CALCULATION_VERSION
from app.api.dependencies import (
    get_research_service,
    get_stock_analysis_service,
    get_stock_query_service,
)
from app.schemas.analysis import CoverageResponse, StockAnalysis
from app.schemas.indicators import IndicatorListResponse
from app.schemas.research import ResearchResponse
from app.schemas.stocks import DailyPriceListResponse, StockListResponse, StockResponse
from app.services.research import ResearchService
from app.services.stock_analysis import StockAnalysisService
from app.services.stock_queries import StockQueryService

router = APIRouter(prefix="/stocks", tags=["stocks"])
Service = Annotated[StockQueryService, Depends(get_stock_query_service)]


@router.get("", response_model=StockListResponse)
def list_stocks(
    service: Service,
    query: Annotated[str, Query(max_length=128)] = "",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> StockListResponse:
    return service.search(query, page=page, page_size=page_size)


AnalysisService = Annotated[StockAnalysisService, Depends(get_stock_analysis_service)]


@router.get("/coverage", response_model=CoverageResponse)
def market_coverage(
    service: AnalysisService,
    symbols: Annotated[str, Query(max_length=1700)] = "",
):
    return service.coverage(symbols.split(",") if symbols else [])


@router.get("/{symbol}/analysis", response_model=StockAnalysis)
def stock_analysis(
    symbol: str,
    service: AnalysisService,
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
):
    return service.analyze(symbol, start_date, end_date, limit=limit)


@router.get("/{symbol}", response_model=StockResponse)
def stock_detail(symbol: str, service: Service) -> StockResponse:
    return service.detail(symbol)


@router.get("/{symbol}/prices", response_model=DailyPriceListResponse)
def daily_prices(
    symbol: str,
    service: Service,
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    limit: Annotated[int, Query(ge=1, le=1000)] = 250,
) -> DailyPriceListResponse:
    return service.prices(symbol, start_date, end_date, limit=limit)


@router.get("/{symbol}/indicators", response_model=IndicatorListResponse)
def indicators(
    symbol: str,
    service: Service,
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    limit: Annotated[int, Query(ge=1, le=1000)] = 250,
    calculation_version: Annotated[str, Query(max_length=32)] = CALCULATION_VERSION,
):
    return service.indicators(
        symbol, start_date, end_date, limit=limit, calculation_version=calculation_version
    )


@router.get("/{symbol}/research", response_model=ResearchResponse)
def research_analysis(
    symbol: str,
    service: Annotated[ResearchService, Depends(get_research_service)],
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    version: Annotated[str | None, Query(pattern=r"^[a-f0-9-]{36}$")] = None,
):
    return service.analyze(symbol, start_date, end_date, version=version)
