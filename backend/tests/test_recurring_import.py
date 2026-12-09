from app import models
from app.auth import create_access_token
from .conftest import headers


def test_private_import_and_merchant_rename(client, db):
    def household(name):
        user = models.User(username=name, password_hash="unused")
        db.add(user)
        db.flush()
        group = models.Group(user1_id=user.id, invite_code=name)
        month = models.Month(group=group, label="January", year=2026, month=1)
        db.add(month)
        db.commit()
        return month, headers(create_access_token(user))

    def book(month, key, label, amount=23):
        tx = models.BankTransaction(month=month, saltedge_id=key, description=label, date="2026-01-03",
                                    category="Logement", amount=amount)
        db.add(tx)
        db.commit()
        return tx

    month, auth = household("alpha")
    other, outside = household("beta")
    lender = "PRLV SEPA SAMPLE LENDER ICS.FR12ZZZ123456 .RUM."
    first = book(month, "a", lender + "CM-1234")
    second = book(month, "b", lender + "OTHER-1234")
    card = book(month, "card", "CARTE 92831 CB SHOP WEST 01/01/26 CBLM CARD HOLDER")
    similar = book(month, "similar", "CB SHOP EAST 02/01/26")
    book(month, "dues", "VIREMENT PERMANENT\nVIR RESIDENCE DEMO janvier")
    foreign = book(other, "external", card.description)

    def upload(rules):
        resp = client.post("/api/bank/recurring-rules/import", headers=auth, json={"rules": rules})
        assert resp.status_code == 200, resp.text
        return resp.json()

    rules = [
        dict(kind="mandate", match="SAMPLE LENDER", ending="1234", text="Ambiguous"),
        dict(kind="mandate", match="SAMPLE LENDER", ending="CM-1234", text="Insurance"),
        dict(kind="reference", match="RESIDENCE DEMO", text="Building dues"),
        dict(kind="merchant", match="SHOP WEST", text="West Market"),
        dict(kind="merchant", match="SHOP SOUTH", text="Missing"),
    ]
    assert upload(rules) == ["ambiguous", "applied", "applied", "applied", "missing"]
    assert upload(rules) == ["ambiguous", "unchanged", "unchanged", "unchanged", "missing"]
    assert upload([{**rules[3], "text": "Other title"}]) == ["conflict"]
    next_card = book(month, "new-card", "CB SHOP WEST 12/01/26")
    bare_card = book(month, "bare-card", "Shop West")
    dues = book(month, "new-dues", "RESIDENCE DEMO février")
    credit = book(month, "credit", dues.description, amount=-12)
    debit = book(month, "next-debit", first.description, amount=35)
    def rows(m=month, token=auth):
        res = client.get(f"/api/bank/months/{m.id}/transactions", headers=token)
        assert res.status_code == 200, res.text
        return {r["id"]: r for r in res.json()}

    result = rows()
    assert result[next_card.id]["merchant_alias"] == "West Market"
    assert result[bare_card.id]["merchant_alias"] == "West Market"
    assert result[similar.id]["merchant_alias"] is None
    assert result[dues.id]["mandate_note"] == "Building dues"
    assert result[credit.id]["mandate_note"] is None
    assert result[debit.id]["mandate_note"] == "Insurance"
    assert result[second.id]["mandate_note"] is None
    assert rows(other, outside)[foreign.id]["merchant_alias"] is None
    def patch(alias):
        resp = client.patch(f"/api/bank/transactions/{next_card.id}", headers=auth, json={"merchant_alias": alias})
        assert resp.status_code == 200, resp.text

    patch("My shop")
    search = client.get("/api/search", headers=auth, params={"q": "My shop"}).json()["transactions"]
    assert {r["id"] for r in search} == {next_card.id, card.id, bare_card.id}
    assert rows()[card.id]["description"] == card.description
    patch(None)
    assert rows()[card.id]["merchant_alias"] is None
    response = client.patch(f"/api/bank/transactions/{first.id}", headers=auth, json={"merchant_alias": "My insurer"})
    assert response.status_code == 200
    updated = rows()
    assert updated[second.id]["merchant_alias"] == "My insurer"
    assert updated[second.id]["mandate_note"] is None


def test_second_member_can_name_one_unidentified_transaction(client, db):
    first, second, outsider = [models.User(username=name, password_hash="unused")
                               for name in ("first", "second", "outsider")]
    db.add_all([first, second, outsider])
    db.flush()
    group = models.Group(user1_id=first.id, user2_id=second.id, invite_code="inside")
    other = models.Group(user1_id=outsider.id, invite_code="outside")
    month = models.Month(group=group, label="January", year=2026, month=1)
    original = "VIREMENT PERMANENT"
    rows = [models.BankTransaction(month=month, saltedge_id=key, description=original,
                                   date="2026-01-03", amount=40) for key in ("first-transfer", "next-transfer")]
    db.add_all([other, *rows])
    db.commit()
    url = f"/api/bank/transactions/{rows[0].id}"
    label = "Versement de janvier"

    def rename(user, value):
        return client.patch(url, headers=headers(create_access_token(user)), json={"transaction_label": value})

    assert rename(outsider, label).status_code == 404
    assert rename(second, '  ' + label + '  ').status_code == 200
    auth = headers(create_access_token(first))
    report = client.get(f"/api/bank/months/{month.id}/transactions", headers=auth)
    assert report.status_code == 200, report.text
    listed = {row["id"]: row for row in report.json()}
    assert listed[rows[0].id]["can_rename_merchant"] is False
    assert listed[rows[0].id]["transaction_label"] == label
    assert listed[rows[0].id]["description"] == original
    assert listed[rows[1].id]["transaction_label"] is None
    results = client.get("/api/search", headers=auth, params={"q": label}).json()["transactions"]
    assert [(r["id"], r["transaction_label"]) for r in results] == [(rows[0].id, label)]
    assert rename(second, None).status_code == 200
    db.refresh(rows[0])
    assert rows[0].transaction_label is None
    assert rows[0].description == original
