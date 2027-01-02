import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from pymongo.errors import PyMongoError
from bson import ObjectId
from fastapi.responses import JSONResponse, Response

from backend.schemas import (
    HealthResponse,
    InvoiceListResponse,
    InvoiceRecordResponse,
    InvoiceUpdateRequest,
    InvoiceUpdateResponse,
    InvoiceUploadResponse,
)

from backend.invoice_repository import (
    get_invoice_by_id,
    get_invoice_collection,
    get_invoice_revision_history,
    list_invoices,
    save_invoice,
    update_invoice,
)

from backend.ai_extractor import extract_invoice_with_ai
from backend.ai_reconciliation import reconcile_invoice

from src.invoice_extractor import extract_invoice
from src.invoice_validator import validate_invoice
from src.pdf_extractor import extract_pdf


APP_VERSION = "1.0.0"
MAX_UPLOAD_SIZE = 15 * 1024 * 1024  # 15 MB

app = FastAPI(
    title="InvoCheck API",
    description=(
        "Invoice extraction, validation and MongoDB storage API."
    ),
    version=APP_VERSION,
)


@app.get("/api/health", response_model=HealthResponse)
def health_check():
    return {
        "status": "healthy",
        "application": "InvoCheck",
        "version": APP_VERSION,
    }


@app.post(
    "/api/invoices/upload",
    response_model=InvoiceUploadResponse,
)
def upload_invoice(file: UploadFile = File(...)):
    filename = Path(file.filename or "").name

    if not filename:
        raise HTTPException(
            status_code=400,
            detail="A filename is required.",
        )

    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(
            status_code=400,
            detail="Only PDF invoice files are supported.",
        )

    try:
        file_content = file.file.read(MAX_UPLOAD_SIZE + 1)

        if not file_content:
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is empty.",
            )

        if len(file_content) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the 15 MB upload limit.",
            )

        if not file_content.startswith(b"%PDF-"):
            raise HTTPException(
                status_code=400,
                detail="The uploaded file is not a valid PDF.",
            )

        # Calculate a unique hash for the uploaded PDF.
        file_sha256 = hashlib.sha256(file_content).hexdigest()

        with TemporaryDirectory(prefix="invocheck_") as temp_dir:
            temp_path = Path(temp_dir)

            pdf_path = temp_path / "uploaded_invoice.pdf"
            output_dir = temp_path / "extracted"

            pdf_path.write_bytes(file_content)

            # Step 1: Extract text from digital or scanned PDF pages.
            pdf_result = extract_pdf(
                str(pdf_path),
                str(output_dir),
            )

            if pdf_result["status"] == "little_or_no_text_found":
                raise HTTPException(
                    status_code=422,
                    detail="No usable invoice text could be extracted.",
                )

            # Step 2: Read the extracted text.
            extracted_text = Path(
                pdf_result["output_file"]
            ).read_text(encoding="utf-8")

            # Step 3: Perform deterministic invoice extraction.
            invoice = extract_invoice(extracted_text)

            # Step 4: Use AI only when important information is missing.
            ai_used = False
            ai_status = "not_needed"
            ai_error = None

            important_missing = any(
                invoice.get(field) is None
                or (
                    isinstance(invoice.get(field), str)
                    and not invoice.get(field).strip()
                )
                for field in [
                    "vendor",
                    "buyer",
                    "invoice_number",
                    "invoice_date",
                    "subtotal",
                    "grand_total",
                ]
            )

            if important_missing or not invoice.get("line_items"):
                try:
                    ai_invoice = extract_invoice_with_ai(extracted_text)

                    invoice = reconcile_invoice(
                        invoice,
                        ai_invoice,
                    )

                    ai_used = True
                    ai_status = "success"

                except (ValueError, RuntimeError, OSError) as error:
                    ai_status = "failed"
                    ai_error = str(error)

            # Step 5: Validate the final reconciled invoice.
            validation = validate_invoice(invoice)

            # Remove temporary filesystem paths from API metadata.
            pdf_metadata = {
                key: value
                for key, value in pdf_result.items()
                if key != "output_file"
            }

            # Step 5: Save the invoice in MongoDB.
            storage_result = save_invoice(
                source_file=filename,
                file_sha256=file_sha256,
                pdf_extraction=pdf_metadata,
                invoice=invoice,
                validation=validation,
            )

            return jsonable_encoder({
                "message": storage_result["message"],
                "invoice_id": storage_result["id"],
                "duplicate": storage_result["duplicate"],
                "possible_duplicate": storage_result.get(
                    "possible_duplicate", False
                ),
                "matching_invoice_id": storage_result.get(
                    "matching_invoice_id"
                ),
                "matching_source_file": storage_result.get(
                    "matching_source_file"
                ),
                "source_file": filename,
                "pdf_extraction": pdf_metadata,
                "invoice": invoice,
                "validation": validation,
                "ai_processing": {
                    "used": ai_used,
                    "status": ai_status,
                    "error": ai_error,
                },
            })

    except HTTPException:
        raise

    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Invoice processing completed, but database storage is unavailable.",
        ) from error

    except (ValueError, RuntimeError) as error:
        raise HTTPException(
            status_code=422,
            detail=f"Invoice processing failed: {error}",
        ) from error

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred during invoice processing.",
        ) from error

    finally:
        file.file.close()


