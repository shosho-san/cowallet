"""Lot 3 (2026-10-20) : commerçant reconnu d'un achat à l'autre, import automatique du matin,
catégorie propagée aux achats du même commerçant, recherche dans tous les mois."""
import datetime

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app import bank_sync, enablebanking, models
from app.database import get_db
from app.routers import bank, search, users
from .conftest import register, headers

PW = "mot-de-passe-de-test"


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(enablebanking, "is_configured", lambda: True)
    app = FastAPI()
    api = APIRouter(prefix="/api")
    for r in (users, bank, search):
        api.include_router(r.router)
    app.include_router(api)

    def override():
        yield db
    app.dependency_overrides[get_db] = override
    with TestClient(app) as c:
        yield c


def _setup(client, db, months=((2026, 10, "Octobre 2026"),)):
    token = register(client, "camille", PW)
    u = db.query(models.User).filter_by(username="camille").first()
    g = models.Group(name="Notre budget", invite_code="ABCD", user1_id=u.id)
    db.add(g); db.commit()
    db.add(models.Category(group_id=g.id, name="Alimentation")); db.commit()   # l'import ne devine qu'une catégorie existante
    ms = [models.Month(group_id=g.id, label=l, year=y, month=m) for (y, m, l) in months]
    db.add_all(ms); db.commit()
    conn = models.BankConnection(user_id=u.id, saltedge_connection_id="sess", saltedge_customer_id="sess",
                                 provider_name="Banque Demo", provider_code="FR", status="active")
    db.add(conn); db.commit()
    db.add(models.BankAccount(connection_id=conn.id, saltedge_account_id="acc-1", name="Compte joint")); db.commit()
    return token, g, ms


def _tx(db, month, sid, description, amount=10.0, category=None, date="2026-10-05"):
    t = models.BankTransaction(month_id=month.id, saltedge_id=sid, date=date, description=description,
                               amount=amount, category=category, account_name="Compte joint")
    db.add(t); db.commit()
    return t


def _eb(sid, description, amount, debit=True, date="2026-10-12"):
    return {"transaction_id": sid, "booking_date": date, "remittance_information": [description],
            "transaction_amount": {"amount": str(amount), "currency": "EUR"},
            "credit_debit_indicator": "DBIT" if debit else "CRDT"}


@pytest.mark.parametrize("description,key", [
    ("HYPER DEMO     FR DEMOVILLE", "HYPER DEMO"),
    ("EPICERIE CENTREFR DEMOVILLE", "EPICERIE CENTRE"),
    ("EPICERIE CENTRE99DEMOVILLE", "EPICERIE CENTRE"),
    ("PRLV SEPA Energie clients", "ENERGIE CLIENTS"),
    ("ECHEANCE PRET", "ECHEANCE PRET"),
    ("Électricité", "ELECTRICITE"),
])
def test_merchant_key(description, key):
    assert bank_sync.merchant_key(description) == key


