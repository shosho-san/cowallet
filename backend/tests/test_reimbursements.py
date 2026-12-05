from uuid import uuid4

import pytest

from app import bank_sync, models, paypal_matching, transfer_matching
from app.auth import create_access_token
from app.routers import months, stats
from app.settlements import Ledger
from .conftest import headers


@pytest.fixture
def household(db):
    users = [models.User(id=i, username=f"user{i}", password_hash="unused") for i in (19, 34, 57)]
    db.add_all(users)
    group = models.Group(user1_id=19, user2_id=34, invite_code="ABCD")
    other = models.Group(user1_id=57, invite_code="EFGH")
    november = models.Month(group=group, label="Nov", year=2026, month=11)
    december = models.Month(group=group, label="Dec", year=2026, month=12)
    foreign = models.Month(group=other, label="Nov", year=2026, month=11)
    db.add_all([november, december, foreign])
    db.flush()
    for key, profile in [('left', '19'), ('right', '34'), ('joint', 'joint')]:
        db.add(models.BankAccountProfile(group_id=group.id, account_key=key, profile=profile))
    db.commit()
    return group, november, december, foreign, headers(create_access_token(users[0])), headers(create_access_token(users[2]))


def booking(db, month, key, amount, account='left', **fields):
    tx = models.BankTransaction(month=month, saltedge_id=key, amount=amount, account_name=account,
                                source_account_key=account, source_provider=account, source_currency="EUR",
                                date=f"2026-{month.month:02}-03", description=fields.pop('description', key), **fields)
    db.add(tx)
    db.commit()
    return tx


def payment(amount=10000, **fields):
    return dict(request_key=str(uuid4()), cents=amount, date="2026-11-03", currency="EUR", debtor=34, **fields)


def test_integrated_month_and_carry(client, db, household):
    g, nov, dec, foreign, auth, outsider = household
    db.query(models.BankAccountProfile).filter_by(group_id=g.id, account_key="left").one().nickname = "Compte courses"
    a = booking(db, nov, "A", 400, note="keep", category="Shopping")
    b = booking(db, nov, "B", 100, "right")
    booking(db, nov, "shared account", 20, "joint", expense_type="shared")
    booking(db, nov, "unknown", 800, "unknown", expense_type="shared", source_user_id=19)
    booking(db, nov, "VIR SEPA", 90, expense_type="shared")
    booking(db, nov, "personal", 90)
    db.add(models.Charge(month=nov, label="rent", category="house", amount=40, paid_by=19))
    db.commit()
    stats_before = stats.get_stats(2026, db, g)
    native = months.compute_totals(nov)
    assert native["user1_to_receive"] == 20
    spent = sum(t.amount for t in nov.bank_transactions if t.counts_as_spending)
    prefix = "/api/reimbursements"
    url = f"{prefix}/months/{nov.id}"
    batch = {"expense_type": "shared", "ids": [a.id, b.id]}
    assert client.patch(prefix+"/expenses", json=batch, headers=outsider).status_code == 404
    assert client.patch(prefix+"/expenses", json=batch).status_code in (401, 403)
    assert client.patch(prefix+"/expenses", json=batch, headers=auth).status_code == 200
    assert client.get(url, headers=outsider).status_code == 404
    result = client.get(url, headers=auth).json()
    first_purchase = next(p for p in result["purchases"] if p["id"] == a.id)
    assert (first_purchase["bank_display_name"], first_purchase["category"], first_purchase["payer"]) == ("Compte courses", "Shopping", 19)
    assert result["advances"] == [40000, 10000] and result["shares"] == [25000, 25000]
    assert result["balance"] == 15000
    assert client.patch(prefix+"/expenses", json=dict(batch, expense_share=101), headers=auth).status_code == 422
    assert client.patch(f"/api/bank/transactions/{a.id}", json={"expense_share": 60}, headers=auth).status_code == 200
    assert client.get(url, headers=auth).json()["balance"] == 11000
    client.patch(f"/api/bank/transactions/{a.id}", json={"expense_share": None}, headers=auth)
    assert a.id in [t['id'] for t in client.get('/api/search?q=commun+user19', headers=auth).json()['transactions']]
    item = dict(saltedge_id="A", date=a.date, amount=400, description="A", account_name="left")
    assert bank_sync.add_transactions(db, g, nov, [item])["skipped"] == 1
    assert (a.note, a.expense_type) == ("keep", "shared")
    p = payment()
    assert client.post(prefix+"/payments", json=dict(p, cents=-2), headers=auth).status_code == 422
    first = client.post(prefix+"/payments", json=p, headers=auth)
    assert first.status_code == 201
    assert client.post(prefix+"/payments", json=p, headers=auth).json() == first.json()
    next_month = client.get(f"{prefix}/months/{dec.id}", headers=auth).json()
    assert (next_month["opening"], next_month["balance"], next_month["purchases"]) == (5000, 5000, [])
    assert stats.get_stats(2026, db, g) == stats_before
    assert months.compute_totals(nov) == native
    assert sum(t.amount for t in nov.bank_transactions if t.counts_as_spending) == spent
    assert client.get(prefix+"/history", headers=outsider).json() == []
    db.delete(a)
    db.commit()
    assert client.get(url, headers=auth).json()["balance"] == -15000


