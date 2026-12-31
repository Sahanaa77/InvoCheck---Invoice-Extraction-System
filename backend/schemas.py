
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    application: str
    version: str


class InvoiceUploadResponse(BaseModel):
    message: str
    invoice_id: str
    duplicate: bool
    source_file: str
    pdf_extraction: dict[str, Any]
    invoice: dict[str, Any]
    validation: dict[str, Any]


class InvoiceListResponse(BaseModel):
    total: int
    invoices: list[dict[str, Any]]


class InvoiceRecordResponse(BaseModel):
    invoice: dict[str, Any]


class InvoiceUpdateRequest(BaseModel):
    invoice: dict[str, Any] = Field(
        ...,
        description="Corrected invoice data to replace the existing extracted invoice.",
    )


class InvoiceUpdateResponse(BaseModel):
    message: str
    invoice_id: str
    invoice: dict[str, Any]
    validation: dict[str, Any]
