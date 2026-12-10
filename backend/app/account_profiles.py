"""Display preferences for a specific account in a household."""
import hashlib
import json
from collections import defaultdict

from . import models


def signature(user_id, provider, name):
    return user_id, (provider or "").strip().casefold(), (name or "").strip().casefold()


def legacy_key(sig):
    return hashlib.sha256(json.dumps(sig).encode()).hexdigest()


def catalog(db, group, viewer_id=None):
    """Keep ambiguous legacy history separate from identified accounts."""
    tx = models.BankTransaction
    sources = db.query(tx.source_account_key, tx.source_user_id, tx.source_provider, tx.account_name).join(
        models.Month).filter(models.Month.group_id == group.id).distinct()
    identified = defaultdict(set)
    rows = {}
    legacy = []
    def add(key, uid, provider, name, live_id=None):
        sig = signature(uid, provider, name)
        if key:
            identified[sig].add(key)
            rows[key] = dict(key=key, provider=provider, name=name, source_user_id=uid, live_id=live_id)
        else:
            legacy.append((sig, uid, provider, name))

    for key, uid, provider, name in sources:
        add(key, uid, provider, name)
    live = db.query(models.BankAccount, models.BankConnection).join(models.BankConnection).filter(
        models.BankConnection.status == "active",
        models.BankConnection.user_id.in_([group.user1_id, group.user2_id]))
    for account, conn in live:
        if viewer_id is None or viewer_id == conn.user_id or account.profile_key in rows:
            add(account.profile_key, conn.user_id, conn.provider_name, account.name, account.id)
        else:
            identified[signature(conn.user_id, conn.provider_name, account.name)].add(account.profile_key)
    for sig, uid, provider, name in legacy:
        keys = identified[sig]
        key = next(iter(keys)) if len(keys) == 1 else legacy_key(sig)
        rows.setdefault(key, dict(key=key, provider=provider, name=name, source_user_id=uid, live_id=None))
    return rows, identified


def preferences(db, group):
    return {p.account_key: p for p in db.query(models.BankAccountProfile).filter_by(group_id=group.id)}


def member_profile(db, group):
    """Resolve the configured household owner or joint status independently of the importer."""
    ids = {uid: uid for uid in (group.user1_id, group.user2_id) if uid is not None}
    assigned = {o.provider_key: o.user_id for o in db.query(models.BankOwner).filter_by(group_id=group.id)
                if o.user_id in ids}
    _, identified = catalog(db, group)
    prefs = preferences(db, group)
    return lambda row: display(row, identified, prefs, assigned, ids, {}, use_import_owner=False)


def bank_display_names(db, members):
    return dict(db.query(models.BankAccount.profile_key, models.BankConnection.display_name)
                .join(models.BankConnection).filter(models.BankConnection.user_id.in_(list(members)),
                                                    models.BankConnection.display_name.isnot(None)).all())


def account_key(tx, identified):
    sig = signature(tx.source_user_id, tx.source_provider, tx.account_name)
    keys = identified.get(sig, set())
    return tx.source_account_key or (next(iter(keys)) if len(keys) == 1 else legacy_key(sig))


def display(tx, identified, prefs, assigned, members, bank_names, use_import_owner=True):
    sig = signature(tx.source_user_id, tx.source_provider, tx.account_name)
    keys = identified.get(sig, set())
    key = account_key(tx, identified)
    pref = prefs.get(key) or (prefs.get(legacy_key(sig)) if len(keys) <= 1 else None)
    profile = pref.profile if pref else "auto"
    joint = profile == "joint" or (profile == "auto" and " ".join(sig[2].split()) in
                                    {"compte joint", "compte commun", "lcl compte commun", "lcl compte joint"})
    owner = members.get(int(profile)) if profile.isdigit() else assigned.get(" ".join(sig[1].split())) or (members.get(sig[0]) if use_import_owner else None)
    return {"is_joint_account": joint, "user_tag": None if joint else owner,
            "bank_display_name": pref.nickname if pref and pref.nickname else bank_names.get(key) or tx.source_provider}