def test_transfers_remain_explicit_and_unique(client, db, household):
    g, nov, _, _, auth, outsider = household
    booking(db, nov, "purchase", 400, expense_type="shared")
    def transfer(key, target):
        d = booking(db, nov, key, 100, "right", description="VIR")
        c = booking(db, nov, key+"-in", -100, target, description="VIR")
        transfer_matching.merge(db, d, c)
        db.commit()
        return d.id
    a, b, joint = transfer("t1", "left"), transfer("t2", "left"), transfer("t3", "joint")
    base = "/api/reimbursements"
    assert client.get(base+"/balance", headers=auth).json()["cents"] == 20000
    p = client.post(base+"/payments", json=payment(), headers=auth).json()["id"]
    url = base+f"/payments/{p}"
    assert {t["id"] for t in client.get(url+"/candidates", headers=auth).json()} == {a, b}
    assert client.put(url+"/association", json={"transaction_id": a}, headers=outsider).status_code == 404
    assert client.put(url+"/association", json={"transaction_id": joint}, headers=auth).status_code == 409
    assert client.put(url+"/association", json={"transaction_id": a}, headers=auth).status_code == 200
    assert client.post(base+"/payments", json=payment(transaction_id=a), headers=auth).status_code == 409
    assert client.get(base+"/balance", headers=auth).json()["cents"] == 10000
    assert client.put(url+"/association", json={"transaction_id": None}, headers=auth).status_code == 200
    assert client.delete(url, headers=auth).status_code == 200
    assert client.get(base+"/balance", headers=auth).json()["cents"] == 20000


def test_refund_profiles_and_paypal(db, client, household):
    g, nov, dec, _, auth, _ = household
    wallet = booking(db, nov, "wallet-id", 400, expense_type="shared")
    bank = booking(db, nov, "bank-id", 400)
    paypal_matching.merge(db, bank, wallet)
    db.commit()
    assert Ledger(db, g).as_of()["balance"] == 20000
    credit = booking(db, dec, "incoming", -100)
    url = f"/api/reimbursements/refunds/{credit.id}"
    assert client.put(url, json={"transaction_id": bank.id}, headers=auth).status_code == 409
    credit.is_refund = True
    db.commit()
    assert client.put(url, json={"transaction_id": bank.id}, headers=auth).status_code == 200
    report = Ledger(db, g).report(dec)
    assert (report["opening"], report["advances"], report["balance"]) == (20000, [-10000, 0], 15000)
    profile = db.query(models.BankAccountProfile).filter_by(group_id=g.id, account_key="left").one()
    profile.profile = "joint"
    db.commit()
    assert Ledger(db, g).as_of()["balance"] == 0
    assert bank.expense_type == "shared"