def test_missing_bank_references_manual_import_and_retry(client, db, monkeypatch):
    token, _, (month,) = _setup(client, db)
    conn = db.query(models.BankConnection).one()
    first = db.query(models.BankAccount).one()
    db.add(models.BankAccount(connection_id=conn.id, saltedge_account_id="acc-2", name="Autre compte"))
    db.commit()
    account_hashes = {"acc-1": "stable-a", "acc-2": "stable-b"}
    monkeypatch.setattr(enablebanking, "get_session", lambda _: {
        "accounts_data": [{"uid": uid, "identification_hash": key} for uid, key in account_hashes.items()]
    })
    purchase = _eb(None, "TEST ACHAT", 10)
    distinct = _eb(None, "AUTRE ACHAT", 10)
    rows = [purchase, distinct, purchase, _eb("existing-id", "ACHAT AVEC ID", 2)]
    monkeypatch.setattr(enablebanking, "get_transactions", lambda uid, *args:
                        [purchase] if uid == "acc-2" else rows)
    url = "/api/bank/transactions?from_date=2026-10-01&to_date=2026-10-31"
    response = client.get(url, headers=headers(token))
    assert response.status_code == 200
    transactions = response.json()
    ids = {tx["id"] for tx in transactions}
    assert len(ids) == len(transactions) == 5
    assert "existing-id" in ids and "" not in ids

    # Une ligne de l'ancien import automatique doit conserver sa catégorie et sa note.
    legacy = _tx(db, month, "", "TEST ACHAT", date="2026-10-12", category="Alimentation")
    legacy.note = "à conserver"
    db.commit()
    body = {"month_id": month.id, "transactions": [{**tx, "saltedge_id": tx["id"]} for tx in transactions]}
    response = client.post("/api/bank/transactions/import", json=body, headers=headers(token))
    assert response.status_code == 200
    assert response.json()["imported"] == 4
    assert legacy.saltedge_id in ids and legacy.note == "à conserver" and legacy.category == "Alimentation"

    # Le renouvellement change l'UID de session ; l'ordre de la banque peut changer aussi.
    account_hashes["new-uid"] = account_hashes.pop("acc-1")
    first.saltedge_account_id = "new-uid"
    db.commit()
    rows.reverse()
    report = bank_sync.auto_import(db, today=datetime.date(2026, 10, 20))
    assert report[0]["imported"] == 0 and report[0]["skipped"] == 5
    assert {tx.saltedge_id for tx in db.query(models.BankTransaction)} == ids


def test_auto_import_morning(client, db, monkeypatch):
    _, g, (oct_,) = _setup(client, db)
    _tx(db, oct_, "old", "EPICERIE CENTREFR DEMOVILLE", category="Alimentation")
    monkeypatch.setattr(enablebanking, "get_transactions", lambda acc, f, t=None, h=None: [
        _eb("new-1", "EPICERIE CENTRE99DEMOVILLE", 42.1),       # même épicerie, autre magasin
        _eb("new-2", "MEUBLES DEMO   FR 99DEMOVILLE", 99.0),      # inconnu : sans catégorie
        _eb("salaire", "VIR SALAIRE", 2700, debit=False),
        _eb("old", "EPICERIE CENTREFR DEMOVILLE", 10.0),        # déjà là : pas de doublon
    ])
    report = bank_sync.auto_import(db, today=datetime.date(2026, 10, 20))
    assert [{k: r[k] for k in ("month", "imported", "skipped", "auto_categorized")} for r in report] == \
        [{"month": "Octobre 2026", "imported": 3, "skipped": 1, "auto_categorized": 1}]
    got = {t.saltedge_id: (t.amount, t.category) for t in db.query(models.BankTransaction)}
    assert got["new-1"] == (42.1, "Alimentation") and got["new-2"] == (99.0, None)
    assert got["salaire"] == (-2700, None)

    repeat = bank_sync.auto_import(db, today=datetime.date(2026, 10, 21))
    assert (repeat[0]["imported"], repeat[0]["skipped"]) == (0, 4)


def test_auto_import_completes_previous_month_early_in_month(client, db, monkeypatch):
    _setup(client, db, months=((2026, 10, "Octobre 2026"), (2026, 11, "Novembre 2026")))
    asked = []
    monkeypatch.setattr(enablebanking, "get_transactions", lambda acc, f, t=None, h=None: asked.append((f, t, h)) or [])
    # Une seule lecture par compte, toute la période, sans en-têtes PSU (lecture en l'absence de l'utilisateur)
    bank_sync.auto_import(db, today=datetime.date(2026, 11, 3))
    assert asked == [("2026-10-01", "2026-11-03", None)]
    asked.clear()
    bank_sync.auto_import(db, today=datetime.date(2026, 11, 12))
    assert asked == [("2026-11-01", "2026-11-12", None)]


