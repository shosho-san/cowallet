import time
import jwt
from app.auth import _get_secret_key, _user_from_token

def test_missing_expiry_rejected(db):
    token = jwt.encode({"sub": "1"}, _get_secret_key(), algorithm="HS256")
    assert _user_from_token(token, db) is None

def test_expired_token_rejected(db):
    token = jwt.encode({"sub": "1", "exp": int(time.time()) - 60}, _get_secret_key(), algorithm="HS256")
    assert _user_from_token(token, db) is None

def test_unsigned_token_rejected(db):
    token = jwt.encode({"sub": "1", "exp": int(time.time()) + 60}, "", algorithm="none")
    assert _user_from_token(token, db) is None
