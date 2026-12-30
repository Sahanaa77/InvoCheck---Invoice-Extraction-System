
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from invoice_extractor import normalize_invoice_number, extract_invoice


class TestInvoiceNumberOCR(unittest.TestCase):

    def test_corrects_lowercase_l_in_uppercase_identifier(self):
        result = normalize_invoice_number("AlS/2026-27/TEST-501")
        self.assertEqual(result, "AIS/2026-27/TEST-501")

    def test_preserves_normal_uppercase_identifier(self):
        result = normalize_invoice_number("ABC/2026/105")
        self.assertEqual(result, "ABC/2026/105")

    def test_preserves_legitimate_lowercase_identifier(self):
        result = normalize_invoice_number("abc-2026-105")
        self.assertEqual(result, "abc-2026-105")

    def test_preserves_missing_value(self):
        self.assertIsNone(normalize_invoice_number(None))

    def test_corrects_invoice_number_during_extraction(self):
        text = """
        AARAV INDUSTRIAL SOLUTIONS PVT. LTD.
        Invoice No: AlS/2026-27/TEST-501
        Invoice Date: 27/12/2026
        """
        invoice = extract_invoice(text)
        self.assertEqual(
            invoice.get("invoice_number"),
            "AIS/2026-27/TEST-501"
        )

    def test_preserves_mixed_case_identifier(self):
        result = normalize_invoice_number("Abc/2026/105")
        self.assertEqual(result, "Abc/2026/105")

    def test_corrects_multiple_ocr_errors_in_uppercase_identifier(self):
        result = normalize_invoice_number("AlS/2026/l05")
        self.assertEqual(result, "AIS/2026/I05")


if __name__ == "__main__":
    unittest.main(verbosity=2)