def test_auto_import_splits_the_period_by_month(client, db, monkeypatch):
    _setup(client, db, months=((2026, 10, "Octobre 2026"), (2026, 11, "Novembre 2026")))
    monkeypatch.setattr(enablebanking, "get_transactions", lambda acc, f, t=None, h=None: [
        _eb("oct", "REMBOURSEMENT DEMO", 30, debit=False, date="2026-10-31"),
        _eb("nov", "MEUBLES DEMO   FR 99DEMOVILLE", 40, date="2026-11-02"),
    ])
    bank_sync.auto_import(db, today=datetime.date(2026, 11, 3))
    got = {t.saltedge_id: t.month.label for t in db.query(models.BankTransaction)}
    assert got == {"oct": "Octobre 2026", "nov": "Novembre 2026"}


def test_manual_import_screen_sends_psu_headers(client, db, monkeypatch):
    token, _, _ = _setup(client, db)
    seen = []
    monkeypatch.setattr(enablebanking, "get_transactions", lambda acc, f, t=None, h=None: seen.append(h) or [])
    from app import limiter as limiter_module   # requête arrivée par notre proxy (adresse privée)
    import ipaddress
    monkeypatch.setattr(limiter_module, "_TRUSTED", [ipaddress.ip_network("10.0.0.21/32")])
    monkeypatch.setattr(limiter_module, "get_remote_address", lambda request: "10.0.0.21")
    r = client.get("/api/bank/transactions?from_date=2026-10-01&to_date=2026-10-31",
                   headers={**headers(token), "X-Forwarded-For": "203.0.113.9", "User-Agent": "iPhone Safari"})
    assert r.status_code == 200
    assert seen == [{"Psu-Ip-Address": "203.0.113.9", "Psu-User-Agent": "iPhone Safari"}]


def test_all_pages_are_read(monkeypatch):
    pages = {None: {"transactions": [{"id": 1}], "continuation_key": "p2"},
             "p2": {"transactions": [{"id": 2}], "continuation_key": None}}
    calls = []
    class R:
        def __init__(self, d): self.d = d
        is_success = True
        def json(self): return self.d
    monkeypatch.setattr(enablebanking, "_headers", lambda: {"Authorization": "x"})
    monkeypatch.setattr(enablebanking.httpx, "get", lambda url, headers, params, timeout: calls.append(dict(headers)) or R(pages[params.get("continuation_key")]))
    assert enablebanking.get_transactions("acc", "2026-10-01", psu_headers={"Psu-Ip-Address": "1.2.3.4"}) == [{"id": 1}, {"id": 2}]
    assert len(calls) == 2 and all(c["Psu-Ip-Address"] == "1.2.3.4" for c in calls)


def test_auto_import_skips_missing_month_and_bank_errors(client, db, monkeypatch):
    _setup(client, db)
    monkeypatch.setattr(enablebanking, "get_transactions", lambda *a: (_ for _ in ()).throw(Exception("HTTP 401")))
    assert bank_sync.auto_import(db, today=datetime.date(2026, 12, 15)) == []     # décembre pas créé
    report = bank_sync.auto_import(db, today=datetime.date(2026, 10, 15))
    assert len(report) == 1 and "HTTP 401" in report[0]["error"]


def test_categorizing_one_categorizes_same_merchant(client, db):
    token, g, (oct_,) = _setup(client, db)
    a = _tx(db, oct_, "a", "EPICERIE CENTREFR DEMOVILLE")
    _tx(db, oct_, "b", "EPICERIE CENTRE99DEMOVILLE")
    _tx(db, oct_, "c", "MEUBLES DEMO   FR 99DEMOVILLE")
    _tx(db, oct_, "d", "EPICERIE CENTREFR DEMOVILLE", category="Autre")     # choix déjà fait : on n'y touche pas
    r = client.patch(f"/api/bank/transactions/{a.id}", json={"category": "Alimentation"}, headers=headers(token))
    assert r.status_code == 200 and r.json()["also_categorized"] == 1
    got = {t.saltedge_id: t.category for t in db.query(models.BankTransaction)}
    assert got == {"a": "Alimentation", "b": "Alimentation", "c": None, "d": "Autre"}


