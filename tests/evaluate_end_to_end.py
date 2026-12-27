import sys
from pathlib import Path
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from invoice_extractor import extract_invoice
from invoice_validator import validate_invoice


EXPECTED = {
    "indian_gst_01.txt": {
        "invoice_number": "AIS/2026-27/104",
        "place_of_supply_state_code": "33",
        "subtotal": 73100.00,
        "tax_amount": 13158.00,
        "grand_total": 86258.00,
        "items": 5,
        "cgst": 6579.00,
        "sgst": 6579.00,
        "igst": 0.00,
    },
    "indian_gst_02.txt": {
        "invoice_number": "SV-2026-089",
        "place_of_supply_state_code": "36",
        "subtotal": 111000.00,
        "tax_amount": 19980.00,
        "grand_total": 130980.00,
        "items": 4,
        "cgst": 0.00,
        "sgst": 0.00,
        "igst": 19980.00,
    },
    "indian_gst_03.txt": {
        "invoice_number": "RTL/2026/4521",
        "place_of_supply_state_code": "33",
        "subtotal": 76600.00,
        "tax_amount": 3830.00,
        "grand_total": 80429.90,
        "items": 4,
        "cgst": 1915.00,
        "sgst": 1915.00,
        "igst": 0.00,
    },
    "indian_gst_04.txt": {
        "invoice_number": "AIC/2026-27/205",
        "place_of_supply_state_code": "33",
        "subtotal": 6000.00,
        "tax_amount": 830.00,
        "grand_total": 6830.00,
        "items": 3,
        "cgst": 415.00,
        "sgst": 415.00,
        "igst": 0.00,
    },
    "indian_gst_05.txt": {
        "invoice_number": "AIC/2026-27/206",
        "place_of_supply_state_code": "29",
        "subtotal": 14800.00,
        "tax_amount": 2376.00,
        "grand_total": 17176.00,
        "items": 2,
        "cgst": 0.00,
        "sgst": 0.00,
        "igst": 2376.00,
    },
}


def close(actual, expected):
    if actual is None:
        return False
    return abs(Decimal(str(actual)) - Decimal(str(expected))) <= Decimal("0.20")


def evaluate_invoice(filename, expected):
    path = ROOT / "data" / "invoices" / filename
    failures = []

    if not path.exists():
        return ["Invoice fixture file not found"]

    text = path.read_text(encoding="utf-8-sig")
    invoice = extract_invoice(text)
    validation = validate_invoice(invoice)

    def check(condition, label):
        if not condition:
            failures.append(label)

    check(
        invoice.get("invoice_number") == expected["invoice_number"],
        "Invoice number",
    )

    check(
        invoice.get("place_of_supply_state_code")
        == expected["place_of_supply_state_code"],
        "Place of supply",
    )

    check(
        len(invoice.get("line_items", [])) == expected["items"],
        "Line-item count",
    )

    check(
        not invoice.get("missing_fields"),
        "Missing required fields",
    )

    check(
        invoice.get("extraction_status") == "complete",
        "Extraction completeness",
    )

    for field in ("subtotal", "tax_amount", "grand_total"):
        check(
            close(invoice.get(field), expected[field]),
            field,
        )

    components = invoice.get("tax_components", {})

    for field in ("cgst", "sgst", "igst"):
        check(
            close(components.get(field), expected[field]),
            f"{field.upper()} amount",
        )

    check(
        validation.get("validation_status") == "passed",
        "Invoice validation status",
    )

    check(
        validation.get("tax_type_consistency") in ("intrastate", "interstate"),
        "Tax-type consistency",
    )

    return failures


def main():
    print("\nINVOICESENSE — END-TO-END EVALUATION")
    print("=" * 55)

    total_checks = 0
    passed_checks = 0
    passed_invoices = 0

    for filename, expected in EXPECTED.items():
        failures = evaluate_invoice(filename, expected)

        if not failures:
            passed_invoices += 1
            passed_checks += 11
            total_checks += 11
            print(f"[PASS] {filename} — All 11 evaluation checks passed")
        else:
            total_checks += 11
            passed_checks += 11 - len(failures)
            print(f"[FAIL] {filename}")
            for failure in failures:
                print(f"       - {failure}")

    print("-" * 55)
    print(f"Invoices passed: {passed_invoices}/{len(EXPECTED)}")
    print(f"Evaluation checks: {passed_checks}/{total_checks}")

    accuracy = (passed_checks / total_checks * 100) if total_checks else 0
    print(f"Evaluation score: {accuracy:.2f}%")

    if passed_invoices == len(EXPECTED):
        print("RESULT: ALL END-TO-END EVALUATIONS PASSED")
        return 0

    print("RESULT: EVALUATION FAILURES FOUND")
    return 1


if __name__ == "__main__":
    sys.exit(main())