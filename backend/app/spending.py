"""Signed impact on monthly net spending, grouped by the account that booked it."""
from . import account_profiles, joint_forecast, mandate_notes, merchant_aliases, models
from .bank_categories import category_group
from .settlement_math import cents
from .transfer_matching import currency


def effect(tx, funding_ids, unit):
    if tx.paypal_purchase_id:
        return "instalment", 0
    if tx.transfer_id or category_group(tx.category) == "transfer" or (not tx.category and tx.id in funding_ids):
        return "transfer", 0
    if currency(tx) and currency(tx) != unit:
        return "other_currency", 0
    if tx.category == "Dons et aides" and tx.amount > 0:
        return "donation", cents(tx.amount)
    if category_group(tx.category) == "income":
        return ("aid" if tx.category == "Dons et aides" else "income"), 0
    return ("credit" if tx.amount < 0 else "expense"), cents(tx.amount)

def report(db, group, month):
    members = {u.id: u.get_display_name() for u in (group.user1, group.user2) if u}
    transactions = month.bank_transactions
    profile = account_profiles.member_profile(db, group)
    _, funding = joint_forecast.forecast(db, group, month, transactions)
    aliases = merchant_aliases.catalog(db, group)
    notes = mandate_notes.catalog(db, group)
    parents = {tx.paypal_purchase_id for tx in transactions if tx.paypal_purchase_id}
    purchases = {}
    if parents:
        purchases = dict(db.query(models.BankTransaction.id, models.BankTransaction.description)
                         .join(models.Month).filter(models.Month.group_id == group.id,
                                                   models.BankTransaction.id.in_(parents)).all())
    rows = []
    for tx in transactions:
        account = profile(tx)
        reason, impact = effect(tx, funding, group.currency)
        details = tx.bank_details or {}
        rows.append(dict(id=tx.id, date=tx.date, purchase_date=tx.purchase_date, amount=tx.amount,
                         description=tx.description, category=tx.category, detail=tx.detail,
                         budget_detail=tx.budget_detail, note=tx.note, is_card=tx.is_card,
                         transfer=bool(tx.transfer_id), bank_details={k: details[k] for k in
                             ("creditor.name", "remittance_information", "credit_debit_indicator") if k in details},
                         merchant_alias=aliases.get(merchant_aliases.identity(tx)),
                         mandate_note=mandate_notes.metadata(tx, notes)["mandate_note"],
                         payer_id=account["user_tag"], payer_name=members.get(account["user_tag"]),
                         is_joint_account=account["is_joint_account"], bank_display_name=account["bank_display_name"],
                         purchase_label=purchases.get(tx.paypal_purchase_id),
                         spending_reason=reason, spending_cents=impact))
    return {"members": members, "rows": rows}
