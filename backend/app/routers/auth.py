from fastapi import APIRouter, Depends, HTTPException, Request, status
from datetime import datetime, timedelta
import secrets
import logging
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models, schemas
from ..auth import verify_password, create_access_token, burn_password_check
from ..limiter import limiter, client_ip
from ..account_throttle import check_account_attempt

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=schemas.LoginResponse)
@limiter.limit("5/minute")
def login(request: Request, body: schemas.LoginRequest, db: Session = Depends(get_db)):
    check_account_attempt(body.username)
    user = db.query(models.User).filter(models.User.username == body.username).first()
    if not user:
        burn_password_check(body.password)   # même durée de réponse qu'un identifiant existant
        logger.warning("auth_failure ip=%s", client_ip(request))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not verify_password(body.password, user.password_hash):
        logger.warning("auth_failure ip=%s", client_ip(request))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    now = datetime.utcnow()
    db.query(models.WebAuthnChallenge).filter(models.WebAuthnChallenge.expires_at <= now).delete(synchronize_session=False)
    credentials = db.query(models.PasskeyCredential).filter_by(user_id=user.id).all()
    if credentials:
        pending_id = secrets.token_urlsafe(32)
        db.add(models.WebAuthnChallenge(
            id=pending_id,
            user_id=user.id,
            purpose="login_pending",
            challenge=None,
            expires_at=datetime.utcnow() + timedelta(minutes=3),
        ))
        db.commit()
        return schemas.MFARequiredResponse(pending_id=pending_id)

    logger.info("auth_success user_id=%s ip=%s", user.id, client_ip(request))
    token = create_access_token(user)
    return schemas.TokenResponse(access_token=token, user_id=user.id, username=user.username, display_name=user.get_display_name())
