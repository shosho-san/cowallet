import pytest
from fastapi import HTTPException
from app import account_throttle as throttle

def test_account_limit(monkeypatch):
    monkeypatch.setattr(throttle, "_attempts", throttle.OrderedDict())
    monkeypatch.setattr(throttle.time, "monotonic", lambda: 1000)
    for _ in range(10):
        throttle.check_account_attempt("Alice")
    with pytest.raises(HTTPException) as exc:
        throttle.check_account_attempt("alice")
    assert exc.value.status_code == 429
    throttle.check_account_attempt("Bob")
    monkeypatch.setattr(throttle.time, "monotonic", lambda: 1601)
    throttle.check_account_attempt("Alice")