def test_personal_beneficiaries_and_shared_split(db, client, household):
    group, nov, dec, _, auth, _ = household
    a = booking(db, nov, "card", 15.20)
    url = f"/api/bank/transactions/{a.id}"
    report = f"/api/reimbursements/months/{nov.id}"

    def assign(row_url, **fields):
        assert client.patch(row_url, json=fields, headers=auth).status_code == 200
        return client.get(report, headers=auth).json()

    assert assign(url, expense_beneficiary_id=19)["balance"] == 0
    data = assign(url, expense_beneficiary_id=34)
    assert data["balance"] == 1520
    purchase = data["purchases"][0]
    assert (purchase["payer"], purchase["beneficiary"], purchase["claim"]) == (19, 34, 1520)
    assert client.get(f"/api/reimbursements/months/{dec.id}", headers=auth).json()["opening"] == 1520
    assert client.patch(url, json={"expense_beneficiary_id": 57}, headers=auth).status_code == 422
    assert assign(url, expense_type="shared")["balance"] == 760
    assert a.expense_beneficiary_id is None
    assert assign(url, expense_type=None)["balance"] == 0
    b = booking(db, nov, "other card", 15.20, "right")
    assert assign(f"/api/bank/transactions/{b.id}", expense_beneficiary_id=19)["balance"] == -1520

    joint = booking(db, nov, "joint card", 60, "joint")
    assert assign(f"/api/bank/transactions/{joint.id}", expense_beneficiary_id=34)["balance"] == -1520


def test_housing_paid_by_wire_can_be_assigned(client, db, household):
    _, month, _, _, auth, _ = household
    wire = booking(db, month, "wire", 177.60, description="VIREMENT VIR SEPA CHARGES")
    listing = f"/api/bank/months/{month.id}/transactions"
    edit = f"/api/bank/transactions/{wire.id}"
    report = f"/api/reimbursements/months/{month.id}"

    assert not client.get(listing, headers=auth).json()[0]["purchase"]
    assert client.patch(edit, json={"category": "Logement"}, headers=auth).status_code == 200
    row = client.get(listing, headers=auth).json()[0]
    assert row["purchase"] and row["eligible"] and row["payer_id"] == 19
    for fields, expected in [
        ({"expense_type": "shared"}, 8880),
        ({"expense_beneficiary_id": 19}, 0),
        ({"expense_beneficiary_id": 34}, 17760),
        ({"category": "Virements internes"}, 0),
    ]:
        assert client.patch(edit, json=fields, headers=auth).status_code == 200
        assert client.get(report, headers=auth).json()["balance"] == expected
    assert not client.get(listing, headers=auth).json()[0]["purchase"]


