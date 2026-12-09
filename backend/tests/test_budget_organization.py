from app import models
from app.bank_categories import FRENCH_CATALOG, category_group, default_budget_detail
from .test_lot3 import _setup, _tx
from .conftest import headers


def test_catalog_and_mortgage():
    groups = [category_group(name) for name, *_ in FRENCH_CATALOG]
    assert (groups.count("expense"), groups.count("income"), groups.count("transfer")) == (9, 3, 1)
    assert default_budget_detail("Logement", "PRÊT IMMOBILIER ECH 01/11/26") == "Crédit immobilier"


def test_housing_charge_can_be_selected_and_saved(client, db):
    token, group, (month,) = _setup(client, db)
    auth = headers(token)
    db.add(models.Category(group_id=group.id, name="Logement"))
    db.commit()
    tx = _tx(db, month, "housing-charge", "Prélèvement", category="Logement")

    categories = client.get("/api/categories", headers=auth).json()
    housing = next(category for category in categories if category["name"] == "Logement")
    assert "Charge" in housing["subcategories"]
    response = client.patch(f"/api/bank/transactions/{tx.id}", json={"budget_detail": "Charge"}, headers=auth)
    assert response.status_code == 200
    db.refresh(tx)
    assert tx.budget_detail == "Charge"


def test_month_separates_income_transfers_and_refunds(client, db):
    token, _, (month,) = _setup(client, db)
    auth = headers(token)
    _tx(db, month, "expense", "Assurance", amount=100, category="Logement")
    refund = _tx(db, month, "refund", "Versement", amount=-30, category="Logement")
    _tx(db, month, "salary", "Salaire", amount=-1000, category="Salaire")
    transfer = _tx(db, month, "savings", "Virement", amount=400, category="Virements internes")
    def patch(tx, **fields):
        return client.patch(f"/api/bank/transactions/{tx.id}", json=fields, headers=auth)
    assert patch(refund, is_professional=True).status_code == 422
    assert patch(refund, is_refund=True, budget_detail="Assurance habitation").status_code == 200
    assert patch(transfer, budget_detail="Mise en épargne", counterpart_account="Livret").status_code == 200
    assert patch(transfer, is_refund=True).status_code == 400
    result = client.get(f"/api/bank/months/{month.id}/budget-vs-actual", headers=auth).json()
    assert result["total_actual"] == 70
    assert result["income"] == 1000
    db.expire_all()
    assert refund.is_refund and not refund.is_professional
    assert transfer.counterpart_account == "Livret" and transfer.amount == 400
