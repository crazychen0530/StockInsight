"""Listing provenance and immutable research close snapshots.

Revision ID: 0002_research_snapshots
Revises: 0001_initial_schema
"""

import sqlalchemy as sa

from alembic import op

revision = "0002_research_snapshots"
down_revision = "0001_initial_schema"
branch_labels = depends_on = None


def upgrade():
    op.add_column("stocks", sa.Column("list_date_source", sa.String(128), nullable=True))
    op.add_column(
        "stocks", sa.Column("list_date_fetched_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "research_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("symbol", sa.String(16), sa.ForeignKey("stocks.symbol"), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("source_interface", sa.String(64), nullable=False),
        sa.Column("adjustment", sa.String(16), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_start", sa.Date, nullable=False),
        sa.Column("requested_end", sa.Date, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("point_count", sa.Integer, nullable=False),
        sa.UniqueConstraint("symbol", "content_hash", name="uq_research_content"),
        sa.CheckConstraint("adjustment = 'qfq'", name="ck_research_adjustment"),
        sa.CheckConstraint(
            "point_count > 0 AND requested_start <= requested_end", name="ck_research_scope"
        ),
    )
    op.create_index("ix_research_snapshots_symbol", "research_snapshots", ["symbol"])
    op.create_table(
        "research_closes",
        sa.Column(
            "snapshot_id", sa.String(36), sa.ForeignKey("research_snapshots.id"), primary_key=True
        ),
        sa.Column("trade_date", sa.Date, primary_key=True),
        sa.Column("close", sa.Numeric(24, 8), nullable=False),
        sa.CheckConstraint("close > 0", name="ck_research_positive_close"),
    )
    op.execute("""CREATE FUNCTION reject_research_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Research snapshots are immutable'; END $$""")
    for table in ("research_snapshots", "research_closes"):
        op.execute(
            f"CREATE TRIGGER immutable_research BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_research_mutation()"
        )

    op.execute("""CREATE FUNCTION check_research_count() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE version_id varchar; actual_count integer; wanted integer;
        BEGIN
          IF TG_TABLE_NAME = 'research_snapshots' THEN version_id := NEW.id;
          ELSE version_id := NEW.snapshot_id; END IF;
          SELECT point_count INTO wanted FROM research_snapshots WHERE id = version_id;
          SELECT count(*) INTO actual_count FROM research_closes WHERE snapshot_id = version_id;
          IF actual_count <> wanted THEN RAISE EXCEPTION 'Research point count mismatch'; END IF;
          RETURN NEW;
        END $$""")
    for table in ("research_snapshots",):
        op.execute(
            f"CREATE CONSTRAINT TRIGGER complete_research AFTER INSERT ON {table} "
            "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION check_research_count()"
        )
    op.execute("""CREATE FUNCTION guard_research_insert() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM research_snapshots
             WHERE id = NEW.snapshot_id AND xmin = pg_current_xact_id()::xid)
          THEN RAISE EXCEPTION 'Research snapshot already published'; END IF;
          RETURN NEW;
        END $$""")
    op.execute(
        "CREATE TRIGGER closed_research BEFORE INSERT ON research_closes "
        "FOR EACH ROW EXECUTE FUNCTION guard_research_insert()"
    )


def downgrade():
    op.drop_table("research_closes")
    op.drop_table("research_snapshots")
    op.execute("DROP FUNCTION reject_research_mutation()")
    op.execute("DROP FUNCTION check_research_count()")
    op.execute("DROP FUNCTION guard_research_insert()")
    op.drop_column("stocks", "list_date_fetched_at")
    op.drop_column("stocks", "list_date_source")
