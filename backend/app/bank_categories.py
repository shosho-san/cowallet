"""Catégories proposées pour les libellés bancaires français."""
import re
import unicodedata


# Le budget existant utilise Alimentation pour les courses.
GROCERIES = ("Courses alimentaires", "Alimentation", "Groceries")
CATEGORIES = (
    ("Restaurants et cafés", "Restaurants and cafés", "🍽️", "#ea580c"),
    ("Transports", "Transport", "🚆", "#0284c7"),
    ("Animaux", "Pets", "🐾", "#65a30d"),
    ("Hygiène et beauté", "Personal care", "🧴", "#db2777"),
    ("Shopping", "Shopping", "🛍️", "#9333ea"),
    ("Prêt immobilier", "Mortgage", "🏠", "#2563eb"),
    ("Téléphone et Internet", "Phone and internet", "📱", "#0891b2"),
    ("Assurances", "Insurance", "🛡️", "#475569"),
    ("Frais bancaires", "Bank fees", "🏦", "#64748b"),
    ("Retrait d’espèces", "Cash withdrawal", "💶", "#15803d"),
    ("Virement interne", "Internal transfer", "↔️", "#64748b"),
)
LABELS = {fr: (fr, en) for fr, en, _, _ in CATEGORIES}
RULES = (
    (r"FRANPRIX|E[. ]?LECLERC|MONOP VALMY|BOUCHERIE", GROCERIES),
    (r"PLAINE CAFE|JAMIE'S DELI|SUNDAY[ *]+PIZZE", LABELS["Restaurants et cafés"]),
    (r"TRAINLINE|RHONEXPRESS", LABELS["Transports"]),
    (r"ANIMALIS", LABELS["Animaux"]),
    (r"LUSH", LABELS["Hygiène et beauté"]),
    (r"(?:MGP\*)?VINTED|MUJI", LABELS["Shopping"]),
    (r"PRET IMMOBILIER ECH", LABELS["Prêt immobilier"]),
    (r"FREE (?:TELECOM|MOBILE)", LABELS["Téléphone et Internet"]),
    (r"COTISATION MENSUELLE CARTE", LABELS["Frais bancaires"]),
    (r"RETRAIT DU", LABELS["Retrait d’espèces"]),
)
TRANSFER = re.compile(r"^VIR(?:EMENT)?\b")
INTERMEDIARY = re.compile(r"^(PAYPAL|SWILE|SUMUP)\b")


def normalized_label(description):
    value = unicodedata.normalize("NFD", description or "")
    value = "".join(c for c in value if not unicodedata.combining(c)).upper().strip()
    value = re.sub(r"^(?:CB\s+)?(?:CRV\*\s*)?", "", value)
    value = re.sub(r"^PRLV SEPA\s+", "", value)
    return re.sub(r"\s+\d{2}/\d{2}(?:/\d{2,4})?$", "", value).strip()


def match_rule(label):
    for pattern, categories in RULES:
        match = re.match(r"(?:" + pattern + r")\b", label)
        if match:
            return match.group(), categories
    return None
