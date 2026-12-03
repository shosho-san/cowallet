"""Mise à jour des catégories françaises livrées avec les premiers budgets."""
from sqlalchemy import text


def update_french_catalog(conn):
    # Le nom et le style d'origine distinguent les catégories prédéfinies.
    for name, icon, color in (
        ("Maison", "🏠", "#3b82f6"), ("Voiture", "🚗", "#f97316"),
        ("Divertissement", "🎬", "#a855f7"), ("Projet", "🎯", "#ef4444"),
        ("Voyage", "✈️", "#06b6d4"), ("Santé", "❤️", "#ec4899"),
        ("Épargne", "💰", "#eab308"), ("Autre", "📦", "#94a3b8"),
    ):
        conn.execute(text("""
            UPDATE categories SET archived=1 WHERE name=:name AND icon=:icon AND color=:color
        """), {"name": name, "icon": icon, "color": color})

    old = "Alimentation"
    new = "Courses alimentaires"
    rows = conn.execute(text("""
        SELECT id, group_id FROM categories
        WHERE name=:old AND icon='🛒' AND color='#10b981' AND group_id IS NOT NULL AND archived=0
    """), {"old": old}).fetchall()
    for category_id, group_id in rows:
        params = {"category_id": category_id, "g": group_id, "old": old, "new": new}
        target = conn.execute(text("""
            SELECT id FROM categories WHERE group_id=:g AND name=:new AND archived=0
        """), params).first()
        if target:
            conn.execute(text("UPDATE categories SET archived=1 WHERE id=:category_id"), params)
        else:
            conn.execute(text("UPDATE categories SET name=:new WHERE id=:category_id"), params)
        for table in ("charges", "bank_transactions"):
            conn.execute(text(f"""
                UPDATE {table} SET category=:new WHERE category=:old
                  AND month_id IN (SELECT id FROM months WHERE group_id=:g)
            """), params)
        conn.execute(text("""
            UPDATE budget_entries SET category=:new WHERE category=:old AND user_id IN (
                SELECT user1_id FROM groups WHERE id=:g UNION SELECT user2_id FROM groups WHERE id=:g
            )
        """), params)
