import re
from datetime import datetime, timezone

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from backend.database import get_database


def get_invoice_collection():
    """Return the invoices collection and ensure indexes exist."""
    collection = get_database()["invoices"]

    collection.create_index(
        "file_sha256",
        unique=True,
        name="unique_file_sha256",
    )

    collection.create_index(
        "created_at",
        name="invoice_created_at",
    )

    collection.create_index(
        "invoice.invoice_number",
        name="invoice_number",
    )

    return collection

def normalize_invoice_identity(value):
    """Normalize invoice numbers for duplicate comparison."""
    if value is None:
        return ""

    return re.sub(r"\s+", "", str(value)).upper()

def save_invoice(
    source_file: str,
    file_sha256: str,
    pdf_extraction: dict,
    invoice: dict,
    validation: dict,
) -> dict:
    """Save an invoice and identify possible invoice-level duplicates."""

    collection = get_invoice_collection()

    # 1. Exact-file duplicate detection.
    existing = collection.find_one(
        {"file_sha256": file_sha256}
    )

    if existing:
        return {
            "id": str(existing["_id"]),
            "duplicate": True,
            "possible_duplicate": False,
            "matching_invoice_id": None,
            "matching_source_file": None,
            "message": "This exact invoice file has already been processed.",
        }

    # 2. Invoice identity duplicate detection.
    seller_gstin = str(
        invoice.get("tax_identifier") or ""
    ).strip().upper()

    invoice_number = normalize_invoice_identity(
        invoice.get("invoice_number")
    )

    possible_match = None

    if (
        re.fullmatch(
            r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]",
            seller_gstin,
        )
        and invoice_number
    ):
        candidates = collection.find(
            {"invoice.tax_identifier": seller_gstin}
        ).sort("created_at", -1)

        for candidate in candidates:
            existing_invoice = candidate.get("invoice", {})

            existing_number = normalize_invoice_identity(
                existing_invoice.get("invoice_number")
            )

            if existing_number == invoice_number:
                possible_match = candidate
                break

    # 3. Save the uploaded PDF as a separate record.
    now = datetime.now(timezone.utc)

    document = {
        "source_file": source_file,
        "file_sha256": file_sha256,
        "pdf_extraction": pdf_extraction,
        "invoice": invoice,
        "validation": validation,
        "revision_history": [],
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = collection.insert_one(document)

        is_possible_duplicate = possible_match is not None

        return {
            "id": str(result.inserted_id),
            "duplicate": False,
            "possible_duplicate": is_possible_duplicate,
            "matching_invoice_id": (
                str(possible_match["_id"])
                if possible_match else None
            ),
            "matching_source_file": (
                possible_match.get("source_file")
                if possible_match else None
            ),
            "message": (
                "Invoice saved, but another record has the same seller GSTIN and invoice number."
                if is_possible_duplicate
                else "Invoice saved successfully."
            ),
        }

    except DuplicateKeyError:
        # Handle simultaneous uploads of the exact same file.
        existing = collection.find_one(
            {"file_sha256": file_sha256}
        )

        if existing:
            return {
                "id": str(existing["_id"]),
                "duplicate": True,
                "possible_duplicate": False,
                "matching_invoice_id": None,
                "matching_source_file": None,
                "message": "This exact invoice file has already been processed.",
            }

        raise

def get_invoice_by_id(invoice_id: str):
    """Retrieve an invoice using its MongoDB ID."""

    if not ObjectId.is_valid(invoice_id):
        return None

    document = get_invoice_collection().find_one(
        {"_id": ObjectId(invoice_id)}
    )

    if document:
        document["id"] = str(document.pop("_id"))

    return document

def list_invoices(limit: int = 50):
    """Return recent invoices with possible-duplicate indicators."""

    collection = get_invoice_collection()

    documents = list(
        collection.find().sort("created_at", -1)
    )

    duplicate_groups = {}

    for document in documents:
        invoice = document.get("invoice", {})

        seller_gstin = str(
            invoice.get("tax_identifier") or ""
        ).strip().upper()

        invoice_number = normalize_invoice_identity(
            invoice.get("invoice_number")
        )

        valid_gstin = re.fullmatch(
            r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]",
            seller_gstin,
        )

        if valid_gstin and invoice_number:
            identity = (seller_gstin, invoice_number)

            duplicate_groups.setdefault(
                identity, []
            ).append(document)

    results = []

    for document in documents[:limit]:
        invoice = document.get("invoice", {})

        seller_gstin = str(
            invoice.get("tax_identifier") or ""
        ).strip().upper()

        invoice_number = normalize_invoice_identity(
            invoice.get("invoice_number")
        )

        identity = (seller_gstin, invoice_number)
        matches = duplicate_groups.get(identity, [])

        matching_records = [
            {
                "id": str(match["_id"]),
                "source_file": match.get("source_file"),
            }
            for match in matches
            if match["_id"] != document["_id"]
        ]

        # Modify a copy, preserving the original MongoDB document.
        result_document = dict(document)
        result_document["id"] = str(
            result_document.pop("_id")
        )
        result_document["possible_duplicate"] = len(matches) > 1
        result_document["matching_records"] = matching_records

        results.append(result_document)

    return results

def update_invoice(
    invoice_id: str,
    updated_invoice: dict,
    updated_validation: dict,
):
    """Update an invoice and preserve its previous version."""

    if not ObjectId.is_valid(invoice_id):
        return None

    collection = get_invoice_collection()
    object_id = ObjectId(invoice_id)

    existing = collection.find_one(
        {"_id": object_id}
    )

    if existing is None:
        return None

    now = datetime.now(timezone.utc)

    previous_revision = {
        "invoice": existing.get("invoice", {}),
        "validation": existing.get("validation", {}),
        "updated_at": existing.get("updated_at"),
        "revision_saved_at": now,
    }

    collection.update_one(
        {"_id": object_id},
        {
            "$set": {
                "invoice": updated_invoice,
                "validation": updated_validation,
                "updated_at": now,
            },
            "$push": {
                "revision_history": previous_revision,
            },
        },
    )

    return get_invoice_by_id(invoice_id)

def get_invoice_revision_history(invoice_id: str):
    """Return previous versions of an invoice."""

    if not ObjectId.is_valid(invoice_id):
        return None

    document = get_invoice_collection().find_one(
        {"_id": ObjectId(invoice_id)},
        {"revision_history": 1},
    )

    if document is None:
        return None

    return document.get("revision_history", [])