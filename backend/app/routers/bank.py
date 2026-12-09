import datetime
import hmac
import secrets
import time
from typing import Literal, Annotated, Optional, List

from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session, selectinload

from . import reimbursements
from .. import account_links, paypal_installments, spending
from ..settlements import Ledger
from ..database import get_db
from .. import planned_payments, joint_forecast, recurring_import, mandate_notes, merchant_aliases, account_profiles, manual_matching, bpri_details, models, enablebanking, bank_sync, paypal_matching, transfer_matching
from ..bank_categories import category_group, default_budget_detail, SUBCATEGORIES
from ..auth import get_current_user, get_current_group
from ..limiter import client_ip

router = APIRouter(prefix="/bank", tags=["bank"])


def _require_enablebanking():
    if not enablebanking.is_configured():
        raise HTTPException(status_code=503, detail="Enable Banking not configured on this server")


EXPIRES_SOON_DAYS = 14


def _consent(conn) -> dict:
    """Échéance de l'accès bancaire (la banque le coupe au bout de 90 à 180 jours)."""
    info = enablebanking.consent_info(conn.saltedge_connection_id)
    if not info:
        return {}
    vu = info["valid_until"]
    days = (vu - datetime.date.today()).days if vu else None
    return {
        "expired":       info["expired"],
        "valid_until":   vu.isoformat() if vu else None,
        "expires_soon":  (not info["expired"]) and days is not None and days <= EXPIRES_SOON_DAYS,
    }


# ── Schemas ────────────────────────────────────────────────────────────────────

class ConnectRequest(BaseModel):
    replaces_id: Optional[int] = None
    return_to:    str
    aspsp_name:   str
    aspsp_country: str = "FR"

class FinishRequest(BaseModel):
    auth_code: Annotated[str, Field(max_length=500)]
    state:     Annotated[str, Field(max_length=100)] = ""


# Une connexion commencée et jamais terminée ne peut plus être finalisée au bout de 30 minutes
PENDING_MAX_SECONDS = 30 * 60


def _check_return_to(return_to: str, request: Request) -> str:
    """Le retour de la banque ne peut ramener que sur la page /bank/callback de cette même instance."""
    url = urlsplit(return_to)
    host = request.headers.get("host", "")
    if url.scheme not in ("https", "http") or url.path != "/bank/callback" or url.query or url.fragment \
            or not host or url.netloc.lower() != host.lower():
        raise HTTPException(status_code=400, detail="Invalid return URL")
    return f"{url.scheme}://{url.netloc}/bank/callback"

class TransactionImportItem(BaseModel):
    account_id: Optional[int] = None
    match_transfer_id: Optional[Annotated[int, Field(ge=0)]] = None
    currency: Optional[Annotated[str, Field(min_length=3, max_length=3)]] = None
    saltedge_id:  Annotated[str, Field(min_length=1, max_length=200)]
    date:         Annotated[str, Field(max_length=10)]
    description:  Annotated[str, Field(max_length=300)]
    amount:       float
    account_name: Annotated[str, Field(max_length=120)]
    is_card:      bool = False
    is_debit:     bool = True
    detail:        Optional[Annotated[str, Field(max_length=200)]] = None
    bank_details: Optional[Annotated[dict[Annotated[str, Field(max_length=bpri_details.MAX_PATH)], Annotated[str, Field(max_length=bpri_details.MAX_VALUE)]], Field(max_length=bpri_details.MAX_FIELDS)]] = None
    card_last4:    Optional[Annotated[str, Field(max_length=4)]] = None
    purchase_date: Optional[Annotated[str, Field(max_length=10)]] = None

class ImportTransactionsRequest(BaseModel):
    connection_id: Optional[int] = None
    month_id:     int
    transactions: List[TransactionImportItem]

class CategorizeRequest(reimbursements.ExpenseEdit):
    contribution_user_id: Optional[Annotated[int, Field(strict=True, gt=0)]] = None
    transaction_label: Optional[Annotated[str, Field(max_length=100)]] = None
    merchant_alias: Optional[Annotated[str, Field(max_length=100)]] = None
    mandate_note: Optional[Annotated[str, Field(max_length=300)]] = None
    is_refund: bool = False
    budget_detail: Optional[Annotated[str, Field(max_length=60)]] = None
    counterpart_account: Optional[Annotated[str, Field(max_length=100)]] = None
    is_professional: bool = False
    # Champs absents de la requête : inchangés (la catégorie et la note s'enregistrent séparément)
    category: Optional[Annotated[str, Field(max_length=60)]] = None
    note:     Optional[Annotated[str, Field(max_length=200)]] = None


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/aspsps")
def list_aspsps(
    country: str = "FR",
    user: models.User = Depends(get_current_user),
):
    """Liste les banques disponibles pour un pays donné."""
    _require_enablebanking()
    try:
        aspsps = enablebanking.get_aspsps(country)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Enable Banking error: {exc}")
    return aspsps


@router.get("/status")
def get_status(
    consent: bool         = True,
    db:      Session      = Depends(get_db),
    user:    models.User  = Depends(get_current_user),
):
    """Retourne l'état de la connexion bancaire de l'utilisateur.
    consent=false : sans l'échéance de l'accès, qui demande Enable Banking (parfois lent) ;
    l'écran s'affiche avec ça puis complète."""
    if not enablebanking.is_configured():
        return {"configured": False}

    active = db.query(models.BankConnection).filter_by(user_id=user.id, status="active").order_by(models.BankConnection.id)
    connections = [_connection_status(conn, consent) for conn in active]
    group = db.query(models.Group).filter((models.Group.user1_id == user.id) | (models.Group.user2_id == user.id)).first()
    prefs = account_profiles.preferences(db, group) if group else {}
    for bank in connections:
        labels = []
        for acc in bank["accounts"]:
            pref = prefs.get(acc.pop("profile_key"))
            acc["display_name"] = pref.nickname if pref and pref.nickname else acc["name"]
            if pref and pref.nickname and pref.nickname not in labels:
                labels.append(pref.nickname)
        bank["display_name"] = bank["nickname"] or " / ".join(labels) or bank["provider_name"]
    # Les anciens clients lisent le résumé de leur première connexion.
    return {**(connections[0] if connections else {}), "configured": True,
            "connected": bool(connections), "connections": connections}


