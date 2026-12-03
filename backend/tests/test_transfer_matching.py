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
