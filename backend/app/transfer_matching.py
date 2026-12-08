"""Match the two booked sides of an internal transfer within a budget."""
from collections import Counter, defaultdict
from datetime import date
from types import SimpleNamespace
import re

from . import account_links, account_profiles, models
from .bank_categories import normalized_label

CATEGORIES = ("Virements internes", "Internal transfer")
TRANSFER = re.compile(r"^(?:VIR(?:EMENT)?|(?:SEPA )?(?:CREDIT )?TRANSFER)\b")


def eligible(row):
    details = row.bank_details or {}
    return (not row.paypal_purchase_id and not row.is_refund and not row.is_card and not row.paypal_id and not row.transfer_id
            and (row.category in CATEGORIES or TRANSFER.match(normalized_label(row.description))
                 or details.get("bank_transaction_code.sub_code") in {"ESCT", "DMCT", "ATXN"}
                 and details.get("bank_transaction_code.code") in {"RCDT", "ICDT"}))


def currency(row):
    return row.source_currency or (row.bank_details or {}).get("transaction_amount.currency")


def account(row):
    return " · ".join(filter(None, (row.source_provider, row.account_name)))


def credit_account(side):
    provider = side.get("credit_provider")
    name = side.get("credit_account_name") or (side.get("account") or "").removeprefix(f"{provider} · ")
    return SimpleNamespace(source_user_id=side.get("credit_user_id"), source_provider=provider,
                           account_name=name, source_account_key=side.get("credit_account_key"))


def attribution_filter(db, group_id):
    profile = None

    def compatible(first, second):
        nonlocal profile
        if not (first.contribution_user_id or second.contribution_user_id):
            return True
        if profile is None:
            profile = account_profiles.member_profile(db, db.get(models.Group, group_id))
        if (first.amount < 0) == (second.amount < 0):
            # A duplicate keeps one row and its account. Preserve the recorded contributor.
            return (profile(first)["is_joint_account"] and profile(second)["is_joint_account"]
                    and (not first.contribution_user_id or not second.contribution_user_id
                         or first.contribution_user_id == second.contribution_user_id))
        debit, credit = (first, second) if first.amount > 0 else (second, first)
        return profile(debit)["user_tag"] == credit.contribution_user_id and profile(credit)["is_joint_account"]

    return compatible


def candidates(db, group_id, rules=None):
    automatic = rules is not None
    if rules is None:
        rules = account_links.MatchRules(db, group_id, "transfer")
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
    compatible = attribution_filter(db, group_id)
    graph = {}
    for day, debit in debits:
        options = []
        for booked, credit in credits[debit.amount]:
            if abs((booked - day).days) > 5 or not compatible(debit, credit):
                continue
            if currency(debit) and currency(credit) and currency(debit) != currency(credit):
                continue
            linked = rules.relationship(debit, credit)
            if automatic and linked is False:
                continue
            different_provider = (debit.source_provider and credit.source_provider
                                  and debit.source_provider.casefold() != credit.source_provider.casefold())
            different_name = (debit.account_name and credit.account_name
                              and debit.account_name.strip().casefold() != credit.account_name.strip().casefold())
            if linked or different_provider or different_name:
                options.append(credit)
        if options:
            graph[debit] = options
    return graph


def merge(db, debit, credit):
    debit.contribution_user_id = credit.contribution_user_id
    debit.transfer_id = credit.saltedge_id
    debit.transfer = dict(amount=debit.amount, account=account(credit), date=credit.date,
                          description=credit.description, detail=credit.detail, bank_details=credit.bank_details,
                          credit_account_key=credit.source_account_key, credit_account_name=credit.account_name,
                          credit_currency=currency(credit), credit_provider=credit.source_provider, credit_user_id=credit.source_user_id)
    debit.budget_detail = debit.budget_detail or credit.budget_detail
    debit.is_refund = False
    debit.amount = 0
    debit.category = next((name for name in (debit.category, credit.category) if name in CATEGORIES), CATEGORIES[0])
    debit.note = " · ".join(dict.fromkeys(n for n in (debit.note, credit.note) if n)) or None
    debit.is_professional = debit.is_professional or credit.is_professional
    debit.absorb_manual_sources(credit)
    db.delete(credit)


def reference(row):
    ref = (row.bank_details or {}).get("end_to_end_id", "").strip()
    if len(ref) >= 8 and ref.upper() not in {"NOTPROVIDED", "NOT PROVIDED"}:
        return ref
    return None


