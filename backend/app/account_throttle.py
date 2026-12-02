import hashlib
import threading
import time
from collections import OrderedDict, deque

from fastapi import HTTPException

# Single-worker, bounded in-memory sliding window; resets on restart.
_lock = threading.Lock()
_attempts = OrderedDict()
_WINDOW = 600
_LIMIT = 10
_MAX_KEYS = 10000

def check_account_attempt(username: str):
    key = hashlib.sha256(username.strip().casefold().encode()).digest()
    now = time.monotonic()
    with _lock:
        while _attempts:
            oldest = next(iter(_attempts))
            if _attempts[oldest][-1] > now - _WINDOW:
                break
            _attempts.popitem(last=False)
        if key not in _attempts and len(_attempts) >= _MAX_KEYS:
            raise HTTPException(429, "Too many attempts", headers={"Retry-After": "60"})
        attempts = _attempts.setdefault(key, deque())
        while attempts and attempts[0] <= now - _WINDOW:
            attempts.popleft()
        if len(attempts) >= _LIMIT:
            raise HTTPException(429, "Too many attempts", headers={"Retry-After": str(max(1, int(_WINDOW - (now - attempts[0])) + 1))})
        attempts.append(now)
        _attempts.move_to_end(key)
