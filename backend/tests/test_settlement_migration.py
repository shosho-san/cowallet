import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.settlement_migration import migrate


class MigrationTests(unittest.TestCase):
    def test_existing_database_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            filename = Path(folder) / "existing.db"
            with sqlite3.connect(filename) as conn:
                conn.executescript("""
                    CREATE TABLE bank_transactions(id INTEGER PRIMARY KEY, category TEXT, note TEXT, transfer_id TEXT);
                    INSERT INTO bank_transactions VALUES(9, 'Food', 'unchanged', 'wire');
                    CREATE TABLE app_config(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                    CREATE TABLE groups(id PRIMARY KEY, user1_id, user2_id);
                    INSERT INTO groups VALUES(1,19,34),(2,2,1);
                    CREATE TABLE months(id PRIMARY KEY, group_id);
                    INSERT INTO months VALUES(2,1),(3,2);
                    CREATE TABLE charges(id PRIMARY KEY, month_id, paid_by);
                    INSERT INTO charges VALUES(3,2,2),(4,3,1);
                """)
                migrate(conn.execute)
                self.assertEqual(conn.execute("SELECT * FROM bank_transactions").fetchone(),
                                 (9, "Food", "unchanged", "wire", None, None, None, None, None))
                conn.execute("UPDATE bank_transactions SET expense_type='shared'")
            with sqlite3.connect(filename) as conn:
                migrate(conn.execute)
                self.assertEqual(conn.execute("SELECT paid_by FROM charges ORDER BY id").fetchall(), [(34,), (2,)])
                self.assertEqual(conn.execute("SELECT expense_type FROM bank_transactions").fetchone(), ("shared",))
