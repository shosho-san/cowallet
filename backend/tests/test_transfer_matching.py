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
