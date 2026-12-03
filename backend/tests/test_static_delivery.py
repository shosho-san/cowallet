from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.security import security_headers

def test_cache_policy(monkeypatch):
    app = FastAPI()
    app.middleware("http")(security_headers)

    @app.get("/{path:path}")
    def resource(path: str):
        return {"ok": True}

    client = TestClient(app)
    assert client.get("/assets/index-AbCd1234.js").headers["cache-control"] == "public, max-age=31536000, immutable"
    assert client.get("/api/assets/index-AbCd1234.js").headers["cache-control"] == "no-store"
    for path in ("/months", "/bank/callback", "/sw.js", "/manifest.webmanifest"):
        assert client.get(path).headers["cache-control"] == "no-cache"
    monkeypatch.setenv("CSP_ENFORCE", "0")
    assert "content-security-policy-report-only" in client.get("/").headers
