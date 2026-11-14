"""Add provider-neutral payments, wallets, ledger, payouts and reconciliation.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

from alembic import op

from localmate.db.base import Base

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "payment_price_snapshots",
    "payments",
    "payment_refunds",
    "guide_wallets",
    "ledger_accounts",
    "ledger_transactions",
    "ledger_entries",
    "guide_payout_accounts",
    "guide_payouts",
    "payment_webhook_events",
    "payment_reconciliation_runs",
    "payment_mutation_records",
)


def upgrade() -> None:
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=False)
    op.execute("""CREATE FUNCTION enforce_balanced_ledger() RETURNS trigger AS $$
    DECLARE imbalance bigint;
    BEGIN
      SELECT COALESCE(SUM(CASE WHEN direction='debit' THEN amount_minor ELSE -amount_minor END),0)
      INTO imbalance FROM ledger_entries WHERE transaction_id=NEW.transaction_id;
      IF imbalance <> 0 THEN RAISE EXCEPTION 'unbalanced ledger transaction %', NEW.transaction_id; END IF;
      RETURN NEW;
    END; $$ LANGUAGE plpgsql""")
    op.execute("""CREATE CONSTRAINT TRIGGER ledger_must_balance AFTER INSERT ON ledger_entries
      DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION enforce_balanced_ledger()""")
    op.execute("""CREATE FUNCTION prevent_ledger_mutation() RETURNS trigger AS $$
      BEGIN RAISE EXCEPTION 'ledger is immutable'; END; $$ LANGUAGE plpgsql""")
    for table in ("ledger_entries", "ledger_transactions"):
        op.execute(f"""CREATE TRIGGER {table}_immutable BEFORE UPDATE OR DELETE ON {table}
          FOR EACH ROW EXECUTE FUNCTION prevent_ledger_mutation()""")


def downgrade() -> None:
    for name in reversed(TABLES):
        op.drop_table(name)
    op.execute("DROP FUNCTION enforce_balanced_ledger()")
    op.execute("DROP FUNCTION prevent_ledger_mutation()")
