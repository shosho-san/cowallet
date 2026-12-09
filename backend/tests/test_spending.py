from uuid import uuid4

from app import models
from .conftest import headers
from .test_lot1 import _couple


def test_scoped_spending_uses_account_owner_and_signed_amounts(client, db):
    token, partner_token, group, month = _couple(client, db)
    for key, role in (("pay", str(group.user1_id)), ("bank", str(group.user2_id)), ("joint", "joint")):
        db.add(models.BankAccountProfile(group_id=group.id, account_key=key, profile=role))
    def row(key, label, amount, cat, **fields):
        tx = models.BankTransaction(month=month, saltedge_id=label, description=label, date="2026-10-05",
            source_account_key=key, source_user_id=group.user1_id, source_provider="Demo", amount=amount,
            category=cat, **fields)
        db.add(tx)
        db.flush()
        return tx
    purchase = row("pay", "Shop", 100, "Shopping")
    row("pay", "Instalment", 25, "Shopping", paypal_purchase_id=purchase.id)
    row("bank", "Refund", -15, "Santé")
    row("bank", "Donation", 40, "Dons et aides")
    row("bank", "Grant", -50, "Dons et aides")
    row("bank", "Salary", -2500, "Salaire")
    row("joint", "Rent", 700, "Logement")
    row("joint", "Transfer", 300, "Virements internes")
    row("missing", "Unknown", 13, None)
    row("bank", "FX", 20, "Shopping", source_currency="USD")
    db.commit()
    url = f"/api/months/{month.id}/spending"
    data = client.get(url, headers=headers(token)).json()
    assert client.get(url, headers=headers(partner_token)).json() == data
    rows = {r["description"]: r for r in data["rows"]}
    assert rows["Donation"]["payer_id"] == group.user2_id
    assert rows["Donation"]["spending_cents"] == 4000
    assert rows["Refund"]["spending_cents"] == -1500
    assert rows["Shop"]["payer_id"] == group.user1_id
    assert rows["Instalment"]["purchase_label"] == "Shop"
    assert rows["Rent"]["is_joint_account"] and rows["Rent"]["payer_id"] is None
    assert rows["Unknown"]["payer_id"] is None
    for label in ("Instalment", "Grant", "Salary", "Transfer", "FX"):
        assert rows[label]["spending_cents"] == 0
    assert sum(r["spending_cents"] for r in rows.values()) == 83800
    assert client.get("/api/months/999999/spending", headers=headers(token)).status_code == 404

    breakdown_url = f"/api/bank/months/{month.id}/budget-vs-actual"
    breakdown = client.get(breakdown_url, headers=headers(partner_token)).json()["category_spending"]
    assert [member["id"] for member in breakdown["members"]] == [group.user1_id, group.user2_id]
    first, second = str(group.user1_id), str(group.user2_id)
    amounts = {row["category"]: row["amounts"] for row in breakdown["rows"]}
    assert amounts == {
        "Shopping": {first: 10000}, "Santé": {second: -1500}, "Dons et aides": {second: 4000},
        "Logement": {"joint": 70000}, None: {"unassigned": 1300},
    }
    assert breakdown["totals"] == {first: 10000, second: 2500, "joint": 70000, "unassigned": 1300}


def test_reimbursable_expense_and_partial_receipts_across_months(client, db):
    token, _, group, october = _couple(client, db)
    auth = headers(token)
    november = models.Month(group_id=group.id, label="Novembre", year=2026, month=11, user1_share=50)
    db.add(november)
    def row(month, date, label, amount):
        tx = models.BankTransaction(month=month, saltedge_id=label, description=label, date=date,
                                    amount=amount, account_name="Compte joint")
        db.add(tx)
        db.flush()
        return tx
    purchase = row(october, "2026-10-30", "Train", 75)
    first = row(october, "2026-10-31", "First receipt", -20)
    last = row(november, "2026-11-02", "Remaining receipt", -55)
    db.commit()

    def pending(month):
        return client.get(f"/api/reimbursements/months/{month.id}", headers=auth).json()["outstanding"]
    def link(credit, target):
        return client.put(f"/api/reimbursements/refunds/{credit.id}", headers=auth, json={"transaction_id": target})
    def budgeting(month):
        return client.get(f"/api/bank/months/{month.id}/budget-vs-actual", headers=auth).json()

    assert client.patch(f"/api/bank/transactions/{purchase.id}", json={"is_professional": True}, headers=auth).status_code == 200
    assert pending(october)[0]["remaining"] == 7500
    assert link(first, purchase.id).status_code == 200
    assert pending(november)[0]["remaining"] == 5500
    assert link(last, purchase.id).status_code == 200
    assert pending(november) == []
    assert pending(october)[0]["remaining"] == 5500
    for month in (october, november):
        report = budgeting(month)
        assert report["total_actual"] == 0 and report["uncategorized_count"] == 0
        assert report["category_spending"]["totals"] == {}
        assert client.get(f"/api/months/{month.id}/spending", headers=auth).json()["rows"] == []
        rows = client.get(f"/api/bank/months/{month.id}/transactions", headers=auth).json()
        assert rows and all(tx["outside_budget"] for tx in rows)
    assert link(last, None).status_code == 200
    assert pending(november)[0]["remaining"] == 5500
    assert budgeting(november)["total_actual"] == -55


