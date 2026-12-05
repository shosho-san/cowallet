import pytest

from app import models
from .test_reimbursements import booking, household


def add(client, auth, month, tx, **fields):
    body = {"label": "Internet", "category": "Services", "amount": 28,
            "is_recurring": True, "linked_transaction_id": tx.id, **fields}
    return client.post(f"/api/months/{month.id}/charges", headers=auth, json=body)


def plans(client, auth, month):
    return client.get(f"/api/months/{month.id}", headers=auth).json()["charges"]


def test_link_and_recognize_next_mandate(client, db, household):
    _, nov, dec, _, auth, _ = household
    label = "PRLV SEPA Test ICS.FR00ZZZ123456 .RUM.A-1"
    first = booking(db, nov, "n1", 29, description=label)
    result = add(client, auth, nov, first)
    assert result.status_code == 201, result.text
    plan = result.json()
    assert plan["linked_transaction"] == {"id": first.id, "amount": 29, "date": first.date}
    assert plan["has_payment_rule"] and plan["amount"] == 28 and plan["actual_amount"] is None
    assert plans(client, auth, dec)[0]["linked_transaction"] is None
    next_tx = booking(db, dec, "d1", 31, description=label)
    booking(db, dec, "d2", 31, description=label + "B")
    assert plans(client, auth, dec)[0]["linked_transaction"]["id"] == next_tx.id
    january = client.post("/api/months", json={"year": 2027, "month": 1}, headers=auth)
    assert january.status_code == 201, january.text
    assert january.json()["charges"][0]["has_payment_rule"]
    assert january.json()["charges"][0]["linked_transaction"] is None
    # Second debit on the same mandate: leave the choice to the household.
    booking(db, dec, "d3", 32, description=label)
    assert plans(client, auth, dec)[0]["linked_transaction"] is None
    rows = client.get(f"/api/bank/months/{nov.id}/transactions", headers=auth).json()
    assert rows[0]["linked_expense_id"] == plan["id"]


def test_edit_link_scope_and_unlink(client, db, household):
    _, nov, dec, _, auth, _ = household
    first = booking(db, nov, "one", 10, description="Example service")
    second = booking(db, dec, "two", 10, description=first.description)
    booking(db, dec, "three", 10, account="right", description=first.description)
    booking(db, dec, "four", 20, description=first.description)
    res = add(client, auth, nov, first, linked_transaction_id=None)
    url = f"/api/charges/{res.json()['id']}"
    r = client.put(url, headers=auth, json={"scope": "following", "linked_transaction_id": first.id})
    assert r.json()["linked_transaction"]["id"] == first.id
    assert plans(client, auth, dec)[0]["linked_transaction"]["id"] == second.id
    r = client.put(url, headers=auth, json={"scope": "following", "linked_transaction_id": None})
    assert not r.json()["has_payment_rule"]
    assert plans(client, auth, dec)[0]["linked_transaction"] is None


@pytest.mark.parametrize("kind", ["income", "transfer", "currency", "foreign", "other_month", "one_off", "occupied"])
def test_invalid_payment_selection(client, db, household, kind):
    _, nov, dec, other, auth, _ = household
    month = {"foreign": other, "other_month": dec}.get(kind, nov)
    tx = booking(db, month, "a", -10 if kind == "income" else 10,
                 category="Virements internes" if kind == "transfer" else "Services")
    if kind == "currency":
        tx.source_currency = "USD"
        db.commit()
    if kind == "occupied":
        assert add(client, auth, nov, tx).status_code == 201
    result = add(client, auth, nov, tx, is_recurring=kind != "one_off")
    assert result.status_code == (409 if kind == "occupied" else 422), result.text
    db.rollback()
    assert db.query(models.Charge).filter_by(month_id=nov.id).count() == int(kind == "occupied")
