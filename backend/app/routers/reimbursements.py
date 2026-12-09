from datetime import date, datetime
from zoneinfo import ZoneInfo
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from .. import models, transfer_matching
from ..auth import get_current_group, get_current_user
from ..database import get_db
from ..settlements import Ledger, dates_match, month_key
from ..settlement_math import cents

router = APIRouter(prefix="/reimbursements", tags=["reimbursements"])
DB = Annotated[Session, Depends(get_db)]
Household = Annotated[models.Group, Depends(get_current_group)]
Actor = Annotated[models.User, Depends(get_current_user)]
Percent = Annotated[int, Field(strict=True, ge=0, le=100)]


class ExpenseEdit(BaseModel):
    expense_type: Literal["personal", "shared"] | None = None
    expense_share: Percent | None = None
    expense_beneficiary_id: Annotated[int, Field(strict=True, gt=0)] | None = None


class Batch(ExpenseEdit):
    ids: list[int] = Field(min_length=1, max_length=1000)


class Payment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_key: UUID
    debtor: int
    cents: Annotated[int, Field(strict=True, gt=0, le=99999999999)]
    date: date
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    transaction_id: int | None = None


class Association(BaseModel):
    transaction_id: int | None


def lock(db, group):
    # Acquire SQLite's write lock before reading balances, tags or available bank matches.
    db.query(models.Group).filter_by(id=group.id).update({models.Group.id: group.id}, synchronize_session=False)


def event(db, group, actor, action, **details):
    db.add(models.SettlementEvent(group_id=group.id, actor=actor.id, action=action, details=details))


def edit(db, group, actor, row, fields):
    beneficiary = fields.get("expense_beneficiary_id")
    if beneficiary is not None:
        if beneficiary not in (group.user1_id, group.user2_id) or fields.get("expense_type", "personal") != "personal":
            raise HTTPException(422, "Invalid expense beneficiary")
        fields = {**fields, "expense_type": "personal", "expense_share": None}
    elif "expense_type" in fields:
        fields = {**fields, "expense_beneficiary_id": None}
    before = {key: getattr(row, key) for key in fields}
    if before != fields:
        for key, value in fields.items():
            setattr(row, key, value)
        event(db, group, actor, "expense", transaction=row.saltedge_id, label=row.description, date=row.date, before=before, after=fields)


@router.patch("/expenses")
def classify(body: Batch, db: DB, group: Household, actor: Actor):
    lock(db, group)
    ids = set(body.ids)
    rows = (db.query(models.BankTransaction).join(models.Month)
            .filter(models.Month.group_id == group.id, models.BankTransaction.id.in_(ids)).all())
    if len(rows) != len(ids):
        raise HTTPException(404, "Transaction not found")
    fields = body.model_dump(exclude_unset=True, exclude={"ids"})
    for row in rows:
        edit(db, group, actor, row, fields)
    db.commit()
    return {"updated": len(rows)}


@router.get("/months/{month_id}")
def monthly(month_id: int, db: DB, group: Household):
    month = db.query(models.Month).filter_by(id=month_id, group_id=group.id).first()
    if month is None:
        raise HTTPException(404, "Month not found")
    ledger = Ledger(db, group, month_id=month_id)
    report = ledger.report(month)
    report["editable"] = [
        dict(id=row.id, label=row.transaction_label or info["merchant_alias"] or info["paypal_merchant"] or row.description, payer=info["payer_id"],
             date=row.date, gross=cents(row.amount), percent=row.expense_share if row.expense_share is not None else month.user1_share)
        for row in sorted(month.bank_transactions, key=lambda tx: (tx.date, tx.id), reverse=True)
        if (info := ledger.info[row.id])["eligible"] and not row.paypal_purchase_id
    ]
    return report


class SplitChoice(BaseModel):
    percent: Percent
    expected_balance: int


def split_purchase(db, group, tx_id):
    ledger = Ledger(db, group, transaction_id=tx_id)
    row = ledger.rows.get(tx_id)
    if row is None:
        raise HTTPException(404, "Purchase not found")
    if row.paypal_purchase_id or not ledger.info[tx_id]["eligible"]:
        raise HTTPException(422, "Choose an eligible purchase on a personal account")
    return row


def projected_split(db, group, row, percent):
    tx_id = row.id
    preview = Ledger(db, group, transaction_id=tx_id, split_preview=(tx_id, percent))
    result = preview.as_of(month_key(row.month))
    claim = sum(p["claim"] for p in result["purchases"]
                if p["id"] == tx_id or p["financed_purchase"] == row.saltedge_id)
    return {"balance": result["balance"], "claim": claim}


@router.get("/expenses/{tx_id}/split-preview")
def preview_split(tx_id: int, percent: Annotated[int, Query(ge=0, le=100)], db: DB, group: Household):
    return projected_split(db, group, split_purchase(db, group, tx_id), percent)