def test_transfers_are_never_guessed_nor_copied(client, db):
    # Classer « Rembours dentiste » en Santé ne doit pas classer le remboursement d'une lampe
    token, g, (oct_,) = _setup(client, db)
    a = _tx(db, oct_, "a", "VIR M SAM DUPONT")
    b = _tx(db, oct_, "b", "VIR M SAM DUPONT")
    r = client.patch(f"/api/bank/transactions/{a.id}", json={"category": "Santé"}, headers=headers(token))
    assert r.status_code == 200 and r.json()["also_categorized"] == 0
    assert bank_sync.guess_classification(bank_sync.category_index(db, g), b) == (None, None)
    assert {t.saltedge_id: t.category for t in db.query(models.BankTransaction)} == {"a": "Santé", "b": None}


def test_search_finds_charges_and_transactions(client, db):
    token, g, (oct_,) = _setup(client, db)
    db.add(models.Charge(month_id=oct_.id, label="Électricité", amount=138.0, category="Maison")); db.commit()
    _tx(db, oct_, "a", "PRLV SEPA Energie clients", category="Maison")
    r = client.get("/api/search", params={"q": "electricite"}, headers=headers(token)).json()
    assert [c["label"] for c in r["charges"]] == ["Électricité"] and r["transactions"] == []
    r = client.get("/api/search", params={"q": "maison"}, headers=headers(token)).json()
    assert len(r["charges"]) == 1 and len(r["transactions"]) == 1 and r["transactions"][0]["month_label"] == "Octobre 2026"
    assert client.get("/api/search", params={"q": "e"}, headers=headers(token)).json() == {"charges": [], "transactions": []}


def test_search_stays_in_own_group(client, db):
    token, g, (oct_,) = _setup(client, db)
    other = models.Group(name="Autres", invite_code="ZZZZ", user1_id=999); db.add(other); db.commit()
    om = models.Month(group_id=other.id, label="Octobre 2026", year=2026, month=10); db.add(om); db.commit()
    db.add(models.Charge(month_id=om.id, label="Loyer secret", amount=900.0, category="Maison")); db.commit()
    assert client.get("/api/search", params={"q": "loyer"}, headers=headers(token)).json()["charges"] == []


def test_paypal_never_gets_a_guessed_category(client, db, monkeypatch):
    token, g, (oct_,) = _setup(client, db)
    a = _tx(db, oct_, "pp1", "PRLV SEPA PayPal (Europe", category="Autre")
    b = _tx(db, oct_, "pp2", "PRLV SEPA PayPal (Europe")
    monkeypatch.setattr(enablebanking, "get_transactions", lambda acc, f, t=None, h=None: [_eb("pp3", "PRLV SEPA PayPal (Europe", 50)])
    bank_sync.auto_import(db, today=datetime.date(2026, 10, 20))
    c = _tx(db, oct_, "epicerie", "EPICERIE CENTREFR DEMOVILLE")
    client.patch(f"/api/bank/transactions/{a.id}", json={"category": "Maison"}, headers=headers(token))
    got = {t.saltedge_id: t.category for t in db.query(models.BankTransaction)}
    assert got["pp2"] is None and got["pp3"] is None and got["epicerie"] is None


