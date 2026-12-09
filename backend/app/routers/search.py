"""Recherche globale dans les dépenses et transactions du groupe."""
import unicodedata

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..settlements import Ledger
from ..database import get_db
from .. import mandate_notes, models
from ..auth import get_current_group
from .months import effective_amount

router = APIRouter(prefix="/search", tags=["search"])
LIMIT = 50
STATE_LABELS = {"settled": "remboursé settled", "partial": "partiellement remboursé partial", "due": "à rembourser due"}


def _fold(value) -> str:
    """Normalise la casse et les accents pour une recherche tolérante."""
    text = unicodedata.normalize("NFD", str(value or ""))
    return "".join(ch for ch in text if unicodedata.category(ch) != "Mn").casefold()


def _matches(query: str, fields) -> bool:
    haystack = _fold(" ".join(str(value or "") for value in fields))
    return all(term in haystack for term in query.split())


@router.get("")
def search(
    q: str = "",
    kind: str = Query("all", pattern="^(all|charges|transactions)$"),
    category: str = "",
    min_amount: float | None = None,
    max_amount: float | None = None,
    month_id: int | None = None,
    db: Session = Depends(get_db),
    group: models.Group = Depends(get_current_group),
):
    query = _fold(q.strip())
    has_filters = bool(category or min_amount is not None or max_amount is not None or month_id is not None or kind != "all")
    if len(query) < 2 and not has_filters:
        return {"charges": [], "transactions": []}

    months = {
        m.id: m for m in db.query(models.Month).filter_by(group_id=group.id).all()
        if month_id is None or m.id == month_id
    }
    month_ids = list(months)
    if not month_ids:
        return {"charges": [], "transactions": [], "total": 0}

    def amount_matches(value):
        amount = abs(float(value or 0))
        return (min_amount is None or amount >= min_amount) and (max_amount is None or amount <= max_amount)

    def category_matches(value):
        return not category or _fold(value) == _fold(category)

    charges = []
    if kind in ("all", "charges"):
        for charge in db.query(models.Charge).filter(models.Charge.month_id.in_(month_ids)).all():
            month = months[charge.month_id]
            amount = effective_amount(charge)
            fields = (
                charge.label, charge.note, charge.category, charge.payment_type,
                month.label, month.year, month.month, amount, charge.is_recurring,
                charge.paid_by_user.get_display_name() if charge.paid_by_user else "",
            )
            if (
                (not query or _matches(query, fields))
                and category_matches(charge.category)
                and amount_matches(amount)
            ):
                charges.append(charge)
        charges.sort(key=lambda c: (months[c.month_id].year, months[c.month_id].month, c.id), reverse=True)

    transactions = []
    info = {}
    if kind in ("all", "transactions"):
        notes = mandate_notes.catalog(db, group)
        info = Ledger(db, group, month_id=month_id, all_rows=month_id is None).metadata()
        for tx in db.query(models.BankTransaction).filter(models.BankTransaction.month_id.in_(month_ids)).all():
            month = months[tx.month_id]
            amount = abs(float(tx.amount or 0))
            tag = info[tx.id]
            tag.update(mandate_notes.metadata(tx, notes))
            fields = (
                ("commun shared" if tag["effective_type"] == "shared" else "personnel personal") if tag["purchase"] else "",
                tx.paypal_purchase.description if tx.paypal_purchase_id and tx.paypal_purchase else "",
                tag["payer_name"], tag["beneficiary_name"], STATE_LABELS.get(tag.get("state")), tx.description, tx.detail, tx.note, tx.category, tx.account_name,
                tx.transaction_label, tag["merchant_alias"], tag["mandate_note"], tx.bank_label, tx.bank_details, tx.paypal_details, tx.card_last4,
                tx.source_provider, tx.date, tx.purchase_date, month.label, amount,
            )
            if (
                (not query or _matches(query, fields))
                and category_matches(tx.category)
                and amount_matches(amount)
            ):
                transactions.append(tx)
        transactions.sort(key=lambda tx: (tx.date, tx.id), reverse=True)

    return {
        "charges": [{
            "id": c.id, "label": c.label, "amount": effective_amount(c), "category": c.category,
            "month_id": c.month_id, "month_label": months[c.month_id].label,
        } for c in charges[:LIMIT]],
        "transactions": [{
            "id": tx.id, "description": tx.description, "amount": tx.amount, "date": tx.date,
            "category": tx.category, "note": tx.note, "month_id": tx.month_id,
            "paypal_merchant": info[tx.id]["paypal_merchant"],
            "transaction_label": tx.transaction_label,
            "merchant_alias": info[tx.id]["merchant_alias"],
            "mandate_note": info[tx.id]["mandate_note"],
            "detail": tx.detail, "is_card": tx.is_card,
            "bank_details": {key: tx.bank_details[key] for key in ("creditor.name", "remittance_information", "credit_debit_indicator")
                             if key in (tx.bank_details or {})},
            "expense_type": info[tx.id]["effective_type"] if info[tx.id]["purchase"] else None,
            "beneficiary": info[tx.id]["beneficiary_name"] if info[tx.id]["expense_beneficiary_id"] != info[tx.id]["payer_id"] else None,
            "payer": info[tx.id]["payer_name"], "state": info[tx.id].get("state"),
            "month_label": months[tx.month_id].label,
        } for tx in transactions[:LIMIT]],
        "total": len(charges) + len(transactions),
    }
