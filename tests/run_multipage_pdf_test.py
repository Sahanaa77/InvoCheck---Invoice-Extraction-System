
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pymupdf
from pdf_extractor import extract_pdf
from invoice_extractor import extract_invoice
from invoice_validator import validate_invoice

SOURCE = ROOT / "data" / "invoices" / "indian_gst_05.txt"
PDF_PATH = ROOT / "data" / "invoices" / "indian_gst_05_multipage.pdf"
OUTPUT_DIR = ROOT / "data" / "outputs"

EXPECTED = {
    "invoice_number": "AIC/2026-27/206",
    "subtotal": 14800.00,
    "tax_amount": 2376.00,
    "grand_total": 17176.00,
    "place_of_supply_state_code": "29",
    "items": 2,
}


def create_pdf():
    text = SOURCE.read_text(encoding="utf-8-sig")

    marker = "Taxable Value:"
    if marker not in text:
        raise ValueError("Could not find invoice totals section.")

    page1_text, _, page2_text = text.partition(marker)
    page2_text = marker + page2_text

    document = pymupdf.open()

    for content in (page1_text, page2_text):
        page = document.new_page()
        remaining = page.insert_textbox(
            pymupdf.Rect(50, 50, 545, 780),
            content,
            fontsize=10,
            fontname="helv",
            lineheight=1.5,
        )
        if remaining < 0:
            raise ValueError("Text overflowed a PDF page.")

    PDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    document.save(PDF_PATH)
    document.close()

    print(f"[PASS] Created two-page PDF: {PDF_PATH.name}")


def main():
    print("\nINVOICESENSE â€” MULTI-PAGE PDF TEST")
    print("=" * 50)

    create_pdf()

    result = extract_pdf(str(PDF_PATH), str(OUTPUT_DIR))

    if result.get("status") != "text_extracted":
        print("[FAIL] PDF text extraction failed:", result)
        return 1

    print(f"[PASS] PDF extraction completed")
    print(f"       Pages detected: {result['total_pages']}")

    if result["total_pages"] != 2:
        print("[FAIL] Expected exactly two pages.")
        return 1

    extracted_path = Path(result["output_file"])
    combined_text = extracted_path.read_text(encoding="utf-8-sig")

    invoice = extract_invoice(combined_text)
    validation = validate_invoice(invoice)

    checks = {
        "Invoice number": invoice.get("invoice_number") == EXPECTED["invoice_number"],
        "Line-item count": len(invoice.get("line_items", [])) == EXPECTED["items"],
        "Subtotal": invoice.get("subtotal") == EXPECTED["subtotal"],
        "Tax amount": invoice.get("tax_amount") == EXPECTED["tax_amount"],
        "Grand total": invoice.get("grand_total") == EXPECTED["grand_total"],
        "Place of supply": invoice.get("place_of_supply_state_code") == EXPECTED["place_of_supply_state_code"],
        "Validation status": validation.get("validation_status") == "passed",
    }

    print("\nMULTI-PAGE INVOICE CHECKS")
    print("-" * 50)

    for name, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {name}")

    passed_count = sum(checks.values())

    print("-" * 50)
    print(f"Checks passed: {passed_count}/{len(checks)}")

    if passed_count == len(checks):
        print("RESULT: MULTI-PAGE PDF TEST PASSED")
        return 0

    print("RESULT: MULTI-PAGE PDF TEST FAILED")
    return 1


if __name__ == "__main__":
    sys.exit(main())


