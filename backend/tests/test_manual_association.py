from app import models
from .conftest import headers
from .test_lot3 import _setup, _tx, client


def test_manual_association_across_months_and_reimport(client, db):
    token, _, (nov, dec) = _setup(client, db, months=((2026, 11, "Novembre"), (2026, 12, "Décembre")))
    auth = headers(token)
    a = _tx(db, nov, "a", "Boutique", date="2026-11-29", category="Shopping")
    b = _tx(db, dec, "b", "Autre libellé", date="2026-12-01")
    other = _tx(db, dec, "c", "Même achat possible", date="2026-12-06")
    other.source_currency = "USD"
    a.source_currency = "EUR"
    _tx(db, dec, "d", "Trop tard", date="2026-12-07")
    b_id = b.id
    db.commit()
    url = f"/api/bank/transactions/{a.id}"
    assert [r["id"] for r in client.get(url + "/manual-candidates", headers=auth).json()] == [b_id]
    assert client.post(url + f"/manual-link/{b_id}?mode=transfer", headers=auth).status_code == 409
    assert client.post(url + f"/manual-link/{b_id}?mode=duplicate", headers=auth).status_code == 200
    assert client.post(url + f"/manual-link/{b_id}?mode=duplicate", headers=auth).status_code == 409
    assert db.get(models.BankTransaction, b_id) is None
    assert a.amount == 10 and a.manual_sources[0].original["description"] == "Autre libellé"
    from app.bank_sync import add_transactions
    result = add_transactions(db, nov.group, dec, [{"saltedge_id": "b"}])
    assert result["skipped"] == 1 and result["imported"] == 0


def test_manual_credit_and_debit_require_transfer_confirmation(client, db):
    token, _, (month,) = _setup(client, db)
    debit = _tx(db, month, "debit", "Libellé court", amount=40)
    credit = _tx(db, month, "credit", "Versement", amount=-40)
    url = f"/api/bank/transactions/{credit.id}/manual-link/{debit.id}"
    assert client.post(url + "?mode=duplicate", headers=headers(token)).status_code == 409
    assert client.post(url + "?mode=transfer", headers=headers(token)).status_code == 200
    db.refresh(debit)
    assert debit.amount == 0 and debit.transfer["amount"] == 40
