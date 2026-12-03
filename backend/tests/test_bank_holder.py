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


def test_joint_account_takes_precedence_over_lcl_owner(app_client, db):
    token, _, group, month = _couple(app_client, db)
    auth = headers(token)
    for account in ("Compte perso", "Compte commun"):
        db.add(models.BankTransaction(month_id=month.id, saltedge_id=account,
                                      date="2026-10-19", description="Virement vers compte commun",
                                      amount=50, source_provider="LCL", account_name=account,
                                      source_user_id=group.user1_id))
    db.commit()
    assert app_client.put("/api/bank/owners", json={"provider": "LCL", "user_id": group.user1_id},
                          headers=auth).status_code == 200
    rows = app_client.get(f"/api/bank/months/{month.id}/transactions", headers=auth).json()
    assert {r["account_name"]: (r["is_joint_account"], r["user_tag"]) for r in rows} == {
        "Compte perso": (False, "camille"), "Compte commun": (True, None)}