def test_note_is_saved_apart_from_category_and_searchable(client, db):
    token, g, (oct_,) = _setup(client, db)
    a = _tx(db, oct_, "pp1", "PRLV SEPA PayPal (Europe", category="Maison")
    b = _tx(db, oct_, "pp2", "PRLV SEPA PayPal (Europe")
    r = client.patch(f"/api/bank/transactions/{a.id}", json={"note": "  Canapé, échéance 2/4 "}, headers=headers(token))
    assert r.status_code == 200 and r.json()["note"] == "Canapé, échéance 2/4" and r.json()["category"] == "Maison"
    client.patch(f"/api/bank/transactions/{a.id}", json={"category": "Autre"}, headers=headers(token))
    db.expire_all()
    assert (a.note, a.category, b.note) == ("Canapé, échéance 2/4", "Autre", None)   # jamais recopiée
    tx = client.get(f"/api/bank/months/{oct_.id}/transactions", headers=headers(token)).json()
    assert {t["id"]: t["note"] for t in tx} == {a.id: "Canapé, échéance 2/4", b.id: None}
    found = client.get("/api/search", params={"q": "canape"}, headers=headers(token)).json()["transactions"]
    assert [t["note"] for t in found] == ["Canapé, échéance 2/4"]
    client.patch(f"/api/bank/transactions/{a.id}", json={"note": "  "}, headers=headers(token))
    db.expire_all()
    assert a.note is None and a.category == "Autre"
    assert client.patch(f"/api/bank/transactions/{a.id}", json={"note": "x" * 201}, headers=headers(token)).status_code == 422


def test_business_flag_and_monthly_rules(client, db):
    token, group, (month,) = _setup(client, db)
    db.add(models.Category(group_id=group.id, name="Sorties au restaurant"))
    db.commit()
    first = _tx(db, month, "a", "CB CRV*PLAINE CAFE 11/01/26")
    second = _tx(db, month, "b", "CB PLAINE CAFE 12/01/26")
    unknown = _tx(db, month, "c", "CB CRV*Swile 12/01/26")
    manual = _tx(db, month, "d", "CB TRAINLINE 13/01/26", category="Voyage")
    auth = headers(token)
    endpoint = f"/api/bank/transactions/{first.id}"
    assert client.patch(endpoint, json={"is_professional": True}, headers=auth).status_code == 200
    action = f"/api/bank/months/{month.id}/categorize"
    assert client.post(action, headers=auth).json() == {"categorized": 2}
    assert client.post(action, headers=auth).json() == {"categorized": 0}
    assert client.patch(endpoint, json={"note": "Déplacement"}, headers=auth).status_code == 200
    rows = client.get(f"/api/bank/months/{month.id}/transactions", headers=auth).json()
    assert {row["id"]: (row["category"], row["is_professional"]) for row in rows} == {
        first.id: ("Sorties au restaurant", True), second.id: ("Sorties au restaurant", False),
        unknown.id: (None, False), manual.id: ("Voyage", False),
    }
    assert client.patch(endpoint, json={"is_professional": False}, headers=auth).status_code == 200
    db.refresh(first)
    assert not first.is_professional and first.note == "Déplacement"


@pytest.mark.parametrize("wallet_first", [False, True])
def test_paypal_single_expense_across_months_and_replays(client, db, wallet_first):
    token, group, (october, november) = _setup(client, db, ((2026, 10, "Oct"), (2026, 11, "Nov")))
    bank = db.query(models.BankConnection).one()
    bank.provider_name = "LCL"
    wallet = models.BankConnection(user_id=bank.user_id, provider_name="PayPal", status="active",
                                   saltedge_customer_id="wallet")
    db.add(wallet)
    db.commit()
    payment = dict(saltedge_id="wallet-1", description="Librairie", date="2026-10-31",
                   amount=36.34, currency="EUR", account_name="PayPal")
    debit = dict(saltedge_id="bank-1", description="PRLV SEPA PayPal Europe S.a.r.l",
                 date="2026-11-02", amount=36.34, currency="EUR", account_name="Compte joint")
    payment["bank_details"] = {"reference_number": "wallet-ref"}
    debit["bank_details"] = {"reference_number": "bank-ref"}
    batches = [(november, bank, debit), (october, wallet, payment)]
    for month, connection, item in (batches[::-1] if wallet_first else batches) + batches:
        response = client.post("/api/bank/transactions/import", headers=headers(token), json={
            "month_id": month.id, "connection_id": connection.id, "transactions": [item]})
        assert response.status_code == 200, response.text
    tx = db.query(models.BankTransaction).one()
    assert (tx.month_id, tx.date, tx.paypal_date) == (november.id, "2026-11-02", "2026-10-31")
    assert (tx.amount, tx.description, tx.paypal_id) == (36.34, "Librairie", "wallet-1")
    assert tx.saltedge_id == debit["saltedge_id"] and tx.bank_label == debit["description"]

    assert tx.bank_details == debit["bank_details"]
    assert tx.paypal_details == payment["bank_details"]
    # Reconstituer une ancienne association dont les détails du portefeuille manquent.
    tx.paypal_details = None
    db.commit()
    replay = client.post("/api/bank/transactions/import", headers=headers(token), json={
        "month_id": october.id, "connection_id": wallet.id, "transactions": [payment]})
    assert replay.status_code == 200
    rows = client.get(f"/api/bank/months/{november.id}/transactions", headers=headers(token)).json()
    assert len(rows) == 1
    assert rows[0]["paypal_details"] == payment["bank_details"]
    assert rows[0]["bank_details"] == debit["bank_details"]


