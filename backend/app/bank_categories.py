"""Catégories proposées pour les libellés bancaires français."""
import re
import unicodedata


# Le budget existant utilise Alimentation pour les courses.
GROCERIES = ("Alimentation", "Groceries")
CATEGORIES = (
    ("Restaurant", "Restaurants and cafés", "🍽️", "#ea580c"),
    ("Transport", "Transport", "🚆", "#0284c7"),
    ("Animaux", "Pets", "🐾", "#65a30d"),
    ("Hygiène et beauté", "Personal care", "🧴", "#db2777"),
    ("Shopping", "Shopping", "🛍️", "#9333ea"),
    ("Crédit immobilier", "Mortgage", "🏠", "#2563eb"),
    ("Téléphone et internet", "Phone and internet", "📱", "#0891b2"),
    ("Assurance", "Insurance", "🛡️", "#475569"),
    ("Frais bancaires", "Bank fees", "🏦", "#64748b"),
    ("Retrait d'espèces", "Cash withdrawal", "💶", "#15803d"),
    ("Virements internes", "Internal transfer", "↔️", "#64748b"),
)
ADDITIONAL_FRENCH_CATEGORIES = [
    ("Location", "🔑", "#0f766e", 8),
    ("Crédit immobilier", "🏠", "#2563eb", 9),
    ("Virements internes", "↔️", "#4338ca", 10),
]
LEGACY_FRENCH_CATALOG = [
    ("Sorties au restaurant", "🍽️", "#7e22ce", 0),
    ("Alimentation", "🛒", "#c2410c", 1),
    ("Général", "◧", "#64748b", 2),
    ("Transport", "🚆", "#0f766e", 3),
    ("Loisirs", "🎟️", "#b45309", 4),
    ("Shopping", "🛍️", "#be185d", 5),
    ("Services", "☁️", "#2563eb", 6),
    ("Santé", "♥", "#15803d", 7),
    *ADDITIONAL_FRENCH_CATEGORIES,
]
FRENCH_CATALOG = [
    ("Alimentation", "🛒", "#c2410c", 0), ("Restaurants", "🍽️", "#7e22ce", 1),
    ("Transport", "🚆", "#0f766e", 2), ("Logement", "🏠", "#2563eb", 3),
    ("Impôts", "🧾", "#475569", 4), ("Shopping", "🛍️", "#be185d", 5),
    ("Loisirs", "🎟️", "#b45309", 6), ("Santé", "♥", "#15803d", 7),
    ("Services et abonnements", "☁️", "#2563eb", 8), ("Salaire", "💼", "#047857", 9),
    ("Revenus locatifs", "🔑", "#0f766e", 10), ("Dons et aides", "🎁", "#a16207", 11),
    ("Virements internes", "↔️", "#4338ca", 12),
]
INCOMES = {"Salaire", "Revenus locatifs", "Dons et aides"}
TRANSFERS = ("Virements internes", "Internal transfer")
SUBCATEGORIES = {"Logement": ("Crédit immobilier", "Assurance habitation", "Charge"),
                 "Virements internes": ("Mise en épargne",)}


def category_group(name):
    if name in TRANSFERS:
        return "transfer"
    return "income" if name in INCOMES else "expense"


LABELS = {fr: (fr, en) for fr, en, _, _ in CATEGORIES}
RULES = (
    (r"INTERMARCHE|FRANPRIX|E[. ]?LECLERC|MONOP VALMY|BOUCHERIE", GROCERIES),
    (r"PLAINE CAFE|JAMIE'S DELI|SUNDAY[ *]+PIZZE", ("Restaurants", "Sorties au restaurant", "Restaurants and cafés")),
    (r"TRAINLINE|RHONEXPRESS", LABELS["Transport"]),
    (r"PHARMACIE", ("Santé", "Health")),
    (r"CINEMA", ("Loisirs", "Entertainment")),
    (r"ANIMALIS", ("Pets",)),
    (r"LUSH", ("Personal care",)),
    (r"(?:MGP\*)?VINTED|MUJI", LABELS["Shopping"]),
    (r"PRET IMMOBILIER ECH", ("Logement", "Crédit immobilier", "Mortgage")),
    (r"FREE (?:TELECOM|MOBILE)", ("Services et abonnements", "Services", "Phone and internet")),
    (r"COTISATION MENSUELLE CARTE", ("Bank fees",)),
    (r"RETRAIT DU", ("Cash withdrawal",)),
)
CARD_PREFIX = re.compile(r"^(?:CARTE\s+\d+\s+)?CB\s+")
TRANSFER = re.compile(r"^VIR(?:EMENT)?\b")
INTERMEDIARY = re.compile(r"^(PAYPAL|SWILE|SUMUP)\b")


def statement_text(text):
    return " ".join(unicodedata.normalize("NFKC", str(text or "")).upper().split())


def card_merchant_name(label):
    name = CARD_PREFIX.sub("", label).removeprefix("CRV*").strip()
    name = re.split(r"\s+CBLM\b", name, maxsplit=1)[0].strip()
    return re.sub(r"\s+\d{2}/\d{2}(?:/\d{2,4})?$", "", name).strip()


def normalized_label(description):
    value = unicodedata.normalize("NFD", description or "")
    value = "".join(c for c in value if not unicodedata.combining(c)).upper().strip()
    value = CARD_PREFIX.sub("", value).removeprefix("CRV*").lstrip()
    value = re.sub(r"^PRLV SEPA\s+", "", value)
    return re.sub(r"\s+\d{2}/\d{2}(?:/\d{2,4})?$", "", value).strip()


def default_budget_detail(category, description):
    if category == "Logement" and re.match(r"^PRET IMMOBILIER ECH\b", normalized_label(description)):
        return "Crédit immobilier"
    return None


def match_rule(label):
    for pattern, categories in RULES:
        match = re.match(r"(?:" + pattern + r")\b", label)
        if match:
            return match.group(), categories
    return None
