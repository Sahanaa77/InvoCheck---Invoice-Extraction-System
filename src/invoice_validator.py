
import argparse
import json
import re
from pathlib import Path
from decimal import Decimal, InvalidOperation

TOLERANCE = Decimal("0.20")

STATE_CODES = {
    "JAMMU AND KASHMIR": "01", "HIMACHAL PRADESH": "02",
    "PUNJAB": "03", "CHANDIGARH": "04", "UTTARAKHAND": "05",
    "HARYANA": "06", "DELHI": "07", "RAJASTHAN": "08",
    "UTTAR PRADESH": "09", "BIHAR": "10", "SIKKIM": "11",
    "ARUNACHAL PRADESH": "12", "NAGALAND": "13", "MANIPUR": "14",
    "MIZORAM": "15", "TRIPURA": "16", "MEGHALAYA": "17",
    "ASSAM": "18", "WEST BENGAL": "19", "JHARKHAND": "20",
    "ODISHA": "21", "CHHATTISGARH": "22", "MADHYA PRADESH": "23",
    "GUJARAT": "24", "DAMAN AND DIU": "25",
    "DADRA AND NAGAR HAVELI": "26", "MAHARASHTRA": "27",
    "KARNATAKA": "29", "GOA": "30", "LAKSHADWEEP": "31",
    "KERALA": "32", "TAMIL NADU": "33", "PUDUCHERRY": "34",
    "ANDAMAN AND NICOBAR ISLANDS": "35", "TELANGANA": "36",
    "ANDHRA PRADESH": "37", "LADAKH": "38",
    "OTHER TERRITORY": "97", "ANDHRA PRADESH (OLD)": "28",
}


def money(value):
    if value is None:
        return None
    try:
        return Decimal(str(value).replace(",", "").replace("₹", "").strip())
    except (InvalidOperation, ValueError, TypeError):
        return None


def is_valid_gstin(value):
    if not value:
        return False
    pattern = r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"
    return bool(re.fullmatch(pattern, str(value).strip().upper()))


def add_check(checks, name, passed, success_message, failure_message):
    checks.append({
        "check": name,
        "passed": bool(passed),
        "message": success_message if passed else failure_message,
    })


