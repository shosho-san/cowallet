from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import pytest
from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models
from app.database import Base
from app.registration import claim_slots, initialize_slots, issue_codes, registration_open
from app.routers.passkeys import _consume_challenge
from .conftest import code_for_slot, headers, register
from .test_securite import sclient


def test_two_accounts_then_permanently_closed(sclient, db):
    password = "long-test-password"
    body = {"username": "one", "password": password}
    assert sclient.post("/api/users/register", json=body).status_code == 403
    first = register(sclient, "one", password)
    assert sclient.post("/api/users/register", json={**body, "username": "two",
                        "registration_code": code_for_slot(1)}).status_code == 403
    register(sclient, "two", password)
    assert sclient.request("DELETE", "/api/users/me", headers=headers(first), json={"password": password}).status_code == 204
    initialize_slots(db)
    db.commit()
    assert sclient.get("/api/setup/registration-status").json() == {"open": False}
    assert sclient.get("/api/setup/status").json() == {"needed": False}
    assert sclient.post("/api/users/register", json={**body, "username": "three"}).status_code == 403
    assert issue_codes(db) == []


def test_wizard_requires_both_codes_and_honors_manual_closure(sclient, db, monkeypatch):
    body = {"user1_username": "one", "user2_username": "two",
            "user1_password": "long-password-one", "user2_password": "long-password-two"}
    assert sclient.post("/api/setup", json=body).status_code == 403
    first, second = issue_codes(db)
    assert sclient.post("/api/setup", json={**body, "user1_code": first, "user2_code": first}).status_code == 403
    body.update(user1_code=first, user2_code=second)
    monkeypatch.setenv("ALLOW_REGISTRATION", "0")
    assert sclient.post("/api/setup", json=body).status_code == 403
    assert sclient.post("/api/users/register", json={"username": "one", "password": "long-password-one",
                        "registration_code": first}).status_code == 403
    monkeypatch.setenv("ALLOW_REGISTRATION", "1")
    assert sclient.post("/api/setup", json=body).status_code == 201
    assert not registration_open(db)


def test_migration_counts_existing_accounts(db):
    db.query(models.RegistrationSlot).delete()
    db.add(models.User(username="existing", password_hash="fixture"))
    db.flush()
    initialize_slots(db)
    assert len(issue_codes(db)) == 1
    db.add(models.User(username="second", password_hash="fixture"))
    db.query(models.RegistrationSlot).delete()
    db.flush()
    initialize_slots(db)
    assert issue_codes(db) == []


@pytest.mark.parametrize("operation", ["registration", "passkey"])
def test_concurrent_claim_has_one_winner(tmp_path, operation):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        initialize_slots(db)
        code, _ = issue_codes(db)
        db.add(models.WebAuthnChallenge(id="once", user_id=1, purpose="login",
                                        challenge=b"data", expires_at=datetime.utcnow() + timedelta(minutes=3)))
        db.commit()

    barrier = Barrier(2)
    def attempt(_):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            try:
                if operation == "registration":
                    claim_slots(db, [SecretStr(code)])
                    db.commit()
                else:
                    _consume_challenge(db, "once", "login")
                return 200
            except HTTPException as error:
                return error.status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(attempt, range(2))) == [200, 403 if operation == "registration" else 401]
    finally:
        engine.dispose()


def test_passkey_challenge_bound_to_user_purpose_and_expiry(db):
    now = datetime.utcnow()
    for challenge_id, expiration in [("valid", now + timedelta(minutes=3)), ("expired", now)]:
        db.add(models.WebAuthnChallenge(id=challenge_id, purpose="register", user_id=1,
                                        challenge=b"data", expires_at=expiration))
    db.commit()
    for challenge_id, purpose, user in [("valid", "register", 2), ("valid", "login", 1), ("expired", "register", 1)]:
        with pytest.raises(HTTPException) as exc:
            _consume_challenge(db, challenge_id, purpose, user)
        assert exc.value.status_code == 401
    assert tuple(_consume_challenge(db, "valid", "register", 1)) == (1, b"data")