def reconcile(db, group_id, only_pair=None):
    rules = account_links.MatchRules(db, group_id, "transfer")
    graph = candidates(db, group_id, rules)
    demand = Counter(row.id for options in graph.values() for row in options)
    for debit, options in graph.items():
        credit = options[0]
        if len(options) != 1 or demand[credit.id] != 1:
            continue
        linked = rules.relationship(debit, credit)
        if only_pair and (not linked or account_links.pair(rules.key(debit), rules.key(credit)) != only_pair):
            continue
        debit_ref = reference(debit)
        credit_ref = reference(credit)
        if linked and debit_ref and credit_ref and debit_ref != credit_ref:
            continue
        same_reference = debit_ref and debit_ref == credit_ref
        if (currency(debit) and currency(debit) == currency(credit)
                and (linked or same_reference or debit.category in CATEGORIES and credit.category in CATEGORIES)):
            merge(db, debit, credit)


def credit_reimports(db, group, connection, items):
    """Plan a batch against the credit sides already folded into transfers."""
    incoming = {item["saltedge_id"]: item for item in items
                if not item.get("is_debit", True) and not item.get("is_card") and item["amount"] > 0}
    if not incoming or not connection:
        return {}, {}
    tx = models.BankTransaction
    saved = db.query(tx).join(models.Month).filter(
        models.Month.group_id == group.id, tx.transfer_id.isnot(None)).all()
    known = {row.transfer_id for row in saved}
    aliases = {}
    by_booking = defaultdict(list)
    for row in saved:
        side = row.transfer or {}
        for alias in side.get("credit_aliases", []):
            if alias["provider"] == connection.provider_name and alias["user_id"] == connection.user_id:
                aliases[alias["id"]] = row
        if side.get("credit_provider") and side["credit_provider"] != connection.provider_name:
            continue
        if side.get("credit_user_id") and side["credit_user_id"] != connection.user_id:
            continue
        if side.get("amount") and side.get("account"):
            by_booking[side.get("date"), side["amount"], side["account"].casefold()].append(row)

    pairs = {}
    demand = Counter()
    for key, item in incoming.items():
        name = (item.get("account_name") or "").strip()
        if not name:
            continue
        matches = []
        for account_label in (name, f"{connection.provider_name} · {name}"):
            for row in by_booking[item["date"], item["amount"], account_label.casefold()]:
                old_currency = (row.transfer.get("bank_details") or {}).get("transaction_amount.currency") or currency(row)
                if old_currency and item.get("currency") and old_currency != item["currency"]:
                    continue
                matches.append(row)
        if matches:
            pairs[key] = matches
            demand.update(row.id for row in matches)

    resolved = {key: aliases[key] for key in incoming.keys() & aliases.keys()}
    pending = {}
    for key, rows in pairs.items():
        if key in resolved or key in known:
            continue
        item = incoming[key]
        options = rows
        chosen = item.get("match_transfer_id")
        if chosen == 0:  # User reviewed this credit and chose a separate booking.
            continue
        row = options[0]
        if chosen is not None:
            row = next((candidate for candidate in options if candidate.id == chosen), None)
            if row:
                resolved[key] = row
                continue
        if (row is not None and len(options) == 1 and demand[row.id] == 1
                and not row.transfer.get("credit_aliases") and same_credit(row, item, connection)):
            resolved[key] = row
        else:
            pending[key] = options
    # Two explicitly selected credits cannot both replace the same stored credit.
    counts = Counter(row.id for row in resolved.values())
    for key, row in list(resolved.items()):
        if counts[row.id] > 1 and key not in aliases:
            pending[key] = [resolved.pop(key)]
    for key, item in incoming.items():
        if item.get("match_transfer_id") and key not in resolved and key not in known:
            pending.setdefault(key, [])
    return resolved, pending


def same_credit(row, item, connection):
    side = row.transfer
    details = item.get("bank_details") or {}
    old = side.get("bank_details") or {}
    code = old.get("transaction_amount.currency") or currency(row)
    if not code or item.get("currency") != code:
        return False
    if not side.get("credit_provider") and (
        row.source_provider != connection.provider_name or row.source_user_id != connection.user_id
    ):
        return False
    for field in ("entry_reference", "end_to_end_id"):
        ref = old.get(field, "").strip()
        if len(ref) >= 8 and ref.upper() not in {"NOTPROVIDED", "NOT PROVIDED"} and ref == details.get(field):
            return True
    # The historic short bank label can be a whole remittance line in the enriched import.
    label = normalized_label(side.get("description"))
    words = re.findall(r"[A-Z]+", label)
    generic = {"VIR", "VIREMENT", "PERMANENT", "SEPA", "RECU", "DE", "CREDIT", "TRANSFERT",
               "TRANSFER", "INSTANTANE", "INSTANT", "VERSEMENT", "COMPTE", "COMMUN"}
    if not TRANSFER.match(label) or not any(len(word) >= 3 and word not in generic for word in words):
        return False
    lines = (item["description"] + "\n" + details.get("remittance_information", "")).splitlines()
    return any(normalized_label(line) == label for line in lines)
