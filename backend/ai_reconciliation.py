
import re
from copy import deepcopy


SAFE_SCALAR_FIELDS = [
    "vendor",
    "buyer",
    "invoice_number",
    "invoice_date",
    "tax_identifier",
    "tax_identifier_type",
    "buyer_tax_identifier",
    "place_of_supply",
    "place_of_supply_state_code",
]

REQUIRED_FIELDS = [
    "vendor",
    "buyer",
    "invoice_number",
    "invoice_date",
    "subtotal",
    "grand_total",
]


def is_missing(value):
    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def is_valid_gstin(value):
    if not isinstance(value, str):
        return False

    return bool(
        re.fullmatch(
            r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]",
            value.strip().upper(),
        )
    )


def reconcile_invoice(deterministic_invoice, ai_invoice):
    """
    Supplement deterministic extraction using AI results.

    Existing deterministic values always take priority.
    Financial values and additional charges are never replaced.
    """

    final_invoice = deepcopy(deterministic_invoice)

    for field in SAFE_SCALAR_FIELDS:
        current_value = final_invoice.get(field)
        ai_value = ai_invoice.get(field)

        if not is_missing(current_value):
            continue

        if is_missing(ai_value):
            continue

        if field in {
            "tax_identifier",
            "buyer_tax_identifier",
        }:
            ai_value = ai_value.strip().upper()

            if not is_valid_gstin(ai_value):
                continue

        elif field == "place_of_supply_state_code":
            ai_value = str(ai_value).strip()

            if not re.fullmatch(r"\d{2}", ai_value):
                continue

        else:
            ai_value = str(ai_value).strip()

        final_invoice[field] = ai_value

    # AI line items are accepted only when deterministic
    # extraction did not identify any line items.
    if (
        not final_invoice.get("line_items")
        and isinstance(ai_invoice.get("line_items"), list)
        and ai_invoice["line_items"]
    ):
        final_invoice["line_items"] = deepcopy(
            ai_invoice["line_items"]
        )

    # Recalculate extraction completeness from the final data.
    missing_fields = [
        field
        for field in REQUIRED_FIELDS
        if is_missing(final_invoice.get(field))
    ]

    final_invoice["missing_fields"] = missing_fields

    final_invoice["extraction_status"] = (
        "complete"
        if not missing_fields and final_invoice.get("line_items")
        else "needs_review"
    )

    return final_invoice
