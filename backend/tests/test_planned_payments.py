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


def test_axa_statement_only_mandate_and_future_import(client, db, household):
    from app import bank_sync
    from types import SimpleNamespace
    group, nov, dec, _, auth, _ = household
    title = "PRLV ECOLE DEMO CENTRE SCOLARITE"
    first = booking(db, nov, "axa-nov", 120, description=f"{title} NOV 2026 MANDAT-00017-002 05-11-26")
    first.source_provider = "AXA Banque"
    db.commit()
    txs = lambda m: client.get(f"/api/bank/months/{m.id}/transactions", headers=auth).json()
    assert txs(nov)[0]["axa_label_mandate"] == ["ECOLE DEMO CENTRE", "00017-002"]
    assert add(client, auth, nov, first).json()["has_payment_rule"]
    next_tx = booking(db, dec, "axa-dec", 140, description=f"{title} DEC 2026 MANDAT-00017-002 07-12-26")
    different = booking(db, dec, "axa-other", 140, account="right", description=next_tx.description)
    for tx in (next_tx, different):
        tx.source_provider = first.source_provider
    db.commit()
    assert plans(client, auth, dec)[0]["linked_transaction"]["id"] == next_tx.id
    # Reimport fills the existing row and preserves both the rule and user edits.
    assert bank_sync.supports_bank_details(first.source_provider)
    conn = SimpleNamespace(provider_name=first.source_provider, user_id=group.user1_id)
    next_tx.source_user_id = group.user1_id
    next_tx.note = "user note"
    db.commit()
    data = dict(saltedge_id=next_tx.saltedge_id, amount=140, description=next_tx.description,
                account_name="left", date=next_tx.date,
                bank_details={"creditor.name": "Ecole Demo", "creditor_account.iban": "FR0000001234"})
    result = bank_sync.add_transactions(db, group, dec, [data], connection=conn)
    assert result["skipped"] == 1 and result["imported"] == 0
    assert next_tx.bank_details == {"creditor.name": "Ecole Demo", "creditor_account.iban": "•••• 1234"}
    assert next_tx.note == "user note"
    conflict = booking(db, dec, "duplicate", 141, description=next_tx.description)
    conflict.source_provider = first.source_provider
    db.commit()
    assert plans(client, auth, dec)[0]["linked_transaction"] is None


def test_legacy_confirmed_axa_debit_carries_rule_into_new_month(client, db, household):
    _, _, dec, _, auth, _ = household
    debit = booking(db, dec, "old", 150, description="PRLV ECOLE DEMO SCOLARITE DEC MANDAT-099-02")
    debit.source_provider = "AXA Banque"
    db.commit()
    plan = add(client, auth, dec, debit).json()
    charge = db.get(models.Charge, plan["id"])
    charge.payment_rule = None
    db.commit()
    new = client.post("/api/months", headers=auth, json={"year": 2027, "month": 1})
    assert new.status_code == 201
    assert new.json()["charges"][0]["has_payment_rule"]
