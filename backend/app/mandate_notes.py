"""Resolve a recurring note from full mandate references on a stored debit."""
import re

from fastapi import HTTPException
from sqlalchemy.dialects.sqlite import insert

from . import models
from .bank_categories import statement_text

_PREFIX = re.compile(r"^(?:PRELVT|PR[ÉE]L[ÈE]VEMENT|PRLV)\s+SEPA\b", re.I)
_MARKER = re.compile(r"(?:^|[\s./;])(?:(ICS|RUM)\s*[.:=]\s*|SDR(?=\d))", re.I)
_ICS = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{4,31}", re.ASCII)
_RUM = re.compile(r"[A-Za-z0-9 /?:().,'+\-]{1,35}", re.ASCII)


def identity(tx):
    details = tx.bank_details or {}
    if tx.is_card or tx.transfer_id or tx.amount <= 0 or details.get("credit_debit_indicator") == "CRDT":
        return None
    labels = [str(value or "").strip() for value in (tx.description, details.get("remittance_information"), tx.detail)]
    if not any(_PREFIX.match(label) for label in labels[:2]):
        return None
    values = {"ICS": set(), "RUM": set()}
    for label in labels:
        label = " ".join(label.split())
        markers = list(_MARKER.finditer(label))
        for index, match in enumerate(markers):
            if not match[1]:
                continue
            end = markers[index + 1].start() if index + 1 < len(markers) else len(label)
            value = label[match.end():end].strip()
            key = match[1].upper()
            if key == "ICS":
                value = value.upper()
            if not (_ICS if key == "ICS" else _RUM).fullmatch(value):
                return None
            values[key].add(value)
    if len(values["ICS"]) == 1 and len(values["RUM"]) == 1:
        return next(iter(values["ICS"])), next(iter(values["RUM"]))
    return None


def catalog(db, group):
    mandates = {(row.creditor_id, row.mandate_ref): row.note
                for row in db.query(models.MandateNote).filter_by(group_id=group.id)}
    references = {row.reference: row.note for row in db.query(models.RecurringReference).filter_by(group_id=group.id)}
    return mandates, references


def reference_matches(tx, reference):
    if (tx.amount <= 0 or tx.is_card or tx.transfer_id or not tx.is_expense_booking
            or (tx.bank_details or {}).get("credit_debit_indicator") == "CRDT"):
        return False
    lines = [tx.description, tx.detail, (tx.bank_details or {}).get("remittance_information")]
    for field in lines:
        for line in str(field or "").splitlines():
            text = statement_text(line)
            text = re.sub(r"^(?:(?:VIR(?:EMENT)?[. ]+)(?:(?:SEPA|PERMANENT|INST(?:ANTANÉ)?) )*)+", "", text)
            if text == reference or text.startswith(reference + " "):
                return True
    return False


def metadata(tx, notes):
    mandates, references = notes
    key = identity(tx)
    if key:
        return {"has_mandate": True, "recurring_reference": None, "mandate_note": mandates.get(key)}
    matches = [ref for ref in references if reference_matches(tx, ref)]
    ref = matches[0] if len(matches) == 1 else None
    return {"has_mandate": False, "recurring_reference": ref, "mandate_note": references.get(ref)}


def save_reference(db, group, ref, note):
    model = models.RecurringReference
    ids = dict(group_id=group.id, reference=ref)
    if not note:
        db.query(model).filter_by(**ids).delete(synchronize_session=False)
        return
    stmt = insert(model).values(**ids, note=note)
    db.execute(stmt.on_conflict_do_update(index_elements=[model.group_id, model.reference], set_={"note": note}))


def save(db, group, tx, note):
    key = identity(tx)
    if not key:
        ref = metadata(tx, catalog(db, group))["recurring_reference"]
        if ref:
            return save_reference(db, group, ref, (note or "").strip())
        raise HTTPException(422, "A complete and unambiguous SEPA mandate is required")
    model = models.MandateNote
    ids = dict(group_id=group.id, creditor_id=key[0], mandate_ref=key[1])
    text = (note or "").strip()
    if not text:
        db.query(model).filter_by(**ids).delete(synchronize_session=False)
        return
    stmt = insert(model).values(**ids, note=text)
    db.execute(stmt.on_conflict_do_update(
        index_elements=[model.group_id, model.creditor_id, model.mandate_ref],
        set_={"note": text},
    ))