def _connection_status(conn, consent):
    accounts = conn.accounts
    return {
        "id": conn.id,
        "country": conn.provider_code or "FR",
        "nickname": conn.display_name or "",
        **(_consent(conn) if consent else {}),
        "no_accounts":   not accounts,
        "provider_name": conn.provider_name,
        "accounts": [
            {"id": a.id, "profile_key": a.profile_key, "name": a.name, "nature": a.nature, "currency": a.currency, "enabled": a.enabled}
            for a in accounts
        ],
    }


@router.post("/connect")
def start_connect(
    body: ConnectRequest,
    request: Request,
    db:   Session      = Depends(get_db),
    user: models.User  = Depends(get_current_user),
):
    """Démarre le flux Enable Banking. Retourne un url à ouvrir côté frontend."""
    _require_enablebanking()
    if body.replaces_id is not None:
        old = _active_connection(db, user.id, body.replaces_id)
        if (old.provider_name, old.provider_code or "FR") != (body.aspsp_name, body.aspsp_country):
            raise HTTPException(422, "Invalid connection to renew")
    return_to = _check_return_to(body.return_to, request)

    try:
        # « state » revient avec le code de la banque : il prouve que le retour appartient à ce
        # parcours, commencé par ce compte (sans lui, un lien piégé pouvait relier la banque d'un autre)
        state = secrets.token_urlsafe(32)
        result = enablebanking.start_auth(body.aspsp_name, body.aspsp_country, return_to, state)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Enable Banking error: {exc}")

    # Stocke la connexion en état pending avec l'auth_code
    auth_code = result.get("auth_code") or result.get("code", "")
    conn = models.BankConnection(
        user_id=user.id,
        saltedge_customer_id=auth_code,   # réutilisé pour stocker l'auth_code
        replaces_id=(body.replaces_id or 0) if "replaces_id" in body.model_fields_set else None,
        provider_name=body.aspsp_name,
        provider_code=body.aspsp_country,
        status="pending",
        oauth_state=f"{state}|{int(time.time())}",
    )
    # Un nouveau parcours pour cette banque annule seulement son précédent essai.
    db.query(models.BankConnection).filter_by(
        user_id=user.id, status="pending", provider_name=body.aspsp_name,
        provider_code=body.aspsp_country,
    ).delete()
    db.add(conn)
    db.commit()

    connect_url = result.get("url") or result.get("connect_url", "")
    return {"connect_url": connect_url}


@router.post("/finish")
def finish_connect(
    body: FinishRequest,
    db:   Session      = Depends(get_db),
    user: models.User  = Depends(get_current_user),
):
    """Finalise la connexion après redirection Enable Banking."""
    _require_enablebanking()

    pending = db.query(models.BankConnection).filter_by(user_id=user.id, status="pending").all()
    if not pending:
        raise HTTPException(status_code=404, detail="Connection not found")
    conn = next((row for row in pending if body.state and hmac.compare_digest(
        (row.oauth_state or "").partition("|")[0].encode(), body.state.encode()
    )), None)
    if conn is None or time.time() - int(conn.oauth_state.partition("|")[2] or 0) > PENDING_MAX_SECONDS:
        raise HTTPException(status_code=400, detail="Bank connection expired, please start again")

    try:
        session = enablebanking.create_session(body.auth_code)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Enable Banking error: {exc}")

    accounts = session.get("accounts", [])
    if not accounts:
        # La banque a autorisé l'accès sans partager de compte : rien à importer.
        # On garde l'ancienne connexion telle quelle.
        db.delete(conn)
        db.commit()
        raise HTTPException(status_code=422, detail="No account shared by the bank")

    session_id = session.get("session_id") or session.get("id", "")
    conn.saltedge_connection_id = session_id
    conn.saltedge_customer_id   = session_id
    conn.status                 = "active"
    conn.oauth_state            = None

    # Les comptes sont retournés directement dans la réponse de session
    db.query(models.BankAccount).filter_by(connection_id=conn.id).delete()

    previous = db.query(models.BankConnection).filter_by(user_id=user.id, status="active",
        provider_name=conn.provider_name, provider_code=conn.provider_code).filter(models.BankConnection.id != conn.id)
    old = previous.filter_by(id=conn.replaces_id).first() if conn.replaces_id else None
    if conn.replaces_id is None:  # Pending authorization started before this upgrade.
        previous_rows = previous.limit(2).all()
        old = previous_rows[0] if len(previous_rows) == 1 else None
    for acc in accounts:
        uid = str(acc.get("uid") or acc.get("id") or acc.get("account_id", ""))
        name = acc.get("name") or acc.get("display_name", "Compte")
        account = models.BankAccount(connection_id=conn.id, saltedge_account_id=uid, name=name,
            nature=acc.get("cash_account_type") or acc.get("nature"),
            currency=acc.get("currency") or acc.get("currency_code", "EUR"))
        if old:
            matches = [a for a in old.accounts if uid and a.saltedge_account_id == uid]
            if not matches and sum((a.get("name") or a.get("display_name", "Compte")) == name for a in accounts) == 1:
                matches = [a for a in old.accounts if a.name == name]
            if len(matches) == 1:
                account.profile_key = matches[0].profile_key
                account.enabled = matches[0].enabled
        db.add(account)
    if old:
        conn.display_name = old.display_name
        db.delete(old)

    db.commit()
    return {"status": "connected", "provider_name": conn.provider_name}


