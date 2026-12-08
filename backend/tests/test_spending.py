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
