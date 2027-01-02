
import re
import json
import argparse
from pathlib import Path


GSTIN_PATTERN = r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"
NUMBER_PATTERN = r"[\d,]+(?:\.\d{1,2})?"


def clean_text(text):
    return text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def find_first(patterns, text):
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
        if match:
            return match.group(1).strip()
    return None

def normalize_invoice_number(value):
    """
    Correct common OCR confusion in uppercase invoice identifiers.

    Only converts lowercase 'l' to uppercase 'I' when the identifier
    otherwise follows an uppercase alphanumeric pattern.
    """
    if not value:
        return value

    if re.fullmatch(r"[A-Z0-9/-]*l[A-Z0-9l/-]*", value):
        return value.replace("l", "I")

    return value

def to_number(value):
    if value is None:
        return None
    cleaned = str(value).strip().replace(",", "").replace("â‚¹", "").replace("$", "")
    cleaned = re.sub(r"^(-?)I(?=\d)", r"\1", cleaned, flags=re.I)
    return float(cleaned.strip())


def extract_vendor(lines):
    ignored = {
        "TAX INVOICE", "INVOICE", "ORIGINAL FOR RECIPIENT",
        "ORIGINAL FOR BUYER"
    }
    for line in lines:
        normalized = line.strip().upper()
        if not normalized or normalized.startswith("--- PAGE"):
            continue
        if normalized in ignored:
            continue
        if re.match(r"^(GSTIN|PAN|INVOICE NO|INVOICE DATE|DATE)\s*:", line, re.I):
            continue
        return line.strip()
    return None


def extract_buyer(lines):
    for line in lines:
        match = re.match(
            r"^\s*(?:Buyer|Billed\s+To|Bill\s+To)\s*:\s*(.+?)\s*$",
            line, re.I
        )
        if match and match.group(1).strip():
            return match.group(1).strip()

    for index, line in enumerate(lines):
        if re.fullmatch(r"\s*(?:BILL TO|BILLED TO)\s*:?\s*", line, re.I):
            for next_line in lines[index + 1:]:
                if next_line.strip():
                    return next_line.strip()
    return None


def extract_gst_components(text):
    components = {}

    for label in ("CGST", "SGST", "IGST"):
        pattern = (
            rf"(?im)^\s*{label}\s*@?\s*[\d.]*\s*%?\s*:?\s*"
            rf"(?:Rs\.?|INR|[₹$])?\s*({NUMBER_PATTERN})\s*$"
        )

        value = find_first([pattern], text)
        components[label.lower()] = to_number(value) if value else 0.0

    return components


def _is_number(value):
    return bool(re.fullmatch(NUMBER_PATTERN, value.strip()))


def detect_code_type(text, code, description=""):
    if re.search(r"\b(?:SERVICE ACCOUNTING CODE|SAC)\b", text, re.I):
        return "sac"
    code = str(code).strip()
    if re.fullmatch(r"\d{6}", code) and code.startswith("99"):
        return "sac"
    return "hsn"


def build_indian_item(
    text, description, code, quantity, rate, discount, gst_rate, amount
):
    quantity_value = float(quantity)
    rate_value = to_number(rate)
    gross_amount = quantity_value * rate_value

    if discount.endswith("%"):
        discount_rate = float(discount[:-1])
        discount_amount = gross_amount * discount_rate / 100
    elif _is_number(discount):
        discount_amount = to_number(discount)
        discount_rate = (
            discount_amount / gross_amount * 100 if gross_amount else 0.0
        )
    else:
        return None

    return {
        "description": description.strip(),
        "hsn": code,
        "code_type": detect_code_type(text, code, description),
        "quantity": quantity_value,
        "unit_price": rate_value,
        "gross_amount": round(gross_amount, 2),
        "discount_rate": round(discount_rate, 2),
        "discount_amount": round(discount_amount, 2),
        "gst_rate": gst_rate,
        "amount": to_number(amount),
    }


