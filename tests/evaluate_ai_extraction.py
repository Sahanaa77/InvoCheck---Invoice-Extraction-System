
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.invoice_extractor import extract_invoice
from backend.ai_extractor import extract_invoice_with_ai


FIXTURE_DIR = ROOT / "data" / "invoices"
TOLERANCE = 0.20

HEADER_FIELDS = [
    "vendor",
    "buyer",
    "invoice_number",
    "invoice_date",
    "tax_identifier",
    "buyer_tax_identifier",
    "place_of_supply_state_code",
    "subtotal",
    "tax_amount",
    "round_off",
    "grand_total",
]

NUMERIC_FIELDS = {
    "subtotal",
    "tax_amount",
    "round_off",
    "grand_total",
    "quantity",
    "unit_price",
    "gross_amount",
    "discount_rate",
    "discount_amount",
    "amount",
    "gst_amount",
}

ITEM_FIELDS = [
    "description",
    "hsn",
    "code_type",
    "quantity",
    "unit_price",
    "gross_amount",
    "discount_rate",
    "discount_amount",
    "gst_rate",
    "amount",
]


def normalize_gst_rate(value):
    if value is None:
        return None

    text = str(value).strip().replace(" ", "")

    if text.startswith("%"):
        text = text[1:] + "%"

    if text.endswith("%"):
        try:
            number = float(text[:-1])
            return f"{number:g}%"
        except ValueError:
            return text.casefold()

    return text.casefold()


def values_match(expected, actual, field):
    if expected is None and actual is None:
        return True

    if expected is None or actual is None:
        return False

    if field == "gst_rate":
        return normalize_gst_rate(expected) == normalize_gst_rate(actual)

    if field in NUMERIC_FIELDS:
        try:
            return abs(float(expected) - float(actual)) <= TOLERANCE
        except (TypeError, ValueError):
            return False

    return str(expected).strip().casefold() == str(actual).strip().casefold()


def evaluate_invoice(path):
    print(f"\n{'=' * 65}")
    print(f"Evaluating: {path.name}")
    print("=" * 65)

    invoice_text = path.read_text(encoding="utf-8")

    expected = extract_invoice(invoice_text)
    actual = extract_invoice_with_ai(invoice_text)

    if not isinstance(expected, dict) or not isinstance(actual, dict):
        raise ValueError("An extractor did not return a dictionary.")

    checks = []

    for field in HEADER_FIELDS:
        checks.append((field, expected.get(field), actual.get(field)))

    expected_items = expected.get("line_items", [])
    actual_items = actual.get("line_items", [])

    checks.append(
        ("line_item_count", len(expected_items), len(actual_items))
    )

    for index in range(max(len(expected_items), len(actual_items))):
        expected_item = (
            expected_items[index] if index < len(expected_items) else {}
        )
        actual_item = (
            actual_items[index] if index < len(actual_items) else {}
        )

        for field in ITEM_FIELDS:
            checks.append((
                f"item_{index + 1}.{field}",
                expected_item.get(field),
                actual_item.get(field),
            ))

    expected_tax = expected.get("tax_components") or {}
    actual_tax = actual.get("tax_components") or {}

    for field in ("cgst", "sgst", "igst"):
        checks.append((
            f"tax_components.{field}",
            expected_tax.get(field),
            actual_tax.get(field),
        ))

    passed = 0

    for field, expected_value, actual_value in checks:
        success = values_match(expected_value, actual_value, field)

        if success:
            passed += 1
            status = "PASS"
        else:
            status = "FAIL"

        print(
            f"[{status}] {field}: "
            f"expected={expected_value!r}, actual={actual_value!r}"
        )

    total = len(checks)
    percentage = passed / total * 100 if total else 0

    print(f"\nResult: {passed}/{total} ({percentage:.2f}%)")

    return passed, total


def main():
    fixtures = sorted(FIXTURE_DIR.glob("indian_gst_*.txt"))

    total_passed = 0
    total_checks = 0
    failed_files = []

    if not fixtures:
        print("ERROR: No invoice fixtures found.")
        return

    for fixture in fixtures:
        try:
            passed, total = evaluate_invoice(fixture)
            total_passed += passed
            total_checks += total
        except Exception as exc:
            failed_files.append((fixture.name, str(exc)))
            print(f"\nERROR evaluating {fixture.name}: {exc}")

    percentage = (
        total_passed / total_checks * 100 if total_checks else 0
    )

    print("\n" + "=" * 65)
    print("OVERALL AI EXTRACTION EVALUATION")
    print("=" * 65)
    print(f"Fixtures found: {len(fixtures)}")
    print(f"Successfully evaluated: {len(fixtures) - len(failed_files)}")
    print(f"Failed evaluations: {len(failed_files)}")
    print(f"Passed checks: {total_passed}/{total_checks}")
    print(f"Agreement: {percentage:.2f}%")

    if failed_files:
        print("\nFailed invoices:")
        for filename, error in failed_files:
            print(f"- {filename}: {error}")

    print("=" * 65)


if __name__ == "__main__":
    main()
