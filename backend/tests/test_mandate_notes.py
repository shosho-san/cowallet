from types import SimpleNamespace

import pytest

from app.mandate_notes import identity


def sample(label="", **fields):
    data = dict(description=label, amount=12, is_card=False, transfer_id=None, bank_details=None, detail=None)
    return SimpleNamespace(**(data | fields))


def test_identity_requires_the_full_pair_on_a_debit():
    raw = "PRELVT SEPA RECU D/O CONFRERE\nPRLV SEPA EXEMPLE ICS.FR12ZZZ123456 .RUM.CONTRAT-17-0195 SDR1234"
    assert identity(sample(raw)) == ("FR12ZZZ123456", "CONTRAT-17-0195")
    assert identity(sample("PRLV SEPA EXEMPLE", bank_details={"remittance_information": raw})) == identity(sample(raw))
    assert identity(sample(raw, detail="RUM.OTHER")) is None
    assert identity(sample(raw, bank_details={"credit_debit_indicator": "CRDT"})) is None
    assert identity(sample(raw, is_card=True)) is None
    assert identity(sample(raw, transfer_id="linked")) is None
    assert identity(sample(raw, amount=-12)) is None


@pytest.mark.parametrize("label", [
    "VIREMENT SEPA EXEMPLE ICS.FR12ZZZ123456 .RUM.CONTRAT-17-0195",
    "PRLV SEPA EXEMPLE …0195",
    "PRLV SEPA EXEMPLE ICS.FR12ZZZ123456",
    "PRLV SEPA EXEMPLE RUM.CONTRAT-17-0195",
    "PRLV SEPA EXEMPLE ICS.FR12ZZZ123456 .RUM.…0195",
])
def test_unidentified_entries_cannot_assign_a_mandate_note(label):
    assert identity(sample(label)) is None


def test_household_mandate_note_follows_debits_and_preserves_payer(client, db):
    from app import models
    from app.auth import create_access_token
    from .conftest import headers

    members = [models.User(username=name, password_hash="unused") for name in ("left", "right", "outside")]
    db.add_all(members)
    db.flush()
    group = models.Group(user1_id=members[0].id, user2_id=members[1].id, invite_code="MNTEST")
    foreign = models.Group(user1_id=members[2].id, invite_code="MNOTHER")
    def month(household, n):
        return models.Month(group=household, label=str(n), year=2026, month=n)
    first, next_month, other = month(group, 1), month(group, 2), month(foreign, 1)
    db.add_all([first, next_month, other])
    db.flush()
    db.add(models.BankAccountProfile(group_id=group.id, account_key="checking", profile=str(members[0].id)))

    def book(period, key, ref, creditor="FR12ZZZ123456"):
        row = models.BankTransaction(month=period, saltedge_id=key, amount=25, account_name="Checking",
                                    source_account_key="checking", date=f"2026-{period.month:02}-02",
                                    description=f"PRLV SEPA SAMPLE ICS.{creditor} .RUM.{ref} SDR1234",
                                    category="Logement", expense_type="personal")
        db.add(row)
        db.flush()
        return row

    tx = book(first, "one", "AGREEMENT-A")
    sibling = book(first, "two", "AGREEMENT-B")
    outside = book(other, "three", "AGREEMENT-A")
    diff_creditor = book(next_month, "other-issuer", "AGREEMENT-A", "FR09ZZZ987654")
    tx.note = "Single payment"
    db.commit()
    owner, partner, third = [headers(create_access_token(u)) for u in members]
    def patch(row, auth, value):
        return client.patch(f"/api/bank/transactions/{row.id}", headers=auth, json={"mandate_note": value})
    def listing(period, auth):
        res = client.get(f"/api/bank/months/{period.id}/transactions", headers=auth)
        assert res.status_code == 200, res.text
        return {r["id"]: r for r in res.json()}

    assert patch(tx, third, "unauthorized").status_code == 404
    assert patch(tx, owner, "Policy A").status_code == 200
    assert patch(tx, owner, "Policy A").status_code == 200
    future = book(next_month, "future", "AGREEMENT-A")
    db.commit()
    first_rows = listing(first, partner)
    assert first_rows[tx.id]["mandate_note"] == "Policy A"
    assert first_rows[tx.id]["note"] == "Single payment"
    assert first_rows[tx.id]["payer_id"] == members[0].id
    assert first_rows[tx.id]["effective_type"] == "personal"
    from app.settlements import Ledger
    assert Ledger(db, group, all_rows=True).as_of()["balance"] == 0
    assert first_rows[sibling.id]["mandate_note"] is None
    feb = listing(next_month, partner)
    assert feb[future.id]["mandate_note"] == "Policy A"
    assert feb[diff_creditor.id]["mandate_note"] is None
    assert listing(other, third)[outside.id]["mandate_note"] is None
    results = client.get("/api/search", headers=partner, params={"q": "Policy A", "kind": "transactions"}).json()
    assert {r["id"] for r in results["transactions"]} == {tx.id, future.id}
    assert patch(future, partner, "Updated").status_code == 200
    assert listing(first, owner)[tx.id]["mandate_note"] == "Updated"
    assert patch(future, owner, None).status_code == 200
    assert listing(first, partner)[tx.id]["mandate_note"] is None
