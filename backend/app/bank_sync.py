"""Transactions bancaires : lecture chez Enable Banking, reconnaissance du commerçant, import automatique.

Partagé par l'écran d'import (routers/bank.py) et la tâche du matin (scheduler.py)."""
import datetime
import hashlib
import json
import logging
import re
import unicodedata
import time
from collections import Counter

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from . import card_reimports, account_profiles, mandate_notes, models, enablebanking, bpri_details, bank_categories, paypal_matching, transfer_matching

logger = logging.getLogger(__name__)

# Jours en début de mois pendant lesquels l'import automatique complète aussi le mois précédent :
# la banque enregistre parfois un achat de fin de mois quelques jours plus tard.
PREVIOUS_MONTH_DAYS = 5


def _eur_fr(s: str) -> str:
    return s.strip().rstrip("E").strip() + " €"


def remittance_detail(lines: list, account_name: str = "") -> str | None:
    """Les lignes après le libellé, quand elles disent quelque chose :
    « Provision charges 01/10/2026 », « Box Fibre », et pour une échéance de prêt
    « DONT CAP 321,09 ASS. 45,67E » + « INT. 123,45 COM. 0,00E » -> « Capital 321,09 € · assurance 45,67 € · intérêts 123,45 € ».
    Écarte les simples références (« 1234567890123 PAYPAL », « A1234B000001234C000000123 ») et le nom du titulaire."""
    joined = " ".join(lines)
    loan = re.findall(r'(CAP|ASS|INT|COM)\.?\s+(\d[\d\s]*,\d{2})E?', joined)
    if loan:
        names = {"CAP": "Capital", "ASS": "assurance", "INT": "intérêts", "COM": "commission"}
        parts = [f"{names[k]} {_eur_fr(v)}" for k, v in loan if v.replace(" ", "") != "0,00"]
        return " · ".join(parts).capitalize() if parts else None
    holder = {w for w in re.split(r"\W+", (account_name or "").upper()) if len(w) >= 4}
    for line in lines:
        words = line.split()
        if re.search(r"\b(RUM|ICS)\s*:", line, re.I):
            continue                                  # « RUM:XX123456789SEPA/ICS:FR00ZZZ0 » : références du mandat SEPA
        if not words or (all(w.isalpha() for w in words) and any(w.upper() in holder for w in words)):
            continue                                  # « DUPONT               JEAN » : le titulaire
        kept = [w for w in words if not re.fullmatch(r"[A-Z0-9]*\d[A-Z0-9]{5,}", w, re.I)]  # numéros de référence
        if kept and kept[-1].upper() in {"PAYPAL"} and len(kept) == 1:
            continue
        text = " ".join(kept)
        if sum(ch.isalpha() for ch in text) >= 3:
            return text[:120]
    return None


def parse_transaction(tx: dict, account: models.BankAccount) -> dict:
    """Transaction au format Enable Banking -> format de l'écran d'import."""
    raw_amount = tx.get("transaction_amount", {}).get("amount") or tx.get("amount") or 0
    amount = float(raw_amount)
    # Enable Banking : credit_debit_indicator = DBIT ou CRDT
    indicator = tx.get("credit_debit_indicator", "")
    is_debit = indicator == "DBIT" if indicator else amount < 0

    # remittance_information est une liste ; on écarte la référence carte (« 210326 CB****1111 »)
    # et la ligne de change (« 5,40EUR 1 EURO = 1,000000 »)
    remittance = tx.get("remittance_information") or []
    card_last4 = purchase_date = detail = None
    if isinstance(remittance, list):
        is_card = any(re.match(r'^\d{6}\s+CB\*', r) for r in remittance if r)
        for r in remittance:
            m = re.match(r'^(\d{2})(\d{2})(\d{2})\s+CB\*+(\d{4})', r or "")
            if m:
                purchase_date = f"20{m.group(3)}-{m.group(2)}-{m.group(1)}"
                card_last4 = m.group(4)
        cleaned = [r for r in remittance if r and not re.match(r'^\d{6}\s+CB\*', r) and "EUR" not in r]
        description = cleaned[0] if cleaned else " / ".join(r for r in remittance if r)
        if not is_card:
            detail = remittance_detail(cleaned[1:], account.name)
    else:
        is_card = False
        description = str(remittance)

    # transaction_id peut être null : entry_reference à défaut
    tx_id = tx.get("transaction_id") or tx.get("entry_reference") or tx.get("id") or ""
    return {
        "id":           str(tx_id),
        "date":         tx.get("booking_date") or tx.get("value_date") or tx.get("date", ""),
        "description":  description,
        "amount":       abs(amount),
        "is_debit":     is_debit,
        "is_card":      is_card,
        "detail":       detail,
        "card_last4":   card_last4,
        "purchase_date": purchase_date,
        "currency":     tx.get("transaction_amount", {}).get("currency") or tx.get("currency", "EUR"),
        "account_name": account.name,
        "account_id":   str(account.id),
    }


