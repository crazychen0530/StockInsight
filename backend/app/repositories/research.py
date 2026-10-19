"""Atomic append-only research persistence and scoped listing repairs."""

from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.models import ResearchClose, ResearchSnapshot, Stock


class ResearchRepository:
    def __init__(self, session):
        self.session = session

    def snapshot(self, symbol, version=None):
        query = select(ResearchSnapshot).where(ResearchSnapshot.symbol == symbol)
        if version:
            query = query.where(ResearchSnapshot.id == version)
        return self.session.scalar(
            query.order_by(ResearchSnapshot.fetched_at.desc(), ResearchSnapshot.id).limit(1)
        )

    def points(self, snapshot_id):
        return list(
            self.session.execute(
                select(ResearchClose.trade_date, ResearchClose.close)
                .where(ResearchClose.snapshot_id == snapshot_id)
                .order_by(ResearchClose.trade_date)
            )
        )

    def append(
        self,
        *,
        symbol,
        points,
        content_hash,
        fetched_at,
        start,
        end,
        source="eastmoney",
        source_interface="stock_zh_a_hist",
    ):
        if (source, source_interface) not in {
            ("eastmoney", "stock_zh_a_hist"),
            ("tencent", "stock_zh_a_hist_tx"),
        }:
            raise ValueError("Research source/interface mismatch")
        version = str(uuid4())
        statement = insert(ResearchSnapshot).values(
            id=version,
            symbol=symbol,
            source=source,
            source_interface=source_interface,
            adjustment="qfq",
            fetched_at=fetched_at,
            requested_start=start,
            requested_end=end,
            content_hash=content_hash,
            point_count=len(points),
        )
        inserted = self.session.scalar(
            statement.on_conflict_do_nothing(constraint="uq_research_content").returning(
                ResearchSnapshot.id
            )
        )
        if inserted is None:
            return self.session.scalar(
                select(ResearchSnapshot.id).where(
                    ResearchSnapshot.symbol == symbol, ResearchSnapshot.content_hash == content_hash
                )
            ), False
        self.session.execute(
            insert(ResearchClose),
            [dict(snapshot_id=version, trade_date=day, close=close) for day, close in points],
        )
        return version, True

    def listing(self, symbol, listing_date, fetched_at):
        return self.session.execute(
            update(Stock)
            .where(Stock.symbol == symbol)
            .values(
                list_date=listing_date,
                list_date_source="eastmoney:CompanySurvey/PageAjax:fxxg.LISTING_DATE",
                list_date_fetched_at=fetched_at,
            )
        ).rowcount