def extract_indian_items(text):
    items = []
    quantity_pattern = r"\d+(?:\.\d+)?"
    percentage_pattern = r"\d+(?:\.\d+)?%"

    for line in text.splitlines():
        if "|" not in line:
            continue

        columns = [part.strip() for part in line.split("|")]

        if len(columns) == 6:
            description, code, quantity, rate, gst_rate, amount = columns
            discount = "0%"
        elif len(columns) == 7:
            description, code, quantity, rate, discount, gst_rate, amount = columns
        else:
            continue

        if description.lower() in ("description", "item", "particulars"):
            continue
        if not re.fullmatch(r"\d{4,8}", code):
            continue
        if not re.fullmatch(quantity_pattern, quantity):
            continue
        if not _is_number(rate):
            continue
        if not re.fullmatch(percentage_pattern, gst_rate):
            continue
        if not _is_number(amount):
            continue

        item = build_indian_item(
            text, description, code, quantity, rate, discount, gst_rate, amount
        )
        if item:
            items.append(item)

    return items


def extract_stacked_indian_items(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    items = []

    start_index = 0
    for index, line in enumerate(lines):
        if re.search(r"\b(?:Line Items|Items|Description)\b", line, re.I):
            start_index = index + 1
            break

    index = start_index

    while index < len(lines):
        code = lines[index]

        if not re.fullmatch(r"\d{4,8}", code):
            index += 1
            continue

        if index == 0:
            index += 1
            continue

        description = lines[index - 1]

        if description.upper() in {"HSN", "SAC", "QTY", "QUANTITY"}:
            index += 1
            continue

        if index + 4 >= len(lines):
            index += 1
            continue

        quantity = lines[index + 1]
        rate = lines[index + 2]
        next_value = lines[index + 3]

        if not re.fullmatch(r"\d+(?:\.\d+)?", quantity):
            index += 1
            continue

        if not _is_number(rate):
            index += 1
            continue

        if not re.fullmatch(r"\d+(?:\.\d+)?%", next_value):
            index += 1
            continue

        # Layout without discount:
        # HSN -> Quantity -> Rate -> GST rate -> Amount
        if _is_number(lines[index + 4]):
            discount = "0%"
            gst_rate = next_value
            amount = lines[index + 4]
            consumed = 5

        # Layout with discount:
        # HSN -> Quantity -> Rate -> Discount -> GST rate -> Amount
        elif (
            index + 5 < len(lines)
            and re.fullmatch(r"\d+(?:\.\d+)?%", lines[index + 4])
            and _is_number(lines[index + 5])
        ):
            discount = next_value
            gst_rate = lines[index + 4]
            amount = lines[index + 5]
            consumed = 6

        else:
            index += 1
            continue

        if not re.fullmatch(r"\d+(?:\.\d+)?%", gst_rate):
            index += 1
            continue

        item = build_indian_item(
            text,
            description,
            code,
            quantity,
            rate,
            discount,
            gst_rate,
            amount,
        )

        if item:
            items.append(item)

        index += consumed

    return items


def extract_ocr_indian_items(text):
    items = []

    row_pattern = re.compile(
        r"^(?P<description>.*?)\s+"
        r"(?P<code>\d{4,8})\D+"
        r"(?P<quantity>\d+(?:\.\d+)?)\D+"
        r"(?P<rate>[\d,]+(?:\.\d{1,2})?)\D+"
        r"(?P<gst_rate>\d+(?:\.\d+)?%)\D+"
        r"(?P<amount>[\d,]+(?:\.\d{1,2})?)\s*$",
        re.I,
    )

    in_item_section = False

    for original_line in text.splitlines():
        line = original_line.strip()
        if not line:
            continue

        if re.search(r"\bDescription\b", line, re.I) and re.search(
            r"\b(?:HSN|SAC|Qty|Quantity)\b", line, re.I
        ):
            in_item_section = True
            continue

        if not in_item_section:
            continue

        if re.search(
            r"\b(?:Taxable Subtotal|Subtotal|Total GST|CGST|SGST|IGST|"
            r"Grand Total|Net Payable|Amount in Words|Terms|Continued on Page)\b",
            line, re.I
        ):
            in_item_section = False
            continue

        match = row_pattern.match(line)
        if not match:
            continue

        description = match.group("description").strip()
        if not description or description.lower() in {
            "description", "item", "particulars"
        }:
            continue

        item = build_indian_item(
            text,
            description,
            match.group("code"),
            match.group("quantity"),
            match.group("rate"),
            "0%",
            match.group("gst_rate"),
            match.group("amount"),
        )
        if item:
            items.append(item)

    return items


def extract_us_items(text):
    items = []
    item_pattern = re.compile(
        r"(?P<description>[A-Za-z][^\n]+)\n"
        r"(?P<qty>\d+(?:\.\d+)?)\n"
        r"(?P<price>[\d,]+\.\d{2})\n"
        r"(?P<amount>[\d,]+\.\d{2})"
    )

    for match in item_pattern.finditer(text):
        quantity = float(match.group("qty"))
        price = to_number(match.group("price"))
        amount = to_number(match.group("amount"))

        items.append({
            "description": match.group("description").strip(),
            "quantity": quantity,
            "unit_price": price,
            "gross_amount": round(quantity * price, 2),
            "discount_rate": 0.0,
            "discount_amount": 0.0,
            "amount": amount,
        })

    return items


def extract_additional_charges(text):
    """
    Extract separately billed charges without treating them as product items.

    GST rate and GST amount remain None unless explicitly printed.
    This prevents the system from assuming a tax rate.
    """
    charges = []

    charge_patterns = [
        (
            r"(?im)^\s*(Packing\s+and\s+Handling)\s*:?\s*"
            r"(?:₹|Rs\.?|INR)?\s*(" + NUMBER_PATTERN + r")\s*$"
        ),
        (
            r"(?im)^\s*(Freight\s+and\s+Handling|Freight|"
            r"Packing\s+Charges|Handling\s+Charges|"
            r"Transportation\s+Charges|Delivery\s+Charges)\s*:?\s*"
            r"(?:₹|Rs\.?|INR)?\s*(" + NUMBER_PATTERN + r")\s*$"
        ),
    ]

    seen = set()

    for pattern in charge_patterns:
        for match in re.finditer(pattern, text):
            description = re.sub(r"\s+", " ", match.group(1)).strip()
            amount = to_number(match.group(2))

            key = (description.lower(), amount)
            if amount is None or key in seen:
                continue

            seen.add(key)
            charges.append({
                "description": description,
                "amount": amount,
                "gst_rate": None,
                "gst_amount": None,
            })

    return charges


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
    "ANDHRA PRADESH": "37", "KARNATAKA": "29", "GOA": "30",
    "LAKSHADWEEP": "31", "KERALA": "32", "TAMIL NADU": "33",
    "PUDUCHERRY": "34", "ANDAMAN AND NICOBAR ISLANDS": "35",
    "TELANGANA": "36", "LADAKH": "38", "OTHER TERRITORY": "97",
    "ANDHRA PRADESH (OLD)": "28",
}