def get_place_of_supply_code(invoice):
    code = invoice.get("place_of_supply_state_code")
    if code is not None and re.fullmatch(r"\d{2}", str(code).strip()):
        return str(code).strip()

    raw = invoice.get("place_of_supply")
    if not raw:
        return None

    raw = str(raw).strip()
    match = re.search(r"\b(\d{2})\s*\)?\s*$", raw)
    if match:
        return match.group(1)

    normalized = re.sub(r"\([^)]*\)", "", raw).upper()
    normalized = re.sub(r"[^A-Z ]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    for state_name in sorted(STATE_CODES, key=len, reverse=True):
        if state_name in normalized:
            return STATE_CODES[state_name]
    return None


def validate_tax_type(invoice, checks, warnings):
    seller_gstin = invoice.get("tax_identifier")
    if not is_valid_gstin(seller_gstin):
        return "not_applicable"

    seller_state = str(seller_gstin).strip()[:2]
    place_state = get_place_of_supply_code(invoice)
    components = invoice.get("tax_components") or {}

    cgst = money(components.get("cgst")) or Decimal("0")
    sgst = money(components.get("sgst")) or Decimal("0")
    igst = money(components.get("igst")) or Decimal("0")
    tax = money(invoice.get("tax_amount"))

    if place_state is None:
        message = (
            "Place of supply is missing or ambiguous; "
            "tax type needs review."
        )
        warnings.append(message)
        add_check(checks, "tax_type_consistency", False,
                  "Place of supply is available for tax-type validation.",
                  message)
        return "needs_review"

    if tax is None:
        message = "Tax amount is missing; tax type needs review."
        warnings.append(message)
        add_check(checks, "tax_type_consistency", False,
                  "Tax amount is available for tax-type validation.",
                  message)
        return "needs_review"

    if abs(tax) <= TOLERANCE:
        add_check(checks, "tax_type_consistency", True,
                  "No material GST charged.",
                  "Tax-type consistency failed.")
        return "no_tax_charged"

    if seller_state == place_state:
        correct = cgst > 0 and sgst > 0 and abs(igst) <= TOLERANCE
        message = (
            f"Intrastate supply: supplier state {seller_state} matches "
            f"place of supply {place_state}; CGST and SGST are present "
            "and IGST is zero."
        )
        failure = (
            f"Intrastate supply expected CGST + SGST; found "
            f"CGST={cgst}, SGST={sgst}, IGST={igst}."
        )
        mode = "intrastate"
    else:
        correct = igst > 0 and abs(cgst) <= TOLERANCE and abs(sgst) <= TOLERANCE
        message = (
            f"Interstate supply: supplier state {seller_state} differs "
            f"from place of supply {place_state}; IGST is present and "
            "CGST/SGST are zero."
        )
        failure = (
            f"Interstate supply expected IGST; found "
            f"CGST={cgst}, SGST={sgst}, IGST={igst}."
        )
        mode = "interstate"

    add_check(checks, "tax_type_consistency", correct, message, failure)

    if not correct:
        warnings.append(f"GST tax-type consistency needs review: {failure}")
        return "needs_review"

    return mode


def validate_additional_charges(charges, checks, warnings):
    """
    Validate separately billed charges.

    A charge with no GST rate and no GST amount is treated as
    tax-unverified, not automatically tax-free.
    """
    total_charges = Decimal("0.00")
    known_charge_gst = Decimal("0.00")
    has_unknown_tax = False

    for index, charge in enumerate(charges, start=1):
        description = charge.get("description", f"Additional charge {index}")
        amount = money(charge.get("amount"))
        gst_rate = money(charge.get("gst_rate"))
        gst_amount = money(charge.get("gst_amount"))

        if amount is None or amount < 0:
            add_check(
                checks,
                f"additional_charge_{index}_amount",
                False,
                "Additional charge amount is valid.",
                f"{description}: amount is missing or invalid.",
            )
            continue

        total_charges += amount

        add_check(
            checks,
            f"additional_charge_{index}_amount",
            True,
            f"{description}: charge amount {amount:.2f} extracted.",
            f"{description}: charge amount is invalid.",
        )

        if gst_rate is None and gst_amount is None:
            has_unknown_tax = True
            warnings.append(
                f"{description} ({amount:.2f}) was extracted, but its GST "
                "rate and GST amount were not stated. Tax treatment needs review."
            )
            add_check(
                checks,
                f"additional_charge_{index}_gst",
                False,
                "Additional charge GST information is available.",
                f"{description}: GST treatment is not specified; "
                "cannot verify its tax amount.",
            )
            continue

        if gst_amount is not None:
            if gst_amount < 0:
                add_check(
                    checks,
                    f"additional_charge_{index}_gst",
                    False,
                    "Additional charge GST amount is valid.",
                    f"{description}: GST amount cannot be negative.",
                )
                has_unknown_tax = True
                continue

            known_charge_gst += gst_amount

            if gst_rate is not None:
                expected_gst = amount * gst_rate / Decimal("100")
                correct = (
                    Decimal("0") <= gst_rate <= Decimal("100")
                    and abs(expected_gst - gst_amount) <= TOLERANCE
                )
                add_check(
                    checks,
                    f"additional_charge_{index}_gst",
                    correct,
                    f"{description}: GST at {gst_rate}% matches "
                    f"{gst_amount:.2f}.",
                    f"{description}: expected GST {expected_gst:.2f}, "
                    f"found {gst_amount:.2f}.",
                )
                if not correct:
                    has_unknown_tax = True
            else:
                has_unknown_tax = True
                warnings.append(
                    f"{description}: GST amount is printed, but its GST "
                    "rate is not available for rate verification."
                )
                add_check(
                    checks,
                    f"additional_charge_{index}_gst",
                    False,
                    "Additional charge GST rate is available.",
                    f"{description}: GST amount is present, but GST rate "
                    "is unavailable.",
                )

        elif gst_rate is not None:
            if gst_rate < 0 or gst_rate > 100:
                has_unknown_tax = True
                add_check(
                    checks,
                    f"additional_charge_{index}_gst",
                    False,
                    "Additional charge GST rate is valid.",
                    f"{description}: invalid GST rate {gst_rate}.",
                )
            else:
                calculated = amount * gst_rate / Decimal("100")
                known_charge_gst += calculated
                add_check(
                    checks,
                    f"additional_charge_{index}_gst",
                    True,
                    f"{description}: GST at {gst_rate}% calculated "
                    f"as {calculated:.2f}.",
                    "Additional charge GST calculation failed.",
                )

    return total_charges, known_charge_gst, has_unknown_tax


def validate_invoice(invoice):
    checks = []
    warnings = []
    items = invoice.get("line_items", [])
    charges = invoice.get("additional_charges", [])

    if not items:
        add_check(
            checks, "line_items_present", False,
            "Line items were extracted.",
            "No line items were extracted."
        )

    calculated_items_total = Decimal("0.00")
    calculated_gst_total = Decimal("0.00")
    gst_rates_found = False

    for index, item in enumerate(items, start=1):
        quantity = money(item.get("quantity"))
        unit_price = money(item.get("unit_price"))
        amount = money(item.get("amount"))

        if quantity is None or unit_price is None or amount is None:
            add_check(
                checks, f"line_item_{index}", False,
                "Line item calculation is valid.",
                "Missing quantity, unit price, or amount."
            )
            continue

        expected_gross = quantity * unit_price
        recorded_gross = money(item.get("gross_amount"))
        if recorded_gross is None:
            recorded_gross = expected_gross

        add_check(
            checks, f"line_item_{index}_gross",
            abs(expected_gross - recorded_gross) <= TOLERANCE,
            "Quantity multiplied by unit price matches gross amount.",
            f"Expected gross amount {expected_gross}, found {recorded_gross}.",
        )

        discount_amount = money(item.get("discount_amount"))
        discount_rate = money(
            str(item.get("discount_rate", 0)).replace("%", "")
        )
        discount_amount = (
            discount_amount if discount_amount is not None else Decimal("0")
        )
        discount_rate = (
            discount_rate if discount_rate is not None else Decimal("0")
        )

        expected_discount = expected_gross * discount_rate / Decimal("100")
        add_check(
            checks, f"line_item_{index}_discount",
            abs(expected_discount - discount_amount) <= TOLERANCE,
            "Discount amount matches the discount percentage.",
            f"Expected discount {expected_discount}, found {discount_amount}.",
        )

        expected_net = expected_gross - discount_amount
        add_check(
            checks, f"line_item_{index}_net",
            abs(expected_net - amount) <= TOLERANCE,
            "Gross amount minus discount matches the line amount.",
            f"Expected net amount {expected_net}, found {amount}.",
        )

        calculated_items_total += amount

        gst_rate_value = item.get("gst_rate")
        if gst_rate_value is not None:
            gst_rates_found = True
            gst_rate = money(str(gst_rate_value).replace("%", ""))

            if gst_rate is None or gst_rate < 0 or gst_rate > 100:
                add_check(
                    checks, f"line_item_{index}_gst", False,
                    "GST rate is valid.",
                    f"Invalid GST rate: {gst_rate_value}."
                )
            else:
                expected_item_gst = amount * gst_rate / Decimal("100")
                calculated_gst_total += expected_item_gst
                add_check(
                    checks, f"line_item_{index}_gst", True,
                    f"GST at {gst_rate}% calculated as {expected_item_gst:.2f}.",
                    "GST calculation failed."
                )

    charges_total, additional_charge_gst, unknown_charge_tax = (
        validate_additional_charges(charges, checks, warnings)
    )

    calculated_subtotal = calculated_items_total + charges_total
    subtotal = money(invoice.get("subtotal"))

    if subtotal is not None and (items or charges):
        add_check(
            checks, "subtotal",
            abs(calculated_subtotal - subtotal) <= TOLERANCE,
            "Line items and additional charges match the taxable subtotal.",
            f"Calculated subtotal is {calculated_subtotal:.2f}, "
            f"but printed subtotal is {subtotal:.2f}.",
        )
    else:
        add_check(
            checks, "subtotal", False,
            "Line items and additional charges match the subtotal.",
            "Subtotal is missing or line items are unavailable."
        )

    tax = money(invoice.get("tax_amount"))

    if gst_rates_found:
        if tax is not None and unknown_charge_tax:
            add_check(
                checks,
                "line_item_gst_total",
                False,
                "GST across line items and additional charges is reconciled.",
                f"GST calculated on product line items is "
                f"{calculated_gst_total:.2f}. Additional charge GST "
                "treatment is not fully specified, so the invoice GST "
                f"of {tax:.2f} cannot yet be fully reconciled.",
            )
            warnings.append(
                "Invoice GST reconciliation is incomplete because at "
                "least one additional charge has unverified tax treatment. "
                "The product GST calculation is not being treated as an "
                "incorrect calculation."
            )
        elif tax is not None:
            expected_total_gst = calculated_gst_total + additional_charge_gst
            add_check(
                checks, "line_item_gst_total",
                abs(expected_total_gst - tax) <= TOLERANCE,
                f"Calculated GST ({expected_total_gst:.2f}) matches invoice tax.",
                f"Calculated GST is {expected_total_gst:.2f}, "
                f"but invoice tax is {tax:.2f}.",
            )
        else:
            add_check(
                checks, "line_item_gst_total", False,
                "Calculated GST matches invoice tax.",
                "Invoice tax amount is missing."
            )
    else:
        add_check(
            checks, "line_item_gst_total", True,
            "No per-item GST rates supplied; GST calculation not applicable.",
            "GST calculation failed."
        )

    components = invoice.get("tax_components", {}) or {}
    cgst = money(components.get("cgst")) or Decimal("0.00")
    sgst = money(components.get("sgst")) or Decimal("0.00")
    igst = money(components.get("igst")) or Decimal("0.00")
    component_total = cgst + sgst + igst
    has_gst_components = any(
        value != Decimal("0.00") for value in (cgst, sgst, igst)
    )

    if has_gst_components and tax is not None:
        add_check(
            checks, "tax_components",
            abs(component_total - tax) <= TOLERANCE,
            "CGST, SGST and IGST components match total tax.",
            f"Tax components total {component_total}, but tax amount is {tax}.",
        )
    elif tax is not None:
        add_check(
            checks, "tax_components", True,
            "No GST components supplied; tax component comparison not applicable.",
            "Tax component comparison failed."
        )
    else:
        add_check(
            checks, "tax_components", False,
            "Tax components are valid.",
            "Tax amount is missing."
        )

    grand_total = money(invoice.get("grand_total"))
    round_off = money(invoice.get("round_off")) or Decimal("0.00")

    if subtotal is not None and tax is not None and grand_total is not None:
        expected_total = subtotal + tax + round_off
        add_check(
            checks, "grand_total",
            abs(expected_total - grand_total) <= TOLERANCE,
            "Subtotal plus tax and round-off matches grand total.",
            f"Expected {expected_total}, found {grand_total}.",
        )
    else:
        add_check(
            checks, "grand_total", False,
            "Grand total calculation is valid.",
            "Subtotal, tax, or grand total is missing."
        )

    seller_gstin = invoice.get("tax_identifier")

    if not seller_gstin:
        seller_gstin_status = "not_provided"
        warnings.append("Seller tax identifier was not found.")
    elif is_valid_gstin(seller_gstin):
        seller_gstin_status = "gstin_format"
        add_check(
            checks, "seller_gstin_format", True,
            "Seller GSTIN matches the expected structure.",
            "Seller GSTIN format is invalid."
        )
    else:
        seller_gstin_status = "not_gstin_format"
        warnings.append(
            "Seller tax identifier does not match Indian GSTIN format. "
            "It may belong to another country's tax system."
        )

    buyer_gstin = invoice.get("buyer_tax_identifier")
    if buyer_gstin:
        add_check(
            checks, "buyer_gstin_format", is_valid_gstin(buyer_gstin),
            "Buyer GSTIN matches the expected structure.",
            "Buyer GSTIN format is invalid."
        )

    tax_type_status = validate_tax_type(invoice, checks, warnings)
    passed_checks = all(check["passed"] for check in checks)

    printed_invoice_gst = money(invoice.get("tax_amount"))

    known_calculated_gst = (
        calculated_gst_total + additional_charge_gst
        if gst_rates_found
        else None
    )

    unreconciled_gst_difference = (
        printed_invoice_gst - known_calculated_gst
        if printed_invoice_gst is not None
        and known_calculated_gst is not None
        else None
    )

    gst_reconciliation = {
        "product_gst": float(calculated_gst_total),
        "additional_charge_gst": (
            None if unknown_charge_tax else float(additional_charge_gst)
        ),
        "known_calculated_gst": (
            float(known_calculated_gst)
            if known_calculated_gst is not None
            else None
        ),
        "printed_invoice_gst": (
            float(printed_invoice_gst)
            if printed_invoice_gst is not None
            else None
        ),
        "unreconciled_difference": (
            float(unreconciled_gst_difference)
            if unreconciled_gst_difference is not None
            else None
        ),
        "additional_charge_gst_status": (
            "unverified" if unknown_charge_tax else "verified"
        ),
        "status": (
            "needs_review"
            if unknown_charge_tax
            or (
                unreconciled_gst_difference is not None
                and abs(unreconciled_gst_difference) > TOLERANCE
            )
            else "reconciled"
        ),
    }

    return {
        "checks": checks,
        "calculated_items_subtotal": float(calculated_items_total),
        "calculated_additional_charges": float(charges_total),
        "calculated_subtotal": float(calculated_subtotal),
        "calculated_gst_total": (
            float(calculated_gst_total + additional_charge_gst)
            if gst_rates_found else None
        ),
        "additional_charge_tax_unverified": unknown_charge_tax,
        "gst_reconciliation": gst_reconciliation,
        "tax_identifier_type": seller_gstin_status,
        "gstin_structure_check": (
            "passed" if seller_gstin_status == "gstin_format"
            else "not_applicable"
        ),
        "place_of_supply_state_code": get_place_of_supply_code(invoice),
        "tax_type_consistency": tax_type_status,
        "warnings": warnings,
        "validation_status": "passed" if passed_checks else "needs_review",
    }


def main():
    parser = argparse.ArgumentParser(
        description="Validate extracted invoice JSON."
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="data/outputs/invoice_result.json"
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"Invoice JSON not found: {input_path}")

    invoice = json.loads(input_path.read_text(encoding="utf-8"))
    validation = validate_invoice(invoice)
    invoice["validation"] = validation

    input_path.write_text(
        json.dumps(invoice, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\nINVOICE VALIDATION REPORT")
    print("=" * 50)

    for check in validation["checks"]:
        status = "PASS" if check["passed"] else "FAIL"
        print(f"[{status}] {check['check']}: {check['message']}")

    if validation["calculated_gst_total"] is not None:
        print(
            "\nCalculated GST across verified rates: "
            f"{validation['calculated_gst_total']:.2f}"
        )

    print(
        "\nCalculated additional charges: "
        f"{validation['calculated_additional_charges']:.2f}"
    )
    print(f"Tax identifier type: {validation['tax_identifier_type']}")
    print(f"Tax type consistency: {validation['tax_type_consistency']}")
    print(f"Overall status: {validation['validation_status']}")

    for warning in validation["warnings"]:
        print(f"WARNING: {warning}")

    print(f"\nUpdated JSON: {input_path}")


if __name__ == "__main__":
    main()
