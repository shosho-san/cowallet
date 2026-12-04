"""Add optional classifications to existing SQLite bookings without rewriting them."""
from sqlalchemy import text


def migrate(conn):
    existing = {row[1] for row in conn.execute(text("PRAGMA table_info(bank_transactions)"))}
    for column, kind in (("expense_type", "TEXT"), ("expense_share", "INTEGER"), ("refund_for", "TEXT")):
        if column not in existing:
            conn.execute(text(f"ALTER TABLE bank_transactions ADD COLUMN {column} {kind}"))

    # Older clients saved payer slots. Only repair values that cannot be a member ID.
    conn.execute(text("""
        UPDATE charges AS c
        SET paid_by = CASE c.paid_by WHEN 1 THEN g.user1_id ELSE g.user2_id END
        FROM months m JOIN groups g ON g.id = m.group_id
        WHERE c.month_id = m.id AND c.paid_by IN (1, 2)
          AND c.paid_by != g.user1_id AND c.paid_by != coalesce(g.user2_id, 0)
          AND (c.paid_by = 1 OR g.user2_id IS NOT NULL)
    """))
