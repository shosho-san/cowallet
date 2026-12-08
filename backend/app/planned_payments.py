"""Reconcile recurring plans against existing bank rows, once per expense and month."""
from collections import defaultdict
import json

from fastapi import HTTPException

from . import axa_details, mandate_notes, merchant_aliases, schemas
from .settlement_math import cents
from .settlements import is_purchase
from .transfer_matching import currency


def eligible(tx, household_currency):
    return is_purchase(tx) and currency(tx) in (None, household_currency)


def reference(tx):
    return json.dumps(["bank", tx.saltedge_id] if tx.saltedge_id else
                      ["legacy", tx.id, tx.date, tx.description, tx.amount])


def payment_rules(tx):
    account = tx.source_account_key
    if not account and tx.account_name:
        account = [tx.source_user_id, tx.source_provider, tx.account_name]
    mandate = mandate_notes.identity(tx)
    rules = [json.dumps(["mandate", account, *mandate])] if mandate else []
    label_mandate = axa_details.label_mandate(tx)
    if label_mandate and account:
        rules.append(json.dumps(["axa-mandate", account, *label_mandate]))
    if rules:
        return rules
    merchant = merchant_aliases.identity(tx)
    if merchant and account:
        return [json.dumps(["merchant", account, merchant, cents(tx.amount)])]
    return []


def rule(tx):
    return next(iter(payment_rules(tx)), None)


def resolve(month, rows=None):
    """Explicit selections reserve their rows before one-to-one automatic matches."""
    plans = [c for c in month.charges if c.payment_ref or c.payment_rule]
    if not plans:
        return {}
    rows = month.bank_transactions if rows is None else rows
    debits = [tx for tx in rows if eligible(tx, month.group.currency)]
    by_ref = {reference(tx): tx for tx in debits}
    linked = {}
    waiting = defaultdict(list)
    for charge in plans:
        if charge.payment_ref:
            tx = by_ref.pop(charge.payment_ref, None)
            if tx:
                linked[charge.id] = tx
        elif charge.is_recurring and charge.payment_rule:
            waiting[charge.payment_rule].append(charge.id)
    if waiting:
        candidates = defaultdict(list)
        demand = defaultdict(int)
        for tx in by_ref.values():
            for key in payment_rules(tx):
                if key in waiting:
                    candidates[key].append(tx)
                    demand[tx.id] += len(waiting[key])
        for key, ids in waiting.items():
            if len(ids) == 1 and len(candidates[key]) == 1 and demand[candidates[key][0].id] == 1:
                linked[ids[0]] = candidates[key][0]
    return linked


def select(charge, month, tx_id):
    if tx_id is None:
        charge.payment_ref = charge.payment_rule = None
        return
    tx = next((row for row in month.bank_transactions if row.id == tx_id), None)
    if not (charge.is_recurring and charge.installments_total == 1 and tx and eligible(tx, month.group.currency)):
        raise HTTPException(422, "Select a debit from this month for a recurring expense")
    if any(row.id == tx.id and cid != charge.id for cid, row in resolve(month).items()):
        raise HTTPException(409, "Transaction already linked to a planned expense")
    charge.payment_ref = reference(tx)
    charge.payment_rule = rule(tx)


def output(charge, links):
    out = schemas.ChargeOut.model_validate(charge)
    tx = links.get(charge.id)
    if tx:
        out.linked_transaction = schemas.LinkedPayment.model_validate(tx)
    out.has_payment_rule = bool(charge.payment_rule)
    return out
