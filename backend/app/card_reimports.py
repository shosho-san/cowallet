"""Review LCL card debits that return under another reference and statement format."""
import re

from . import models
from .bank_categories import statement_text

# The detailed statement may continue with a Curve exchange line and/or CBLM.
CARD = re.compile(r"^(?:(CARTE) \d+ )?CB (?:CRV\*\s*)?(.+?) (\d{2}/\d{2}/\d{2}(?:\d{2})?)(?:$| CBLM\b| CURVE\.COM\b)")


def signature(description, details):
    for text in (description, (details or {}).get("remittance_information")):
        match = CARD.match(statement_text(text))
        if match:
            return bool(match[1]), match[2], match[3]
    return None


def candidates(db, values):
    key = signature(values["description"], values.get("bank_details"))
    if not key or not values.get("source_account_key") or not values.get("source_currency") or values["amount"] <= 0:
        return []
    scope = ("month_id", "date", "amount", "source_user_id", "source_provider", "source_account_key", "source_currency")
    rows = db.query(models.BankTransaction).filter_by(**{k: values[k] for k in scope}).all()
    if any(row.saltedge_id == values["saltedge_id"] for row in rows):
        return []
    alternate = (not key[0], key[1], key[2])
    return [row for row in rows if not row.paypal_id and not row.transfer_id
            and signature(row.description, row.bank_details) == alternate]
