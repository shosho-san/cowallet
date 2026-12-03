from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.security import security_headers


def test_security_headers(monkeypatch):
    monkeypatch.delenv("CSP_ENFORCE", raising=False)
    app = FastAPI()
    app.middleware("http")(security_headers)
    response = TestClient(app).get("/api/missing")
    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "content-security-policy" in response.headers
    assert response.headers["cross-origin-opener-policy"] == "same-origin-allow-popups"
    assert response.headers["x-robots-tag"] == "noindex, nofollow"
    img_src = next(d.strip().split()[1:] for d in response.headers["content-security-policy"].split(";")
                   if d.strip().startswith("img-src "))
    assert "https://enablebanking.com/brands/" in img_src
    assert "https:" not in img_src and "*" not in img_src
