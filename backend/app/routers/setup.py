from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from .. import models, schemas
from ..auth import hash_password, password_problem
from ..limiter import limiter
from ..registration import claim_slots, registration_open

router = APIRouter(prefix="/setup", tags=["setup"])


@router.get("/status", response_model=schemas.SetupStatus)
def setup_status(db: Session = Depends(get_db)):
    needed = registration_open(db, 2)
    return schemas.SetupStatus(needed=needed)


@router.get("/registration-status")
def registration_status(db: Session = Depends(get_db)):
    return {"open": registration_open(db)}


@router.post("", status_code=201)
@limiter.limit("5/minute")
def do_setup(request: Request, body: schemas.SetupRequest, db: Session = Depends(get_db)):
    if not registration_open(db, 2):
        raise HTTPException(status_code=403, detail="Registration is closed")

    u1, u2 = body.user1_username.strip(), body.user2_username.strip()
    if not u1 or not u2:
        raise HTTPException(status_code=400, detail="Username is required")
    if u1 == u2:
        raise HTTPException(status_code=400, detail="Both usernames must be different")
    for password in (body.user1_password, body.user2_password):
        if problem := password_problem(password):
            raise HTTPException(status_code=400, detail=problem)

    claim_slots(db, [body.user1_code, body.user2_code])
    db.add(models.User(username=u1, password_hash=hash_password(body.user1_password)))
    db.add(models.User(username=u2, password_hash=hash_password(body.user2_password)))
    db.add(models.AppConfig(key="default_user1_share", value=str(body.default_user1_share)))
    db.commit()

    return {"detail": "Setup complete"}
