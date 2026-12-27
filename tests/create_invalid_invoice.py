import json
from pathlib import Path

source = Path("data/outputs/invoice_result.json")
target = Path("data/outputs/test_invalid_invoice.json")

invoice = json.loads(source.read_text(encoding="utf-8"))

# Deliberately introduce an incorrect grand total.
invoice["grand_total"] = 300.00

# Remove the previous validation result.
invoice.pop("validation", None)

target.write_text(
    json.dumps(invoice, indent=4),
    encoding="utf-8"
)

print("Created test invoice with an incorrect grand total.")
