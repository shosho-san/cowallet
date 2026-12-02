"""One permanent slot for each of the two accounts on this instance."""
import hashlib
import os
import secrets

from fastapi import HTTPException
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import RegistrationSlot


def initialize_slots(connection):
    # Older databases have no registration history. The old two-person wizard
    # recorded its completion in app_config, including after an account deletion.
    connection.execute(text("""
        INSERT OR IGNORE INTO registration_slots (id, consumed)
        SELECT slot, slot <= (SELECT count(*) FROM users)
            OR EXISTS (SELECT 1 FROM app_config WHERE key = 'default_user1_share')
        FROM (SELECT 1 AS slot UNION ALL SELECT 2)
    """))


def registration_open(db: Session, seats: int = 1) -> bool:
    return (os.getenv("ALLOW_REGISTRATION", "1") != "0"
            and db.query(RegistrationSlot).filter_by(consumed=False).count() >= seats)


def issue_codes(db: Session) -> list[str]:
    codes = []
    if os.getenv("ALLOW_REGISTRATION", "1") != "0":
        for slot_id in (1, 2):
            code = secrets.token_urlsafe(24)
            changed = db.query(RegistrationSlot).filter_by(id=slot_id, consumed=False).update(
                {"code_hash": hashlib.sha256(code.encode()).hexdigest()}, synchronize_session=False
            )
            if changed:
                codes.append(code)
    db.commit()
    return codes


def claim_slots(db: Session, codes: list[SecretStr | None]):
    if not registration_open(db, len(codes)):
        raise HTTPException(status_code=403, detail="Registration is closed")
    hashes = [hashlib.sha256(code.get_secret_value().encode()).hexdigest() for code in codes if code]
    claimed = db.query(RegistrationSlot).filter(
        RegistrationSlot.consumed.is_(False), RegistrationSlot.code_hash.in_(hashes)
    ).update({"consumed": True, "code_hash": None}, synchronize_session=False)
    if claimed != len(codes):
        db.rollback()
        raise HTTPException(status_code=403, detail="Invalid registration code")
    # The caller commits both the slot reservation and the new accounts.


if __name__ == "__main__":
    with SessionLocal() as db:
        codes = issue_codes(db)
    if not codes:
        raise SystemExit("Registration is closed.")
    for code in codes:
        print(code)
