from datetime import date

import pytest

from app import bank_sync, enablebanking, models, scheduler
from .conftest import headers
from .test_lot3 import _eb, _setup, client


@pytest.mark.parametrize("confirm_duplicate", [True, False])
def test_review_rotated_card_reference(client, db, monkeypatch, confirm_duplicate):
    token, _, (month,) = _setup(client, db)
    conn = db.query(models.BankConnection).one()
    conn.provider_name = "LCL"
    account = db.query(models.BankAccount).one()
    other_account = models.BankAccount(connection_id=conn.id, saltedge_account_id="acc-2", name="Autre compte")
    db.add(other_account)
    db.commit()

    statement = {"acc-1": [_eb("first", "CARTE\n1234567\nCB  CRV*CAFE DEMO 05/10/26\nCurve.com EUR 12,00\nCBLM DEMO", 12)]}
    monkeypatch.setattr(enablebanking, "get_transactions", lambda uid, *args: statement.get(uid, []))
    day = date(2026, 10, 20)
    bank_sync.auto_import(db, today=day)
    original = db.query(models.BankTransaction).one()
    original.category, original.note = "Restaurants", "Repas"
    db.commit()

    short = "CB CRV*CAFE DEMO 05/10/26"
    statement["acc-1"] = [_eb("second", short, 12), _eb("other-day", "CB CRV*CAFE DEMO 06/10/26", 12),
                          _eb("other-shop", "CB CRV*CAFE DEUX 05/10/26", 12)]
    statement["acc-2"] = [_eb("other-account", short, 12)]
    result = bank_sync.auto_import(db, today=day)[0]
    assert result["imported"] == 3
    assert [(r["kind"], r["id"], [o["id"] for o in r["options"]]) for r in result["review"]] == [
        ("card", "second", [original.id])]
    assert db.query(models.BankTransaction).filter_by(saltedge_id="second").first() is None

    notices = []
    monkeypatch.setattr(scheduler, "send_notification", lambda db, uid, **kw: notices.append((uid, kw["url"])))
    scheduler.notify_import_results(db, [result])
    assert (conn.user_id, f"/bank/import/{month.id}") in notices

    item = dict(saltedge_id="second", account_id=account.id, account_name=account.name, amount=12,
                currency="EUR", date="2026-10-12", description=short)
    def submit(**extra):
        return client.post("/api/bank/transactions/import", headers=headers(token), json={
            "connection_id": conn.id, "month_id": month.id, "transactions": [{**item, **extra}]})

    assert submit().json()["review"] == result["review"]
    assert submit(match_card_id=other_account.id + 1000).status_code == 409
    decision = original.id if confirm_duplicate else 0
    assert submit(match_card_id=decision).json()["imported"] == int(not confirm_duplicate)
    assert submit(match_card_id=decision).json()["imported"] == 0
    repeat = bank_sync.auto_import(db, today=day)[0]
    assert repeat["imported"] == 0 and not repeat.get("review")
    db.refresh(original)
    assert (original.category, original.note, original.amount) == ("Restaurants", "Repas", 12)
    assert [s.import_id for s in original.manual_sources] == (["second"] if confirm_duplicate else [])
    assert db.query(models.BankTransaction).count() == 4 + int(not confirm_duplicate)