def _psu_headers(request: Request) -> dict:
    """L'utilisateur est devant l'écran : la banque ne compte pas cette lecture dans sa limite
    d'environ 4 par jour (réservée aux lectures en son absence)."""
    headers = {"Psu-Ip-Address": client_ip(request)}
    if request.headers.get("user-agent"):
        headers["Psu-User-Agent"] = request.headers["user-agent"]
    return headers


def _active_connection(db, user_id, connection_id):
    query = db.query(models.BankConnection).filter_by(user_id=user_id, status="active")
    if connection_id is not None:
        query = query.filter_by(id=connection_id)
    matches = query.limit(2).all()
    if not matches:
        raise HTTPException(status_code=404, detail="No active bank connection")
    if len(matches) > 1:
        raise HTTPException(status_code=409, detail="Select a bank connection")
    return matches[0]


@router.get("/transactions")
def get_transactions(
    request:   Request,
    connection_id: Optional[int] = None,
    from_date: Optional[str] = None,
    to_date:   Optional[str] = None,
    db:   Session      = Depends(get_db),
    user: models.User  = Depends(get_current_user),
):
    """Récupère les transactions postées depuis Enable Banking."""
    _require_enablebanking()

    conn = _active_connection(db, user.id, connection_id)

    if not from_date:
        today     = datetime.date.today()
        from_date = today.replace(day=1).isoformat()

    try:
        result = bank_sync.fetch_transactions(db, conn, from_date, to_date, _psu_headers(request))
    except Exception as exc:
        # Accès coupé par la banque (fin de validité) : le dire clairement, l'écran propose de reconnecter
        info = enablebanking.consent_info(conn.saltedge_connection_id, max_age=0)
        if info and info["expired"]:
            raise HTTPException(status_code=409, detail="Bank access expired")
        raise HTTPException(status_code=502, detail=f"Enable Banking error: {exc}")

    if paypal_matching.is_wallet(conn.provider_name):
        aliases = {key: missing and owner == user.id for key, missing, owner in
                   db.query(models.BankTransaction.paypal_id, models.BankTransaction.paypal_details.is_(None),
                            models.BankTransaction.source_user_id)
                   .join(models.Month, models.BankTransaction.month_id == models.Month.id)
                   .join(models.Group, models.Month.group_id == models.Group.id).filter(
                       (models.Group.user1_id == user.id) | (models.Group.user2_id == user.id),
                       models.BankTransaction.paypal_id.isnot(None)).all()}
        for tx in result:
            tx["linked"] = tx["id"] in aliases
            if aliases.get(tx["id"]):
                tx["linked_missing_details"] = True
    linked_transfers = {key for key, in db.query(models.ManualSource.import_id)
                        .join(models.BankTransaction).join(models.Month).join(models.Group).filter(
                            (models.Group.user1_id == user.id) | (models.Group.user2_id == user.id)).all()}
    for key, side in (db.query(models.BankTransaction.transfer_id, models.BankTransaction.transfer)
                      .join(models.Month).join(models.Group).filter(
                          (models.Group.user1_id == user.id) | (models.Group.user2_id == user.id),
                          models.BankTransaction.transfer_id.isnot(None)).all()):
        linked_transfers.add(key)
        for alias in (side or {}).get("credit_aliases", []):
            if alias["provider"] == conn.provider_name and alias["user_id"] == user.id:
                linked_transfers.add(alias["id"])
    for tx in result:
        if tx["id"] in linked_transfers:
            tx["linked"] = True
    return result


@router.patch("/accounts/{account_id}")
def toggle_account(
    account_id: int,
    db:   Session      = Depends(get_db),
    user: models.User  = Depends(get_current_user),
):
    account = db.query(models.BankAccount).join(models.BankConnection).filter(
        models.BankAccount.id == account_id, models.BankConnection.user_id == user.id,
        models.BankConnection.status == "active",
    ).first()
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    account.enabled = not account.enabled
    db.commit()
    return {"id": account.id, "enabled": account.enabled}


@router.delete("/connection")
def delete_connection(
    connection_id: Optional[int] = None,
    db:   Session      = Depends(get_db),
    user: models.User  = Depends(get_current_user),
):
    conn = _active_connection(db, user.id, connection_id)
    db.delete(conn)
    db.commit()
    return {"status": "disconnected"}


# ── Transactions importées ─────────────────────────────────────────────────────

@router.post("/transactions/import")
def import_transactions(
    body:  ImportTransactionsRequest,
    user: models.User = Depends(get_current_user),
    db:    Session       = Depends(get_db),
    group: models.Group  = Depends(get_current_group),
):
    month = db.query(models.Month).filter_by(id=body.month_id, group_id=group.id).first()
    if not month:
        raise HTTPException(status_code=404, detail="Month not found")

    conn = _active_connection(db, user.id, body.connection_id) if body.connection_id is not None else None
    return bank_sync.add_transactions(db, group, month, [tx.model_dump() for tx in body.transactions], conn)


def _provider_key(name):
    return " ".join((name or "").split()).casefold()


class BankOwnerChoice(BaseModel):
    provider: Annotated[str, Field(min_length=1, max_length=200)]
    user_id: int | None


