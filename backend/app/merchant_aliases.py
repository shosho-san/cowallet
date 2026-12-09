"""Household display names for a specific merchant, independent of bank imports."""
import re

from fastapi import HTTPException
from sqlalchemy.dialects.sqlite import insert

from . import mandate_notes, models
from .bank_categories import INTERMEDIARY, TRANSFER, statement_text

_CARD = re.compile(r"^(?:CARTE\s+\d+\s+)?CB\s+")
_DATE = re.compile(r"\s+\d{2}/\d{2}(?:/\d{2,4})?\s*$")


def paypal_payee(tx):
    """The wallet side of a reconciled purchase, independent of the bank's funding mandate."""
    if not tx.paypal_id:
        return None
    details = tx.paypal_details or {}
    if details.get("bank_transaction_code.sub_code") == "LOAN":
        return None
    for candidate in (details.get("creditor.name"), tx.description):
        if not isinstance(candidate, str):
            continue
        name = " ".join(candidate.split())
        raw = statement_text(name)
        if (name and any(c.isalpha() for c in name) and not INTERMEDIARY.match(raw)
                and not re.match(r"^(?:PRLV|PRELVT|PR[ÉE]L[ÈE]VEMENT|SEPA|VIREMENT|PAYMENT|LOAN)\b", raw)):
            return name
    return None


def paypal_display_name(tx):
    name = paypal_payee(tx)
    if name and re.fullmatch(r"Uber Payments B\.?V\.?", name, re.I):
        return "Uber"
    return name


def identity(tx):
    if tx.paypal_id:
        payee = paypal_payee(tx)
        return statement_text(payee) if payee else None
    raw = statement_text(tx.description)
    if not raw or tx.transfer_id or TRANSFER.match(raw) or raw.startswith(("RETRAIT", "CB RETRAIT")):
        return None
    if not tx.is_card and not _CARD.match(raw):
        mandate = mandate_notes.identity(tx)
        if mandate:
            return "sepa:" + mandate[0]
        # Some imports contain just the shop name and no card flag.
        if (tx.amount <= 0 or not tx.is_expense_booking or len(raw) > 80
                or not re.fullmatch(r"[A-ZÀ-ÖØ-Þ0-9][A-ZÀ-ÖØ-Þ0-9 &'’.\-]*", raw)
                or re.match(r"^(?:PRLV|PRELVT|PR[ÉE]L[ÈE]VEMENT|SEPA|CARTE|PAYMENT|VIREMENT)\b", raw)):
            return None
    name = _CARD.sub("", raw).removeprefix("CRV*").strip()
    name = _DATE.sub("", re.split(r"\s+CBLM\b", name, maxsplit=1)[0]).strip()
    if not name or INTERMEDIARY.match(name) or name.startswith("RETRAIT") or not any(c.isalpha() for c in name):
        return None
    return name


def catalog(db, group):
    return {row.merchant_key: row.alias for row in db.query(models.MerchantAlias).filter_by(group_id=group.id)}


def save(db, group, tx, value):
    key = identity(tx)
    if not key:
        raise HTTPException(422, "A recognizable merchant is required")
    model = models.MerchantAlias
    ids = dict(group_id=group.id, merchant_key=key)
    alias = (value or "").strip()
    if not alias:
        db.query(model).filter_by(**ids).delete(synchronize_session=False)
        return
    statement = insert(model).values(**ids, alias=alias)
    db.execute(statement.on_conflict_do_update(index_elements=[model.group_id, model.merchant_key], set_={"alias": alias}))
