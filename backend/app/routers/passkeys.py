import json
import logging
import os
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import options_to_json
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from .. import models, schemas
from ..auth import create_access_token, get_current_user, verify_password
from ..database import get_db
from ..limiter import limiter, client_ip

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/passkeys", tags=["passkeys"])

RP_ID = os.getenv("WEBAUTHN_RP_ID", "panier.shosho.ovh").strip().lower()
RP_NAME = os.getenv("WEBAUTHN_RP_NAME", "Le Panier de Sous")
EXPECTED_ORIGIN = os.getenv("WEBAUTHN_ORIGIN", "https://panier.shosho.ovh:54567").rstrip("/")


def _credential_id_bytes(value: str) -> bytes:
    try:
        return base64url_to_bytes(value)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid passkey response")


def _live_challenge(db: Session, challenge_id: str, purpose: str):
    row = db.query(models.WebAuthnChallenge).filter_by(id=challenge_id, purpose=purpose).first()
    if not row:
        raise HTTPException(status_code=401, detail="Passkey verification expired. Sign in again.")
    if row.expires_at <= datetime.utcnow():
        db.delete(row)
        db.commit()
        raise HTTPException(status_code=401, detail="Passkey verification expired. Sign in again.")
    return row


def _options_json(options):
    return json.loads(options_to_json(options))