@router.put("/expenses/{tx_id}/split")
def save_split(tx_id: int, body: SplitChoice, db: DB, group: Household, actor: Actor):
    lock(db, group)
    row = split_purchase(db, group, tx_id)
    if projected_split(db, group, row, body.percent)["balance"] != body.expected_balance:
        raise HTTPException(409, "Balance changed; refresh the preview")
    edit(db, group, actor, row, {"expense_type": "shared", "expense_share": body.percent})
    db.commit()
    return {"updated": row.id}


@router.get("/balance")
def balance(db: DB, group: Household):
    return {"cents": Ledger(db, group).as_of()["balance"], "first": group.user1_id, "currency": group.currency}


def compatible(payment, transfer):
    return (transfer["debtor"] == payment.debtor and transfer["recipient"] == payment.recipient
            and transfer["currency"] == payment.currency and transfer["cents"] == payment.cents
            and dates_match(transfer["date"], payment.date))


def link(db, group, ledger, payment, tx_id):
    if tx_id is None:
        payment.transfer_key = None
        return
    transfer = ledger.transfers.get(tx_id)
    if not transfer or not compatible(payment, transfer):
        raise HTTPException(409, "Incompatible transfer")
    if any(p["id"] != payment.id and p["transfer_key"] == transfer["key"] for p in ledger.payments):
        raise HTTPException(409, "Transfer already linked")
    payment.transfer_key = transfer["key"]


def record_payment(db, group, actor, payment, action, **details):
    db.flush()
    applied = Ledger(db, group).as_of()["allocations"].get(payment.id, [])
    event(db, group, actor, action, payment=payment.id, date=payment.date, cents=payment.cents,
          debtor=payment.debtor, recipient=payment.recipient, currency=payment.currency,
          transfer=payment.transfer_key, allocations=applied, **details)
    db.commit()
    return {"id": payment.id}


@router.post("/payments", status_code=201)
def register(body: Payment, db: DB, group: Household, actor: Actor):
    lock(db, group)
    if not group.user2_id or body.debtor not in (group.user1_id, group.user2_id) or body.currency != group.currency:
        raise HTTPException(422, "Invalid payer or currency")
    old = db.query(models.PersonalRepayment).filter_by(group_id=group.id, request_key=str(body.request_key)).first()
    if old:
        if (old.cents, old.date, old.debtor, old.currency) != (body.cents, body.date.isoformat(), body.debtor, body.currency):
            raise HTTPException(409, "Request key already used")
        return {"id": old.id}
    ledger = Ledger(db, group)
    recipient = group.user2_id if body.debtor == group.user1_id else group.user1_id
    payment = models.PersonalRepayment(group_id=group.id, debtor=body.debtor, recipient=recipient,
                                       cents=body.cents, date=body.date.isoformat(), currency=body.currency,
                                       request_key=str(body.request_key))
    link(db, group, ledger, payment, body.transaction_id)
    db.add(payment)
    return record_payment(db, group, actor, payment, "record")


def find_payment(db, group, payment_id):
    p = db.query(models.PersonalRepayment).filter_by(id=payment_id, group_id=group.id, voided=False).first()
    if not p:
        raise HTTPException(404, "Payment not found")
    return p


@router.get("/payments/{payment_id}/candidates")
def candidates(payment_id: int, db: DB, group: Household):
    p = find_payment(db, group, payment_id)
    ledger = Ledger(db, group)
    used = {row["transfer_key"] for row in ledger.payments}
    return [t for t in ledger.transfers.values() if t["key"] not in used and compatible(p, t)]


@router.put("/payments/{payment_id}/association")
def associate(payment_id: int, body: Association, db: DB, group: Household, actor: Actor):
    lock(db, group)
    p = find_payment(db, group, payment_id)
    old = p.transfer_key
    link(db, group, Ledger(db, group), p, body.transaction_id)
    return record_payment(db, group, actor, p, "association", previous_transfer=old)


@router.delete("/payments/{payment_id}")
def void(payment_id: int, db: DB, group: Household, actor: Actor):
    lock(db, group)
    p = find_payment(db, group, payment_id)
    old = p.transfer_key
    p.voided = True
    p.transfer_key = None
    return record_payment(db, group, actor, p, "void", previous_transfer=old)


def refund_candidates(ledger, credit):
    if (credit.amount >= 0 or credit.transfer_id or credit.paypal_purchase_id
            or (transfer_matching.currency(credit) or ledger.group.currency) != ledger.group.currency):
        return []
    amount = -cents(credit.amount)
    external = [p for p in ledger.outstanding(exclude_credit=credit.id)
                if p["key"] and p["date"] <= credit.date and p["period"] <= month_key(credit.month)
                and p["remaining"] >= amount]
    if not credit.is_refund:
        return external
    used = {}
    for refund in ledger.refunds:
        if refund["id"] != credit.id:
            key = refund["purchase"]
            used[key] = used.get(key, 0) + refund["cents"]
    return external + [p for p in ledger.purchases if p["payer"] == ledger.info[credit.id]["payer_id"]
            and p["date"] <= credit.date and p["period"] <= month_key(credit.month)
            and p["gross"] - used.get(p["key"], 0) >= -cents(credit.amount)
            and (transfer_matching.currency(credit) or ledger.group.currency) == ledger.group.currency]


