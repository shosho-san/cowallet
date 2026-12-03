from sqlalchemy import create_engine, text

from app.category_migration import restore_french_categories


def test_restore_archived_and_missing_categories():
    with create_engine("sqlite://").begin() as conn:
        conn.execute(text("CREATE TABLE groups (id INTEGER PRIMARY KEY)"))
        conn.execute(text("""CREATE TABLE categories (id INTEGER PRIMARY KEY, group_id INTEGER,
            name TEXT, icon TEXT, color TEXT, sort_order INTEGER, archived INTEGER)"""))
        conn.execute(text("INSERT INTO groups VALUES (1), (2)"))
        conn.execute(text("""INSERT INTO categories (group_id, name, archived) VALUES
            (1, 'Alimentation', 0), (1, 'Location', 1), (1, 'Frais bancaires', 1),
            (2, 'Groceries', 0)"""))
        restore_french_categories(conn, "en")
        restore_french_categories(conn, "en")
        assert conn.execute(text("""
            SELECT name FROM categories WHERE group_id=1 AND archived=0 ORDER BY sort_order
        """)).scalars().all() == ["Alimentation", "Location", "Crédit immobilier", "Virements internes"]
        assert conn.execute(text("SELECT archived FROM categories WHERE id=2")).scalar_one() == 0
        assert conn.execute(text("SELECT COUNT(*) FROM categories WHERE group_id=2")).scalar_one() == 1
