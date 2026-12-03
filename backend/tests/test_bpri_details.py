import unittest

from app import bpri_details


class RivesDeParisDetailsTest(unittest.TestCase):
    def test_extracts_nested_and_repeated_fields(self):
        tx = {
            "transaction_id": "detail-1",
            "debtor_account_additional_identification": [
                {"scheme_name": "CPAN", "identification": "1234567890123456"},
                {"scheme_name": "BBAN", "identification": "123456789012"},
            ],
            "creditor_agent": {"clearing_system_member_id": {"member_id": 0}},
            "remittance_information": ["First", "", "Second"],
            "extra": {"empty": None, "present": False},
        }
        fields = bpri_details.extract(tx)
        self.assertEqual(fields["transaction_id"], "detail-1")
        self.assertEqual(fields["debtor_account_additional_identification.1.identification"], "•••• 3456")
        self.assertEqual(fields["debtor_account_additional_identification.2.scheme_name"], "BBAN")
        self.assertEqual(fields["creditor_agent.clearing_system_member_id.member_id"], "0")
        self.assertEqual(fields["remittance_information"], "First\nSecond")
        self.assertEqual(fields["extra.present"], "False")
        self.assertNotIn("extra.empty", fields)
        self.assertEqual({k: bpri_details.clean_field(k, v) for k, v in fields.items()}, fields)

    def test_provider_and_payload_limits(self):
        self.assertTrue(bpri_details.supported("Banque Populaire Rives de Paris"))
        self.assertFalse(bpri_details.supported("Banque Populaire Val de France"))
        fields = bpri_details.extract({f"field_{i}": "x" * 2500 for i in range(300)})
        self.assertEqual(len(fields), bpri_details.MAX_FIELDS)
        self.assertEqual(len(fields["field_0"]), bpri_details.MAX_VALUE)
