"""Seed only the empty, disposable CI container. Emit the test session for the browser."""
import json

from app import models
from app.auth import create_access_token
from app.database import SessionLocal

with SessionLocal() as db:
    if db.query(models.User).count() or db.query(models.Month).count():
        raise RuntimeError("The mobile smoke test needs an empty database")
    first = models.User(id=19, username="mobile-a", password_hash="disabled")
    second = models.User(id=34, username="mobile-b", password_hash="disabled")
    group = models.Group(user1=first, user2=second, invite_code="mobile-smoke")
    month = models.Month(group=group, label="Novembre", year=2026, month=11)
    db.add(month)
    db.flush()
    for profile, key, amount, description, category in (
        (first, "left", 400, "VIREMENT VIR SEPA Charges mobile", "Logement"),
        (second, "right", 100, "Repas mobile", None),
    ):
        db.add(models.BankAccountProfile(group_id=group.id, account_key=key, profile=str(profile.id)))
        db.add(models.BankTransaction(month=month, saltedge_id=key, amount=amount,
                                      source_account_key=key, account_name=key, source_currency="EUR",
                                      description=description, category=category, date="2026-11-01"))
    db.commit()
    print(json.dumps({"token": create_access_token(first), "monthId": month.id}))
