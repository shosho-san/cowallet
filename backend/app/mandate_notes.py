"""Resolve a recurring note from full mandate references on a stored debit."""
import re

from fastapi import HTTPException
from sqlalchemy.dialects.sqlite import insert

from . import models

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
    return {(row.creditor_id, row.mandate_ref): row.note
            for row in db.query(models.MandateNote).filter_by(group_id=group.id)}


def metadata(tx, notes):
    key = identity(tx)
    return {"has_mandate": key is not None, "mandate_note": notes.get(key)}


def save(db, group, tx, note):
    key = identity(tx)
    if not key:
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
