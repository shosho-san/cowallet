"""Install household display rules from a private file, using existing bookings as evidence."""
import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import mandate_notes, merchant_aliases, models
from .bank_categories import statement_text


class Rule(BaseModel):
    kind: Literal["mandate", "merchant", "reference"]
    match: Annotated[str, Field(min_length=3, max_length=100)]
    ending: Annotated[str, Field(min_length=4, max_length=35)] | None = None
    text: Annotated[str, Field(min_length=1, max_length=300)]


class RuleFile(BaseModel):
    rules: Annotated[list[Rule], Field(min_length=1, max_length=60)]


def apply(db: Session, group, data: RuleFile):
    # Serialize lookup and creation with all other SQLite writers. Existing edits take precedence.
    db.query(models.Group).filter_by(id=group.id).update({models.Group.id: group.id}, synchronize_session=False)
    rows = db.query(models.BankTransaction).join(models.Month).filter(models.Month.group_id == group.id).all()
    notes, references = mandate_notes.catalog(db, group)
    aliases = merchant_aliases.catalog(db, group)
    results = []
    for rule in data.rules:
        needle = statement_text(rule.match)
        text = rule.text.strip()
        pattern = re.compile(r"(?<!\w)" + re.escape(needle) + r"(?!\w)")
        options = {}
        if (len(needle) < 3 or not text or (rule.kind != "mandate" and rule.ending)
                or (rule.kind == "merchant" and len(text) > 100)
                or (rule.kind == "reference" and (len(needle) < 8 or len(needle.split()) < 2))):
            results.append("invalid")
            continue
        for tx in rows:
            if rule.kind == "mandate":
                key = mandate_notes.identity(tx)
                if not key or (rule.ending and not key[1].endswith(rule.ending)):
                    continue
                details = tx.bank_details or {}
                fields = (tx.description, tx.detail, details.get("creditor.name"), details.get("remittance_information"), key[0])
                if any(pattern.search(statement_text(s)) for s in fields):
                    options[key] = tx
            elif rule.kind == "merchant":
                key = merchant_aliases.identity(tx)
                if key and (key == needle or key.startswith(needle + " ")):
                    options[key] = tx
            elif not mandate_notes.identity(tx) and mandate_notes.reference_matches(tx, needle):
                options[needle] = tx
        if len(options) != 1:
            results.append("ambiguous" if options else "missing")
            continue
        key, tx = next(iter(options.items()))
        index = {"merchant": aliases, "reference": references, "mandate": notes}[rule.kind]
        if key in index:
            results.append("unchanged" if index[key] == text else "conflict")
            continue
        if rule.kind == "merchant":
            merchant_aliases.save(db, group, tx, text)
        elif rule.kind == "reference":
            if any(k.startswith(key + " ") or key.startswith(k + " ") for k in references):
                results.append("ambiguous")
                continue
            mandate_notes.save_reference(db, group, key, text)
        else:
            mandate_notes.save(db, group, tx, text)
        index[key] = text
        results.append("applied")
    db.commit()
    return results
