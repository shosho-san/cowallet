"""Monthly spending envelope and bank evidence for personal contributions to joint accounts."""
from collections import defaultdict
from types import SimpleNamespace

from sqlalchemy.dialects.sqlite import insert

from . import account_profiles, models, transfer_matching
from .bank_categories import normalized_label
from .settlement_math import cents
from .settlements import is_purchase, month_key

DEFAULT_CENTS = 200_000


def set_target(db, month, user_id, value):
    model = models.ContributionTarget
    stmt = insert(model).values(month_id=month.id, user_id=user_id, cents=value)
    db.execute(stmt.on_conflict_do_update(index_elements=[model.month_id, model.user_id], set_={"cents": value}))


def receipt_amount(row, currency, profile):
    """Amount of a booked incoming transfer to a joint account (in account units)."""
    if (transfer_matching.currency(row) or currency) != currency:
        return 0
    joint = profile(row)["is_joint_account"]
    if row.transfer_id:
        side = row.transfer or {}
        unit = side.get("credit_currency") or (side.get("bank_details") or {}).get("transaction_amount.currency")
        target = transfer_matching.credit_account(side)
        if not joint and (not unit or unit == currency) and profile(target)["is_joint_account"]:
            return max(0, side.get("amount") or 0)
    elif joint and row.amount < 0 and (not row.category or row.category in transfer_matching.CATEGORIES):
        if transfer_matching.eligible(row):
            return -row.amount
    return 0


def forecast(db, group, month, rows):
    funding_ids = set()
    members = [u for u in (group.user2, group.user1) if u]
    ids = {u.id: u.id for u in members}
    actual = defaultdict(int)
    sent = set()
    names = defaultdict(set)
    for u in members:
        for name in (u.username, u.get_display_name()):
            if name:
                names[normalized_label(name)].add(u.id)
    assigned = {o.provider_key: o.user_id for o in db.query(models.BankOwner).filter_by(group_id=group.id)
                if o.user_id in ids}
    accounts, identified = account_profiles.catalog(db, group)
    prefs = account_profiles.preferences(db, group)

    def profile(row):
        return account_profiles.display(row, identified, prefs, assigned, ids, {}, use_import_owner=False)

    joint_labels = {"COMPTE COMMUN", "COMPTE JOINT"}
    for acc in accounts.values():
        src = SimpleNamespace(source_user_id=acc["source_user_id"], source_provider=acc["provider"],
                              account_name=acc["name"], source_account_key=acc["key"])
        if profile(src)["is_joint_account"]:
            for name in (acc["name"], getattr(prefs.get(acc["key"]), "nickname", "")):
                if name:
                    joint_labels.add(normalized_label(name))

    period = month_key(month)
    # A debit in the previous budget month can contain the canonical credit for this month.
    tx = models.BankTransaction
    cross_month = db.query(tx).join(models.Month).filter(
        models.Month.group_id == group.id, tx.month_id != month.id, tx.transfer_id.isnot(None),
        tx.transfer["date"].as_string().startswith(period + "-")).all()
    spent = unmatched = 0
    for row in [*rows, *cross_month]:
        if (transfer_matching.currency(row) or group.currency) != group.currency:
            continue
        source = profile(row)
        payer = source["user_tag"]
        internal = row.category in transfer_matching.CATEGORIES
        eligible = (internal or not row.category) and transfer_matching.eligible(row)
        received = receipt_amount(row, group.currency, profile)
        if received:
            if row.transfer_id and not ((row.transfer or {}).get("date") or row.date).startswith(period + "-"):
                continue
            owner = row.contribution_user_id
            if owner not in ids:
                if row.transfer_id:
                    owner = payer
                else:
                    debtor = normalized_label((row.bank_details or {}).get("debtor.name"))
                    owners = names.get(debtor, set())
                    owner = next(iter(owners)) if len(owners) == 1 else None
            if owner:
                actual[owner] += cents(received)
                funding_ids.add(row.id)
            elif internal or row.transfer_id:
                unmatched += cents(received)
            continue
        if row.transfer_id:
            continue
        if source["is_joint_account"]:
            if is_purchase(row) or (row.is_refund and row.amount < 0 and row.counts_as_spending):
                spent += cents(row.amount)
        elif payer and eligible and row.amount > 0:
            # A debit with a named destination is evidence of sending, not of receipt.
            labels = (row.counterpart_account, row.detail, row.description, (row.bank_details or {}).get("creditor.name"),
                      row.note if internal else None)
            if any(normalized_label(value).removeprefix("VIR ").removeprefix("SEPA ") in joint_labels
                   for value in labels if value):
                sent.add(payer)
                funding_ids.add(row.id)

    targets = {r.user_id: r.cents for r in db.query(models.ContributionTarget).filter_by(month_id=month.id)}
    people = [dict(id=u.id, name=u.get_display_name(), planned=targets.get(u.id, DEFAULT_CENTS),
                   received=actual[u.id], debit_seen=u.id in sent) for u in members]
    planned = sum(p["planned"] for p in people)
    return dict(members=people, planned=planned, received=sum(actual.values()), spent=spent,
                remaining=planned - spent, unidentified=unmatched), funding_ids