def test_joint_forecast_existing_month_targets_and_bank_evidence(client, db, household):
    group, nov, dec, foreign, auth, outsider = household
    def read(month):
        response = client.get(f"/api/bank/months/{month.id}/budget-vs-actual", headers=auth)
        assert response.status_code == 200, response.text
        return response.json()["joint_forecast"]

    initial = read(dec)
    assert (initial["planned"], initial["received"], initial["remaining"]) == (400000, 0, 400000)
    assert [m["id"] for m in initial["members"]] == [34, 19]
    url = f"/api/bank/months/{nov.id}/contributions"
    assert client.put(url + "/19", json={"cents": 180055}, headers=outsider).status_code == 404
    assert client.put(url + "/57", json={"cents": 100}, headers=auth).status_code == 404
    for invalid in (-1, 2000.25, True):
        assert client.put(url + "/19", json={"cents": invalid}, headers=auth).status_code == 422
    for _ in range(2):
        result = client.put(url + "/19", json={"cents": 180055}, headers=auth)
        assert result.status_code == 200, result.text
        assert result.json()["planned"] == 380055
    assert read(dec)["planned"] == 400000
    debit = booking(db, nov, "sent", 2000, account="left", description="VIR SEPA Compte commun",
                    category="Virements internes")
    assert read(nov)["members"][1]["debit_seen"]
    assert read(nov)["received"] == 0
    credit = booking(db, dec, "received", -2000, account="joint", description="VIR SEPA",
                     bank_details={"debtor.name": "user19"})
    budget = client.get(f"/api/bank/months/{dec.id}/budget-vs-actual", headers=auth).json()
    assert budget["joint_forecast"]["received"] == 200000
    assert budget["total_actual"] == 0
    transfer_matching.merge(db, debit, credit)
    db.commit()
    assert read(nov)["received"] == 0
    assert read(dec)["received"] == 200000
    assert read(dec)["members"][0]["received"] == 0
    booking(db, dec, "part", -500.55, account="joint", category="Virements internes",
            bank_details={"debtor.name": "user34"})
    booking(db, dec, "unidentified", -2000, account="joint", category="Virements internes")
    booking(db, dec, "groceries", 115.70, account="joint")
    booking(db, dec, "refund", -20, account="joint", is_refund=True)
    booking(db, dec, "own", 85, account="left")
    booking(db, dec, "savings", 2000, account="joint", category="Virements internes")
    booking(db, dec, "salary", -2700, account="joint", category="Salaire")
    final = read(dec)
    assert final["received"] == 250055
    assert final["unidentified"] == 200000
    assert final["spent"] == 9570 and final["remaining"] == 390430
    assert Ledger(db, group).as_of()["balance"] == 0


def test_assign_joint_credit_without_its_debit_then_reconcile(client, db, household):
    group, _, month, _, auth, outsider = household
    credit = booking(db, month, "incoming", -2000, account="joint", description="VIR SEPA incoming",
                     category="Virements internes", note="Keep this note")
    debit = booking(db, month, "other member", 2000, account="left", category="Virements internes")
    forecast_url = f"/api/bank/months/{month.id}/budget-vs-actual"
    listing = f"/api/bank/months/{month.id}/transactions"

    def forecast():
        response = client.get(forecast_url, headers=auth)
        assert response.status_code == 200, response.text
        return response.json()["joint_forecast"]

    def assign(row, uid, token=auth):
        return client.patch(f"/api/bank/transactions/{row.id}", headers=token, json={"contribution_user_id": uid})

    assert next(t for t in client.get(listing, headers=auth).json() if t["id"] == credit.id)["can_assign_contribution"]
    assert forecast()["unidentified"] == 200000
    assert assign(credit, 34, outsider).status_code == 404
    assert assign(credit, 57).status_code == 422
    assert assign(debit, 34).status_code == 422
    for _ in range(2):
        response = assign(credit, 34)
        assert response.status_code == 200, response.text
    result = forecast()
    assert [p["received"] for p in result["members"]] == [200000, 0]
    assert (result["planned"], result["received"], result["unidentified"], result["spent"]) == (400000, 200000, 0, 0)
    assert credit.note == "Keep this note"
    assert assign(credit, 19).status_code == 200
    assert [p["received"] for p in forecast()["members"]] == [0, 200000]
    assert assign(credit, None).status_code == 200
    assert forecast()["unidentified"] == 200000
    assert assign(credit, 34).status_code == 200
    transfer_matching.reconcile(db, group.id)
    assert not debit.transfer_id
    incompatible = client.post(f"/api/bank/transactions/{debit.id}/manual-link/{credit.id}?mode=transfer", headers=auth)
    assert incompatible.status_code == 409
    own = booking(db, month, "right sender", 2000, account="right", category="Virements internes")
    transfer_matching.reconcile(db, group.id)
    db.commit()
    assert own.transfer_id == "incoming" and not debit.transfer_id
    assert own.contribution_user_id == 34
    assert [p["received"] for p in forecast()["members"]] == [200000, 0]
    assert forecast()["unidentified"] == 0
    assert next(t for t in client.get(listing, headers=auth).json() if t["id"] == own.id)["can_assign_contribution"]
