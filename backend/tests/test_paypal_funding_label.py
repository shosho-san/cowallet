from types import SimpleNamespace
from unittest.mock import patch

from app import paypal_matching


def test_generic_lcl_debit_needs_manual_confirmation():
    class Row(SimpleNamespace):
        __hash__ = object.__hash__

    bank = Row(description="PRELVT SEPA RECU D/O CONFRERE", amount=42.15,
               source_provider="LCL", bank_details={}, category=None, source_currency="EUR",
               source_user_id=1, paypal_id=None, transfer_id=None)
    wallet = Row(id=2, category=None, source_currency="EUR", source_user_id=1)
    assert paypal_matching.funding_evidence(bank) == "manual"
    with patch.object(paypal_matching, "candidates", return_value={bank: [wallet]}), \
         patch.object(paypal_matching, "merge") as merge:
        paypal_matching.reconcile(None, 1)
        merge.assert_not_called()
        bank.bank_details["creditor.name"] = "PayPal Europe S.a.r.l"
        paypal_matching.reconcile(None, 1)
        merge.assert_called_once_with(None, bank, wallet)
    bank.bank_details["creditor.name"] = "Autre créancier"
    assert paypal_matching.funding_evidence(bank) is None
