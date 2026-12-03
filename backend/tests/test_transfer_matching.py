from types import SimpleNamespace

from app import bank_sync, models, transfer_matching
from app.routers import bank


def test_transfer_choice_and_reimport(db):
    group = models.Group(user1_id=1, invite_code="transfer-test")
    month = models.Month(group=group, year=2026, month=11, label="Novembre")
    db.add(month)
    db.commit()

    def ingest(key, account, debit):
        item = dict(saltedge_id=key, account_name=account, amount=42, date="2026-11-30",
                    description="VIR SEPA", is_debit=debit, currency="EUR")
        conn = SimpleNamespace(provider_name=account, user_id=1)
        return bank_sync.add_transactions(db, group, month, [item], conn)

    ingest("out", "LCL", True)
    ingest("in", "N26", False)
    ingest("other", "Livret", False)
    outgoing = db.query(models.BankTransaction).filter_by(saltedge_id="out").one()
    incoming = db.query(models.BankTransaction).filter_by(saltedge_id="in").one()
    assert len(transfer_matching.candidates(db, group.id)[outgoing]) == 2
    bank.match_transfer(outgoing.id, incoming.id, db, group)
    assert outgoing.amount == 0
    assert outgoing.transfer["amount"] == 42
    assert outgoing.category == "Virements internes"
    assert ingest("in", "N26", False)["skipped"] == 1
    assert ingest("out", "LCL", True)["skipped"] == 1
    assert db.query(models.BankTransaction).count() == 2


def test_categorizing_existing_standing_order_reconciles_both_sides(db):
    group = models.Group(user1_id=1, invite_code="existing-transfer")
    month = models.Month(group=group, year=2026, month=12, label="Décembre")
    db.add(month)
    db.flush()
    def booked(key, amount, account, description, category):
        return models.BankTransaction(month=month, saltedge_id=key, amount=amount,
                                      date="2026-12-01", account_name=account, description=description,
                                      category=category, bank_details={"transaction_amount.currency": "EUR"})
    outgoing = booked("out", 2000, "Compte perso", "VIR.PERMANENT Compte commun", "Virements internes")
    incoming = booked("in", -2000, "Compte commun", "VIR.PERMANENT Titulaire", None)
    db.add_all([outgoing, incoming])
    db.commit()
    bank.categorize_transaction(incoming.id, bank.CategorizeRequest(category="Virements internes"), db, group)
    assert db.query(models.BankTransaction).one().transfer_id == "in"
    assert outgoing.amount == 0
    assert outgoing.transfer["amount"] == 2000


def test_select_all_recognizes_enriched_credit_and_keeps_other_payer(db):
    group = models.Group(user1_id=1, invite_code="credit-reimport")
    month = models.Month(group=group, year=2026, month=12, label="Décembre")
    db.add(month)
    db.flush()
    saved = models.BankTransaction(month=month, saltedge_id="debit", account_name="Personnel",
        date="2026-12-01", amount=0, description="VIR PERMANENT", source_provider="LCL",
        source_user_id=1, source_currency="EUR", transfer_id="old-credit",
        transfer={"amount": 2000, "account": "Commun", "date": "2026-12-01",
                  "description": "VIR.PERMANENT TITULAIRE"})
    db.add(saved)
    db.commit()
    conn = SimpleNamespace(provider_name="LCL", user_id=1)
    credit = dict(saltedge_id="new-credit", account_name="Commun", date="2026-12-01",
                  amount=2000, currency="EUR", is_debit=False, description="VIREMENT PERMANENT CREDITE")
    other = dict(credit, saltedge_id="other", date="2026-12-02", description="AUTRE EMETTEUR")
    result = bank_sync.add_transactions(db, group, month, [credit, other], conn)
    assert result["imported"] == 1
    assert result["review"][0]["options"][0]["id"] == saved.id
    credit["bank_details"] = {"remittance_information": "VIR.PERMANENT TITULAIRE"}
    result = bank_sync.add_transactions(db, group, month, [credit, other], conn)
    assert "review" not in result and result["skipped"] == 2
    assert saved.transfer_id == "old-credit" and saved.transfer["credit_aliases"][0]["id"] == "new-credit"
    assert bank_sync.add_transactions(db, group, month, [credit], conn)["skipped"] == 1
    assert db.query(models.BankTransaction).count() == 2

    another = dict(credit, saltedge_id="same-day-other")
    assert bank_sync.add_transactions(db, group, month, [another], conn)["review"]
    another["match_transfer_id"] = 0
    assert bank_sync.add_transactions(db, group, month, [another], conn)["imported"] == 1
