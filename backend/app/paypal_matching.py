"""Reconcile booked PayPal payments with their funding debits inside one budget."""
from collections import defaultdict
from datetime import date
import re

from sqlalchemy.orm import selectinload

from . import account_links, models

# Includes LCL's shortened and SEPA-prefixed versions of the PayPal creditor.
FUNDING = re.compile(r"^(?:(?:PRLV|PRELEVEMENT|PRÉLÈVEMENT|DIRECT DEBIT)\s+(?:SEPA\s+)?)?PAYPAL(?:\s+EUROPE\b.*|\s*)$", re.I)
LCL_DIRECT_DEBIT = re.compile(r"^PRELVT\s+SEPA\s+RECU\s+D/O\s+CONFR", re.I)
MAX_DELAY_DAYS = 7


def funding_evidence(row):
    """Explicit PayPal creditor, or an unidentified LCL debit for manual review."""
    label = (row.description or "").strip()
    if is_wallet(row.source_provider) or row.paypal_id or row.transfer_id or row.amount <= 0:
        return None
    if FUNDING.match(label):
        return "paypal"
    if not LCL_DIRECT_DEBIT.match(label):
        return None
    creditor = ((row.bank_details or {}).get("creditor.name") or "").strip()
    if creditor:
        return "paypal" if FUNDING.fullmatch(creditor) else None
    return "manual"



def is_wallet(provider):
    return bool(re.match(r"^paypal\b", provider or "", re.I))


def candidates(db, group_id, rules=None):
    tx = models.BankTransaction
    rows = (db.query(tx).join(models.Month).options(selectinload(tx.paypal_installments)).filter(
        models.Month.group_id == group_id, tx.amount > 0, tx.paypal_id.is_(None)
    ).order_by(tx.date, tx.id).all())
    wallets = defaultdict(list)
    banks = []
    for row in rows:
        try:
            day = date.fromisoformat(row.date)
        except ValueError:
            continue
        if is_wallet(row.source_provider):
            label = row.description.strip()
            loan = (row.bank_details or {}).get("bank_transaction_code.sub_code") == "LOAN"
            if not row.paypal_installments and (loan or (label and not FUNDING.match(label))):
                wallets[row.amount].append((day, row))
        elif funding_evidence(row):
            banks.append((day, row))
    automatic = rules is not None
    if rules is None:
        rules = account_links.MatchRules(db, group_id, "paypal")
    matches = {}
    for bank_day, bank in banks:
        options = []
        for wallet_day, wallet in wallets[bank.amount]:
            if not 0 <= (bank_day - wallet_day).days <= MAX_DELAY_DAYS:
                continue
            if bank.source_currency and wallet.source_currency and bank.source_currency != wallet.source_currency:
                continue
            linked = rules.relationship(bank, wallet)
            if automatic and linked is False:
                continue
            if not linked and bank.source_user_id and wallet.source_user_id and bank.source_user_id != wallet.source_user_id:
                continue
            options.append(wallet)
        if options:
            matches[bank] = options
    return matches


def merge(db, bank, wallet):
    bank.paypal_wallet_key = wallet.source_account_key
    bank.paypal_purchase_id = wallet.paypal_purchase_id
    bank.paypal_slot = wallet.paypal_slot
    bank.bank_label = bank.description
    bank.paypal_id = wallet.saltedge_id
    bank.paypal_details = wallet.bank_details
    bank.paypal_date = wallet.purchase_date or wallet.date
    bank.description = wallet.description
    bank.category = bank.category or wallet.category
    bank.is_professional = bank.is_professional or wallet.is_professional
    bank.note = " · ".join(dict.fromkeys(n for n in (bank.note, wallet.note) if n)) or None
    bank.absorb_expense(wallet, db)
    bank.absorb_manual_sources(wallet)
    db.delete(wallet)


def reconcile(db, group_id, only_pair=None):
    rules = account_links.MatchRules(db, group_id, "paypal")
    graph = candidates(db, group_id, rules)
    demand = defaultdict(int)
    for options in graph.values():
        for wallet in options:
            demand[wallet.id] += 1
    for bank, options in graph.items():
        wallet = options[0]
        linked = rules.relationship(bank, wallet)
        if only_pair and (not linked or account_links.pair(rules.key(bank), rules.key(wallet)) != only_pair):
            continue
        if (funding_evidence(bank) == "paypal"
                and not (bank.category and wallet.category and bank.category != wallet.category)
                and len(options) == 1 and demand[wallet.id] == 1
                and bank.source_currency and wallet.source_currency
                and (linked or bank.source_user_id and wallet.source_user_id)):
            merge(db, bank, wallet)