@pytest.mark.parametrize("provider", ["LCL", "PayPal"])
def test_bank_details_in_preview_and_legacy_import(client, db, monkeypatch, provider):
    token, _, (month,) = _setup(client, db)
    conn = db.query(models.BankConnection).one()
    conn.provider_name = provider
    old = _tx(db, month, "old-payment", "Librairie", category="Alimentation")
    old.note = "Reçu conservé"
    db.commit()
    raw = _eb("old-payment", "Librairie", 10)
    raw["creditor_account"] = {"iban": "FR00000000001234"}
    raw["bank_transaction_code"] = {"description": "Paiement"}
    monkeypatch.setattr(enablebanking, "get_transactions", lambda *args: [raw])
    response = client.get("/api/bank/transactions", headers=headers(token),
                          params={"connection_id": conn.id, "from_date": "2026-10-01", "to_date": "2026-10-31"})
    assert response.status_code == 200, response.text
    item, = response.json()
    assert item["bank_details"]["creditor_account.iban"] == "•••• 1234"
    assert item["bank_details"]["bank_transaction_code.description"] == "Paiement"
    item["saltedge_id"] = item["id"]
    result = client.post("/api/bank/transactions/import", headers=headers(token), json={
        "month_id": month.id, "connection_id": conn.id, "transactions": [item]})
    assert result.status_code == 200, result.text
    row = db.query(models.BankTransaction).one()
    assert (row.bank_details, row.note, row.category) == (item["bank_details"], "Reçu conservé", "Alimentation")


def test_paypal_legacy_and_ambiguous_choice(client, db):
    token, group, (month,) = _setup(client, db)
    bank = _tx(db, month, "old", "PayPal Europe S.a.r.l")
    bank.note = "Déjà vérifié"
    wallet = models.BankConnection(user_id=group.user1_id, provider_name="PayPal",
                                   saltedge_customer_id="wallet", status="active")
    db.add(wallet)
    db.commit()
    payments = [dict(saltedge_id=s, description=s, date="2026-10-03", amount=10,
                     currency="EUR", account_name="PayPal") for s in ("Librairie", "Boulangerie")]
    bank_sync.add_transactions(db, group, month, payments, wallet)
    rows = client.get(f"/api/bank/months/{month.id}/transactions", headers=headers(token)).json()
    options = next(row["paypal_candidates"] for row in rows if row["id"] == bank.id)
    assert {w["merchant"] for w in options} == {"Librairie", "Boulangerie"}
    chosen = next(w for w in options if w["merchant"] == "Librairie")
    url = f"/api/bank/transactions/{bank.id}/paypal/{chosen['id']}"
    assert client.post(url, headers=headers(token)).status_code == 200
    assert client.post(url, headers=headers(token)).status_code == 409
    assert db.query(models.BankTransaction).count() == 2
    assert bank.description == "Librairie" and bank.note == "Déjà vérifié"