def _fallback_id(group_scope, account_hash, parsed, remittance, occurrences):
    # La date comptable et le compte délimitent les occurrences : le résultat reste le
    # même pour la lecture d'un jour, du mois ou d'une période à cheval sur deux mois.
    fields = [group_scope, account_hash, parsed["date"], parsed["amount"],
              parsed["currency"], parsed["is_debit"], remittance]
    digest = hashlib.sha256(json.dumps(fields, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    occurrences[digest] += 1
    return f"eb1:{digest}:{occurrences[digest]}"


def valid_day(value):
    try:
        return datetime.date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def paypal_fields(tx, parsed):
    party = tx.get("creditor" if parsed["is_debit"] else "debtor") or {}
    merchant = (party.get("name") or "").strip()
    if merchant and not paypal_matching.is_wallet(merchant):
        parsed["description"] = merchant[:300]
    for key in ("transaction_date", "booking_date", "value_date", "date"):
        value = tx.get(key)
        if isinstance(value, str):
            try:
                parsed["date"] = datetime.date.fromisoformat(value.split("T")[0]).isoformat()
                return
            except ValueError:
                continue
    parsed["date"] = ""



BANK_DETAIL_FIELDS = (
    "bank_transaction_code.description",
    "bank_transaction_code.code",
    "bank_transaction_code.sub_code",
    "booking_date",
    "value_date",
    "transaction_date",
    "credit_debit_indicator",
    "status",
    "transaction_amount.amount",
    "transaction_amount.currency",
    "creditor.name",
    "creditor_account.iban",
    "debtor.name",
    "debtor_account.iban",
    "remittance_information",
    "note",
    "entry_reference",
    "end_to_end_id",
    "reference_number",
    "reference_number_schema",
    "merchant_category_code",
    "balance_after_transaction.amount",
    "balance_after_transaction.currency",
    "exchange_rate.instructed_amount.amount",
    "exchange_rate.instructed_amount.currency",
    "exchange_rate.exchange_rate",
    "exchange_rate.unit_currency",
    "exchange_rate.rate_type",
    "exchange_rate.contract_identification",
)


def bank_details(transaction):
    details = {}
    for path in BANK_DETAIL_FIELDS:
        value = transaction
        for key in path.split("."):
            value = value.get(key) if isinstance(value, dict) else None
        if isinstance(value, list):
            value = "\n".join(line.strip() for line in value if isinstance(line, str) and line.strip())
        if value is None or not str(value).strip():
            continue
        value = str(value).strip()
        if path.endswith(".iban"):
            value = "•••• " + value.replace(" ", "")[-4:]
        details[path] = value[:2000]
    return details

def supports_bank_details(provider):
    return bpri_details.supported(provider) or paypal_matching.is_wallet(provider) or bool(
        re.search(r"\b(?:N26|LCL|Cr[eé]dit Lyonnais)\b", provider or "", re.I)
    )


def n26_fields(tx, parsed):
    party = tx.get("creditor" if parsed["is_debit"] else "debtor") or {}
    name = (party.get("name") or "").strip()
    note = (tx.get("note") or "").strip()
    labels = [name, parsed["description"].strip(), note, parsed["detail"]]
    distinct = list(dict.fromkeys(label for label in labels if label))
    parsed["description"] = distinct[0][:300] if distinct else ""
    parsed["detail"] = " · ".join(distinct[1:])[:200] or None


def fetch_transactions(db: Session, conn: models.BankConnection, from_date: str, to_date: str = None,
                       psu_headers: dict = None) -> list:
    """Transactions des comptes activés de la connexion, les plus récentes d'abord.
    psu_headers : à passer quand l'utilisateur est devant l'écran (lecture non comptée par la banque)."""
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    if from_date > today:
        return []
    # La borne de fin est inclusive. Pour le mois en cours, la banque
    # fournit ses dernières opérations disponibles si on omet cette borne.
    if to_date and to_date >= today:
        to_date = None
    accounts = db.query(models.BankAccount).filter_by(connection_id=conn.id, enabled=True).all()
    result = []
    account_hashes = None
    occurrences = Counter()
    is_paypal = paypal_matching.is_wallet(conn.provider_name)
    is_n26 = re.match(r"^N26\b", conn.provider_name or "", re.I) is not None
    is_bpri = bpri_details.supported(conn.provider_name)
    include_details = supports_bank_details(conn.provider_name)
    enrich = paypal_fields if is_paypal else n26_fields
    fetch_detail = bool(psu_headers) and (is_paypal or is_n26)
    detail_deadline = time.monotonic() + 15
    for account in accounts:
        for tx in enablebanking.get_transactions(account.saltedge_account_id, from_date, to_date, psu_headers):
            # Seulement les opérations passées : une opération en attente (PDNG) change de numéro une fois
            # passée, elle serait importée deux fois (un péage vu en double, puis en triple)
            if tx.get("status", "BOOK") != "BOOK":
                continue
            parsed = parse_transaction(tx, account)
            if not parsed["id"].strip():
                if account_hashes is None:
                    session = enablebanking.get_session(conn.saltedge_connection_id)
                    account_hashes = {a["uid"]: a["identification_hash"] for a in session["accounts_data"]}
                    group_id = db.query(models.Group.id).filter(
                        (models.Group.user1_id == conn.user_id) | (models.Group.user2_id == conn.user_id)
                    ).scalar()
                    group_scope = group_id if group_id is not None else f"user:{conn.user_id}"
                account_hash = account_hashes.get(account.saltedge_account_id)
                if not account_hash:
                    raise ValueError("Missing stable account identification for bank import")
                parsed["id"] = _fallback_id(group_scope, account_hash, parsed,
                                            tx.get("remittance_information") or [], occurrences)
            # Keep the original fallback ID, even if a later read supplies a better date.
            if include_details:
                parsed["bank_details"] = bpri_details.extract(tx) if is_bpri else bank_details(tx)
            if is_paypal or is_n26:
                enrich(tx, parsed)
                if (fetch_detail and time.monotonic() < detail_deadline and tx.get("transaction_id")
                        and (not parsed["date"] or not parsed["description"].strip())):
                    try:
                        detail = enablebanking.get_transaction_detail(account.saltedge_account_id, tx["transaction_id"], psu_headers)
                    except enablebanking.httpx.HTTPStatusError as exc:
                        fetch_detail = exc.response.status_code == 404
                    except enablebanking.httpx.HTTPError:
                        fetch_detail = False
                    else:
                        richer = {**tx, **{k: v for k, v in detail.items() if v}}
                        enriched = parse_transaction(richer, account)
                        enrich(richer, enriched)
                        parsed["bank_details"].update(bank_details(richer))
                        for field in (("description", "date") if is_paypal else ("description", "detail")):
                            parsed[field] = enriched[field] or parsed[field]
            result.append(parsed)
    result.sort(key=lambda x: x["date"], reverse=True)
    return result


def is_generic(description: str) -> bool:
    return bool(bank_categories.INTERMEDIARY.match(bank_categories.normalized_label(description))) or "PAYPAL" in merchant_key(description, raw=True)


# Un virement (« VIR M ALEX MARTIN ») n'a pas de commerçant : chacun a son motif (un remboursement de dentiste,
# puis d'une lampe) ; jamais de catégorie devinée ni recopiée d'un virement à l'autre (2026-10-22)
def is_transfer(description: str) -> bool:
    return bool(bank_categories.TRANSFER.match(bank_categories.normalized_label(description)))


def merchant_key(description: str, raw: bool = False) -> str:
    """Le commerçant derrière un libellé, pour reconnaître un même achat d'un mois à l'autre.

    Paiement par carte : 15 caractères de commerçant, puis le pays ou le département, puis la ville
    (« HYPER DEMO     FR DEMOVILLE », « EPICERIE CENTRE99DEMOVILLE ») -> « HYPER DEMO », « EPICERIE CENTRE ».
    Prélèvement : « PRLV SEPA Energie clients » -> « ENERGIE CLIENTS ». Sinon le libellé entier."""
    s = unicodedata.normalize("NFD", description or "")
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").upper()
    if raw:
        return s
    if is_generic(description) or is_transfer(description):
        return ""
    label = bank_categories.normalized_label(s)
    rule = bank_categories.match_rule(label)
    if rule:
        # Une boucherie identifiée par son activité peut être un commerce différent.
        return label if rule[0] == "BOUCHERIE" else rule[0]
    if s.startswith(("CB ", "CRV*")):
        return label
    if s.startswith("PRLV SEPA "):
        s = s[len("PRLV SEPA "):]
    elif len(s) > 17 and re.match(r"[A-Z]{2}|\d{2}", s[15:17]):
        s = s[:15]
    return re.sub(r"\s+", " ", s).strip()


def merchant_group(description: str, is_card: bool = None, detail: str = None) -> tuple:
    """(clé, nom affiché, genre) d'un commerçant, pour regrouper ses opérations dans l'Historique.
    Même découpe que merchant_key, sur le libellé d'origine (accents et casse gardés), et le nom raccourci
    seulement pour un paiement par carte quand on le sait (is_card) ; un virement est nommé par son motif
    (detail, « Rembours dentiste »), sinon par son libellé ; PayPal est un seul commerçant."""
    desc = re.sub(r"\s+", " ", (description or "").strip())
    if is_transfer(desc):
        return f"{merchant_key(desc, raw=True)}|{detail or ''}", detail or desc, "transfer"
    if is_generic(desc):
        provider = bank_categories.INTERMEDIARY.match(bank_categories.normalized_label(desc))
        key = provider.group(1) if provider else "PAYPAL"
        return key, {"PAYPAL": "PayPal", "SWILE": "Swile", "SUMUP": "SumUp"}[key], "debit"
    key = merchant_key(description)          # libellé d'origine : la découpe compte les espaces
    if (description or "").startswith("PRLV SEPA "):
        return key, desc[len("PRLV SEPA "):].strip(), "debit"
    s = description or ""
    card = is_card if is_card is not None else bool(len(s) > 17 and re.match(r"[A-Z]{2}|\d{2}", merchant_key(s, raw=True)[15:17]))
    if card:          # « EPICERIE CENTREFR DEMOVILLE » -> « EPICERIE CENTRE » ; un libellé court reste entier
        return key, re.sub(r"\s+", " ", s[:15]).strip() if len(s) > 17 else desc, "card"
    return key, desc, "other"


def category_keys(tx, identified):
    """Prefer a complete mandate on its account over any changing statement text."""
    label = tx.description
    if not (label or "").strip() or tx.transfer_id or is_generic(label) or is_transfer(label):
        return ()
    mandate = None if tx.paypal_id else mandate_notes.identity(tx)
    if mandate:
        details = tx.bank_details or {}
        if any(is_generic(text) for text in (tx.detail, details.get("creditor.name"),
                                             details.get("remittance_information")) if text):
            return ()
        return (("mandate", account_profiles.account_key(tx, identified), *mandate),)
    # This bank heading is shared by unrelated creditors.
    if paypal_matching.LCL_DIRECT_DEBIT.match(label.strip()):
        return ()
    direction = tx.amount < 0
    merchant = merchant_key(label)
    if not merchant:
        return ()
    return (("exact", direction, label), ("merchant", direction, merchant))


def category_index(db: Session, group: models.Group):
    names = {c.name for c in db.query(models.Category).filter_by(group_id=group.id, archived=False)}
    _, identified = account_profiles.catalog(db, group)
    learned = {}
    past = (db.query(models.BankTransaction).join(models.Month)
            .filter(models.Month.group_id == group.id, models.BankTransaction.category.in_(names))
            .order_by(models.BankTransaction.date.desc(), models.BankTransaction.id.desc()))
    for tx in past:
        detail = tx.budget_detail if tx.budget_detail in bank_categories.SUBCATEGORIES.get(tx.category, ()) else None
        for key in category_keys(tx, identified):
            learned.setdefault(key, (tx.category, detail))
    return learned, names, identified


def guess_classification(index, tx):
    learned, names, identified = index
    keys = category_keys(tx, identified)
    for key in keys:
        if key in learned:
            category, detail = learned[key]
            return category, detail or bank_categories.default_budget_detail(category, tx.description)
    if keys:
        rule = bank_categories.match_rule(bank_categories.normalized_label(tx.description))
        if rule:
            category = next((name for name in rule[1] if name in names), None)
            return category, bank_categories.default_budget_detail(category, tx.description)
    return None, None


def add_transactions(db: Session, group: models.Group, month: models.Month, items: list, connection=None) -> dict:
    """Enregistre des transactions dans un mois, sans doublon, avec la catégorie devinée.
    items : dicts avec saltedge_id, date, description, amount, account_name, is_card, is_debit."""
    lcl = connection and re.search(r"\b(?:LCL|Cr[eé]dit Lyonnais)\b", connection.provider_name or "", re.I)
    if connection and items and (lcl or any(not item.get("is_debit", True) for item in items)):
        # Obtain the SQLite write lock before reading aliases or asking the user to confirm a match.
        db.query(models.Group).filter_by(id=group.id).update(
            {models.Group.id: models.Group.id}, synchronize_session=False)
    source_ids = {key for key, in db.query(models.ManualSource.import_id)
                  .join(models.BankTransaction).join(models.Month)
                  .filter(models.Month.group_id == group.id).all()}
    retained = [item for item in items if item["saltedge_id"] not in source_ids]
    skipped_sources = len(items) - len(retained)
    items = retained
    resolved, pending = transfer_matching.credit_reimports(db, group, connection, items)
    review = []
    index = category_index(db, group)
    account_keys = {}
    if connection and any(item.get("account_id") for item in items):
        account_keys = {str(a.id): a.profile_key for a in db.query(models.BankAccount).filter_by(connection_id=connection.id)}
    imported = auto_categorized = 0
    skipped = skipped_sources
    for tx in items:
        if tx["saltedge_id"] in source_ids:
            skipped += 1
            continue
        if db.query(models.BankTransaction.id).filter_by(transfer_id=tx["saltedge_id"]).first():
            skipped += 1
            continue
        values = dict(
            month_id=month.id,
            saltedge_id=tx["saltedge_id"],
            date=tx["date"],
            description=tx["description"],
            # Dépense en positif ; un remboursement reçu en négatif, pour qu'il diminue le réel
            amount=abs(tx["amount"]) if tx.get("is_debit", True) else -abs(tx["amount"]),
            account_name=tx["account_name"],
            is_card=tx.get("is_card", False),
            detail=tx.get("detail"),
            card_last4=tx.get("card_last4"),
            purchase_date=tx.get("purchase_date"),
        )
        table = models.BankTransaction.__table__
        # Keep both import identifiers valid after the wallet row is folded into the bank debit.
        provenance = {}
        if connection:
            provenance = dict(source_provider=connection.provider_name, source_user_id=connection.user_id,
                              source_currency=tx.get("currency"))
            account_key = account_keys.get(str(tx.get("account_id")))
            if account_key:
                provenance["source_account_key"] = account_key
                db.execute(table.update().where(table.c.month_id == month.id, table.c.saltedge_id == tx["saltedge_id"],
                    table.c.source_user_id == connection.user_id, table.c.source_provider == connection.provider_name,
                    table.c.source_account_key.is_(None)).values(source_account_key=account_key))
            backfill = dict(provenance)
            if paypal_matching.is_wallet(connection.provider_name) and tx["description"]:
                backfill["description"] = tx["description"]
            db.execute(table.update().where(table.c.month_id == month.id,
                       table.c.saltedge_id == tx["saltedge_id"], table.c.source_provider.is_(None))
                       .values(**backfill))
            if paypal_matching.is_wallet(connection.provider_name):
                existing = db.query(models.BankTransaction).filter_by(
                    month_id=month.id, saltedge_id=tx["saltedge_id"],
                    source_user_id=connection.user_id, source_provider=connection.provider_name,
                ).first()
                if existing and not existing.paypal_id:
                    if valid_day(tx["date"]) and not valid_day(existing.date):
                        existing.date = tx["date"]
                    if tx["description"].strip() and not existing.description.strip():
                        existing.description = tx["description"].strip()
                    db.flush()
        details = {}
        if connection and supports_bank_details(connection.provider_name) and tx.get("bank_details"):
            if bpri_details.supported(connection.provider_name):
                for key, value in tx["bank_details"].items():
                    cleaned = bpri_details.clean_field(key, value)
                    if cleaned is not None:
                        details[key] = cleaned
            else:
                details = {key: tx["bank_details"][key] for key in BANK_DETAIL_FIELDS if key in tx["bank_details"]}
                for key in ("creditor_account.iban", "debtor_account.iban"):
                    if key in details:
                        details[key] = "•••• " + details[key].replace(" ", "")[-4:]
        linked = db.query(models.BankTransaction).filter_by(paypal_id=tx["saltedge_id"]).first()
        if linked:
            if (details and paypal_matching.is_wallet(connection.provider_name)
                    and linked.month.group_id == group.id
                    and linked.source_user_id == connection.user_id and not linked.paypal_details):
                linked.paypal_details = details
            skipped += 1
            continue
        if details:
            values["bank_details"] = details
            update = table.update().where(
                table.c.month_id == month.id, table.c.saltedge_id == tx["saltedge_id"],
                table.c.source_user_id == connection.user_id, table.c.source_provider == connection.provider_name,
            )
            if bpri_details.supported(connection.provider_name):
                merged = func.json_patch(func.coalesce(table.c.bank_details, "{}"), json.dumps(details))
                db.execute(update.values(bank_details=merged))
            else:
                db.execute(update.where(table.c.bank_details.is_(None)).values(bank_details=details))
        key = tx["saltedge_id"]
        if key in resolved or key in pending:
            if db.query(models.BankTransaction.id).filter_by(saltedge_id=key).first():
                skipped += 1
                continue
            if key in pending:
                review.append({"id": key, "options": [
                    {"id": row.id, "account": row.account_name, "description": row.transfer["description"]}
                    for row in pending[key]]})
                continue
            row = resolved[key]
            aliases = list(row.transfer.get("credit_aliases", []))
            alias = {"id": key, "provider": connection.provider_name, "user_id": connection.user_id}
            if alias not in aliases:
                aliases.append(alias)
            row.transfer = {**row.transfer, "credit_aliases": aliases,
                            "bank_details": {**(row.transfer.get("bank_details") or {}), **details}}
            skipped += 1
            continue
        if tx["saltedge_id"].startswith("eb1:"):
            # L'ancien import du matin a pu enregistrer une ligne avec un identifiant vide.
            # Réparer la ligne sur correspondance, en gardant sa note et sa catégorie.
            match = {k: v for k, v in values.items() if k not in ("saltedge_id", "category", "bank_details", "budget_detail")}
            table = models.BankTransaction.__table__
            repaired = db.execute(table.update().prefix_with("OR IGNORE")
                                  .where(table.c.saltedge_id == "", *(table.c[k] == v for k, v in match.items()))
                                  .values(saltedge_id=tx["saltedge_id"], **provenance,
                                          **({"bank_details": values["bank_details"]} if "bank_details" in values else {})))
            if repaired.rowcount:
                skipped += 1
                continue
        values.update(provenance)
        choice = tx.get("match_card_id")
        if lcl and choice != 0:
            options = card_reimports.candidates(db, values)
            if options and choice is None:
                review.append({"id": key, "kind": "card", "options": [
                    {"id": row.id, "account": row.account_name, "description": row.description,
                     "category": row.category} for row in options]})
                continue
            if choice is not None:
                keeper = next((row for row in options if row.id == choice), None)
                if keeper is None:
                    # An idempotent retry may arrive after a separate import.
                    if db.query(models.BankTransaction.id).filter_by(saltedge_id=key).first():
                        skipped += 1
                        continue
                    raise HTTPException(409, "Card match no longer available")
                db.add(models.ManualSource(transaction_id=keeper.id, import_id=key, original=values.copy()))
                source_ids.add(key)
                skipped += 1
                continue
        category, detail = guess_classification(index, models.BankTransaction(**values))
        values.update(category=category, budget_detail=detail)
        outcome = db.execute(insert(models.BankTransaction).values(**values).on_conflict_do_nothing(
            index_elements=["saltedge_id"]))
        if outcome.rowcount:
            imported += 1
            auto_categorized += bool(category)
        else:
            skipped += 1
    if connection and items:
        paypal_matching.reconcile(db, group.id)
        db.flush()
        transfer_matching.reconcile(db, group.id)
    db.commit()
    return {"imported": imported, "skipped": skipped, "auto_categorized": auto_categorized,
            **({"review": review} if review else {})}


def auto_import(db: Session, today: datetime.date = None, only: set = None) -> list:
    """Import du matin : pour chaque connexion bancaire active, les opérations comptabilisées du mois en cours (et du mois
    précédent les premiers jours) vont dans le mois correspondant s'il est créé. Mêmes règles que l'écran
    d'import : débits et crédits, sans doublon, catégorie devinée.
    Une seule lecture par compte, toute la période d'un coup : la banque n'en sert qu'environ 4 par jour
    sans l'utilisateur. Une banque en erreur (accès expiré, quota atteint…) n'empêche pas les autres.
    only : identifiants de connexion à relire (nouvel essai de midi), toutes sinon."""
    today = today or datetime.date.today()
    first = today.replace(day=1)
    if today.day <= PREVIOUS_MONTH_DAYS:
        first = (first - datetime.timedelta(days=1)).replace(day=1)
    report = []
    for conn in db.query(models.BankConnection).filter_by(status="active").all():
        if only is not None and conn.id not in only:
            continue
        group = db.query(models.Group).filter(
            (models.Group.user1_id == conn.user_id) | (models.Group.user2_id == conn.user_id)
        ).first()
        if not group or not conn.saltedge_connection_id:
            continue
        months = {f"{m.year:04d}-{m.month:02d}": m for m in db.query(models.Month).filter_by(group_id=group.id).all()
                  if (first.year, first.month) <= (m.year, m.month) <= (today.year, today.month)}
        if not months:
            continue
        try:
            txs = fetch_transactions(db, conn, first.isoformat(), today.isoformat())
        except Exception as exc:
            logger.warning("Import automatique : banque injoignable (%s)", exc)
            report.append({"connection_id": conn.id, "user_id": conn.user_id, "error": str(exc)})
            continue
        for ym, month in sorted(months.items(), reverse=True):
            items = [{**t, "saltedge_id": t["id"]} for t in txs if t["date"][:7] == ym]
            res = add_transactions(db, group, month, items, conn)
            logger.info("Import automatique, %s : %d nouvelles, %d à vérifier",
                        month.label, res["imported"], len(res.get("review", [])))
            report.append({"connection_id": conn.id, "user_id": conn.user_id, "group_id": group.id, "month_id": month.id,
                           "month": month.label, **res})
    return report
