"""User-confirmed links between equally valued booked transactions."""
from datetime import date, timedelta
from fastapi import HTTPException
from . import models, paypal_matching, transfer_matching

WINDOW = timedelta(days=7)


def summary(original):
    return {key: original.get(key) for key in
            ("id", "amount", "description", "date", "source_provider", "account_name", "source_currency", "category")}


def describe(row):
    return summary({key: getattr(row, key) for key in
                    ("id", "amount", "description", "date", "source_provider", "account_name", "source_currency", "category")})


def lookup(db, group_id, tx_id, lock=False):
    query = db.query(models.BankTransaction).filter(
        models.BankTransaction.id == tx_id,
        models.BankTransaction.month_id.in_(db.query(models.Month.id).filter_by(group_id=group_id)))
    if lock:
        query.update({models.BankTransaction.id: tx_id}, synchronize_session=False)
    row = query.first()
    if not row:
        raise HTTPException(404, "Transaction not found")
    return row


def options(db, group_id, row):
    try:
        booked = date.fromisoformat(row.date)
    except (ValueError, TypeError):
        return []
    if not row.amount or row.paypal_purchase_id or row.paypal_installments:
        return []
    tx = models.BankTransaction
    currency = transfer_matching.currency(row)
    choices = (db.query(tx).join(models.Month)
               .filter(models.Month.group_id == group_id, tx.id != row.id,
                       tx.amount.in_((row.amount, -row.amount)),
                       tx.date.between((booked - WINDOW).isoformat(), (booked + WINDOW).isoformat()))
               .order_by(tx.date, tx.id).all())
    compatible = transfer_matching.attribution_filter(db, group_id)
    return [other for other in choices if compatible(row, other) and
            (not currency or not transfer_matching.currency(other) or currency == transfer_matching.currency(other))
            and not other.paypal_purchase_id and not other.paypal_installments
            and not other.paypal_id and not other.transfer_id
            and not (row.paypal_id and row.amount != other.amount)]


def associate(db, group_id, tx_id, other_id, mode):
    row = lookup(db, group_id, tx_id, lock=True)
    other = next((candidate for candidate in options(db, group_id, row) if candidate.id == other_id), None)
    if other is None or mode != ("duplicate" if row.amount == other.amount else "transfer"):
        raise HTTPException(409, "Association no longer available")
    if mode == "transfer":
        debit, credit = (row, other) if row.amount > 0 else (other, row)
        transfer_matching.merge(db, debit, credit)
        keeper = debit
    else:
        wallet, bank = (row, other) if paypal_matching.is_wallet(row.source_provider) else (other, row)
        if (paypal_matching.is_wallet(wallet.source_provider)
                and (wallet.bank_details or {}).get("bank_transaction_code.sub_code") == "LOAN"
                and wallet in paypal_matching.candidates(db, group_id).get(bank, [])):
            paypal_matching.merge(db, bank, wallet)
            db.commit()
            return {"id": bank.id}
        original = {col.name: getattr(other, col.name) for col in other.__table__.columns}
        row.manual_sources.append(models.ManualSource(import_id=other.saltedge_id, original=original))
        row.contribution_user_id = row.contribution_user_id or other.contribution_user_id
        row.absorb_expense(other, db)
        row.absorb_manual_sources(other)
        if not row.category:
            row.category = other.category
            row.budget_detail = other.budget_detail
        row.is_professional = row.is_professional or other.is_professional
        row.is_refund = row.is_refund or other.is_refund
        row.note = " · ".join(dict.fromkeys(n for n in (row.note, other.note) if n)) or None
        db.delete(other)
        keeper = row
    db.commit()
    return {"id": keeper.id}
