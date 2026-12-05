"""Upgrade SQLite in the caller's transaction, including historic charge payer slots."""


def migrate(execute):
    columns = {row[1] for row in execute("PRAGMA table_info(bank_transactions)")}
    for name, kind in (("expense_type", "TEXT"), ("expense_share", "INTEGER"), ("refund_for", "TEXT"),
                       ("expense_beneficiary_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
                       ("contribution_user_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL")):
        if name not in columns:
            execute(f"ALTER TABLE bank_transactions ADD COLUMN {name} {kind}")

    # The old form, CSV export and monthly totals all interpreted 1/2 as slots.
    # Run once, including for groups whose real member IDs are in reverse order.
    inserted = execute("INSERT OR IGNORE INTO app_config(key,value) VALUES ('charge_payer_member_ids_v1','1')")
    if inserted.rowcount:
        execute("""
            UPDATE charges AS c
            SET paid_by = CASE c.paid_by WHEN 1 THEN g.user1_id ELSE g.user2_id END
            FROM months m JOIN groups g ON g.id = m.group_id
            WHERE c.month_id = m.id AND c.paid_by IN (1, 2)
        """)