def test_paypal_sparse_list_repairs_imported_payment(client, db, monkeypatch):
    token, group, (month,) = _setup(client, db)
    conn = db.query(models.BankConnection).one()
    conn.provider_name = "PayPal"
    old = _tx(db, month, "pp", "", amount=36.34, date="")
    old.source_provider = "PayPal"
    old.source_user_id = group.user1_id
    old.note = "à garder"
    db.commit()
    raw = _eb("pp", "", 36.34)
    del raw["booking_date"]
    raw["transaction_date"] = "2026-10-11"
    monkeypatch.setattr(enablebanking, "get_transactions", lambda *args: [raw])
    monkeypatch.setattr(enablebanking, "get_transaction_detail",
                        lambda *args: {"creditor": {"name": "Uber Payments BV"}})
    items = bank_sync.fetch_transactions(db, conn, "2026-10-01", psu_headers={"Psu-Ip-Address": "127.0.0.1"})
    assert items[0]["date"] == "2026-10-11"
    assert items[0]["description"] == "Uber Payments BV"
    bank_sync.add_transactions(db, group, month, [{**items[0], "saltedge_id": "pp"}], conn)
    assert db.query(models.BankTransaction).one().id == old.id
    assert (old.date, old.description, old.note) == ("2026-10-11", "Uber Payments BV", "à garder")


def test_complete_missing_paypal_from_receipt(client, db):
    token, _, (month,) = _setup(client, db)
    debit = _tx(db, month, "bank", "PayPal Europe S.a.r.l", date="2026-10-13")
    wallet = _tx(db, month, "paypal", "", date="")
    response = client.patch(f"/api/bank/transactions/{wallet.id}/paypal-details", headers=headers(token),
                            json={"date": "2026-10-11", "merchant": "AliExpress"})
    assert response.status_code == 200
    options = client.get(f"/api/bank/months/{month.id}/transactions", headers=headers(token)).json()
    assert next(row for row in options if row["id"] == debit.id)["paypal_candidates"][0]["id"] == wallet.id


def test_recurring_mandate_keeps_category_and_detail(client, db, monkeypatch):
    token, group, (october, november) = _setup(client, db, ((2026, 10, "Oct"), (2026, 11, "Nov")))
    conn = db.query(models.BankConnection).one()
    conn.provider_name = "LCL"
    account = db.query(models.BankAccount).one()
    db.add(models.Category(group_id=group.id, name="Logement"))
    db.add(models.BankAccount(connection_id=conn.id, saltedge_account_id="acc-2", name="Autre compte"))
    db.commit()

    def statement(ref, period):
        return f"PRLV SEPA ASSUREUR {period} ICS.FR12ZZZ123456 .RUM.{ref}"

    # Older bookings may have bank provenance but no stable account key yet.
    old = _tx(db, october, "classified", statement("CONTRAT-A", "OCT"))
    old.source_user_id, old.source_provider = conn.user_id, conn.provider_name
    pending = _tx(db, november, "pending", statement("CONTRAT-A", "NOV"))
    pending.source_account_key = account.profile_key
    db.commit()
    auth = headers(token)
    fields = {"category": "Logement", "budget_detail": "Assurance habitation"}
    response = client.patch(f"/api/bank/transactions/{old.id}", json=fields, headers=auth)
    assert response.status_code == 200 and response.json()["also_categorized"] == 1
    db.refresh(pending)
    assert (pending.category, pending.budget_detail) == ("Logement", "Assurance habitation")

    def bookings(uid, *args):
        def debit(key, ref):
            row = _eb(key, "PRELVT SEPA RECU D/O CONFRERE", 29, date="2026-11-10")
            row["remittance_information"].append(statement(ref, "NOVEMBRE"))
            return row
        if uid == "acc-2":
            return [debit("other-account", "CONTRAT-A")]
        return [debit("renewal", "CONTRAT-A"), debit("other-contract", "CONTRAT-B")]

    monkeypatch.setattr(enablebanking, "get_transactions", bookings)
    report = bank_sync.auto_import(db, today=datetime.date(2026, 11, 12))
    assert report[0]["auto_categorized"] == 1
    rows = {tx.saltedge_id: tx for tx in db.query(models.BankTransaction)}
    renewal = rows["renewal"]
    assert (renewal.category, renewal.budget_detail) == ("Logement", "Assurance habitation")
    assert rows["other-contract"].category is None and rows["other-account"].category is None

    # Recover an already imported booking through the month action, without reimporting.
    renewal.category = renewal.budget_detail = None
    db.commit()
    action = f"/api/bank/months/{november.id}/categorize"
    assert client.post(action, headers=auth).json() == {"categorized": 1}
    db.refresh(renewal)
    assert (renewal.category, renewal.budget_detail) == ("Logement", "Assurance habitation")
    assert client.post(action, headers=auth).json() == {"categorized": 0}


