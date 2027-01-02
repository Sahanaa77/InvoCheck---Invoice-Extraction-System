
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from backend.main import app


class TestInvoCheckAPI(unittest.TestCase):

    def setUp(self):
        self.client = TestClient(app)
        self.invoice_id = "507f1f77bcf86cd799439011"

        self.ai_patcher = patch(
            "backend.main.extract_invoice_with_ai",
            side_effect=RuntimeError(
                "AI disabled during API unit tests."
            ),
        )
        self.ai_patcher.start()
        self.addCleanup(self.ai_patcher.stop)

    def fake_extract_pdf(self, pdf_path, output_dir):
        """Create a temporary extracted-text file for upload tests."""
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        text_file = output_path / "extracted.txt"
        text_file.write_text(
            "Invoice Number: INV-001\nTotal: 1000",
            encoding="utf-8",
        )

        return {
            "status": "success",
            "output_file": str(text_file),
            "total_pages": 1,
            "digital_pages": 1,
            "ocr_pages": 0,
        }

    def upload_test_file(self):
        return {
            "file": (
                "invoice.pdf",
                b"%PDF-1.4 fake test PDF content",
                "application/pdf",
            )
        }

    def test_health_endpoint(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")

    @patch("backend.main.get_invoice_collection")
    @patch("backend.main.list_invoices")
    def test_list_invoices(self, mock_list, mock_collection):
        mock_list.return_value = [
            {"id": "test123", "source_file": "sample.pdf"}
        ]
        mock_collection.return_value.count_documents.return_value = 1

        response = self.client.get("/api/invoices")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 1)
        self.assertEqual(len(response.json()["invoices"]), 1)

    @patch("backend.main.get_invoice_by_id")
    def test_get_invoice(self, mock_get):
        mock_get.return_value = {
            "id": self.invoice_id,
            "source_file": "sample.pdf",
            "invoice": {"invoice_number": "INV-001"},
        }

        response = self.client.get(f"/api/invoices/{self.invoice_id}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["invoice"]["invoice"]["invoice_number"],
            "INV-001",
        )

    @patch("backend.main.get_invoice_by_id", return_value=None)
    def test_get_missing_invoice(self, mock_get):
        response = self.client.get(f"/api/invoices/{self.invoice_id}")

        self.assertEqual(response.status_code, 404)

    def test_export_rejects_invalid_invoice_id(self):
        response = self.client.get("/api/invoices/invalid-id/export")

        self.assertEqual(response.status_code, 400)

    @patch("backend.main.get_invoice_by_id")
    def test_export_invoice(self, mock_get):
        mock_get.return_value = {
            "id": self.invoice_id,
            "source_file": "sample.pdf",
            "invoice": {"invoice_number": "INV-001"},
        }

        response = self.client.get(
            f"/api/invoices/{self.invoice_id}/export"
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "attachment",
            response.headers["content-disposition"],
        )
        self.assertEqual(
            response.json()["invoice"]["invoice_number"],
            "INV-001",
        )

    def test_update_rejects_invalid_invoice_id(self):
        response = self.client.patch(
            "/api/invoices/invalid-id",
            json={"invoice": {"invoice_number": "INV-002"}},
        )

        self.assertEqual(response.status_code, 400)

    @patch("backend.main.update_invoice")
    @patch("backend.main.validate_invoice")
    def test_update_invoice(self, mock_validate, mock_update):
        invoice = {"invoice_number": "INV-002"}
        validation = {"status": "passed"}

        mock_validate.return_value = validation
        mock_update.return_value = {
            "id": self.invoice_id,
            "invoice": invoice,
            "validation": validation,
        }

        response = self.client.patch(
            f"/api/invoices/{self.invoice_id}",
            json={"invoice": invoice},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["validation"]["status"], "passed")
        mock_update.assert_called_once()

    def test_revision_history_success(self):
        revisions = [
            {
                "invoice": {"invoice_number": "INV-001"},
                "validation": {"status": "needs_review"},
            }
        ]

        with patch(
            "backend.main.get_invoice_revision_history",
            return_value=revisions,
        ):
            response = self.client.get(
                f"/api/invoices/{self.invoice_id}/revisions"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_revisions"], 1)
        self.assertEqual(
            response.json()["revisions"][0]["invoice"]["invoice_number"],
            "INV-001",
        )

    def test_revision_history_empty(self):
        with patch(
            "backend.main.get_invoice_revision_history",
            return_value=[],
        ):
            response = self.client.get(
                f"/api/invoices/{self.invoice_id}/revisions"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_revisions"], 0)
        self.assertEqual(response.json()["revisions"], [])

    def test_revision_history_invalid_id(self):
        response = self.client.get(
            "/api/invoices/invalid-id/revisions"
        )

        self.assertEqual(response.status_code, 400)

    @patch(
        "backend.main.get_invoice_revision_history",
        return_value=None,
    )
    def test_revision_history_missing_invoice(self, mock_history):
        response = self.client.get(
            f"/api/invoices/{self.invoice_id}/revisions"
        )

        self.assertEqual(response.status_code, 404)

    def test_upload_rejects_non_pdf(self):
        response = self.client.post(
            "/api/invoices/upload",
            files={
                "file": (
                    "invoice.txt",
                    b"Invoice content",
                    "text/plain",
                )
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_upload_rejects_invalid_pdf_content(self):
        response = self.client.post(
            "/api/invoices/upload",
            files={
                "file": (
                    "invoice.pdf",
                    b"Not a real PDF",
                    "application/pdf",
                )
            },
        )

        self.assertEqual(response.status_code, 400)

    def test_upload_rejects_oversized_file(self):
        oversized_content = b"%PDF-" + (
            b"A" * (15 * 1024 * 1024)
        )

        response = self.client.post(
            "/api/invoices/upload",
            files={
                "file": (
                    "large_invoice.pdf",
                    oversized_content,
                    "application/pdf",
                )
            },
        )

        self.assertEqual(response.status_code, 413)

    @patch("backend.main.save_invoice")
    @patch("backend.main.validate_invoice")
    @patch("backend.main.extract_invoice")
    @patch("backend.main.extract_pdf")
    def test_upload_success(
        self,
        mock_extract_pdf,
        mock_extract_invoice,
        mock_validate,
        mock_save,
    ):
        mock_extract_pdf.side_effect = self.fake_extract_pdf
        mock_extract_invoice.return_value = {
            "invoice_number": "INV-001",
            "grand_total": 1000,
        }
        mock_validate.return_value = {"status": "passed"}
        mock_save.return_value = {
            "id": self.invoice_id,
            "duplicate": False,
            "message": "Invoice saved successfully.",
        }

        response = self.client.post(
            "/api/invoices/upload",
            files=self.upload_test_file(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["duplicate"])
        self.assertEqual(response.json()["invoice_id"], self.invoice_id)
        mock_save.assert_called_once()

    @patch("backend.main.save_invoice")
    @patch("backend.main.validate_invoice")
    @patch("backend.main.extract_invoice")
    @patch("backend.main.extract_pdf")
    def test_duplicate_upload(
        self,
        mock_extract_pdf,
        mock_extract_invoice,
        mock_validate,
        mock_save,
    ):
        mock_extract_pdf.side_effect = self.fake_extract_pdf
        mock_extract_invoice.return_value = {
            "invoice_number": "INV-001",
            "grand_total": 1000,
        }
        mock_validate.return_value = {"status": "passed"}
        mock_save.return_value = {
            "id": self.invoice_id,
            "duplicate": True,
            "message": "This exact invoice file has already been processed.",
        }

        response = self.client.post(
            "/api/invoices/upload",
            files=self.upload_test_file(),
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["duplicate"])
        self.assertEqual(response.json()["invoice_id"], self.invoice_id)


    @patch("backend.main.save_invoice")
    @patch("backend.main.validate_invoice")
    @patch("backend.main.extract_invoice")
    @patch("backend.main.extract_pdf")
    def test_possible_duplicate_upload(
        self,
        mock_extract_pdf,
        mock_extract_invoice,
        mock_validate,
        mock_save,
    ):
        mock_extract_pdf.side_effect = self.fake_extract_pdf
        mock_extract_invoice.return_value = {
            "invoice_number": "AIC/2026-27/206",
            "tax_identifier": "33AABCA1234F1Z5",
            "grand_total": 17176,
        }
        mock_validate.return_value = {"status": "passed"}

        mock_save.return_value = {
            "id": self.invoice_id,
            "duplicate": False,
            "possible_duplicate": True,
            "matching_invoice_id": "507f1f77bcf86cd799439012",
            "matching_source_file": "indian_gst_05_multipage_scanned.pdf",
            "message": (
                "Invoice saved, but another record has the same "
                "seller GSTIN and invoice number."
            ),
        }

        response = self.client.post(
            "/api/invoices/upload",
            files=self.upload_test_file(),
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertFalse(data["duplicate"])
        self.assertTrue(data["possible_duplicate"])
        self.assertEqual(data["invoice_id"], self.invoice_id)
        self.assertEqual(
            data["matching_invoice_id"],
            "507f1f77bcf86cd799439012",
        )
        self.assertEqual(
            data["matching_source_file"],
            "indian_gst_05_multipage_scanned.pdf",
        )

        mock_save.assert_called_once()


    @patch(
        "backend.main.save_invoice",
        side_effect=PyMongoError("Database unavailable"),
    )
    @patch("backend.main.validate_invoice")
    @patch("backend.main.extract_invoice")
    @patch("backend.main.extract_pdf")
    def test_upload_handles_database_failure(
        self,
        mock_extract_pdf,
        mock_extract_invoice,
        mock_validate,
        mock_save,
    ):
        mock_extract_pdf.side_effect = self.fake_extract_pdf
        mock_extract_invoice.return_value = {
            "invoice_number": "INV-001",
            "grand_total": 1000,
        }
        mock_validate.return_value = {"status": "passed"}

        response = self.client.post(
            "/api/invoices/upload",
            files=self.upload_test_file(),
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn(
            "database storage is unavailable",
            response.json()["detail"],
        )


if __name__ == "__main__":
    unittest.main()
