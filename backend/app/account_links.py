"""Household rules for automatic PayPal funding and internal transfer matches."""
from . import account_profiles, models


def pair(first, second):
    return tuple(sorted((first, second)))


class MatchRules:
    def __init__(self, db, group_id, kind):
        links = db.query(models.BankAccountLink).filter_by(group_id=group_id, kind=kind).all()
        self.pairs = set()
        self.endpoints = set()
        self.identified = {}
        if links:
            _, self.identified = account_profiles.catalog(db, db.get(models.Group, group_id))
            # A historical account may acquire a stable key on its next bank import.
            aliases = {account_profiles.legacy_key(sig): next(iter(keys))
                       for sig, keys in self.identified.items() if len(keys) == 1}
            for link in links:
                keys = pair(aliases.get(link.first_key, link.first_key),
                            aliases.get(link.second_key, link.second_key))
                self.pairs.add(keys)
                self.endpoints.update(keys)

    def key(self, row):
        if row.source_account_key:
            return row.source_account_key
        sig = account_profiles.signature(row.source_user_id, row.source_provider, row.account_name)
        keys = self.identified.get(sig, set())
        if len(keys) == 1:
            return next(iter(keys))
        if not keys:
            return account_profiles.legacy_key(sig)
        return None

    def relationship(self, first, second):
        """True for an explicit pair, False for a conflict, None for ordinary matching."""
        if not self.pairs:
            return None
        a, b = self.key(first), self.key(second)
        if a is None or b is None:
            return False
        if a in self.endpoints or b in self.endpoints:
            return pair(a, b) in self.pairs
        return None
