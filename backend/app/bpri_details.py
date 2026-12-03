"""Transaction details supplied by Banque Populaire Rives de Paris via Enable Banking."""
import re

MAX_FIELDS = 256
MAX_PATH = 160
MAX_VALUE = 2000

_FIELD = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*|\.\d+)*")
_PROVIDER = re.compile(r"\bBanque Populaire Rives de Paris\b|\bBPRI\b", re.I)


def supported(provider):
    return bool(_PROVIDER.search(provider or ""))


def clean_field(path, value):
    if len(path) > MAX_PATH or not _FIELD.fullmatch(path):
        return None
    if not isinstance(value, (str, int, float, bool)):
        return None
    value = str(value).strip()
    if not value:
        return None
    leaf = re.sub(r"(?:\.\d+)+$", "", path).rsplit(".", 1)[-1]
    if leaf in {"iban", "bban", "pan", "cpan", "tpan", "card_number", "account_number", "identification"}:
        value = "•••• " + "".join(value.split())[-4:]
    return value[:MAX_VALUE]


def extract(transaction):
    details = {}

    def visit(path, value):
        if len(details) >= MAX_FIELDS or len(path) > MAX_PATH:
            return
        if isinstance(value, dict):
            for key, child in value.items():
                if re.fullmatch(r"[a-z][a-z0-9_]*", key):
                    visit(f"{path}.{key}" if path else key, child)
        elif isinstance(value, list):
            if path.rsplit(".", 1)[-1] in {"remittance_information", "address_line"} and all(isinstance(item, str) for item in value):
                visit(path, "\n".join(item.strip() for item in value if item.strip()))
            else:
                for index, item in enumerate(value, start=1):
                    visit(f"{path}.{index}", item)
        else:
            cleaned = clean_field(path, value)
            if cleaned is not None:
                details[path] = cleaned

    visit("", transaction)
    return details
