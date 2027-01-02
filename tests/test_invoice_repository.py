
import unittest
from unittest.mock import patch, MagicMock

from backend.invoice_repository import (
    update_invoice,
    save_invoice,
)


class TestInvoiceRevisionHistory(unittest.TestCase):

    def setUp(self):
        self.invoice_id = "507f1f77bcf86cd799439011"

    @patch("backend.invoice_repository.get_invoice_by_id")
    @patch("backend.invoice_repository.get_invoice_collection")
    def test_update_preserves_previous_revision(
        self, mock_get_collection, mock_get_invoice
    ):
        collection = MagicMock()
        mock_get_collection.return_value = collection

        previous_invoice = {
            "invoice_number": "INV-001",
            "grand_total": 1000,
        }
        previous_validation = {"status": "needs_review"}

        collection.find_one.return_value = {
            "_id": None,
            "invoice": previous_invoice,
            "validation": previous_validation,
            "updated_at": None,
        }

        updated_invoice = {
            "invoice_number": "INV-001",
            "grand_total": 1200,
        }
        updated_validation = {"status": "passed"}

        mock_get_invoice.return_value = {
            "id": self.invoice_id,
            "invoice": updated_invoice,
            "validation": updated_validation,
        }

        result = update_invoice(
            self.invoice_id,
            updated_invoice,
            updated_validation,
        )

        self.assertIsNotNone(result)
        self.assertEqual(result["invoice"], updated_invoice)

        update_document = collection.update_one.call_args.args[1]

        self.assertEqual(
            update_document["$set"]["invoice"],
            updated_invoice,
        )
        self.assertEqual(
            update_document["$push"]["revision_history"]["invoice"],
            previous_invoice,
        )
        self.assertEqual(
            update_document["$push"]["revision_history"]["validation"],
            previous_validation,
        )

    @patch("backend.invoice_repository.get_invoice_collection")
    def test_invalid_invoice_id_returns_none(self, mock_collection):
        result = update_invoice(
            "invalid-id",
            {"invoice_number": "INV-002"},
            {"status": "passed"},
        )

        self.assertIsNone(result)
        mock_collection.assert_not_called()

    @patch("backend.invoice_repository.get_invoice_collection")
    def test_missing_invoice_returns_none(self, mock_get_collection):
        collection = MagicMock()
        mock_get_collection.return_value = collection
        collection.find_one.return_value = None

        result = update_invoice(
            self.invoice_id,
            {"invoice_number": "INV-002"},
            {"status": "passed"},
        )

        self.assertIsNone(result)
        collection.update_one.assert_not_called()


class TestInvoiceDuplicateDetection(unittest.TestCase):

    def setUp(self):
        self.file_hash = "new-file-hash"
        self.invoice = {
            "tax_identifier": "33AABCA1234F1Z5",
            "invoice_number": "AIC/2026-27/206",
        }

    @patch("backend.invoice_repository.get_invoice_collection")
    def test_exact_file_duplicate_returns_existing_record(
        self, mock_get_collection
    ):
        collection = MagicMock()
        mock_get_collection.return_value = collection

        collection.find_one.return_value = {
            "_id": "existing-id",
        }

        result = save_invoice(
            "invoice.pdf",
            self.file_hash,
            {},
            self.invoice,
            {},
        )

        self.assertTrue(result["duplicate"])
        self.assertFalse(result["possible_duplicate"])
        self.assertEqual(result["id"], "existing-id")
        collection.insert_one.assert_not_called()

    @patch("backend.invoice_repository.get_invoice_collection")
    def test_same_gstin_and_invoice_number_is_flagged(
        self, mock_get_collection
    ):
        collection = MagicMock()
        mock_get_collection.return_value = collection

        collection.find_one.return_value = None

        collection.find.return_value.sort.return_value = [
            {
                "_id": "matching-id",
                "source_file": "original_scanned.pdf",
                "invoice": {
                    "tax_identifier": "33AABCA1234F1Z5",
                    "invoice_number": "AIC/2026-27/206",
                },
            }
        ]

        collection.insert_one.return_value.inserted_id = "new-id"

        result = save_invoice(
            "new_digital.pdf",
            self.file_hash,
            {},
            {
                "tax_identifier": "33AABCA1234F1Z5",
                "invoice_number": " aic / 2026-27 / 206 ",
            },
            {},
        )

        self.assertFalse(result["duplicate"])
        self.assertTrue(result["possible_duplicate"])
        self.assertEqual(result["matching_invoice_id"], "matching-id")
        self.assertEqual(
            result["matching_source_file"],
            "original_scanned.pdf",
        )
        collection.insert_one.assert_called_once()

    @patch("backend.invoice_repository.get_invoice_collection")
    def test_invalid_gstin_does_not_trigger_identity_match(
        self, mock_get_collection
    ):
        collection = MagicMock()
        mock_get_collection.return_value = collection

        collection.find_one.return_value = None
        collection.insert_one.return_value.inserted_id = "new-id"

        result = save_invoice(
            "sample_invoice.pdf",
            self.file_hash,
            {},
            {
                "tax_identifier": "31-1234567",
                "invoice_number": "ACM-100145",
            },
            {},
        )

        self.assertFalse(result["duplicate"])
        self.assertFalse(result["possible_duplicate"])
        collection.find.assert_not_called()
        collection.insert_one.assert_called_once()

    @patch("backend.invoice_repository.get_invoice_collection")
    def test_different_invoice_number_is_not_flagged(
        self, mock_get_collection
    ):
        collection = MagicMock()
        mock_get_collection.return_value = collection

        collection.find_one.return_value = None
        collection.find.return_value.sort.return_value = [
            {
                "_id": "other-id",
                "source_file": "other.pdf",
                "invoice": {
                    "tax_identifier": "33AABCA1234F1Z5",
                    "invoice_number": "AIC/2026-27/205",
                },
            }
        ]
        collection.insert_one.return_value.inserted_id = "new-id"

        result = save_invoice(
            "different_invoice.pdf",
            self.file_hash,
            {},
            self.invoice,
            {},
        )

        self.assertFalse(result["duplicate"])
        self.assertFalse(result["possible_duplicate"])
        collection.insert_one.assert_called_once()


if __name__ == "__main__":
    unittest.main()