@app.get(
    "/api/invoices",
    response_model=InvoiceListResponse,
)
def get_invoices(
    limit: int = Query(default=50, ge=1, le=100),
):
    """List recently processed invoices."""

    try:
        invoices = list_invoices(limit=limit)
        total = get_invoice_collection().count_documents({})

        return jsonable_encoder({
            "total": total,
            "invoices": invoices,
        })

    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Invoice database is currently unavailable.",
        ) from error


@app.get(
    "/api/invoices/{invoice_id}",
    response_model=InvoiceRecordResponse,
)
def get_invoice(invoice_id: str):
    """Retrieve one invoice using its MongoDB ID."""

    try:
        invoice = get_invoice_by_id(invoice_id)

        if invoice is None:
            raise HTTPException(
                status_code=404,
                detail="Invoice not found.",
            )

        return jsonable_encoder({
            "invoice": invoice,
        })

    except HTTPException:
        raise

    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Invoice database is currently unavailable.",
        ) from error


@app.patch(
    "/api/invoices/{invoice_id}",
    response_model=InvoiceUpdateResponse,
)
def update_invoice_record(
    invoice_id: str,
    request: InvoiceUpdateRequest,
):
    """Correct invoice data and automatically validate it again."""

    try:
        if not ObjectId.is_valid(invoice_id):
            raise HTTPException(
                status_code=400,
                detail="Invalid invoice ID.",
            )

        # Revalidate the corrected invoice data.
        updated_validation = validate_invoice(
            request.invoice
        )

        # Save corrected data and its new validation result.
        updated_record = update_invoice(
            invoice_id=invoice_id,
            updated_invoice=request.invoice,
            updated_validation=updated_validation,
        )

        if updated_record is None:
            raise HTTPException(
                status_code=404,
                detail="Invoice not found.",
            )

        return jsonable_encoder({
            "message": "Invoice updated and revalidated successfully.",
            "invoice_id": invoice_id,
            "invoice": updated_record["invoice"],
            "validation": updated_record["validation"],
        })

    except HTTPException:
        raise

    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Invoice database is currently unavailable.",
        ) from error

    except (ValueError, RuntimeError) as error:
        raise HTTPException(
            status_code=422,
            detail=f"Invoice update failed: {error}",
        ) from error



@app.get("/api/invoices/{invoice_id}/export")
def export_invoice(invoice_id: str):
    """Export a stored invoice as a formatted JSON file."""

    try:
        if not ObjectId.is_valid(invoice_id):
            raise HTTPException(
                status_code=400,
                detail="Invalid invoice ID.",
            )

        invoice = get_invoice_by_id(invoice_id)

        if invoice is None:
            raise HTTPException(
                status_code=404,
                detail="Invoice not found.",
            )

        formatted_json = json.dumps(
            jsonable_encoder(invoice),
            indent=2,
            ensure_ascii=False,
        )

        return Response(
            content=formatted_json,
            media_type="application/json",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="invocheck_{invoice_id}.json"'
                )
            },
        )

    except HTTPException:
        raise

    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Invoice database is currently unavailable.",
        ) from error


@app.get("/api/invoices/{invoice_id}/revisions")
def get_invoice_revisions(invoice_id: str):
    """Retrieve the revision history of an invoice."""

    try:
        if not ObjectId.is_valid(invoice_id):
            raise HTTPException(
                status_code=400,
                detail="Invalid invoice ID.",
            )

        revisions = get_invoice_revision_history(invoice_id)

        if revisions is None:
            raise HTTPException(
                status_code=404,
                detail="Invoice not found.",
            )

        return jsonable_encoder({
            "invoice_id": invoice_id,
            "total_revisions": len(revisions),
            "revisions": revisions,
        })

    except HTTPException:
        raise

    except PyMongoError as error:
        raise HTTPException(
            status_code=503,
            detail="Invoice database is currently unavailable.",
        ) from error
