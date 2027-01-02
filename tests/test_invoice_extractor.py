import unittest

from src.invoice_extractor import extract_invoice


class TestStackedInvoiceLayout(unittest.TestCase):

    def setUp(self):
        self.invoice_text = """
TAX INVOICE
Aarav Industrial Solutions Pvt. Ltd.
Industrial Components & Supplies
GSTIN: 33AABCA1234F1Z5
Tamil Nadu, India

Invoice Number
AIS/2026-27/104
Invoice Date
28/12/2026
Place of Supply
Tamil Nadu (33)
Payment Terms
15 days

Bill To
Test Buyer Engineering Works
GSTIN: 33AAFCK5678G1Z2
Tamil Nadu, India

S.No.
Description
HSN
Qty
Unit Price (Rs.)
GST Rate Amount (Rs.)
1
Precision steel mounting brackets
7326
10
1,250.00
18%
12,500.00
2
Industrial fastener kit
7318
5
800.00
18%
4,000.00

Taxable Subtotal
Rs. 16,500.00
CGST @ 9%
Rs. 1,485.00
SGST @ 9%
Rs. 1,485.00
Grand Total
Rs. 19,470.00
"""

        self.invoice = extract_invoice(self.invoice_text)

    def test_extracts_two_line_items(self):
        items = self.invoice["line_items"]

        self.assertEqual(len(items), 2)

        self.assertEqual(
            items[0]["description"],
            "Precision steel mounting brackets",
        )
        self.assertEqual(items[0]["quantity"], 10)
        self.assertEqual(items[0]["unit_price"], 1250.00)
        self.assertEqual(items[0]["amount"], 12500.00)

        self.assertEqual(
            items[1]["description"],
            "Industrial fastener kit",
        )
        self.assertEqual(items[1]["quantity"], 5)
        self.assertEqual(items[1]["unit_price"], 800.00)
        self.assertEqual(items[1]["amount"], 4000.00)

    def test_extracts_subtotal(self):
        self.assertEqual(self.invoice["subtotal"], 16500.00)

    def test_extracts_cgst_and_sgst(self):
        components = self.invoice["tax_components"]

        self.assertEqual(components["cgst"], 1485.00)
        self.assertEqual(components["sgst"], 1485.00)
        self.assertEqual(components["igst"], 0.00)

    def test_extracts_grand_total(self):
        self.assertEqual(self.invoice["grand_total"], 19470.00)


if __name__ == "__main__":
    unittest.main()