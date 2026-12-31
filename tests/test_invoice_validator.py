
import unittest

from src.invoice_validator import validate_invoice


class TestGSTReconciliation(unittest.TestCase):

    def make_invoice(self, tax_amount=180.0, additional_charges=None):
        return {
            "vendor": "Aarav Industrial Solutions Pvt. Ltd.",
            "buyer": "Kaveri Engineering Works",
            "invoice_number": "AIS-TEST-001",
            "invoice_date": "31/12/2026",
            "tax_identifier": "33AABCA1234F1Z5",
            "buyer_tax_identifier": "33AAFCK5678G1Z2",
            "place_of_supply": "Tamil Nadu (33)",
            "place_of_supply_state_code": "33",
            "line_items": [
                {
                    "description": "Industrial Pump",
                    "quantity": 2,
                    "unit_price": 1000,
                    "gross_amount": 2000,
                    "discount_amount": 0,
                    "amount": 2000,
                    "gst_rate": "9%",
                }
            ],
            "additional_charges": additional_charges or [],
            "subtotal": 2000,
            "tax_amount": tax_amount,
            "tax_components": {
                "cgst": 90,
                "sgst": 90,
                "igst": 0,
            },
            "grand_total": 2180,
            "round_off": 0,
        }

    def test_unknown_additional_charge_gst_requires_review(self):
        invoice = self.make_invoice(
            tax_amount=198,
            additional_charges=[
                {
                    "description": "Packing and Handling",
                    "amount": 100,
                    "gst_rate": None,
                    "gst_amount": None,
                }
            ],
        )

        result = validate_invoice(invoice)
        reconciliation = result["gst_reconciliation"]

        self.assertEqual(reconciliation["product_gst"], 180.0)
        self.assertIsNone(reconciliation["additional_charge_gst"])
        self.assertEqual(reconciliation["printed_invoice_gst"], 198.0)
        self.assertEqual(
            reconciliation["unreconciled_difference"], 18.0
        )
        self.assertEqual(
            reconciliation["additional_charge_gst_status"],
            "unverified",
        )
        self.assertEqual(reconciliation["status"], "needs_review")
        self.assertEqual(result["validation_status"], "needs_review")

    def test_correctly_reconciled_gst_passes(self):
        invoice = self.make_invoice(tax_amount=180)

        result = validate_invoice(invoice)
        reconciliation = result["gst_reconciliation"]

        self.assertEqual(reconciliation["product_gst"], 180.0)
        self.assertEqual(reconciliation["printed_invoice_gst"], 180.0)
        self.assertEqual(
            reconciliation["unreconciled_difference"], 0.0
        )
        self.assertEqual(reconciliation["status"], "reconciled")

    def test_gst_difference_beyond_tolerance_requires_review(self):
        invoice = self.make_invoice(tax_amount=181)

        result = validate_invoice(invoice)
        reconciliation = result["gst_reconciliation"]

        self.assertEqual(
            reconciliation["unreconciled_difference"], 1.0
        )
        self.assertEqual(reconciliation["status"], "needs_review")
        self.assertEqual(result["validation_status"], "needs_review")

    def test_missing_printed_gst_is_not_compared(self):
        invoice = self.make_invoice(tax_amount=None)

        result = validate_invoice(invoice)
        reconciliation = result["gst_reconciliation"]

        self.assertIsNone(reconciliation["printed_invoice_gst"])
        self.assertIsNone(reconciliation["unreconciled_difference"])
        self.assertEqual(reconciliation["status"], "reconciled")


if __name__ == "__main__":
    unittest.main()