def _b64url(value: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


@router.get("", response_model=list[dict])
def list_passkeys(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return [
        {
            "credential_id": _b64url(item.credential_id),
            "name": item.name,
            "created_at": item.created_at.isoformat(),
        }
        for item in db.query(models.PasskeyCredential).filter_by(user_id=current_user.id).order_by(models.PasskeyCredential.id).all()
    ]


@router.post("/register/options")
@limiter.limit("5/minute")
def registration_options(
    request: Request,
    body: schemas.PasskeyRegistrationOptionsRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Passkey name is required")
    now = datetime.utcnow()
    db.query(models.WebAuthnChallenge).filter(models.WebAuthnChallenge.expires_at <= now).delete(synchronize_session=False)

    credentials = db.query(models.PasskeyCredential).filter_by(user_id=current_user.id).all()
    options = generate_registration_options(
        rp_id=RP_ID,
        rp_name=RP_NAME,
        user_id=str(current_user.id).encode("utf-8"),
        user_name=current_user.username,
        user_display_name=current_user.get_display_name(),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=item.credential_id) for item in credentials],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        timeout=60000,
    )
    public_key = _options_json(options)
    challenge_id = secrets.token_urlsafe(32)
    db.add(models.WebAuthnChallenge(
        id=challenge_id,
        user_id=current_user.id,
        purpose="register",
        challenge=base64url_to_bytes(public_key["challenge"]),
        expires_at=datetime.utcnow() + timedelta(minutes=3),
    ))
    db.commit()
    return {"challenge_id": challenge_id, "public_key": public_key}


@router.post("/register/verify")
@limiter.limit("5/minute")
def verify_registration(
    request: Request,
    body: schemas.PasskeyRegistrationVerifyRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    challenge = _live_challenge(db, body.challenge_id, "register")
    if challenge.user_id != current_user.id:
        raise HTTPException(status_code=401, detail="Invalid passkey verification")
    expected_challenge = challenge.challenge
    # A challenge is one-use, including failed attempts.
    db.delete(challenge)
    db.commit()
    try:
        verification = verify_registration_response(
            credential=body.credential,
            expected_challenge=expected_challenge,
            expected_rp_id=RP_ID,
            expected_origin=EXPECTED_ORIGIN,
            require_user_verification=True,
        )
    except Exception:
        logger.warning("mfa_registration_failure user_id=%s ip=%s", current_user.id, client_ip(request))
        raise HTTPException(status_code=400, detail="Passkey registration failed")

    existing = db.query(models.PasskeyCredential).filter_by(credential_id=verification.credential_id).first()
    if existing:
        raise HTTPException(status_code=409, detail="This passkey is already registered")

    transports = body.credential.get("response", {}).get("transports", [])
    db.add(models.PasskeyCredential(
        user_id=current_user.id,
        credential_id=verification.credential_id,
        public_key=verification.credential_public_key,
        sign_count=verification.sign_count,
        name=body.name.strip(),
        transports=json.dumps(transports[:8] if isinstance(transports, list) else []),
    ))
    db.commit()
    logger.info("mfa_registration_success user_id=%s ip=%s", current_user.id, client_ip(request))
    return {"ok": True}


@router.post("/login/options")
@limiter.limit("5/minute")
def login_options(
    request: Request,
    body: schemas.PasskeyLoginOptionsRequest,
    db: Session = Depends(get_db),
):
    pending = _live_challenge(db, body.pending_id, "login_pending")
    credentials = db.query(models.PasskeyCredential).filter_by(user_id=pending.user_id).all()
    if not credentials:
        db.delete(pending)
        db.commit()
        raise HTTPException(status_code=401, detail="Sign in again")

    options = generate_authentication_options(
        rp_id=RP_ID,
        allow_credentials=[PublicKeyCredentialDescriptor(id=item.credential_id) for item in credentials],
        user_verification=UserVerificationRequirement.REQUIRED,
        timeout=60000,
    )
    public_key = _options_json(options)
    pending.purpose = "login"
    pending.challenge = base64url_to_bytes(public_key["challenge"])
    db.commit()
    return {"public_key": public_key}


@router.post("/login/verify", response_model=schemas.TokenResponse)
@limiter.limit("5/minute")
def verify_login(
    request: Request,
    body: schemas.PasskeyLoginVerifyRequest,
    db: Session = Depends(get_db),
):
    challenge = _live_challenge(db, body.pending_id, "login")
    user = db.query(models.User).filter_by(id=challenge.user_id).first()
    credential_id = _credential_id_bytes(body.credential.get("id", ""))
    stored = db.query(models.PasskeyCredential).filter_by(
        user_id=challenge.user_id,
        credential_id=credential_id,
    ).first()
    if not user or not stored or not challenge.challenge:
        db.delete(challenge)
        db.commit()
        raise HTTPException(status_code=401, detail="Passkey verification failed")

    expected_challenge = challenge.challenge
    # Consume before verifying to prevent replay and concurrent reuse.
    db.delete(challenge)
    db.commit()
    try:
        verification = verify_authentication_response(
            credential=body.credential,
            expected_challenge=expected_challenge,
            expected_rp_id=RP_ID,
            expected_origin=EXPECTED_ORIGIN,
            credential_public_key=stored.public_key,
            credential_current_sign_count=stored.sign_count,
            require_user_verification=True,
        )
        if not verification.user_verified:
            raise ValueError("User verification required")
    except Exception:
        logger.warning("mfa_login_failure ip=%s", client_ip(request))
        raise HTTPException(status_code=401, detail="Passkey verification failed")

    stored.sign_count = verification.new_sign_count
    db.commit()
    logger.info("mfa_login_success user_id=%s ip=%s", user.id, client_ip(request))
    token = create_access_token(user)
    return schemas.TokenResponse(
        access_token=token,
        user_id=user.id,
        username=user.username,
        display_name=user.get_display_name(),
    )


@router.delete("/{credential_id}", status_code=204)
@limiter.limit("5/minute")
def delete_passkey(
    request: Request,
    credential_id: str,
    body: schemas.PasskeyDeleteRequest,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    raw_id = _credential_id_bytes(credential_id)
    item = db.query(models.PasskeyCredential).filter_by(
        user_id=current_user.id,
        credential_id=raw_id,
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Passkey not found")
    db.delete(item)
    db.commit()
    logger.info("mfa_removed user_id=%s ip=%s", current_user.id, client_ip(request))
    return None
