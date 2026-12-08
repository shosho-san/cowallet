from app import models, paypal_matching, transfer_matching
from .conftest import create_group, headers, register


def setup_month(client, db):
    token = register(client, "alice")
    auth = headers(token)
    group = create_group(client, token)
    month = models.Month(group_id=group["id"], year=2026, month=12, label="Décembre")
    db.add(month)
    db.commit()
    return auth, month


def booked(db, month, uid, account, provider, label, amount):
    row = models.BankTransaction(month=month, saltedge_id=uid, account_name=account,
                                 source_account_key=account, source_provider=provider,
                                 source_currency="EUR", source_user_id=month.group.user1_id,
                                 description=label, amount=amount, date="2026-12-08")
    db.add(row)
    db.flush()
    return row


def test_wallet_link_applies_to_existing_and_future_bookings(client, db):
    auth, month = setup_month(client, db)
    bank = booked(db, month, "debit", "personal", "LCL", "PRLV SEPA PAYPAL EUROPE", 42)
    other = booked(db, month, "other-debit", "joint", "LCL", "PRLV SEPA PAYPAL EUROPE", 42)
    booked(db, month, "wallet-id", "wallet", "PayPal", "Shop", 42)
    db.commit()
    url = "/api/bank/account-links/wallet/personal"
    for _ in range(2):
        assert client.put(url, headers=auth).status_code == 200
    assert bank.paypal_id == "wallet-id" and other.paypal_id is None
    profiles = client.get("/api/bank/account-profiles", headers=auth).json()
    assert profiles["links"] == [dict(first="personal", second="wallet")]
    future = booked(db, month, "second", "personal", "LCL", "PAYPAL EUROPE", 42)
    booked(db, month, "next", "wallet", "PayPal", "Another shop", 42)
    paypal_matching.reconcile(db, month.group_id)
    db.commit()
    assert future.paypal_id == "next" and other.paypal_id is None
    assert client.delete(url, headers=auth).status_code == 200
    assert client.get("/api/bank/account-profiles", headers=auth).json()["links"] == []


def test_bank_links_preserve_ambiguity_and_reject_unknown_accounts(client, db):
    auth, month = setup_month(client, db)
    debit = booked(db, month, "out", "a", "Bank", "VIR SEPA", 20)
    booked(db, month, "in", "b", "Bank", "VIR SEPA", -20)
    other = booked(db, month, "also-in", "b", "Bank", "VIR SEPA", -20)
    db.commit()
    for a, b, status in [("a", "a", 422), ("a", "unknown", 404), ("b", "a", 200)]:
        assert client.put(f"/api/bank/account-links/{a}/{b}", headers=auth).status_code == status
    assert debit.transfer_id is None
    other.source_currency = "USD"
    db.flush()
    transfer_matching.reconcile(db, month.group_id)
    db.commit()
    assert debit.transfer_id == "in" and db.get(models.BankTransaction, other.id)


def test_rule_respects_conflicting_transfer_references_and_household_scope(client, db):
    auth, month = setup_month(client, db)
    out = booked(db, month, "debit", "a", "Bank", "VIR SEPA", 20)
    incoming = booked(db, month, "credit", "b", "Bank", "VIR SEPA", -20)
    out.bank_details = {"end_to_end_id": "different123"}
    incoming.bank_details = {"end_to_end_id": "reference123"}
    db.commit()
    assert client.put("/api/bank/account-links/a/b", headers=auth).status_code == 200
    assert out.transfer_id is None
    other_token = register(client, "other")
    create_group(client, other_token)
    other_auth = headers(other_token)
    assert client.get("/api/bank/account-profiles", headers=other_auth).json()["links"] == []
    assert client.put("/api/bank/account-links/a/b", headers=other_auth).status_code == 404
    assert client.delete("/api/bank/account-links/a/b", headers=other_auth).status_code == 200
    assert len(client.get("/api/bank/account-profiles", headers=auth).json()["links"]) == 1
