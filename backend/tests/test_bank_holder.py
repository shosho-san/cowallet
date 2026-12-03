from app import models
from .conftest import headers
from .test_lot1 import app_client, _couple


def test_bank_assignment_applies_to_existing_import_and_can_be_changed(app_client, db):
    token, _, group, month = _couple(app_client, db)
    auth = headers(token)
    db.add(models.BankTransaction(month_id=month.id, saltedge_id="tx", date="2026-10-19",
                                  description="Carte", amount=10, source_provider="N26",
                                  account_name="Compte", source_user_id=group.user1_id))
    db.commit()
    def tag():
        return app_client.get(f"/api/bank/months/{month.id}/transactions", headers=auth).json()[0]["user_tag"]

    assert tag() == "camille"
    def assign(uid):
        return app_client.put("/api/bank/owners", json={"provider": " n26 ", "user_id": uid}, headers=auth)

    assert assign(group.user2_id).status_code == 200
    assert tag() == "lou"
    assert app_client.get("/api/bank/owners", headers=auth).json()["banks"] == [
        {"provider": "n26", "user_id": group.user2_id}]
    assert assign(99999).status_code == 422
    assert tag() == "lou"
    assert assign(None).status_code == 200
    assert tag() == "camille"


def test_two_paypal_accounts_with_same_name_and_shared_lcl(app_client, db):
    token, _, group, month = _couple(app_client, db)
    auth = headers(token)
    for key in ("first", "second", None):
        db.add(models.BankTransaction(month_id=month.id, saltedge_id=key or "legacy",
            source_account_key=key, date="2026-10-19", description="Achat", amount=10,
            source_provider="PayPal", account_name="EUR", source_user_id=group.user1_id))
    db.add(models.BankTransaction(month_id=month.id, saltedge_id="joint", date="2026-10-19",
        description="Achat", amount=20, source_provider="LCL", account_name="Compte commun",
        source_user_id=group.user1_id))
    db.commit()
    for key, title, uid in [("first", "PayPal perso", group.user1_id), ("second", "PayPal famille", group.user2_id)]:
        response = app_client.put(f"/api/bank/account-profiles/{key}", headers=auth,
                                  json={"nickname": title, "profile": str(uid)})
        assert response.status_code == 200
    rows = app_client.get(f"/api/bank/months/{month.id}/transactions", headers=auth).json()
    assert {r["saltedge_id"]: (r["bank_display_name"], r["user_tag"], r["is_joint_account"]) for r in rows} == {
        "first": ("PayPal perso", "camille", False), "second": ("PayPal famille", "lou", False),
        "legacy": ("PayPal", "camille", False), "joint": ("LCL", None, True)}
    assert app_client.put("/api/bank/account-profiles/first", headers=auth,
                          json={"profile": "joint"}).status_code == 200
    row = next(r for r in app_client.get(f"/api/bank/months/{month.id}/transactions", headers=auth).json()
               if r["saltedge_id"] == "first")
    assert row["is_joint_account"] and row["user_tag"] is None
