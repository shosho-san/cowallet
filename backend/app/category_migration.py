"""Mise à jour des catégories françaises livrées avec les premiers budgets."""
from sqlalchemy import text
from .bank_categories import ADDITIONAL_FRENCH_CATEGORIES, FRENCH_CATALOG, LEGACY_FRENCH_CATALOG


def update_french_catalog(conn, app_lang):
    # Le nom et le style d'origine distinguent les catégories prédéfinies.
    for name, icon, color in (
        ("Animaux", "🐾", "#65a30d"), ("Hygiène et beauté", "🧴", "#db2777"),
        ("Maison", "🏠", "#3b82f6"), ("Voiture", "🚗", "#f97316"),
        ("Divertissement", "🎬", "#a855f7"), ("Projet", "🎯", "#ef4444"),
        ("Voyage", "✈️", "#06b6d4"), ("Santé", "❤️", "#ec4899"),
        ("Épargne", "💰", "#eab308"), ("Autre", "📦", "#94a3b8"),
    ):
        conn.execute(text("""
            UPDATE categories SET archived=1 WHERE name=:name AND icon=:icon AND color=:color
        """), {"name": name, "icon": icon, "color": color})

    renames = {
        "Courses alimentaires": "Alimentation",
        "Restaurants et cafés": "Sorties au restaurant",
        "Restaurant": "Sorties au restaurant",
        "Transports": "Transport",
        "Prêt immobilier": "Crédit immobilier",
        "Assurances": "Assurance",
        "Retrait d’espèces": "Retrait d'espèces",
        "Téléphone et Internet": "Téléphone et internet",
        "Virement interne": "Virements internes",
    }
    for (group_id,) in conn.execute(text("SELECT id FROM groups")).fetchall():
        names = {row[0] for row in conn.execute(text(
            "SELECT name FROM categories WHERE group_id=:g"
        ), {"g": group_id})}
        if app_lang != "fr" and not names.intersection({"Alimentation", *renames}):
            continue
        for old, new in renames.items():
            if old in names:
                rename_category(conn, group_id, old, new)
        # Garder le détail des anciennes affectations, notamment les virements.
        conn.execute(text("""
            UPDATE categories SET archived=1 WHERE group_id=:g AND name IN (
                'Assurance', 'Retrait d''espèces', 'Téléphone et internet',
                'Frais bancaires'
            )
        """), {"g": group_id})
        activate_categories(conn, group_id, LEGACY_FRENCH_CATALOG)


def restore_french_categories(conn, app_lang):
    groups = conn.execute(text("""
        SELECT id FROM groups WHERE :lang='fr' OR id IN (
            SELECT group_id FROM categories WHERE name IN ('Alimentation', 'Sorties au restaurant')
        )
    """), {"lang": app_lang}).fetchall()
    for (group_id,) in groups:
        activate_categories(conn, group_id, ADDITIONAL_FRENCH_CATEGORIES)


def organize_french_catalog(conn, app_lang):
    group_ids = conn.execute(text("""
        SELECT id FROM groups WHERE :lang='fr' OR id IN (
            SELECT group_id FROM categories WHERE name IN ('Alimentation', 'Sorties au restaurant')
        )
    """), {"lang": app_lang}).fetchall()
    for (group_id,) in group_ids:
        conn.execute(text("""
            UPDATE bank_transactions SET budget_detail='Crédit immobilier'
            WHERE category='Crédit immobilier' AND month_id IN (SELECT id FROM months WHERE group_id=:g)
        """), {"g": group_id})
        for old, new in (("Sorties au restaurant", "Restaurants"), ("Services", "Services et abonnements"),
                         ("Crédit immobilier", "Logement")):
            rename_category(conn, group_id, old, new)
        # Le sens distingue un loyer encaissé d'une location payée.
        conn.execute(text("""
            UPDATE bank_transactions SET category='Revenus locatifs' WHERE category='Location'
              AND amount < 0 AND month_id IN (SELECT id FROM months WHERE group_id=:g)
        """), {"g": group_id})
        conn.execute(text("""
            UPDATE categories SET archived=1 WHERE group_id=:g AND name IN ('Général', 'Location')
        """), {"g": group_id})
        activate_categories(conn, group_id, FRENCH_CATALOG)


def activate_categories(conn, group_id, catalog):
    for name, icon, color, order in catalog:
        params = {"g": group_id, "name": name, "icon": icon, "color": color, "ord": order}
        existing = conn.execute(text("""
            SELECT id FROM categories WHERE group_id=:g AND name=:name ORDER BY archived, id LIMIT 1
        """), params).first()
        if existing:
            conn.execute(text("UPDATE categories SET archived=0, sort_order=:ord WHERE id=:id"),
                         {"id": existing[0], "ord": order})
        else:
            conn.execute(text("""
                INSERT INTO categories (group_id, name, icon, color, sort_order, archived)
                VALUES (:g, :name, :icon, :color, :ord, 0)
            """), params)


def rename_category(conn, group_id, old, new):
    params = {"g": group_id, "old": old, "new": new}
    target = conn.execute(text("SELECT id FROM categories WHERE group_id=:g AND name=:new"), params).first()
    if target:
        conn.execute(text("UPDATE categories SET archived=1 WHERE group_id=:g AND name=:old"), params)
    else:
        conn.execute(text("UPDATE categories SET name=:new WHERE group_id=:g AND name=:old"), params)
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