def test_company_case_details_manual_follow_up_and_history(client, db):
    token, _, group, month = _couple(client, db)
    auth = headers(token)
    tx = models.BankTransaction(month=month, saltedge_id="ticket", description="Train", amount=75,
                                date="2020-10-10", is_professional=True)
    db.add(tx)
    db.commit()
    url = f"/api/reimbursements/cases/{tx.id}"
    assert client.get(url, headers=auth).json()["history"] == []
    fields = dict(version=0, company="Acme", contact="Service comptable", reference="TR-42",
                  next_follow_up="2020-11-02", notes="Facture remise")
    case = client.patch(url, headers=auth, json=fields).json()
    assert case["version"] == 1 and case["remaining"] == 7500 and case["reference"] == "TR-42"
    assert client.patch(url, headers=auth, json=fields).status_code == 409
    report = client.get(f"/api/reimbursements/months/{month.id}", headers=auth).json()
    assert report["outstanding"][0]["next_follow_up"] == "2020-11-02"
    entry = dict(version=1, request_key=str(uuid4()), date_done="2020-11-02",
                 method="phone", note="Rappel au service comptable", next_follow_up="2020-11-09")
    for _ in range(2):
        result = client.post(url + "/follow-ups", headers=auth, json=entry).json()
        assert len(result["history"]) == 1 and result["version"] == 2
    assert result["history"][0]["actor"] == group.user1.get_display_name()
    assert result["next_follow_up"] == "2020-11-09"
    entry.update(version=2, request_key=str(uuid4()), next_follow_up=None)
    assert client.post(url + "/follow-ups", headers=auth, json=entry).json()["next_follow_up"] is None
    credit = models.BankTransaction(month=month, saltedge_id="receipt", description="Acme", amount=-75,
                                    date="2020-11-15", refund_for=tx.saltedge_id)
    db.add(credit)
    db.commit()
    case = client.get(url, headers=auth).json()
    assert case["remaining"] == 0 and len(case["history"]) == 2
    assert client.post(url + "/follow-ups", headers=auth, json={
        **entry, "version": 3, "request_key": str(uuid4()),
    }).status_code == 409


def test_matched_paypal_payee_is_shared_by_list_search_and_dashboard(client, db):
    token, _, _, month = _couple(client, db)
    bank = {"creditor.name": "PayPal Europe", "remittance_information": "PRLV SEPA PayPal Europe ICS.FR12ZZZ123456 .RUM.TEST"}
    def purchase(key, payee):
        return models.BankTransaction(month=month, saltedge_id=key, description=payee, date="2026-12-08",
                                      amount=26.96, source_provider="LCL", bank_details=bank, paypal_id="wallet-" + key,
                                      paypal_details={"creditor.name": payee}, paypal_date="2026-12-04")
    trip = purchase("trip", "Uber Payments BV")
    shop = purchase("shop", "Boutique exemple")
    older = purchase("legacy", "Librairie exemple")
    older.paypal_details = None
    db.add_all([trip, shop, older])
    db.commit()
    auth = headers(token)
    def rows():
        return {r["id"]: r for r in client.get(f"/api/bank/months/{month.id}/transactions", headers=auth).json()}
    listed = rows()
    assert listed[trip.id]["paypal_merchant"] == "Uber"
    assert listed[trip.id]["description"] == "Uber Payments BV"
    assert listed[trip.id]["bank_details"] == bank
    assert listed[older.id]["paypal_merchant"] == "Librairie exemple"
    search = client.get("/api/search", headers=auth, params={"q": "Uber"}).json()["transactions"]
    assert [(r["id"], r["paypal_merchant"]) for r in search] == [(trip.id, "Uber")]
    dashboard = client.get(f"/api/months/{month.id}/spending", headers=auth).json()["rows"]
    assert next(r for r in dashboard if r["id"] == trip.id)["paypal_merchant"] == "Uber"
    assert client.patch(f"/api/bank/transactions/{trip.id}", headers=auth, json={"merchant_alias": "Mes courses"}).status_code == 200
    updated = rows()
    assert updated[trip.id]["merchant_alias"] == "Mes courses"
    assert updated[shop.id]["merchant_alias"] is None
