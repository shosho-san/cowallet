from .conftest import register, headers


def test_create_budget_entry(client):
    token = register(client, "camille")
    r = client.post("/api/budget", json={
        "type": "income", "label": "Salaire", "amount": 2500.0, "category": "Revenus"
    }, headers=headers(token))
    assert r.status_code == 201
    data = r.json()
    assert data["label"] == "Salaire"
    assert data["amount"] == 2500.0
    assert data["type"] == "income"


def test_get_budget_entries(client):
    token = register(client, "camille")
    client.post("/api/budget", json={"type": "income", "label": "Salaire", "amount": 2500.0}, headers=headers(token))
    client.post("/api/budget", json={"type": "expense", "label": "Loyer", "amount": 800.0}, headers=headers(token))
    r = client.get("/api/budget", headers=headers(token))
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_budget_isolation_between_users(client):
    """Les entrées de budget de camille ne sont pas visibles par lou."""
    token1 = register(client, "camille")
    token2 = register(client, "lou")
    client.post("/api/budget", json={"type": "income", "label": "Salaire", "amount": 3000.0}, headers=headers(token1))

    r = client.get("/api/budget", headers=headers(token2))
    assert r.status_code == 200
    assert len(r.json()) == 0


def test_update_budget_entry(client):
    token = register(client, "camille")
    r = client.post("/api/budget", json={"type": "income", "label": "Salaire", "amount": 2500.0}, headers=headers(token))
    entry_id = r.json()["id"]

    r = client.patch(f"/api/budget/{entry_id}", json={"amount": 3000.0}, headers=headers(token))
    assert r.status_code == 200
    assert r.json()["amount"] == 3000.0


def test_delete_budget_entry(client):
    token = register(client, "camille")
    r = client.post("/api/budget", json={"type": "income", "label": "Salaire", "amount": 2500.0}, headers=headers(token))
    entry_id = r.json()["id"]

    r = client.delete(f"/api/budget/{entry_id}", headers=headers(token))
    assert r.status_code == 204

    r = client.get("/api/budget", headers=headers(token))
    assert len(r.json()) == 0


def test_cannot_delete_other_users_entry(client):
    token1 = register(client, "camille")
    token2 = register(client, "lou")
    r = client.post("/api/budget", json={"type": "income", "label": "Salaire", "amount": 2500.0}, headers=headers(token1))
    entry_id = r.json()["id"]

    r = client.delete(f"/api/budget/{entry_id}", headers=headers(token2))
    assert r.status_code == 404


def test_invalid_budget_type(client):
    token = register(client, "camille")
    r = client.post("/api/budget", json={"type": "invalid", "label": "Test", "amount": 100.0}, headers=headers(token))
    assert r.status_code == 422


def test_expense_payment_plan(client):
    auth = headers(register(client, "camille"))
    expense = {"type": "expense", "label": "Achat", "amount": 130.69}
    plan = {"frequency": "four_times", "start_month": "2026-11"}
    entry = client.post("/api/budget", json={**expense, "payment_plan": plan}, headers=auth)
    assert entry.status_code == 201
    url = f"/api/budget/{entry.json()['id']}"
    assert client.patch(url, json={"amount": 150}, headers=auth).json()["payment_plan"] == plan
    assert client.get("/api/budget", headers=auth).json()[0]["payment_plan"] == plan
    assert client.patch(url, json={"payment_plan": {"frequency": "once"}}, headers=auth).status_code == 422
    assert client.patch(url, json={"payment_plan": None}, headers=auth).json()["payment_plan"] is None
