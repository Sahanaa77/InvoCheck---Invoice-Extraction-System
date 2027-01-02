from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    application: str
    version: str


class AIProcessingResponse(BaseModel):
    used: bool
    status: str
    error: str | None = None


class InvoiceUploadResponse(BaseModel):
    message: str
    invoice_id: str
    duplicate: bool
    possible_duplicate: bool = False
    matching_invoice_id: str | None = None
    matching_source_file: str | None = None
    source_file: str
    pdf_extraction: dict[str, Any]
    invoice: dict[str, Any]
    validation: dict[str, Any]
    ai_processing: AIProcessingResponse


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