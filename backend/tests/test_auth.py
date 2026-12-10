from .conftest import register, headers, code_for_slot, create_group


def test_register(client):
    r = client.post("/api/users/register", json={"username": "camille", "password": "password1234", "registration_code": code_for_slot(1)})
    assert r.status_code == 201
    data = r.json()
    assert data["username"] == "camille"
    assert "access_token" in data


def test_register_duplicate(client):
    client.post("/api/users/register", json={"username": "camille", "password": "password1234", "registration_code": code_for_slot(1)})
    r = client.post("/api/users/register", json={"username": "camille", "password": "autrepass1234", "registration_code": code_for_slot(2)})
    assert r.status_code == 409


def test_register_password_too_short(client):
    r = client.post("/api/users/register", json={"username": "camille", "password": "abc"})
    assert r.status_code == 400


def test_login(client):
    register(client, "camille")
    r = client.post("/api/auth/login", json={"username": "camille", "password": "password1234"})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_login_wrong_password(client):
    register(client, "camille")
    r = client.post("/api/auth/login", json={"username": "camille", "password": "mauvais"})
    assert r.status_code == 401


def test_protected_route_without_token(client):
    r = client.get("/api/groups/me")
    assert r.status_code == 401


def test_account_testing_uses_only_the_current_partner(client, monkeypatch):
    first_token = register(client, "camille")
    first = headers(first_token)
    second = headers(register(client, "lou"))
    group = create_group(client, first_token)
    joined = client.post("/api/groups/join", headers=second, json={"invite_code": group["invite_code"]})
    assert joined.status_code == 200
    target_id = joined.json()["user2_id"]
    test_headers = {**first, "X-Cowallet-Test-Account": str(target_id)}
    monkeypatch.delenv("ALLOW_ACCOUNT_TESTING", raising=False)
    assert client.get("/api/budget", headers=test_headers).status_code == 403

    monkeypatch.setenv("ALLOW_ACCOUNT_TESTING", "1")
    assert client.get("/api/budget", headers={"X-Cowallet-Test-Account": str(target_id)}).status_code == 401
    assert client.get("/api/budget", headers={**first, "X-Cowallet-Test-Account": "999"}).status_code == 403
    entry = {"type": "income", "label": "Test", "amount": 12}
    assert client.post("/api/budget", json=entry, headers=test_headers).status_code == 201
    assert client.get("/api/budget", headers=second).json()[0]["label"] == "Test"
    assert client.get("/api/budget", headers=first).json() == []
    reverse = {**second, "X-Cowallet-Test-Account": str(group["user1_id"])}
    assert client.get("/api/budget", headers=reverse).json() == []
    monkeypatch.delenv("ALLOW_ACCOUNT_TESTING")
    assert client.get("/api/budget", headers=test_headers).status_code == 403
