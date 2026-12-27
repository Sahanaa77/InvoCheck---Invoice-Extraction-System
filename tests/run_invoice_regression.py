"""Run the five synthetic Indian GST regression fixtures for InvoiceSense.

Run from the InvoiceSense project root:
    python tests/run_invoice_regression.py

This script tests extraction and deterministic validation, including the printed
place-of-supply state code. It does not verify GSTIN registration against the GST
portal or independently determine the legally applicable place of supply.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from invoice_extractor import extract_invoice  # noqa: E402
from invoice_validator import validate_invoice  # noqa: E402

TOLERANCE = Decimal("0.20")

CASES = [
    {
        "file": "indian_gst_01.txt",
        "name": "Classic goods invoice",
        "item_count": 5,
        "codes": ["7318", "9026", "8481", "3919", "2710"],
        "code_type": "hsn",
        "subtotal": "73100.00",
        "tax": "13158.00",
        "cgst": "6579.00",
        "sgst": "6579.00",
        "igst": "0.00",
        "grand_total": "86258.00",
        "pos_state_code": "33",
        "tax_type": "intrastate",
    },
    {
        "file": "indian_gst_02.txt",
        "name": "Service invoice / SAC",
        "item_count": 4,
        "codes": ["998315", "998314", "998313", "998316"],
        "code_type": "sac",
        "subtotal": "111000.00",
        "tax": "19980.00",
        "cgst": "0.00",
        "sgst": "0.00",
        "igst": "19980.00",
        "grand_total": "130980.00",
        "pos_state_code": "36",
        "tax_type": "interstate",
    },
    {
        "file": "indian_gst_03.txt",
        "name": "Goods invoice with item discounts and round-off",
        "item_count": 4,
        "codes": ["1006", "1512", "0713", "1701"],
        "code_type": "hsn",
        "subtotal": "76600.00",
        "tax": "3830.00",
        "cgst": "1915.00",
        "sgst": "1915.00",
        "igst": "0.00",
        "grand_total": "80429.90",
        "round_off": "-0.10",
        "pos_state_code": "33",
        "tax_type": "intrastate",
    },
    {
        "file": "indian_gst_04.txt",
        "name": "Mixed GST rates",
        "item_count": 3,
        "codes": ["4804", "2710", "8537"],
        "code_type": "hsn",
        "subtotal": "6000.00",
        "tax": "830.00",
        "cgst": "415.00",
        "sgst": "415.00",
        "igst": "0.00",
        "grand_total": "6830.00",
        "pos_state_code": "33",
        "tax_type": "intrastate",
    },
    {
        "file": "indian_gst_05.txt",
        "name": "Interstate invoice / IGST",
        "item_count": 2,
        "codes": ["8413", "8544"],
        "code_type": "hsn",
        "subtotal": "14800.00",
        "tax": "2376.00",
        "cgst": "0.00",
        "sgst": "0.00",
        "igst": "2376.00",
        "grand_total": "17176.00",
        "pos_state_code": "29",
        "tax_type": "interstate",
    },
]


def as_decimal(value: object, field: str) -> Decimal:
    if value is None:
        raise AssertionError(f"Missing numeric field: {field}")
    try:
        return Decimal(str(value))
    except Exception as exc:
        raise AssertionError(f"Invalid numeric field {field}: {value!r}") from exc


def check_amount(actual: object, expected: str, field: str) -> None:
    actual_decimal = as_decimal(actual, field)
    expected_decimal = Decimal(expected)
    difference = abs(actual_decimal - expected_decimal)
    if difference > TOLERANCE:
        raise AssertionError(
            f"{field}: expected {expected_decimal}, got {actual_decimal} "
            f"(difference {difference}, tolerance {TOLERANCE})"
        )


def run_case(case: dict[str, object]) -> tuple[bool, str, int]:
    fixture_path = PROJECT_ROOT / "data" / "invoices" / str(case["file"])
    if not fixture_path.is_file():
        return False, f"Fixture not found: {fixture_path}", 0

    try:
        source_text = fixture_path.read_text(encoding="utf-8-sig")
        invoice = extract_invoice(source_text)
        validation = validate_invoice(invoice)

        if invoice.get("extraction_status") != "complete":
            raise AssertionError(
                f"Extraction status is {invoice.get('extraction_status')!r}"
            )
        if invoice.get("missing_fields"):
            raise AssertionError(f"Missing fields: {invoice['missing_fields']}")

        actual_pos_code = str(invoice.get("place_of_supply_state_code") or "")
        if actual_pos_code != case["pos_state_code"]:
            raise AssertionError(
                f"Expected place-of-supply state code {case['pos_state_code']}, got {actual_pos_code or 'missing'}"
            )
        if validation.get("tax_type_consistency") != case["tax_type"]:
            raise AssertionError(
                f"Expected tax-type consistency {case['tax_type']!r}, "
                f"got {validation.get('tax_type_consistency')!r}"
            )

        items = invoice.get("line_items") or []
        if len(items) != case["item_count"]:
            raise AssertionError(
                f"Expected {case['item_count']} line items, got {len(items)}"
            )

        actual_codes = [str(item.get("hsn", "")).strip() for item in items]
        if actual_codes != case["codes"]:
            raise AssertionError(
                f"Classification codes differ. Expected {case['codes']}, got {actual_codes}"
            )

        actual_types = [str(item.get("code_type", "")).lower() for item in items]
        expected_types = [case["code_type"]] * int(case["item_count"])
        if actual_types != expected_types:
            raise AssertionError(
                f"Expected code_type {expected_types}, got {actual_types}"
            )

        for field in ("subtotal", "tax_amount", "grand_total"):
            expected_key = "tax" if field == "tax_amount" else field
            check_amount(invoice.get(field), str(case[expected_key]), field)

        components = invoice.get("tax_components") or {}
        for field in ("cgst", "sgst", "igst"):
            check_amount(components.get(field), str(case[field]), f"tax_components.{field}")

        if "round_off" in case:
            check_amount(invoice.get("round_off"), str(case["round_off"]), "round_off")

        checks = validation.get("checks") or []
        failed_checks = [check for check in checks if not check.get("passed")]
        if failed_checks:
            names = ", ".join(str(check.get("check", "unnamed")) for check in failed_checks)
            raise AssertionError(f"Validation checks failed: {names}")
        if validation.get("validation_status") != "passed":
            raise AssertionError(
                f"Validation status is {validation.get('validation_status')!r}"
            )
        if validation.get("warnings"):
            raise AssertionError(f"Validation warnings: {validation['warnings']}")

        return True, "", len(checks)
    except Exception as exc:
        return False, str(exc), 0



def run_tax_type_negative_tests() -> tuple[int, int]:
    """Ensure an incorrect tax split and missing POS are sent for review."""
    base = {
        "tax_identifier": "33AABCA1234F1Z5",
        "buyer_tax_identifier": "29AAFCK5678G1Z2",
        "place_of_supply": "Karnataka (29)",
        "place_of_supply_state_code": "29",
        "line_items": [{
            "quantity": 1, "unit_price": 100, "gross_amount": 100,
            "discount_rate": 0, "discount_amount": 0,
            "gst_rate": "18%", "amount": 100,
        }],
        "subtotal": 100, "tax_amount": 18,
        "tax_components": {"cgst": 0, "sgst": 0, "igst": 18},
        "round_off": 0, "grand_total": 118,
    }
    scenarios = [
        ("wrong CGST/SGST split on interstate supply", {
            **base, "tax_components": {"cgst": 9, "sgst": 9, "igst": 0}
        }),
        ("missing place of supply", {
            **base, "place_of_supply": None, "place_of_supply_state_code": None
        }),
    ]
    passed = 0
    for name, invoice in scenarios:
        result = validate_invoice(invoice)
        tax_check = next(
            (item for item in result.get("checks", [])
             if item.get("check") == "tax_type_consistency"),
            None,
        )
        if tax_check and not tax_check.get("passed") and result.get("validation_status") == "needs_review":
            passed += 1
            print(f"[PASS] Negative tax test — {name} correctly flagged")
        else:
            print(f"[FAIL] Negative tax test — {name} was not flagged")
    return passed, len(scenarios)

def main() -> int:
    print("INVOICESENSE — INDIAN GST REGRESSION TESTS")
    print("=" * 54)
    passed_cases = 0
    total_checks = 0

    for case in CASES:
        passed, error, check_count = run_case(case)
        if passed:
            passed_cases += 1
            total_checks += check_count
            print(f"[PASS] {case['file']} — {case['name']} ({check_count} validation checks)")
        else:
            print(f"[FAIL] {case['file']} — {case['name']}")
            print(f"       {error}")

    print("-" * 54)
    print(f"Fixtures passed: {passed_cases}/{len(CASES)}")
    print(f"Validation checks passed: {total_checks}")
    negative_passed, negative_total = run_tax_type_negative_tests()
    print(f"Negative tax-type tests passed: {negative_passed}/{negative_total}")

    if passed_cases == len(CASES) and negative_passed == negative_total:
        print("RESULT: ALL REGRESSION TESTS PASSED")
        return 0

    print("RESULT: REGRESSION FAILURES FOUND")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
