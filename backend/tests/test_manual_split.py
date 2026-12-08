from app import models
from .test_reimbursements import booking, household  # noqa: F401


def test_preview_is_read_only_and_edit_applies_to_one_purchase(client, db, household):
    group, nov, dec, _, auth, outsider = household
    booking(db, nov, "previous advance", 120, expense_type="shared")
    purchase = booking(db, dec, "recurring charge DEC", 300, "right")
    later = booking(db, dec, "other booking", 300, "right")
    url = f"/api/reimbursements/expenses/{purchase.id}"
    monthly = f"/api/reimbursements/months/{dec.id}"
    preview = lambda pct: client.get(url + f"/split-preview?percent={pct}", headers=auth)
    assert client.get(url + "/split-preview?percent=33", headers=outsider).status_code == 404
    assert preview(101).status_code == 422
    assert preview(33).json() == {"balance": -3900, "claim": 9900}
    assert preview(0).json()["claim"] == 0 and preview(100).json()["claim"] == 30000
    assert client.get(monthly, headers=auth).json()["balance"] == 6000
    body = {"percent": 33, "expected_balance": -3900}
    assert client.put(url + "/split", json=dict(body, expected_balance=0), headers=auth).status_code == 409
    assert purchase.expense_type is None
    for _ in range(2):
        assert client.put(url + "/split", json=body, headers=auth).status_code == 200
        report = client.get(monthly, headers=auth).json()
        assert report["balance"] == -3900
        assert report["claims_by_payer"][str(group.user2_id)] == 9900
    assert later.expense_type is None and later.expense_share is None
    assert db.query(models.SettlementEvent).filter_by(group_id=group.id, action="expense").count() == 1
    assert preview(25).json() == {"balance": -1500, "claim": 7500}
    joint = booking(db, dec, "joint charge", 10, "joint")
    assert client.get(f"/api/reimbursements/expenses/{joint.id}/split-preview?percent=25", headers=auth).status_code == 422
