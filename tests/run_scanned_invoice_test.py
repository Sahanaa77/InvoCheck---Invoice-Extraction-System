
import sys
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pdf_extractor import extract_pdf
from src.invoice_extractor import extract_invoice
from src.invoice_validator import validate_invoice


PDF_PATH = (
    ROOT
    / "data"
    / "invoices"
    / "InvoiceSense_scanned_GST_test_invoice.pdf"
)

TOLERANCE = Decimal("0.20")


def close(actual, expected):
    if actual is None:
        return False

    return (
        abs(Decimal(str(actual)) - Decimal(str(expected)))
        <= TOLERANCE
    )


def main():
    print("\nINVOICHECK - SCANNED INVOICE EVALUATION")
    print("=" * 60)

    passed = 0
    total = 0
    failures = []

    def check(label, condition):
        nonlocal passed, total
        total += 1

        if condition:
            passed += 1
            print(f"[PASS] {label}")
        else:
            failures.append(label)
            print(f"[FAIL] {label}")

    # 1. PDF existence
    check("Scanned PDF exists", PDF_PATH.exists())

    if not PDF_PATH.exists():
        return 1

    # 2. Run PDF extraction and OCR
    try:
        pdf_result = extract_pdf(str(PDF_PATH))
    except Exception as error:
        print(f"[ERROR] PDF extraction failed: {error}")
        return 1

    check(
        "Two PDF pages detected",
        pdf_result.get("total_pages") == 2,
    )

    check(
        "Both pages processed using OCR",
        pdf_result.get("ocr_pages") == 2,
    )

    check(
        "No digital-text pages detected",
        pdf_result.get("digital_pages") == 0,
    )

    output_file = pdf_result.get("output_file")

    if not output_file:
        print("[ERROR] PDF extractor did not return an output file.")
        return 1

    output_path = Path(output_file)

    if not output_path.is_absolute():
        output_path = ROOT / output_path

    check("OCR output file created", output_path.exists())

    if not output_path.exists():
        return 1

    text = output_path.read_text(encoding="utf-8-sig")

    check("OCR output contains usable text", len(text.strip()) > 100)
    check("OCR output contains both page markers",
          "--- PAGE 1 ---" in text and "--- PAGE 2 ---" in text)

    # 3. Extract invoice information
    invoice = extract_invoice(text)

    check(
        "Vendor name",
        invoice.get("vendor") == "AARAV INDUSTRIAL SOLUTIONS PVT. LTD.",
    )

    check(
        "Buyer name",
        invoice.get("buyer") == "Kaveri Engineering Works",
    )

    check(
        "Invoice number",
        invoice.get("invoice_number") == "AIS/2026-27/TEST-501",
    )

    check(
        "Invoice date",
        invoice.get("invoice_date") == "27/12/2026",
    )

    check(
        "Seller GSTIN",
        invoice.get("tax_identifier") == "33AABCA1234F1Z5",
    )

    check(
        "Buyer GSTIN",
        invoice.get("buyer_tax_identifier") == "33AAFCK5678G1Z2",
    )

    check(
        "Place of supply",
        invoice.get("place_of_supply_state_code") == "33",
    )

    check(
        "Three line items extracted",
        len(invoice.get("line_items", [])) == 3,
    )

    expected_descriptions = [
        "Industrial Hydraulic Pump",
        "Electrical Wiring Components",
        "Stainless Steel Fasteners",
    ]

    actual_descriptions = [
        item.get("description")
        for item in invoice.get("line_items", [])
    ]

    check(
        "All three item descriptions",
        actual_descriptions == expected_descriptions,
    )

    check(
        "Additional charge extracted",
        len(invoice.get("additional_charges", [])) == 1
        and invoice["additional_charges"][0].get("description")
        == "Packing and Handling"
        and close(invoice["additional_charges"][0].get("amount"), 500),
    )

    # 4. Financial values
    check("Subtotal", close(invoice.get("subtotal"), 17800))
    check("Total tax", close(invoice.get("tax_amount"), 3024))
    check("Grand total", close(invoice.get("grand_total"), 20824))

    components = invoice.get("tax_components", {})

    check("CGST", close(components.get("cgst"), 1512))
    check("SGST", close(components.get("sgst"), 1512))
    check("IGST", close(components.get("igst"), 0))

    check(
        "Extraction completeness",
        invoice.get("extraction_status") == "complete"
        and not invoice.get("missing_fields"),
    )

    # 5. Deterministic invoice validation
    validation = validate_invoice(invoice)

    validation_checks = {
        item["check"]: item["passed"]
        for item in validation.get("checks", [])
    }

    check(
        "Subtotal reconciliation",
        validation_checks.get("subtotal") is True,
    )

    check(
        "GST component reconciliation",
        validation_checks.get("tax_components") is True,
    )

    check(
        "Grand total reconciliation",
        validation_checks.get("grand_total") is True,
    )

    check(
        "Additional charge tax uncertainty detected",
        validation.get("additional_charge_tax_unverified") is True,
    )

    check(
        "Validation correctly requires review",
        validation.get("validation_status") == "needs_review",
    )

    check(
        "Product GST reconciliation remains unverified",
        validation_checks.get("line_item_gst_total") is False,
    )

    # 6. Final report
    print("\n" + "=" * 60)
    print(f"Checks passed: {passed}/{total}")
    print(f"Checks failed: {len(failures)}")

    if failures:
        print("\nFailed checks:")
        for failure in failures:
            print(f"- {failure}")

    print(f"Validation status: {validation.get('validation_status')}")
    print(
        "Additional-charge tax review required: "
        f"{validation.get('additional_charge_tax_unverified')}"
    )

    if not failures:
        print(
            "\nRESULT: SCANNED INVOICE TEST PASSED "
            "(EXPECTED REVIEW FLAG CONFIRMED)"
        )
        return 0

    print("\nRESULT: SCANNED INVOICE TEST FAILED")
    return 1


if __name__ == "__main__":
    sys.exit(main())
