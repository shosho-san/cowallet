"""Household display names for a specific merchant, independent of bank imports."""
import re
import unicodedata

from fastapi import HTTPException
from sqlalchemy.dialects.sqlite import insert

from . import models
from .bank_categories import INTERMEDIARY, TRANSFER

_CARD = re.compile(r"^(?:CARTE\s+\d+\s+)?CB\s+")
_DATE = re.compile(r"\s+\d{2}/\d{2}(?:/\d{2,4})?\s*$")


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text or "").upper().split())


def identity(tx):
    raw = normalized(tx.description)
    if not raw or tx.transfer_id or TRANSFER.match(raw) or raw.startswith(("RETRAIT", "CB RETRAIT")):
        return None
    if not tx.is_card and not _CARD.match(raw):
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
        raise HTTPException(422, "A recognizable card merchant is required")
    model = models.MerchantAlias
    ids = dict(group_id=group.id, merchant_key=key)
    alias = (value or "").strip()
    if not alias:
        db.query(model).filter_by(**ids).delete(synchronize_session=False)
        return
    statement = insert(model).values(**ids, alias=alias)
    db.execute(statement.on_conflict_do_update(index_elements=[model.group_id, model.merchant_key], set_={"alias": alias}))