@router.get("/refunds/{credit_id}/candidates")
def refundable(credit_id: int, db: DB, group: Household):
    ledger = Ledger(db, group, transaction_id=credit_id)
    if credit_id not in ledger.rows:
        raise HTTPException(404, "Transaction not found")
    return refund_candidates(ledger, ledger.rows[credit_id])


@router.put("/refunds/{credit_id}")
def refund(credit_id: int, body: Association, db: DB, group: Household, actor: Actor):
    lock(db, group)
    ledger = Ledger(db, group, transaction_id=credit_id)
    credit = ledger.rows.get(credit_id)
    if not credit:
        raise HTTPException(404, "Transaction not found")
    key = None
    if body.transaction_id is not None:
        purchase = next((p for p in refund_candidates(ledger, credit) if p["id"] == body.transaction_id), None)
        if not purchase:
            raise HTTPException(409, "Incompatible purchase")
        key = purchase["key"]
    edit(db, group, actor, credit, {"refund_for": key})
    db.commit()
    return {"id": credit.id}


class CaseFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: Annotated[int, Field(ge=0)]
    company: Annotated[str, Field(max_length=120)] = ""
    contact: Annotated[str, Field(max_length=200)] = ""
    reference: Annotated[str, Field(max_length=120)] = ""
    notes: Annotated[str, Field(max_length=2000)] = ""
    next_follow_up: date | None = None


class FollowUp(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    version: Annotated[int, Field(ge=0)]
    request_key: UUID
    date_done: date
    method: Literal["email", "phone", "portal", "other"]
    note: Annotated[str, Field(min_length=1, max_length=1000)]
    next_follow_up: date | None = None


def company_case(db, group, tx_id):
    ledger = Ledger(db, group, transaction_id=tx_id)
    row = ledger.rows.get(tx_id)
    purchase = next((p for p in ledger.outstanding(include_settled=True) if p["id"] == tx_id), None)
    if not row or not purchase:
        raise HTTPException(404, "Reimbursement case not found")
    return row, purchase


def case_result(row, purchase):
    return {**purchase, "version": 0, "history": [], **(row.reimbursement_case or {})}


@router.get("/cases/{tx_id}")
def get_case(tx_id: int, db: DB, group: Household):
    return case_result(*company_case(db, group, tx_id))


def check_version(case, version):
    if case.get("version", 0) != version:
        raise HTTPException(409, "Case changed; reload before saving")


@router.patch("/cases/{tx_id}")
def set_case(tx_id: int, body: CaseFields, db: DB, group: Household):
    lock(db, group)
    row, purchase = company_case(db, group, tx_id)
    case = row.reimbursement_case or {}
    check_version(case, body.version)
    fields = body.model_dump(mode="json", exclude={"version"}, exclude_unset=True)
    if not purchase["remaining"] and fields.get("next_follow_up"):
        raise HTTPException(409, "Reimbursement already received")
    row.reimbursement_case = {**case, **fields, "version": body.version + 1}
    db.commit()
    return case_result(row, purchase)


@router.post("/cases/{tx_id}/follow-ups")
def record_follow_up(tx_id: int, body: FollowUp, db: DB, group: Household, actor: Actor):
    lock(db, group)
    row, purchase = company_case(db, group, tx_id)
    case = row.reimbursement_case or {}
    history = case.get("history", [])
    key = str(body.request_key)
    if any(entry["id"] == key for entry in history):
        return case_result(row, purchase)
    check_version(case, body.version)
    if not purchase["remaining"]:
        raise HTTPException(409, "Reimbursement already received")
    if body.date_done > datetime.now(ZoneInfo("Europe/Paris")).date() or (body.next_follow_up and body.next_follow_up < body.date_done):
        raise HTTPException(422, "Invalid follow-up dates")
    entry = dict(id=key, date=body.date_done.isoformat(), method=body.method, note=body.note,
                 actor=actor.get_display_name())
    row.reimbursement_case = {**case, "history": [*history, entry], "version": body.version + 1,
                              "next_follow_up": body.next_follow_up.isoformat() if body.next_follow_up else None}
    db.commit()
    return case_result(row, purchase)


@router.get("/history")
def history(db: DB, group: Household, month: str | None = None):
    events = db.query(models.SettlementEvent).filter_by(group_id=group.id).order_by(models.SettlementEvent.id.desc())
    return [dict(id=e.id, actor=e.actor, at=e.recorded_at, action=e.action, details=e.details) for e in events
            if month is None or e.details.get("date", e.recorded_at.isoformat())[:7] == month]
