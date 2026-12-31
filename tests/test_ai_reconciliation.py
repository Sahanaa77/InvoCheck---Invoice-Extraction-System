
import unittest

from backend.ai_reconciliation import reconcile_invoice


class TestAIReconciliation(unittest.TestCase):

    def setUp(self):
        self.deterministic = {
            "vendor": "Aarav Industrial Solutions",
            "buyer": None,
            "invoice_number": "AIS/2026-27/104",
            "invoice_date": None,
            "tax_identifier": "33AABCA1234F1Z5",
            "tax_identifier_type": "GSTIN",
            "buyer_tax_identifier": None,
            "place_of_supply": "Tamil Nadu (33)",
            "place_of_supply_state_code": "33",
            "line_items": [],
            "additional_charges": [],
            "subtotal": 73100.0,
            "tax_amount": 13158.0,
            "tax_components": {
                "cgst": 6579.0,
                "sgst": 6579.0,
                "igst": 0.0,
            },
            "round_off": 0.0,
            "grand_total": 86258.0,
            "missing_fields": ["buyer", "invoice_date"],
            "extraction_status": "needs_review",
        }

        self.ai = {
            "vendor": "Incorrect AI Vendor",
            "buyer": "Kaveri Engineering Works",
            "invoice_number": "WRONG-001",
            "invoice_date": "26/12/2026",
            "tax_identifier": "29AABFV9012K1Z8",
            "tax_identifier_type": "GSTIN",
            "buyer_tax_identifier": "33AAFCK5678G1Z2",
            "place_of_supply": "Tamil Nadu (33)",
            "place_of_supply_state_code": "33",
            "line_items": [],
            "additional_charges": [],
            "subtotal": 99999.0,
            "tax_amount": 99999.0,
            "tax_components": {
                "cgst": 0,
                "sgst": 0,
                "igst": 99999,
            },
            "round_off": 0,
            "grand_total": 99999.0,
            "missing_fields": [],
            "extraction_status": "complete",
        }

    def test_fills_missing_fields(self):
        result = reconcile_invoice(self.deterministic, self.ai)

        self.assertEqual(
            result["buyer"],
            "Kaveri Engineering Works",
        )
        self.assertEqual(
            result["invoice_date"],
            "26/12/2026",
        )

    def test_preserves_existing_financial_values(self):
        result = reconcile_invoice(self.deterministic, self.ai)

        self.assertEqual(result["subtotal"], 73100.0)
        self.assertEqual(result["tax_amount"], 13158.0)
        self.assertEqual(result["grand_total"], 86258.0)
        self.assertEqual(
            result["tax_components"]["cgst"],
            6579.0,
        )

    def test_preserves_existing_vendor_and_invoice_number(self):
        result = reconcile_invoice(self.deterministic, self.ai)

        self.assertEqual(
            result["vendor"],
            "Aarav Industrial Solutions",
        )
        self.assertEqual(
            result["invoice_number"],
            "AIS/2026-27/104",
        )

    def test_rejects_invalid_ai_gstin(self):
        self.ai["buyer_tax_identifier"] = "INVALID-GSTIN"

        result = reconcile_invoice(self.deterministic, self.ai)

        self.assertIsNone(result["buyer_tax_identifier"])

    def test_accepts_ai_line_items_when_deterministic_items_missing(self):
        self.ai["line_items"] = [
            {
                "description": "Test Product",
                "hsn": "1006",
                "code_type": "hsn",
                "quantity": 2,
                "unit_price": 100,
                "gross_amount": None,
                "discount_rate": None,
                "discount_amount": None,
                "gst_rate": "5%",
                "amount": 200,
            }
        ]

        result = reconcile_invoice(self.deterministic, self.ai)

        self.assertEqual(len(result["line_items"]), 1)
        self.assertEqual(
            result["line_items"][0]["description"],
            "Test Product",
        )


if __name__ == "__main__":
    unittest.main()
