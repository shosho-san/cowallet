"""User-confirmed PayPal Pay in 4 schedules across budget months."""
from calendar import monthrange
from datetime import date
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import selectinload

from . import models, paypal_matching, transfer_matching
from .manual_matching import lookup
from .settlement_math import cents


def kind(row):
    if row.amount <= 0 or row.transfer_id or row.is_refund:
        return None
    if row.paypal_id:
        details = row.paypal_details or {}
    elif paypal_matching.is_wallet(row.source_provider):
        details = row.bank_details or {}
    else:
        return None
    if details.get("bank_transaction_code.code") != "PAYMENT":
        return None
    return details.get("bank_transaction_code.sub_code")


def wallet_key(row):
    return row.paypal_wallet_key if row.paypal_id else row.source_account_key


def payment_day(row):
    return (row.paypal_date if row.paypal_id else None) or row.purchase_date or row.date


def due_date(start, offset):
    year, m = divmod(start.year * 12 + start.month - 1 + offset, 12)
    return date(year, m + 1, min(start.day, monthrange(year, m + 1)[1]))


def upcoming(purchase, parts):
    start = date.fromisoformat(payment_day(purchase))
    outstanding = cents(purchase.amount) - sum(cents(p.amount) for p in parts)
    slots = [n for n in range(1, 5) if all(p.paypal_slot != n for p in parts)]
    expected = []
    for i, n in enumerate(slots):
        amount = outstanding if i == len(slots) - 1 else (cents(purchase.amount) + 2) // 4
        expected.append(dict(slot=n, date=due_date(start, n - 1).isoformat(), amount=amount))
        outstanding -= amount
    return expected


def slot(purchase, payment):
    """Match the first booking day or the monthly anniversary of an established plan."""
    try:
        start = date.fromisoformat(payment_day(purchase))
        paid = date.fromisoformat(payment_day(payment))
    except (TypeError, ValueError):
        return None
    if paid == start:
        return 1
    if not purchase.paypal_installments:
        return None
    for offset in range(1, 4):
        due = due_date(start, offset)
        if abs((paid - due).days) <= 7:
            return offset + 1
    return None


def compatible(purchase, payment):
    currency = transfer_matching.currency(purchase)
    if not currency or currency != transfer_matching.currency(payment):
        return False
    if purchase.source_user_id and payment.source_user_id and purchase.source_user_id != payment.source_user_id:
        return False
    a, b = wallet_key(purchase), wallet_key(payment)
    if a and b:
        if a != b:
            return False
    elif not purchase.source_user_id or purchase.source_user_id != payment.source_user_id:
        return False
    number = slot(purchase, payment)
    if not number or any(p.paypal_slot == number for p in purchase.paypal_installments):
        return False
    total, amount = cents(purchase.amount), cents(payment.amount)
    outstanding = total - sum(cents(p.amount) for p in purchase.paypal_installments)
    if len(purchase.paypal_installments) == 3:
        return amount == outstanding and abs(4 * amount - total) <= 9
    return 0 < amount < outstanding and abs(4 * amount - total) <= (9 if number == 4 else 3)


def describe(row):
    return dict(id=row.id, month_id=row.month_id, label=row.description, note=row.note,
                date=payment_day(row), amount=cents(row.amount), slot=row.paypal_slot,
                bank=row.source_provider if row.paypal_id else None, bank_date=row.date if row.paypal_id else None)


def metadata(db, group_id, month_rows):
    if not any(kind(r) in ("LOAN", "PAYMENT") or r.paypal_purchase_id for r in month_rows):
        return {}
    tx = models.BankTransaction
    rows = (db.query(tx).join(models.Month).filter(models.Month.group_id == group_id, tx.amount > 0,
            or_(tx.source_provider.ilike("paypal%"), tx.paypal_id.isnot(None)))
            .options(selectinload(tx.paypal_installments)).all())
    purchases = defaultdict(list)
    for r in rows:
        if kind(r) == "PAYMENT" and not r.paypal_id:
            purchases[cents(r.amount)].append(r)
    payments = [r for r in rows if kind(r) == "LOAN" and not r.paypal_purchase_id]
    visible = {r.id for r in month_rows}
    by_id = {r.id: r for r in rows}
    choices = defaultdict(list)
    for loan in payments:
        quarter = cents(loan.amount)
        candidates = (r for total in range(4 * quarter - 9, 4 * quarter + 10) for r in purchases.get(total, ()))
        for purchase in candidates:
            if (loan.id in visible or purchase.id in visible) and compatible(purchase, loan):
                choices[loan.id].append(describe(purchase))
                choices[purchase.id].append(describe(loan))
    result = {}
    for row in month_rows:
        purchase = by_id.get(row.paypal_purchase_id) if row.paypal_purchase_id else row
        if not purchase:
            continue
        parts = sorted(purchase.paypal_installments, key=lambda p: p.paypal_slot)
        if parts or choices[row.id] or kind(row) == "LOAN":
            result[row.id] = dict(loan=kind(row) == "LOAN", purchase=describe(purchase) if parts else None,
                                  parts=[describe(p) for p in parts], upcoming=upcoming(purchase, parts) if parts else [],
                                  choices=choices[row.id],
                                  remaining=cents(purchase.amount) - sum(cents(p.amount) for p in parts))
    return result


def associate(db, group_id, loan_id, purchase_id):
    loan = lookup(db, group_id, loan_id, lock=True)
    if purchase_id is None:
        loan.paypal_purchase_id = loan.paypal_slot = None
    else:
        purchase = lookup(db, group_id, purchase_id)
        if loan.paypal_purchase_id == purchase.id:
            return
        if (loan.paypal_purchase_id or purchase.paypal_id or kind(loan) != "LOAN" or kind(purchase) != "PAYMENT"
                or not compatible(purchase, loan)):
            raise HTTPException(409, "PayPal instalment no longer matches")
        loan.paypal_purchase_id = purchase.id
        loan.paypal_slot = slot(purchase, loan)
    db.commit()
