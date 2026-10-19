"""Grouped price coverage; counts never derive from sync-job results."""

from sqlalchemy import distinct, func, select

from app.models import DailyPrice


class CoverageRepository:
    def __init__(self, session):
        self.session = session

    def counts(self, symbols):
        return self.session.execute(
            select(DailyPrice.symbol, func.max(DailyPrice.trade_date), func.count())
            .where(DailyPrice.symbol.in_(symbols))
            .group_by(DailyPrice.symbol)
        ).all()

    def total(self):
        return self.session.scalar(select(func.count(distinct(DailyPrice.symbol))))