@router.get("/owners")
def bank_owners(db: Session = Depends(get_db), group: models.Group = Depends(get_current_group),
                user: models.User = Depends(get_current_user)):
    members = [{"id": u.id, "name": u.username} for u in (group.user1, group.user2) if u]
    banks = {}
    imported = db.query(models.BankTransaction.source_provider).join(models.Month).filter(
        models.Month.group_id == group.id, models.BankTransaction.source_provider.isnot(None)).distinct()
    connected = db.query(models.BankConnection.provider_name).filter_by(user_id=user.id, status="active")
    for (name,) in [*imported, *connected]:
        if key := _provider_key(name):
            banks[key] = {"provider": name, "user_id": None}
    for row in db.query(models.BankOwner).filter_by(group_id=group.id):
        banks[row.provider_key] = {"provider": row.provider_name, "user_id": row.user_id}
    return {"members": members, "banks": [banks[k] for k in sorted(banks)]}


@router.put("/owners")
def assign_bank_owner(body: BankOwnerChoice, db: Session = Depends(get_db),
                      group: models.Group = Depends(get_current_group)):
    key = _provider_key(body.provider)
    if not key or (body.user_id is not None and body.user_id not in (group.user1_id, group.user2_id)):
        raise HTTPException(422, "Invalid bank or household member")
    model = models.BankOwner
    if body.user_id is None:
        db.query(model).filter_by(group_id=group.id, provider_key=key).delete()
    else:
        stmt = sqlite_insert(model).values(group_id=group.id, provider_key=key,
                                           provider_name=body.provider.strip(), user_id=body.user_id)
        db.execute(stmt.on_conflict_do_update(index_elements=[model.group_id, model.provider_key],
                                              set_={"user_id": body.user_id}))
    db.commit()
    return {"user_id": body.user_id}


class BankNickname(BaseModel):
    nickname: Annotated[str, Field(max_length=80)]


