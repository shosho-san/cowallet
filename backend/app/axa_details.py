"""AXA direct debits with an explicit mandate reference in the statement text."""
import re
import unicodedata


def supported(provider):
    return bool(re.match(r"^AXA(?:\b|BANK|BANQUE)", (provider or "").strip(), re.I))


_DEBIT = re.compile(r"^PRLV\s+(?:SEPA\s+)?(.+?)\s+SCOLARIT[ÉE]\b", re.I)
_MANDATE = re.compile(r"(?:^|\s)MANDAT-([0-9]+(?:-[0-9]+)+)(?=\s|$)", re.I)


def label_mandate(tx):
    details = tx.bank_details or {}
    if (not supported(tx.source_provider) or tx.amount <= 0 or tx.is_card or tx.transfer_id or tx.is_refund
            or details.get("credit_debit_indicator") == "CRDT"):
        return None
    labels = [tx.description, tx.detail, details.get("remittance_information")]
    texts = [" ".join(s.split()) for s in labels if isinstance(s, str)]
    creditors = set()
    mandates = set()
    for text in texts:
        match = _DEBIT.match(text)
        if match:
            name = unicodedata.normalize("NFC", match[1]).upper()
            if len(name) <= 100:
                creditors.add(name)
        mandates.update(_MANDATE.findall(text))
    if len(creditors) == len(mandates) == 1:
        return creditors.pop(), mandates.pop()
    return None
