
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


def save_invoice(
    source_file: str,
    file_sha256: str,
    pdf_extraction: dict,
    invoice: dict,
    validation: dict,
) -> dict:
    """Save an extracted and validated invoice in MongoDB."""

    collection = get_invoice_collection()

    existing = collection.find_one(
        {"file_sha256": file_sha256}
    )

    if existing:
        return {
            "id": str(existing["_id"]),
            "duplicate": True,
            "message": "This exact invoice file has already been processed.",
        }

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

        return {
            "id": str(result.inserted_id),
            "duplicate": False,
            "message": "Invoice saved successfully.",
        }

    except DuplicateKeyError:
        existing = collection.find_one(
            {"file_sha256": file_sha256}
        )

        if existing:
            return {
                "id": str(existing["_id"]),
                "duplicate": True,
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
    """Return the most recently processed invoices."""

    collection = get_invoice_collection()

    documents = collection.find().sort(
        "created_at", -1
    ).limit(limit)

    results = []

    for document in documents:
        document["id"] = str(document.pop("_id"))
        results.append(document)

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