def extract_place_of_supply(text):
    raw = find_first([
        r"(?im)^\s*Place\s+of\s+Supply\s*:?\s+(.+?)\s*$",
        r"(?im)^\s*Place\s+of\s+Supply\s*\n\s*(.+?)\s*$",
    ], text)

    if not raw:
        return None, None

    explicit = re.search(r"\b(\d{2})\s*\)?\s*$", raw)
    if explicit:
        return raw.strip(), explicit.group(1)

    normalized = re.sub(r"\([^)]*\)", "", raw).strip().upper()
    normalized = re.sub(r"[^A-Z ]", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    for state_name in sorted(STATE_CODES, key=len, reverse=True):
        if state_name in normalized:
            return raw.strip(), STATE_CODES[state_name]

    return raw.strip(), None


def extract_invoice(text):
    text = clean_text(text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    invoice_number = normalize_invoice_number(find_first([
        r"Invoice\s*#\s*:\s*\n?\s*([A-Z0-9/-]+)",
        r"Invoice\s*(?:No\.?|Number)\s*[:#]?\s*\n?\s*([A-Z0-9/-]+)",
    ], text))

    invoice_date = find_first([
        r"Invoice\s*Date\s*:\s*\n?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        r"Invoice\s*Date\s*\n\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        r"(?m)^Date\s*:\s*\n?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
    ], text)

    vendor = extract_vendor(lines)
    buyer = extract_buyer(lines)

    gstins = re.findall(GSTIN_PATTERN, text, re.IGNORECASE)
    seller_gstin = gstins[0].upper() if gstins else None
    buyer_gstin = gstins[1].upper() if len(gstins) > 1 else None

    us_tax_id = find_first([r"Tax ID:\s*([A-Z0-9-]+)"], text)
    tax_identifier = seller_gstin or us_tax_id
    tax_identifier_type = (
        "GSTIN" if seller_gstin else "unknown" if not us_tax_id else "non_gstin"
    )

    subtotal = find_first([
        rf"(?im)^\s*Taxable\s+Subtotal\s*:?\s*\n?\s*(?:Rs\.?|INR|[₹$]|[Ii])?\s*({NUMBER_PATTERN})\s*$",
        rf"(?im)^\s*Taxable Value\s*:?\s*\n?\s*(?:Rs\.?|INR|[₹$]|[Ii])?\s*({NUMBER_PATTERN})\s*$",
        rf"(?im)^\s*Subtotal\s*:?\s*\n?\s*(?:Rs\.?|INR|[₹$]|[Ii])?\s*({NUMBER_PATTERN})\s*$",
    ], text)

    gst_components = extract_gst_components(text)

    if any(value > 0 for value in gst_components.values()):
        tax_amount = sum(gst_components.values())
    else:
        tax = find_first([
            rf"Sales Tax\s*(?:\([^)]*\))?\s*\n?\s*\$?\s*({NUMBER_PATTERN})",
            rf"(?im)^\s*Total GST\s*:\s*(?:[₹$]|[Ii])?\s*({NUMBER_PATTERN})\s*$",
            rf"(?im)^\s*Tax\s*:\s*(?:[₹$]|[Ii])?\s*({NUMBER_PATTERN})\s*$",
        ], text)
        tax_amount = to_number(tax) if tax else None

    total = find_first([
        rf"(?im)^\s*Grand Total\s*:?\s*\n?\s*(?:Rs\.?|INR|[₹$]|[Ii])?\s*({NUMBER_PATTERN})\s*$",
        rf"(?im)^\s*Net Payable\s*:?\s*\n?\s*(?:Rs\.?|INR|[₹$]|[Ii])?\s*({NUMBER_PATTERN})\s*$",
        rf"(?im)^\s*TOTAL\s*:?\s*\n?\s*(?:Rs\.?|INR|[₹$])?\s*({NUMBER_PATTERN})\s*$",
    ], text)

    round_off = find_first([
        rf"(?im)^\s*Round\s*Off\s*:\s*(-?(?:[â‚¹$]|[Ii])?\s*{NUMBER_PATTERN})\s*$"
    ], text)

    items = extract_indian_items(text)
    if not items:
        items = extract_stacked_indian_items(text)
    if not items:
        items = extract_ocr_indian_items(text)
    if not items:
        items = extract_us_items(text)

    additional_charges = extract_additional_charges(text)
    place_of_supply, place_of_supply_state_code = extract_place_of_supply(text)

    result = {
        "vendor": vendor,
        "buyer": buyer,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "tax_identifier": tax_identifier,
        "tax_identifier_type": tax_identifier_type,
        "buyer_tax_identifier": buyer_gstin,
        "place_of_supply": place_of_supply,
        "place_of_supply_state_code": place_of_supply_state_code,
        "line_items": items,
        "additional_charges": additional_charges,
        "subtotal": to_number(subtotal),
        "tax_amount": tax_amount,
        "tax_components": gst_components,
        "round_off": to_number(round_off) if round_off else 0.0,
        "grand_total": to_number(total),
    }

    missing = [
        key for key in [
            "vendor", "buyer", "invoice_number", "invoice_date",
            "subtotal", "grand_total"
        ]
        if result[key] is None
    ]

    result["missing_fields"] = missing
    result["extraction_status"] = (
        "complete" if not missing and items else "needs_review"
    )

    return result


def main():
    parser = argparse.ArgumentParser(
        description="Extract structured invoice information from text."
    )
    parser.add_argument("input", help="Invoice text file")
    parser.add_argument(
        "--output",
        default="data/outputs/invoice_result.json"
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    text = input_path.read_text(encoding="utf-8-sig")
    result = extract_invoice(text)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(result, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    print(json.dumps(result, indent=4, ensure_ascii=False))
    print(f"\nJSON saved to: {output_path}")


if __name__ == "__main__":
    main()
