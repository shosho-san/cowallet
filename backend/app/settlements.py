"""Read the household's canonical bank rows and project a separate personal ledger."""
from datetime import date

from sqlalchemy import or_
from sqlalchemy.orm import joinedload, selectinload

from . import account_profiles, merchant_aliases, models, transfer_matching
from .settlement_math import cents, snapshot


def month_key(month):
    return f"{month.year:04}-{month.month:02}"


def is_purchase(tx):
    if tx.amount <= 0 or tx.is_refund or not tx.counts_as_spending:
        return False
    # Rent and other expenses can be paid by SEPA transfer. Use bank hints only
    # while the booking is uncategorized; counts_as_spending excludes internal transfers.
    return bool(tx.category) or not transfer_matching.eligible(tx)


def dates_match(first, second):
    try:
        return abs((date.fromisoformat(first) - date.fromisoformat(second)).days) <= 5
    except (ValueError, TypeError):
        return False


class Ledger:
    def __init__(self, db, group, *, month_id=None, transaction_id=None, all_rows=False, bank_names=None, split_preview=None):
        self.group = group
        self.members = {u.id: u.get_display_name() for u in (group.user1, group.user2) if u}
        assigned = {o.provider_key: o.user_id for o in db.query(models.BankOwner).filter_by(group_id=group.id)
                    if o.user_id in self.members}
        _, identified = account_profiles.catalog(db, group)
        prefs = account_profiles.preferences(db, group)
        member_ids = {uid: uid for uid in self.members}

        if bank_names is None:
            bank_names = account_profiles.bank_display_names(db, self.members)

        def profile(row):
            return account_profiles.display(row, identified, prefs, assigned, member_ids, bank_names,
                                            use_import_owner=False)
        aliases = merchant_aliases.catalog(db, group)
        self.rows = {}
        self.info = {}
        self.purchases = []
        self.refunds = []
        self.reimbursable = []
        self.receipts = []
        self.transfers = {}
        rows = (db.query(models.BankTransaction).join(models.Month).options(joinedload(models.BankTransaction.month),
                joinedload(models.BankTransaction.paypal_purchase), selectinload(models.BankTransaction.paypal_installments))
                .filter(models.Month.group_id == group.id))
        if not all_rows:
            tx = models.BankTransaction
            conditions = [tx.is_professional.is_(True), tx.paypal_purchase_id.isnot(None), tx.expense_type == "shared", tx.expense_beneficiary_id.isnot(None), tx.refund_for.isnot(None), tx.transfer_id.isnot(None)]
            if month_id is not None:
                conditions.append(tx.month_id == month_id)
            if transaction_id is not None:
                conditions.append(tx.id == transaction_id)
            rows = rows.filter(or_(*conditions))
        for tx in rows:
            self.rows[tx.id] = tx
            source = profile(tx)
            joint = source["is_joint_account"]
            payer = source["user_tag"]
            kind = tx.expense_type or ("shared" if joint else "personal")
            beneficiary = tx.expense_beneficiary_id if tx.expense_beneficiary_id in self.members else None
            unit = transfer_matching.currency(tx) or group.currency
            purchase = is_purchase(tx)
            eligible = bool(purchase and payer and group.user2_id and unit == group.currency)
            percent = tx.expense_share if tx.expense_share is not None else tx.month.user1_share
            if beneficiary is not None:
                percent = 100 if beneficiary == group.user1_id else 0
            merchant_key = merchant_aliases.identity(tx)
            alias = aliases.get(merchant_key)
            paypal_merchant = merchant_aliases.paypal_display_name(tx)
            self.info[tx.id] = dict(paypal_merchant=paypal_merchant, transaction_label=tx.transaction_label,
                                    merchant_alias=alias, can_rename_merchant=bool(merchant_key),
                                    expense_beneficiary_id=beneficiary, beneficiary_name=self.members.get(beneficiary),
                                    expense_type=tx.expense_type, effective_type=kind, payer_id=payer,
                                    payer_name=self.members.get(payer), expense_share=tx.expense_share,
                                    user1_name=self.members.get(group.user1_id), month_share=tx.month.user1_share,
                                    purchase=bool(purchase), eligible=eligible, refund_for=tx.refund_for)
            # Expense reports use the full merchant price. Personal advances accrue on each booked instalment.
            label = tx.transaction_label or alias or paypal_merchant or tx.description
            parent = tx.paypal_purchase
            if parent:
                kind = parent.expense_type or ("shared" if profile(parent)["is_joint_account"] else "personal")
                beneficiary = parent.expense_beneficiary_id
                percent = parent.expense_share if parent.expense_share is not None else parent.month.user1_share
                if beneficiary is not None:
                    percent = 100 if beneficiary == group.user1_id else 0
                label = (tx.transaction_label or parent.transaction_label or aliases.get(merchant_aliases.identity(parent))
                         or merchant_aliases.paypal_display_name(parent) or parent.description)
                eligible = bool(payer and group.user2_id and unit == group.currency and is_purchase(parent))
            if split_preview and (parent or tx).id == split_preview[0]:
                kind, percent, beneficiary = "shared", split_preview[1], None
            if eligible and not tx.paypal_installments and (kind == "shared" or (beneficiary is not None and beneficiary != payer)):
                self.purchases.append(dict(id=tx.id, key=tx.saltedge_id, date=tx.date, month_id=tx.month_id,
                                           period=month_key(tx.month), label=label, payer=payer,
                                           financed_purchase=parent.saltedge_id if parent else None,
                                           gross=cents(tx.amount), percent=percent, category=parent.category if parent else tx.category, beneficiary=beneficiary,
                                           bank_display_name=source["bank_display_name"]))
            if tx.is_professional and tx.amount > 0 and not tx.transfer_id and not tx.paypal_purchase_id and unit == group.currency:
                case = tx.reimbursement_case or {}
                self.reimbursable.append(dict(company=case.get("company"), next_follow_up=case.get("next_follow_up"),
                                              id=tx.id, key=tx.saltedge_id, label=label,
                                              date=tx.date, month_id=tx.month_id, period=month_key(tx.month),
                                              account=source["bank_display_name"] or tx.account_name,
                                              payer=payer, owner=self.members.get(payer), joint=joint, gross=cents(tx.amount)))
            if tx.refund_for and tx.amount < 0 and not tx.transfer_id and unit == group.currency:
                self.receipts.append((tx.refund_for, tx.id, month_key(tx.month), -cents(tx.amount)))
            if tx.refund_for and tx.is_refund and tx.amount < 0 and not tx.transfer_id and unit == group.currency:
                self.refunds.append(dict(purchase=tx.refund_for, cents=-cents(tx.amount),
                                         period=month_key(tx.month), payer=payer, id=tx.id))
            side = tx.transfer or {}
            if not (tx.transfer_id and payer and side.get("amount") and unit == group.currency):
                continue
            recipient = profile(transfer_matching.credit_account(side))["user_tag"]
            credit_currency = side.get("credit_currency") or (side.get("bank_details") or {}).get("transaction_amount.currency")
            if (recipient and recipient != payer and dates_match(tx.date, side.get("date"))
                    and transfer_matching.currency(tx) == unit and (not credit_currency or credit_currency == unit)):
                self.transfers[tx.id] = dict(id=tx.id, key=tx.saltedge_id, cents=cents(side["amount"]),
                                             debtor=payer, recipient=recipient, currency=unit, date=tx.date,
                                             label=tx.description, account=side.get("account"),
                                             reference=(tx.bank_details or {}).get("end_to_end_id"))

        owners = {p["key"]: p["payer"] for p in self.purchases}
        owners.update({p["financed_purchase"]: p["payer"] for p in self.purchases if p["financed_purchase"]})
        self.refunds = [r for r in self.refunds if r["payer"] == owners.get(r["purchase"]) and r["payer"]]
        self.payments = [dict(id=p.id, debtor=p.debtor, recipient=p.recipient, cents=p.cents, date=p.date,
                              period=p.date[:7], currency=p.currency, transfer_key=p.transfer_key, voided=p.voided)
                         for p in db.query(models.PersonalRepayment).filter_by(group_id=group.id, currency=group.currency)
                         .order_by(models.PersonalRepayment.date, models.PersonalRepayment.id)]

    def as_of(self, period="9999-12"):
        return snapshot(self.purchases, self.refunds, self.payments, period, self.group.user1_id)

    def outstanding(self, through="9999-12", exclude_credit=None, *, include_settled=False):
        received = {}
        for key, credit_id, period, amount in self.receipts:
            if credit_id != exclude_credit and period <= through:
                received[key] = received.get(key, 0) + amount
        result = []
        for purchase in self.reimbursable:
            remaining = purchase["gross"] - received.get(purchase["key"], 0)
            if purchase["period"] <= through and (include_settled or remaining > 0):
                result.append(dict(purchase, remaining=max(0, remaining)))
        return sorted(result, key=lambda p: (p["date"], p["id"]))

    def metadata(self):
        for p in self.as_of()["purchases"]:
            self.info[p["id"]].update({k: p[k] for k in ("state", "claim", "remaining", "offset", "paid")})
            row = self.rows[p["id"]]
            if row.paypal_purchase_id:
                other = self.group.user2_id if p["payer"] == self.group.user1_id else self.group.user1_id
                part = dict(id=row.id, debtor=self.members[other], claim=p["claim"])
                self.info[row.id]["instalment_share"] = part
                if row.paypal_purchase_id in self.info:
                    self.info[row.paypal_purchase_id].setdefault("instalment_shares", []).append(part)
        return self.info

    def report(self, month):
        period = month_key(month)
        previous = f"{month.year:04}-{month.month-1:02}"
        opening = self.as_of(previous)
        closing = self.as_of(period)
        labels = {p["key"]: p["label"] for p in closing["purchases"]}
        payments = [dict(p, allocations=[dict(a, label=labels.get(a["purchase"])) for a in closing["allocations"].get(p["id"], [])])
                    for p in self.payments if p["period"] == period]
        used = {p["transfer_key"] for p in self.payments if not p["voided"]}
        transfers = []
        for t in self.transfers.values():
            if t["key"] in used or t["date"][:7] != period:
                continue
            existing = [p["id"] for p in self.payments if not p["voided"] and not p["transfer_key"]
                        and all(p[k] == t[k] for k in ("debtor", "recipient", "currency", "cents"))
                        and dates_match(p["date"], t["date"])]
            transfers.append(dict(t, possible_payments=existing))
        by_payer = {uid: sum(p["claim"] for p in closing["purchases"] if p["payer"] == uid)
                         - sum(p["claim"] for p in opening["purchases"] if p["payer"] == uid)
                    for uid in self.members}
        outstanding = self.outstanding(period)
        # Historical balances still include advances that were repaid in a later month.
        if any(row["next_follow_up"] for row in outstanding):
            still_open = {row["id"] for row in self.outstanding()}
            for row in outstanding:
                if row["id"] not in still_open:
                    row["next_follow_up"] = None
        return dict(claims_by_payer=by_payer, currency=self.group.currency, members=self.members, first=self.group.user1_id,
                    second=self.group.user2_id, opening=opening["balance"], balance=closing["balance"],
                    global_balance=self.as_of()["balance"],
                    advances=[a-b for a,b in zip(closing["advances"], opening["advances"])],
                    shares=[a-b for a,b in zip(closing["shares"], opening["shares"])],
                    outstanding=outstanding,
                    purchases=[p for p in closing["purchases"] if p["period"] == period],
                    refunds=[r for r in self.refunds if r["period"] == period],
                    payments=payments, transfers=transfers)
