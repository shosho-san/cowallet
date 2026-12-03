"""Match the two booked sides of an internal transfer within a budget."""
from collections import Counter, defaultdict
from datetime import date
import re

from . import models
from .bank_categories import normalized_label

CATEGORIES = ("Virements internes", "Internal transfer")
TRANSFER = re.compile(r"^(?:VIR(?:EMENT)?|(?:SEPA )?(?:CREDIT )?TRANSFER)\b")


def eligible(row):
    details = row.bank_details or {}
    return (not row.is_card and not row.paypal_id and not row.transfer_id
            and (row.category in CATEGORIES or TRANSFER.match(normalized_label(row.description))
                 or details.get("bank_transaction_code.sub_code") in {"ESCT", "DMCT", "ATXN"}
                 and details.get("bank_transaction_code.code") in {"RCDT", "ICDT"}))


def currency(row):
    return row.source_currency or (row.bank_details or {}).get("transaction_amount.currency")


def account(row):
    return " · ".join(filter(None, (row.source_provider, row.account_name)))


def candidates(db, group_id):
    tx = models.BankTransaction
    rows = db.query(tx).join(models.Month).filter(
        models.Month.group_id == group_id, tx.amount != 0, tx.is_card.is_(False),
        tx.paypal_id.is_(None), tx.transfer_id.is_(None)).all()
    credits = defaultdict(list)
    debits = []
    for row in rows:
        if not eligible(row) or not account(row):
            continue
        try:
            day = date.fromisoformat(row.date)
        except ValueError:
            continue
        if row.amount < 0:
            credits[-row.amount].append((day, row))
        else:
            debits.append((day, row))
    graph = {}
    for day, debit in debits:
        options = [credit for booked, credit in credits[debit.amount]
                   if abs((booked - day).days) <= 5
                   and ((debit.source_provider and credit.source_provider
                         and debit.source_provider.casefold() != credit.source_provider.casefold())
                        or (debit.account_name and credit.account_name
                            and debit.account_name.strip().casefold() != credit.account_name.strip().casefold()))
                   and (not currency(debit) or not currency(credit)
                        or currency(debit) == currency(credit))]
        if options:
            graph[debit] = options
    return graph


def merge(db, debit, credit):
    debit.transfer_id = credit.saltedge_id
    debit.transfer = dict(amount=debit.amount, account=account(credit), date=credit.date,
                          description=credit.description, detail=credit.detail, bank_details=credit.bank_details)
    debit.amount = 0
    debit.category = next((name for name in (debit.category, credit.category) if name in CATEGORIES), CATEGORIES[0])
    debit.note = " · ".join(dict.fromkeys(n for n in (debit.note, credit.note) if n)) or None
    debit.is_professional = debit.is_professional or credit.is_professional
    db.delete(credit)


def reconcile(db, group_id):
    graph = candidates(db, group_id)
    demand = Counter(row.id for options in graph.values() for row in options)
    for debit, options in graph.items():
        credit = options[0]
        if len(options) != 1 or demand[credit.id] != 1:
            continue
        ref = (debit.bank_details or {}).get("end_to_end_id", "").strip()
        same_reference = (len(ref) >= 8 and ref.upper() not in {"NOTPROVIDED", "NOT PROVIDED"}
                          and ref == (credit.bank_details or {}).get("end_to_end_id"))
        if (currency(debit) and currency(debit) == currency(credit)
                and (same_reference or debit.category in CATEGORIES and credit.category in CATEGORIES)):
            merge(db, debit, credit)
