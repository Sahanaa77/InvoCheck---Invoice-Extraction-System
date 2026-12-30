
import sys
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from invoice_extractor import extract_invoice
from invoice_validator import validate_invoice


INVOICE_DIR = ROOT / "data" / "invoices"
OUTPUT_DIR = ROOT / "data" / "outputs"

TOLERANCE = Decimal("0.20")


EXPECTED = {
    "indian_gst_01.txt": {
        "invoice_number": "AIS/2026-27/104",
        "place_of_supply_state_code": "33",
        "items": 5,
        "subtotal": 73100.00,
        "tax_amount": 13158.00,
        "grand_total": 86258.00,
        "cgst": 6579.00,
        "sgst": 6579.00,
        "igst": 0.00,
        "tax_type": "intrastate",
    },
    "indian_gst_02.txt": {
        "invoice_number": "SV-2026-089",
        "place_of_supply_state_code": "36",
        "items": 4,
        "subtotal": 111000.00,
        "tax_amount": 19980.00,
        "grand_total": 130980.00,
        "cgst": 0.00,
        "sgst": 0.00,
        "igst": 19980.00,
        "tax_type": "interstate",
    },
    "indian_gst_03.txt": {
        "invoice_number": "RTL/2026/4521",
        "place_of_supply_state_code": "33",
        "items": 4,
        "subtotal": 76600.00,
        "tax_amount": 3830.00,
        "grand_total": 80429.90,
        "cgst": 1915.00,
        "sgst": 1915.00,
        "igst": 0.00,
        "tax_type": "intrastate",
    },
    "indian_gst_04.txt": {
        "invoice_number": "AIC/2026-27/205",
        "place_of_supply_state_code": "33",
        "items": 3,
        "subtotal": 6000.00,
        "tax_amount": 830.00,
        "grand_total": 6830.00,
        "cgst": 415.00,
        "sgst": 415.00,
        "igst": 0.00,
        "tax_type": "intrastate",
    },
    "indian_gst_05.txt": {
        "invoice_number": "AIC/2026-27/206",
        "place_of_supply_state_code": "29",
        "items": 2,
        "subtotal": 14800.00,
        "tax_amount": 2376.00,
        "grand_total": 17176.00,
        "cgst": 0.00,
        "sgst": 0.00,
        "igst": 2376.00,
        "tax_type": "interstate",
    },
    "sample_invoice_extracted.txt": {
        "invoice_number": "ACM-100145",
        "vendor": "Acme Industrial Supply Co",
        "buyer": "Hayes & Mitchell LLP",
        "invoice_date": "03/12/2024",
        "items": 3,
        "subtotal": 346.50,
        "tax_amount": 25.99,
        "grand_total": 372.49,
        "tax_type": "not_applicable",
    },
}


def close(actual, expected):
    if actual is None:
        return False

    return (
        abs(Decimal(str(actual)) - Decimal(str(expected)))
        <= TOLERANCE
    )


def load_text(filename):
    if filename.endswith("_extracted.txt"):
        path = OUTPUT_DIR / filename
    else:
        path = INVOICE_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Invoice file not found: {path}")

    return path.read_text(encoding="utf-8-sig")


def evaluate_invoice(filename, expected):
    text = load_text(filename)
    invoice = extract_invoice(text)
    validation = validate_invoice(invoice)

    failures = []
    passed = 0
    total = 0

    def check(label, condition):
        nonlocal passed, total
        total += 1

        if condition:
            passed += 1
            print(f"[PASS] {label}")
        else:
            failures.append(label)
            print(f"[FAIL] {label}")

    print(f"\n{filename}")
    print("-" * 60)

    # Exact identity fields
    for field in ("invoice_number", "vendor", "buyer", "invoice_date"):
        if field in expected:
            check(
                field,
                invoice.get(field) == expected[field],
            )

    # Line-item count
    check(
        "line_item_count",
        len(invoice.get("line_items", [])) == expected["items"],
    )

    # Financial values
    for field in ("subtotal", "tax_amount", "grand_total"):
        check(
            field,
            close(invoice.get(field), expected[field]),
        )

    # Indian GST-specific checks
    if "place_of_supply_state_code" in expected:
        check(
            "place_of_supply_state_code",
            invoice.get("place_of_supply_state_code")
            == expected["place_of_supply_state_code"],
        )

        components = invoice.get("tax_components", {})

        for field in ("cgst", "sgst", "igst"):
            check(
                field,
                close(components.get(field), expected[field]),
            )

    # Validation status and tax classification
    check(
        "validation_status",
        validation.get("validation_status") == "passed",
    )

    check(
        "tax_type_consistency",
        validation.get("tax_type_consistency") == expected["tax_type"],
    )

    if "place_of_supply_state_code" in expected:
        check(
            "extraction_completeness",
            invoice.get("extraction_status") == "complete"
            and not invoice.get("missing_fields"),
        )

    print(
        f"Checks passed: {passed}/{total}"
    )

    return passed, total, failures


def main():
    print("\nINVOICHECK — VALUE-BASED VENDOR EVALUATION")
    print("=" * 65)

    total_passed = 0
    total_checks = 0
    successful_invoices = 0

    for filename, expected in EXPECTED.items():
        try:
            passed, total, failures = evaluate_invoice(
                filename,
                expected,
            )

            total_passed += passed
            total_checks += total

            if not failures:
                successful_invoices += 1

        except Exception as error:
            print(f"\n[ERROR] {filename}: {error}")

    score = (
        total_passed / total_checks * 100
        if total_checks else 0
    )

    print("\n" + "=" * 65)
    print(
        f"Invoices fully passed: "
        f"{successful_invoices}/{len(EXPECTED)}"
    )
    print(
        f"Value-based checks: "
        f"{total_passed}/{total_checks}"
    )
    print(f"Evaluation score: {score:.2f}%")

    if successful_invoices == len(EXPECTED):
        print("RESULT: ALL VALUE-BASED EVALUATIONS PASSED")
        return 0

    print("RESULT: EVALUATION FAILURES FOUND")
    return 1


if __name__ == "__main__":
    sys.exit(main())
