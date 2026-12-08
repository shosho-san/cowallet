from app import models, paypal_matching
from .test_reimbursements import household  # noqa: F401


def book(db, month, key, amount, code, day="08", account="left", **kw):
    row = models.BankTransaction(month=month, saltedge_id=key, source_provider="PayPal",
                                 source_account_key=account, source_user_id=19, source_currency="EUR",
                                 description=key, amount=amount, date=f"{month.year}-{month.month:02}-{day}",
                                 bank_details={"bank_transaction_code.code": "PAYMENT",
                                               "bank_transaction_code.sub_code": code}, **kw)
    db.add(row)
    db.commit()
    return row


def test_four_payments_across_months_and_bank_merge(client, db, household):
    group, _, dec, _, auth, outsider = household
    buy = book(db, dec, "merchant", 381.99, "PAYMENT", category="Shopping", expense_type="shared")
    loan = book(db, dec, "part1", 95.50, "LOAN", category="Shopping")
    other = book(db, dec, "another wallet", 381.99, "PAYMENT", account="right")
    rows = lambda m: client.get(f"/api/bank/months/{m.id}/transactions", headers=auth).json()
    actual = lambda m: client.get(f"/api/bank/months/{m.id}/budget-vs-actual", headers=auth).json()["total_actual"]
    def link(row, parent, headers=auth):
        return client.put(f"/api/bank/transactions/{row.id}/paypal-plan",
                          headers=headers, json={"purchase_id": parent.id if parent else None})
    def info(row):
        return next(r["paypal_plan"] for r in rows(row.month) if r["id"] == row.id)
    assert [r["id"] for r in info(loan)["choices"]] == [buy.id]
    assert link(loan, buy, outsider).status_code == 404
    assert link(loan, other).status_code == 409
    assert link(loan, buy).status_code == 200
    assert link(loan, buy).status_code == 200
    assert info(buy)["remaining"] == 28649
    assert [p["amount"] for p in info(buy)["upcoming"]] == [9550, 9550, 9549]
    assert actual(dec) == 763.98  # the separate wallet purchase is still spending
    duplicate = book(db, dec, "second LOAN same day", 95.50, "LOAN")
    assert link(duplicate, buy).status_code == 409
    db.delete(duplicate)
    db.commit()

    bank = models.BankTransaction(month=dec, saltedge_id="bank-first", description="PAYPAL EUROPE",
                                  amount=95.50, date="2026-12-10", source_provider="LCL",
                                  source_user_id=19, source_currency="EUR", source_account_key="left")
    db.add(bank)
    db.commit()
    paypal_matching.reconcile(db, group.id)
    db.commit()
    assert info(buy)["parts"][0]["bank"] == "LCL"
    assert actual(dec) == 763.98
    report = client.get(f"/api/reimbursements/months/{dec.id}", headers=auth).json()
    assert report["balance"] == 4775

    for number, amount in [(1, 95.50), (2, 95.50), (3, 95.49)]:
        month = models.Month(group=group, label=str(number), year=2027, month=number)
        db.add(month)
        db.commit()
        part = book(db, month, f"next{number}", amount, "LOAN")
        assert [x["id"] for x in info(part)["choices"]] == [buy.id]
        assert link(part, buy).status_code == 200
        assert actual(month) == 0
    assert info(buy)["remaining"] == 0 and len(info(buy)["parts"]) == 4
    assert link(part, None).status_code == 200
    assert info(buy)["remaining"] == 9549
    assert actual(month) == 95.49


def test_ambiguous_choice_and_deleted_purchase(client, db, household):
    _, _, dec, _, auth, _ = household
    purchases = [book(db, dec, label, 200, "PAYMENT") for label in ("one", "two")]
    loan = book(db, dec, "loan", 50, "LOAN")
    def put(parent):
        return client.put(f"/api/bank/transactions/{loan.id}/paypal-plan",
                          headers=auth, json={"purchase_id": parent.id})
    rows = client.get(f"/api/bank/months/{dec.id}/transactions", headers=auth).json()
    plan = next(r["paypal_plan"] for r in rows if r["id"] == loan.id)
    assert {p["id"] for p in plan["choices"]} == {p.id for p in purchases}
    assert loan.counts_as_spending
    assert put(purchases[0]).status_code == 200
    assert put(purchases[1]).status_code == 409
    db.delete(purchases[0])
    db.commit()
    assert loan.paypal_purchase_id is None and loan.counts_as_spending
