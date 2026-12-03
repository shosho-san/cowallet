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
FRENCH_NAMES = (
    "Alimentation", "Transport", "Shopping", "Restaurant", "Crédit immobilier",
    "Assurance", "Retrait d'espèces", "Téléphone et internet", "Frais bancaires",
    "Virements internes", "Location",
)
_styles = {fr: (icon, color) for fr, _, icon, color in CATEGORIES}
_styles.update({"Alimentation": ("🛒", "#10b981"), "Location": ("🔑", "#0f766e")})
FRENCH_CATALOG = [(name, *_styles[name], order) for order, name in enumerate(FRENCH_NAMES)]
LABELS = {fr: (fr, en) for fr, en, _, _ in CATEGORIES}
RULES = (
    (r"FRANPRIX|E[. ]?LECLERC|MONOP VALMY|BOUCHERIE", GROCERIES),
    (r"PLAINE CAFE|JAMIE'S DELI|SUNDAY[ *]+PIZZE", LABELS["Restaurant"]),
    (r"TRAINLINE|RHONEXPRESS", LABELS["Transport"]),
    (r"ANIMALIS", ("Pets",)),
    (r"LUSH", ("Personal care",)),
    (r"(?:MGP\*)?VINTED|MUJI", LABELS["Shopping"]),
    (r"PRET IMMOBILIER ECH", LABELS["Crédit immobilier"]),
    (r"FREE (?:TELECOM|MOBILE)", LABELS["Téléphone et internet"]),
    (r"COTISATION MENSUELLE CARTE", LABELS["Frais bancaires"]),
    (r"RETRAIT DU", LABELS["Retrait d'espèces"]),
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