@router.put("/connection/{connection_id}/nickname")
def rename_connection(connection_id: int, body: BankNickname, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    conn = _active_connection(db, user.id, connection_id)
    conn.display_name = body.nickname.strip() or None
    db.commit()
    return {"nickname": conn.display_name or ""}


class AccountChoice(BaseModel):
    nickname: Annotated[str, Field(max_length=80)] = ""
    profile: Annotated[str, Field(max_length=24)] = "auto"


def link_catalog(db, group, user):
    rows, identified = account_profiles.catalog(db, group, user.id)
    # A wallet's last imported row can disappear into a matched funding debit.
    # Keep the creator's selected accounts addressable even after disconnection.
    saved = db.query(models.BankAccountLink).filter_by(group_id=group.id, created_by=user.id)
    for link in saved:
        for key, fields in link.account_labels.items():
            sig = account_profiles.signature(fields["source_user_id"], fields["provider"], fields["name"])
            if key == account_profiles.legacy_key(sig) and len(identified[sig]) == 1:
                continue
            rows.setdefault(key, dict(key=key, live_id=None, **fields))
    return rows, identified


def visible_account_links(db, group, rows, identified):
    aliases = {account_profiles.legacy_key(sig): next(iter(keys))
               for sig, keys in identified.items() if len(keys) == 1}
    result = []
    for link in db.query(models.BankAccountLink).filter_by(group_id=group.id):
        first = aliases.get(link.first_key, link.first_key)
        second = aliases.get(link.second_key, link.second_key)
        if first in rows and second in rows:
            result.append((account_links.pair(first, second), link))
    return result


@router.put("/account-links/{first}/{second}")
def link_accounts(first: str, second: str, db: Session = Depends(get_db),
                  group: models.Group = Depends(get_current_group), user: models.User = Depends(get_current_user)):
    rows, identified = link_catalog(db, group, user)
    if first not in rows or second not in rows:
        raise HTTPException(404, "Account not found")
    if first == second:
        raise HTTPException(422, "Choose two different accounts")
    selected = (rows[first], rows[second])
    for row in selected:
        sig = account_profiles.signature(row["source_user_id"], row["provider"], row["name"])
        if row["key"] == account_profiles.legacy_key(sig) and len(identified[sig]) > 1:
            raise HTTPException(422, "Choose an identified bank account")
    wallets = sum(paypal_matching.is_wallet(row["provider"]) for row in selected)
    if wallets == 2:
        raise HTTPException(422, "Choose a funding bank account")
    keys = account_links.pair(first, second)
    kind = "paypal" if wallets else "transfer"
    if not any(existing == keys for existing, _ in visible_account_links(db, group, rows, identified)):
        labels = {row["key"]: {field: row[field] for field in ("provider", "name", "source_user_id")}
                  for row in selected}
        db.execute(sqlite_insert(models.BankAccountLink).values(
            group_id=group.id, first_key=keys[0], second_key=keys[1], kind=kind,
            created_by=user.id, account_labels=labels).on_conflict_do_nothing())
    matcher = paypal_matching if wallets else transfer_matching
    matcher.reconcile(db, group.id, only_pair=keys)
    db.commit()
    return {"first": keys[0], "second": keys[1]}


@router.delete("/account-links/{first}/{second}")
def unlink_accounts(first: str, second: str, db: Session = Depends(get_db),
                    group: models.Group = Depends(get_current_group), user: models.User = Depends(get_current_user)):
    rows, identified = link_catalog(db, group, user)
    for keys, link in visible_account_links(db, group, rows, identified):
        if keys == account_links.pair(first, second):
            db.delete(link)
    db.commit()
    return {"ok": True}


@router.get("/account-profiles")
def get_account_profiles(db: Session = Depends(get_db), group: models.Group = Depends(get_current_group),
                         user: models.User = Depends(get_current_user)):
    rows, identified = link_catalog(db, group, user)
    prefs = account_profiles.preferences(db, group)
    for row in rows.values():
        sig = account_profiles.signature(row["source_user_id"], row["provider"], row["name"])
        pref = prefs.get(row["key"]) or (prefs.get(account_profiles.legacy_key(sig)) if len(identified[sig]) <= 1 else None)
        row.update(nickname=pref.nickname if pref else "", profile=pref.profile if pref else "auto")
        row["wallet"] = paypal_matching.is_wallet(row["provider"])
        row["linkable"] = row["key"] != account_profiles.legacy_key(sig) or len(identified[sig]) <= 1
    links = [{"first": a, "second": b} for (a, b), _ in visible_account_links(db, group, rows, identified)]
    return {"accounts": list(rows.values()), "links": links,
            "members": [{"id": u.id, "name": u.username} for u in (group.user1, group.user2) if u]}


@router.put("/account-profiles/{key}")
def save_account_profile(key: str, body: AccountChoice, db: Session = Depends(get_db),
                         group: models.Group = Depends(get_current_group), user: models.User = Depends(get_current_user)):
    rows, _ = link_catalog(db, group, user)
    if key not in rows:
        raise HTTPException(404, "Account not found")
    if body.profile not in {"auto", "joint", *(str(u.id) for u in (group.user1, group.user2) if u)}:
        raise HTTPException(422, "Invalid profile")
    fields = {"nickname": body.nickname.strip(), "profile": body.profile}
    model = models.BankAccountProfile
    stmt = sqlite_insert(model).values(group_id=group.id, account_key=key, **fields)
    db.execute(stmt.on_conflict_do_update(index_elements=[model.group_id, model.account_key], set_=fields))
    db.commit()
    return fields


@router.post("/recurring-rules/import")
def import_recurring_rules(body: recurring_import.RuleFile, db: Session = Depends(get_db),
                           group: models.Group = Depends(get_current_group)):
    return recurring_import.apply(db, group, body)


@router.get("/months/{month_id}/transactions")
def get_month_transactions(
    month_id: int,
    db:    Session       = Depends(get_db),
    group: models.Group  = Depends(get_current_group),
):
    month = db.query(models.Month).filter_by(id=month_id, group_id=group.id).first()
    if not month:
        raise HTTPException(status_code=404, detail="Month not found")

    txs = db.query(models.BankTransaction).options(selectinload(models.BankTransaction.manual_sources)).filter_by(month_id=month_id).order_by(
        models.BankTransaction.date.desc()
    ).all()
    # « 4242 » -> « Camille » : qui a payé, d'après les cartes renseignées dans Réglages › Compte
    members = {u.id: u.username for u in (group.user1, group.user2) if u}
    assigned = {row.provider_key: members[row.user_id] for row in db.query(models.BankOwner)
                .filter_by(group_id=group.id) if row.user_id in members}
    owners = {}
    for u in (group.user1, group.user2):
        for digits in ((u.card_digits or "").split(",") if u else []):
            if digits.strip():
                owners[digits.strip()] = u.get_display_name()

    _, identified = account_profiles.catalog(db, group)
    bank_names = account_profiles.bank_display_names(db, members)
    prefs = account_profiles.preferences(db, group)
    def profile(row):
        return account_profiles.display(row, identified, prefs, assigned, members, bank_names)

    linked = {tx.id: cid for cid, tx in planned_payments.resolve(month, txs).items()}
    notes = mandate_notes.catalog(db, group)
    expense_info = Ledger(db, group, month_id=month_id, bank_names=bank_names).metadata()
    transfers = transfer_matching.candidates(db, group.id) if any(
        tx.amount > 0 and transfer_matching.eligible(tx) for tx in txs) else {}
    matches = paypal_matching.candidates(db, group.id) if any(
        paypal_matching.funding_evidence(tx) for tx in txs
    ) else {}
    plans = paypal_installments.metadata(db, group.id, txs)
    return [
        {
            "paypal_plan": plans.get(tx.id),
            **expense_info[tx.id],
            "can_link_expense": planned_payments.eligible(tx, group.currency),
            "linked_expense_id": linked.get(tx.id),
            **mandate_notes.metadata(tx, notes),
            "id":           tx.id,
            "saltedge_id":  tx.saltedge_id,
            "date":         tx.date,
            "description":  tx.description,
            "amount":       tx.amount,
            "category":     tx.category,
            "is_professional": tx.is_professional,
            "outside_budget": tx.outside_budget,
            "is_refund": tx.is_refund,
            "budget_detail": tx.budget_detail,
            "counterpart_account": tx.counterpart_account,
            "account_name": tx.account_name,
            "is_card":      tx.is_card,
            "detail":        tx.detail,
            "bank_details":  tx.bank_details,
            "paypal_details": tx.paypal_details,
            "card_last4":    tx.card_last4,
            "card_owner":    owners.get(tx.card_last4 or ""),
            "purchase_date": tx.purchase_date,
            "source_provider": tx.source_provider,
            **profile(tx),
            "can_assign_contribution": bool(joint_forecast.receipt_amount(tx, group.currency, profile)),
            "contribution_user_id": tx.contribution_user_id,
            "transfer": tx.transfer,
            "transfer_candidates": [{"id": c.id, "merchant": c.description, "date": c.date,
                                     "account": transfer_matching.account(c)} for c in transfers.get(tx, [])],
            "paypal_id": tx.paypal_id,
            "paypal_date": tx.paypal_date,
            "bank_label": tx.bank_label,
            "manual_sources": [manual_matching.summary(src.original) for src in tx.manual_sources],
            "paypal_candidates": [{"id": w.id, "merchant": w.description, "date": w.date,
                                   "account": w.account_name} for w in matches.get(tx, [])],
            "note":          tx.note,
        }
        for tx in txs
    ]


class InstalmentLink(BaseModel):
    purchase_id: int | None


@router.put("/transactions/{loan_id}/paypal-plan")
def set_paypal_plan(loan_id: int, body: InstalmentLink, db: Session = Depends(get_db),
                    group: models.Group = Depends(get_current_group)):
    paypal_installments.associate(db, group.id, loan_id, body.purchase_id)
    return {"id": loan_id}


@router.get("/transactions/{tx_id}/manual-candidates")
def manual_candidates(tx_id: int, db: Session = Depends(get_db), group: models.Group = Depends(get_current_group)):
    row = manual_matching.lookup(db, group.id, tx_id)
    return [manual_matching.describe(other) for other in manual_matching.options(db, group.id, row)]


@router.post("/transactions/{tx_id}/manual-link/{other_id}")
def manual_link(tx_id: int, other_id: int, mode: Literal["duplicate", "transfer"],
                db: Session = Depends(get_db), group: models.Group = Depends(get_current_group)):
    return manual_matching.associate(db, group.id, tx_id, other_id, mode)


class PaypalDetails(BaseModel):
    date: datetime.date
    merchant: Annotated[str, Field(min_length=1, max_length=300)]


@router.patch("/transactions/{tx_id}/paypal-details")
def complete_paypal(tx_id: int, body: PaypalDetails, db: Session = Depends(get_db),
                    group: models.Group = Depends(get_current_group)):
    tx = db.query(models.BankTransaction).join(models.Month).filter(
        models.Month.group_id == group.id, models.BankTransaction.id == tx_id,
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    merchant = body.merchant.strip()
    if not merchant:
        raise HTTPException(status_code=422, detail="Missing merchant")
    if tx.paypal_id or (tx.source_provider and not paypal_matching.is_wallet(tx.source_provider)):
        raise HTTPException(status_code=409, detail="Not a PayPal payment")
    if bank_sync.valid_day(tx.date) and tx.description.strip():
        raise HTTPException(status_code=409, detail="Payment already complete")
    if not bank_sync.valid_day(tx.date):
        tx.date = body.date.isoformat()
    if not tx.description.strip():
        tx.description = merchant
    tx.source_provider = tx.source_provider or "PayPal"
    db.flush()
    paypal_matching.reconcile(db, group.id)
    db.commit()
    return {"updated": True}


@router.post("/transactions/{debit_id}/transfer/{credit_id}")
def match_transfer(debit_id: int, credit_id: int, db: Session = Depends(get_db),
                   group: models.Group = Depends(get_current_group)):
    tx = models.BankTransaction
    months = db.query(models.Month.id).filter_by(group_id=group.id)
    scoped = db.query(tx).filter(tx.id == debit_id, tx.month_id.in_(months))
    if not scoped.update({tx.id: tx.id}, synchronize_session=False):
        raise HTTPException(status_code=404, detail="Transaction not found")
    debit = scoped.one()
    for credit in transfer_matching.candidates(db, group.id).get(debit, []):
        if credit.id == credit_id:
            transfer_matching.merge(db, debit, credit)
            db.commit()
            return {"id": debit.id}
    raise HTTPException(status_code=409, detail="Transfer match no longer available")


@router.post("/transactions/{bank_id}/paypal/{wallet_id}")
def match_paypal(bank_id: int, wallet_id: int, db: Session = Depends(get_db),
                 group: models.Group = Depends(get_current_group)):
    tx = models.BankTransaction
    # Serialize with imports before rechecking the choice shown on the phone.
    months = db.query(models.Month.id).filter_by(group_id=group.id)
    scoped = db.query(tx).filter(tx.id == bank_id, tx.month_id.in_(months))
    if not scoped.update({tx.id: tx.id}, synchronize_session=False):
        raise HTTPException(status_code=404, detail="Transaction not found")
    bank = scoped.one()
    for wallet in paypal_matching.candidates(db, group.id).get(bank, []):
        if wallet.id == wallet_id:
            paypal_matching.merge(db, bank, wallet)
            db.commit()
            return {"id": bank.id}
    raise HTTPException(status_code=409, detail="PayPal match no longer available")


@router.post("/months/{month_id}/categorize")
def categorize_month(month_id: int, db: Session = Depends(get_db), group: models.Group = Depends(get_current_group)):
    if not db.query(models.Month).filter_by(id=month_id, group_id=group.id).first():
        raise HTTPException(status_code=404, detail="Month not found")
    pending = db.query(models.BankTransaction).filter_by(month_id=month_id, category=None)
    index = bank_sync.category_index(db, group)
    count = 0
    for tx_id, description in pending.with_entities(models.BankTransaction.id, models.BankTransaction.description).all():
        category = bank_sync.guess_category(index, description)
        if category:
            fields = {"category": category, "budget_detail": default_budget_detail(category, description)}
            count += pending.filter_by(id=tx_id).update(fields, synchronize_session=False)
    db.commit()
    return {"categorized": count}


@router.patch("/transactions/{tx_id}")
def categorize_transaction(
    tx_id: int,
    body:  CategorizeRequest,
    db:    Session       = Depends(get_db),
    group: models.Group  = Depends(get_current_group),
    actor: models.User = Depends(get_current_user),
):
    fields = body.model_dump(include={"expense_type", "expense_share", "expense_beneficiary_id"}, exclude_unset=True)
    if fields or {"contribution_user_id", "is_professional"} & body.model_fields_set:
        reimbursements.lock(db, group)
    group_month_ids = db.query(models.Month.id).filter_by(group_id=group.id).subquery()
    tx = db.query(models.BankTransaction).filter(
        models.BankTransaction.id == tx_id,
        models.BankTransaction.month_id.in_(group_month_ids),
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if fields:
        reimbursements.edit(db, group, actor, tx, fields)
    sent = body.model_fields_set
    if "transaction_label" in sent:
        tx.transaction_label = (body.transaction_label or "").strip() or None
    if "merchant_alias" in sent:
        merchant_aliases.save(db, group, tx, body.merchant_alias)
    if "mandate_note" in sent:
        mandate_notes.save(db, group, tx, body.mandate_note)
    if "contribution_user_id" in sent:
        uid = body.contribution_user_id
        if uid is not None:
            if uid not in (group.user1_id, group.user2_id):
                raise HTTPException(422, "Unknown household member")
            if ("category" in sent and body.category and body.category not in transfer_matching.CATEGORIES
                    or body.is_refund or not joint_forecast.receipt_amount(tx, group.currency, account_profiles.member_profile(db, group))):
                raise HTTPException(422, "Choose an incoming transfer on the joint account")
        tx.contribution_user_id = uid
    if sent and sent <= {"transaction_label", "merchant_alias", "mandate_note", "contribution_user_id"}:
        db.commit()
        return {"id": tx.id, "category": tx.category, "note": tx.note, "also_categorized": 0}
    category = body.category if "category" in sent else tx.category
    role = category_group(category)
    if tx.transfer_id and role != "transfer":
        raise HTTPException(400, "A matched transfer must remain an internal transfer")
    if body.is_refund and (tx.amount >= 0 or role != "expense"):
        raise HTTPException(400, "A refund requires an incoming payment and an expense category")
    if body.budget_detail and body.budget_detail not in SUBCATEGORIES.get(category, ()):
        raise HTTPException(400, "Invalid subcategory")
    if body.counterpart_account and role != "transfer":
        raise HTTPException(400, "A counterpart account requires an internal transfer")
    if "budget_detail" in sent or category != tx.category:
        tx.budget_detail = body.budget_detail
    if "counterpart_account" in sent or role != "transfer":
        tx.counterpart_account = (body.counterpart_account or "").strip() or None
    if "is_refund" in sent or role != "expense":
        tx.is_refund = body.is_refund
    if "is_professional" in sent:
        if body.is_professional and not tx.is_professional and (
                tx.amount <= 0 or tx.transfer_id or tx.paypal_purchase_id or role != "expense"
                or (transfer_matching.currency(tx) or group.currency) != group.currency):
            raise HTTPException(422, "Choose a booked expense in the household currency")
        tx.is_professional = body.is_professional
    if "note" in sent:
        tx.note = (body.note or "").strip() or None
    # Les autres transactions du même commerçant encore sans catégorie suivent (« EPICERIE CENTRE » une fois pour toutes)
    also = 0
    key = bank_sync.merchant_key(tx.description)
    if "category" in sent:
        tx.category = body.category
        if body.category and body.category not in transfer_matching.CATEGORIES:
            tx.contribution_user_id = None
    if "category" in sent and body.category and key:
        for other in db.query(models.BankTransaction).filter(
            models.BankTransaction.month_id.in_(group_month_ids),
            models.BankTransaction.category.is_(None),
            models.BankTransaction.id != tx.id,
        ).all():
            if (not other.transfer_id and (other.amount < 0) == (tx.amount < 0)
                    and bank_sync.merchant_key(other.description) == key):
                other.category = body.category
                also += 1
    result = {"id": tx.id, "category": tx.category, "note": tx.note, "also_categorized": also}
    if "category" in sent and body.category in transfer_matching.CATEGORIES:
        db.flush()
        transfer_matching.reconcile(db, group.id)
    db.commit()
    return result


@router.delete("/transactions/{tx_id}", status_code=204)
def delete_transaction(
    tx_id: int,
    db:    Session       = Depends(get_db),
    group: models.Group  = Depends(get_current_group),
):
    group_month_ids = db.query(models.Month.id).filter_by(group_id=group.id).subquery()
    tx = db.query(models.BankTransaction).filter(
        models.BankTransaction.id == tx_id,
        models.BankTransaction.month_id.in_(group_month_ids),
    ).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    db.delete(tx)
    db.commit()


class ContributionAmount(BaseModel):
    cents: Annotated[int, Field(strict=True, ge=0, le=99999999999)]


@router.put("/months/{month_id}/contributions/{user_id}")
def update_contribution(month_id: int, user_id: int, body: ContributionAmount, db: Session = Depends(get_db),
                        group: models.Group = Depends(get_current_group)):
    month = db.query(models.Month).filter_by(id=month_id, group_id=group.id).first()
    if not month or user_id not in (group.user1_id, group.user2_id):
        raise HTTPException(404, "Month or member not found")
    joint_forecast.set_target(db, month, user_id, body.cents)
    result, _ = joint_forecast.forecast(db, group, month, month.bank_transactions)
    db.commit()
    return result


@router.get("/months/{month_id}/budget-vs-actual")
def budget_vs_actual(
    month_id: int,
    db:    Session       = Depends(get_db),
    group: models.Group  = Depends(get_current_group),
):
    month = db.query(models.Month).filter_by(id=month_id, group_id=group.id).first()
    if not month:
        raise HTTPException(status_code=404, detail="Month not found")

    categories = db.query(models.Category).filter_by(group_id=group.id).order_by(
        models.Category.sort_order
    ).all()
    cat_map = {c.name: {"icon": c.icon, "color": c.color} for c in categories}

    budget: dict[str, float] = {}
    for charge in month.charges:
        budget[charge.category] = budget.get(charge.category, 0.0) + charge.amount

    actual: dict[str, float] = {}
    txs = db.query(models.BankTransaction).filter_by(month_id=month_id).all()
    forecast, funding_ids = joint_forecast.forecast(db, group, month, txs)
    for tx in txs:
        if tx.counts_as_spending and tx.category:
            actual[tx.category] = actual.get(tx.category, 0.0) + tx.amount

    # Si pas de transactions bancaires, utiliser les actual_amount saisis manuellement
    if not txs:
        for charge in month.charges:
            if charge.actual_amount is not None:
                actual[charge.category] = actual.get(charge.category, 0.0) + charge.actual_amount

    all_cats = sorted(set(budget.keys()) | set(actual.keys()))
    result = []
    for cat in all_cats:
        b    = round(budget.get(cat, 0.0), 2)
        a    = round(actual.get(cat, 0.0), 2)
        meta = cat_map.get(cat, {"icon": "📦", "color": "#94a3b8"})
        result.append({
            "category": cat,
            "icon":     meta["icon"],
            "color":    meta["color"],
            "budget":   b,
            "actual":   a,
            "delta":    round(a - b, 2),
        })

    uncategorized = round(sum(tx.amount for tx in txs if not tx.outside_budget and not tx.category and not tx.paypal_purchase_id and tx.id not in funding_ids), 2)
    return {
        "joint_forecast": forecast,
        "category_spending": spending.by_category(db, group, month, txs, funding_ids, cat_map),
        "rows":          result,
        "income": round(-sum(tx.amount for tx in txs if not tx.outside_budget and not tx.paypal_purchase_id and category_group(tx.category) == "income"), 2),
        "total_budget":  round(sum(r["budget"] for r in result), 2),
        # Le réel compte aussi ce qui n'est pas encore catégorisé : sinon le total paraît sous le budget
        "total_actual":  round(sum(r["actual"] for r in result) + uncategorized, 2),
        "uncategorized": uncategorized,
        "uncategorized_count": sum(1 for tx in txs if not tx.outside_budget and not tx.category and not tx.paypal_purchase_id),
        "has_transactions": bool(txs),
        "first_date": min((tx.date for tx in txs), default=None),
        "last_date": max((tx.date for tx in txs), default=None),
    }


SUGGEST_LOOKBACK = 3      # mois précédents regardés
SUGGEST_MIN_OVER = 2      # dont au moins 2 au-dessus du budget de leur mois


def _cat_sums(rows) -> dict:
    out: dict[str, float] = {}
    for r in rows:
        if r.category:
            out[r.category] = out.get(r.category, 0.0) + r.amount
    return out


@router.get("/months/{month_id}/budget-suggestions")
def budget_suggestions(
    month_id: int,
    db:    Session       = Depends(get_db),
    group: models.Group  = Depends(get_current_group),
):
    """Catégories dont le réel dépasse le budget dans au moins 2 des 3 derniers mois importés, et dont la moyenne
    dépasse encore le budget du mois. La moyenne est un repère : le nouveau budget, c'est le couple qui le choisit.
    Un mois exceptionnel seul ne déclenche rien."""
    month = db.query(models.Month).filter_by(id=month_id, group_id=group.id).first()
    if not month:
        raise HTTPException(status_code=404, detail="Month not found")

    earlier = db.query(models.Month).filter_by(group_id=group.id).filter(
        (models.Month.year < month.year) |
        ((models.Month.year == month.year) & (models.Month.month < month.month))
    ).order_by(models.Month.year.desc(), models.Month.month.desc()).all()
    # Seuls les mois avec des opérations importées disent ce qui a vraiment été dépensé
    history = [m for m in earlier if m.bank_transactions][:SUGGEST_LOOKBACK]
    if len(history) < SUGGEST_MIN_OVER:
        return {"rows": []}
    history.reverse()   # du plus ancien au plus récent, pour l'affichage

    planned = _cat_sums(month.charges)
    past = [(m, _cat_sums(m.charges), _cat_sums(tx for tx in m.bank_transactions if tx.counts_as_spending)) for m in history]
    cat_meta = {c.name: c for c in db.query(models.Category).filter_by(group_id=group.id).all()}

    rows = []
    for cat, budget in planned.items():
        if budget <= 0:
            continue
        actuals = [a.get(cat, 0.0) for _, _, a in past]
        over = sum(1 for _, b, a in past
                   if a.get(cat, 0.0) > b.get(cat, 0.0) * 1.1 and a.get(cat, 0.0) - b.get(cat, 0.0) >= 20)
        average = sum(actuals) / len(actuals)
        if over < SUGGEST_MIN_OVER or average <= budget * 1.1 or average - budget < 20:
            continue
        # Le changement ira sur la plus grosse dépense simple de la catégorie (« Courses »), jamais sur un paiement en plusieurs fois
        target = max((c for c in month.charges if c.category == cat and c.installments_total <= 1),
                     key=lambda c: c.amount, default=None)
        meta = cat_meta.get(cat)
        rows.append({
            "category":     cat,
            "color":        meta.color if meta else "#94a3b8",
            "budget":       round(budget, 2),
            "average":      round(average, 2),
            "months":       [{"label": m.label, "year": m.year, "month": m.month, "budget": round(b.get(cat, 0.0), 2), "actual": round(a.get(cat, 0.0), 2)}
                             for m, b, a in past],
            "charge_id":    target.id if target else None,
            "charge_label": target.label if target else None,
            "charge_amount": target.amount if target else None,
        })
    rows.sort(key=lambda r: r["average"] - r["budget"], reverse=True)
    return {"rows": rows}
