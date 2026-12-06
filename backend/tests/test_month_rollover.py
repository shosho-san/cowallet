from datetime import date

import pytest
from sqlalchemy.orm import sessionmaker

from app import joint_forecast, models, scheduler
from .test_reimbursements import household  # noqa: F401


@pytest.fixture
def scheduled_db(db, monkeypatch):
    monkeypatch.setattr(scheduler, "SessionLocal", sessionmaker(bind=db.get_bind()))


def test_new_year_opens_once_and_preserves_a_prepared_sheet(db, household, scheduled_db, monkeypatch):
    group, _, december, other, *_ = household
    group.default_share = 60
    december.user1_transferred = True
    prepared = models.Month(group=other.group, label="January plan", year=2027, month=1, user1_share=25)
    db.add_all([
        models.Charge(month=prepared, label="Custom", amount=8, category="Home"),
        models.Charge(month=december, label="Internet", amount=25, category="Services", is_recurring=True,
                      actual_amount=24, paid_by=group.user1_id, payment_ref="old", payment_rule="rule"),
        models.Charge(month=december, label="Desk", amount=33.34, installment_amount=33.33,
                      category="Home", installments_total=3, installments_left=3),
        models.Charge(month=december, label="Once", amount=20, category="Home"),
    ])
    db.commit()
    monkeypatch.setattr(scheduler, "_auto_import_enabled", lambda: False)
    scheduler.import_bank_transactions(date(2027, 1, 1))
    db.expire_all()
    jan = db.query(models.Month).filter_by(group_id=group.id, year=2027, month=1).one()
    assert jan.user1_share == 60 and not jan.user1_transferred
    assert jan.bank_transactions == []
    planned, _ = joint_forecast.forecast(db, group, jan, [])
    assert [(m["planned"], m["received"]) for m in planned["members"]] == [(200_000, 0), (200_000, 0)]
    charges = {c.label: c for c in jan.charges}
    assert set(charges) == {"Internet", "Desk"}
    recurring = charges["Internet"]
    assert (recurring.amount, recurring.payment_rule, recurring.is_recurring) == (25, "rule", True)
    assert (recurring.actual_amount, recurring.paid_by, recurring.payment_ref) == (None, None, None)
    assert (charges["Desk"].amount, charges["Desk"].installments_left) == (33.33, 2)
    assert prepared.user1_share == 25 and [c.label for c in prepared.charges] == ["Custom"]

    scheduler.prepare_current_months(date(2027, 1, 2))
    db.expire_all()
    assert len(jan.charges) == 2
    db.delete(jan)
    db.commit()
    scheduler.prepare_current_months(date(2027, 1, 3))
    assert db.query(models.Month).filter_by(group_id=group.id, year=2027, month=1).count() == 0


def test_missed_month_creates_current_sheet_before_bank_import(db, household, scheduled_db, monkeypatch):
    group, _, dec, _, *_ = household
    db.add_all([models.Charge(month=dec, label=f"Plan {left}", category="Home", amount=20,
                              installments_left=left, installments_total=4) for left in (2, 4)])
    db.commit()
    seen = []

    def bank_import(session, today):
        month = session.query(models.Month).filter_by(group_id=group.id, year=today.year, month=today.month).one()
        seen.extend((c.label, c.installments_left) for c in month.charges)
        return []

    monkeypatch.setattr(scheduler, "_auto_import_enabled", lambda: True)
    monkeypatch.setattr(scheduler.bank_sync, "auto_import", bank_import)
    scheduler.import_bank_transactions(date(2027, 2, 4))
    assert seen == [("Plan 4", 2)]
    assert db.query(models.Month).filter_by(year=2027, month=1).count() == 0


def test_failed_rollover_retries_the_whole_transaction(db, household, scheduled_db, monkeypatch):
    original = scheduler.create_if_missing

    def fail_after_insert(*args):
        original(*args)
        raise RuntimeError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(scheduler, "create_if_missing", fail_after_insert)
        with pytest.raises(RuntimeError, match="interrupted"):
            scheduler.prepare_current_months(date(2027, 1, 1))
    assert db.query(models.Month).filter_by(year=2027, month=1).count() == 0
    scheduler.prepare_current_months(date(2027, 1, 2))
    assert db.query(models.Month).filter_by(year=2027, month=1).count() == 2