def test_franprix_card_label_on_import_and_month_action(client, db, monkeypatch):
    token, _, (month,) = _setup(client, db)
    label = "CARTE 12345 CB FRANPRIX LE STADE 12/10/26 CBLM"
    monkeypatch.setattr(enablebanking, "get_transactions", lambda *args: [_eb("new-card", label, 10)])
    report = bank_sync.auto_import(db, today=datetime.date(2026, 10, 13))
    assert report[0]["auto_categorized"] == 1
    assert db.query(models.BankTransaction).filter_by(saltedge_id="new-card").one().category == "Alimentation"
    pending = _tx(db, month, "pending-card", "CARTE 789 CB FRANPRIX LE STADE 10/10/26 CBLM")
    _tx(db, month, "transfer", "VIR FRANPRIX LE STADE")
    assert client.post(f"/api/bank/months/{month.id}/categorize", headers=headers(token)).json() == {"categorized": 1}
    db.refresh(pending)
    assert pending.category == "Alimentation"


def test_morning_import_preserves_card_category_across_statement_formats(client, db, monkeypatch):
    token, group, _ = _setup(client, db)
    db.add(models.Category(group_id=group.id, name="Shopping"))
    db.commit()
    previous = _eb("original", "CARTE 12345 CB BOUTIQUE DEMO 05/10/26 CBLM", 18)
    statement = [previous]
    monkeypatch.setattr(enablebanking, "get_transactions", lambda *args: statement)
    today = datetime.date(2026, 10, 20)
    bank_sync.auto_import(db, today=today)
    original = db.query(models.BankTransaction).one()
    original_id = original.id
    auth = headers(token)
    url = f"/api/bank/transactions/{original_id}"
    assert client.patch(url, json={"category": "Alimentation"}, headers=auth).status_code == 200

    statement.extend([
        _eb("repeat", "CARTE 789 CB BOUTIQUE DEMO 12/10/26 CBLM", 9),
        _eb("different", "CARTE 12345 CB AUTRE BOUTIQUE 12/10/26 CBLM", 18),
    ])
    report = bank_sync.auto_import(db, today=today)[0]
    assert (report["imported"], report["skipped"], report["auto_categorized"]) == (2, 1, 1)
    # A deliberate override on one booking survives another read of the same bank IDs.
    assert client.patch(url, json={"category": "Shopping"}, headers=auth).status_code == 200
    report = bank_sync.auto_import(db, today=today)[0]
    assert (report["imported"], report["skipped"]) == (0, 3)
    db.expire_all()
    rows = {tx.saltedge_id: tx for tx in db.query(models.BankTransaction)}
    assert (rows["original"].id, rows["original"].category) == (original_id, "Shopping")
    assert rows["repeat"].category == "Alimentation"
    assert rows["different"].category is None
