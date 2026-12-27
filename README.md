# InvoCheck
### Intelligent Invoice Extraction & Validation System

**Extract. Validate. Reconcile.**

InvoCheck is a locally processed invoice extraction and validation application designed to convert digital and scanned invoices into structured JSON data while identifying calculation inconsistencies and missing information.

Built with Python, Streamlit, PyMuPDF Lite and Tesseract OCR, InvoCheck supports an India-first invoice processing workflow with a focus on Indian GST fields, financial reconciliation and transparent validation results.

The application provides a browser-based interface for uploading invoices, reviewing extracted information, examining validation results and downloading structured JSON output.

---

## Key Features

### 1. Invoice Extraction
- Extracts information from digital PDF and text invoices.
- Supports scanned, image-based PDF documents through OCR.
- Processes multi-page invoices.
- Extracts vendor and buyer information.
- Identifies invoice numbers, dates and tax identifiers.
- Extracts line-item descriptions, quantities, unit prices and HSN/SAC codes.
- Identifies discounts, taxes, additional charges and invoice totals.

### 2. OCR-Based Processing
- Uses Tesseract OCR for scanned invoice pages.
- Automatically uses OCR when a PDF page does not contain sufficient extractable text.
- Combines digital text extraction and OCR processing in the same workflow.
- Preserves extracted page text for downstream processing.

### 3. Financial Validation
- Quantity × unit price = gross amount.
- Validates discount amounts against discount percentages.
- Checks gross amount minus discount against line-item net amounts.
- Recalculates GST using supplied rates.
- Reconciles line items and additional charges against taxable subtotals.
- Checks CGST, SGST and IGST components.
- Validates grand totals, including taxes and round-off.
- Uses a ₹0.20 tolerance for supported financial comparisons.

### 4. Indian GST Validation
- Checks the structural format of seller and buyer GSTINs.
- Uses seller state and place of supply to assess intrastate and interstate tax consistency.
- Identifies expected CGST/SGST and IGST treatment.
- Flags missing or ambiguous place-of-supply information for review.

### 5. Additional Charges & Review Handling
- Identifies charges such as packing, handling, freight and transportation.
- Includes additional charges in taxable subtotal reconciliation.
- Does not assume an unspecified GST rate for additional charges.
- Flags incomplete tax information and calculation inconsistencies for review.

### 6. Interactive Browser Interface
- Built using Streamlit.
- Upload and process PDF or TXT invoices.
- Review extracted invoice details and line items.
- View tax summaries and GST reconciliation.
- Inspect individual validation results and warnings.
- Download structured JSON output.

---

## Application Workflow

```mermaid
flowchart TD
    A["Upload PDF or TXT Invoice"] --> B["Document Processing"]
    B --> C{"Digital Text Available?"}
    C -->|Yes| D["PyMuPDF Text Extraction"]
    C -->|No| E["Tesseract OCR"]
    D --> F["Invoice Text"]
    E --> F
    F --> G["Structured Invoice Extraction"]
    G --> H["Financial & GST Validation"]
    H --> I["Validation Results and Review Flags"]
    I --> J["Streamlit Results Interface"]
    J --> K["Download JSON Output"]
```

---

## Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| User interface | Streamlit |
| PDF processing | PyMuPDF Lite |
| OCR integration | pytesseract |
| OCR engine | Tesseract OCR |
| Image processing | Pillow |
| Financial calculations | Python Decimal |
| Structured output | JSON |

---

## Project Structure

```text
InvoCheck/
│
├── app.py
├── requirements.txt
├── .gitignore
│
├── data/
│   ├── invoices/
│   │   ├── indian_gst_01.txt
│   │   ├── indian_gst_02.txt
│   │   ├── indian_gst_03.txt
│   │   ├── indian_gst_04.txt
│   │   └── indian_gst_05.txt
│   │
│   └── outputs/
│
├── src/
│   ├── invoice_extractor.py
│   ├── invoice_validator.py
│   └── pdf_extractor.py
│
└── tests/
    ├── create_invalid_invoice.py
    ├── evaluate_end_to_end.py
    ├── run_invoice_regression.py
    └── run_multipage_pdf_test.py
```

---

## Installation and Setup

### Prerequisites

- Python 3.10 or later.
- Windows, macOS or Linux.
- Tesseract OCR installed separately for scanned document processing.

### 1. Clone the repository

```bash
git clone https://github.com/Sahanaa77/InvoCheck---Invoice-Extraction-System.git
cd InvoCheck---Invoice-Extraction-System
```

### 2. Create a virtual environment

**Windows PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Install Tesseract OCR

Install the Tesseract OCR engine separately.

On Windows, ensure its executable is available in your system PATH.

Verify the installation:

```powershell
tesseract --version
```

### 5. Run the application

```powershell
streamlit run app.py
```

Open the local URL displayed in the terminal to access the InvoCheck interface.

---

## Running the Tests

### Indian GST Regression Tests

```powershell
python .\tests\run_invoice_regression.py
```

### End-to-End Evaluation

```powershell
python .\tests\evaluate_end_to_end.py
```

### Multi-Page PDF Test

```powershell
python .\tests\run_multipage_pdf_test.py
```

---

## Evaluation Results

InvoCheck has been evaluated using five Indian GST invoice fixtures covering different invoice scenarios.

| Evaluation | Result |
|---|---:|
| Indian GST invoice fixtures | 5/5 passed |
| Regression validation checks | 107/107 passed |
| End-to-end evaluation checks | 55/55 passed |
| End-to-end evaluation score | 100% |
| Negative invoice cases | 3 tested |
| Scanned PDF OCR pages | 2/2 processed |

### Tested Invoice Scenarios

- Standard intrastate goods invoice with CGST and SGST.
- Interstate service invoice with SAC and IGST.
- Item-level discounts and round-off.
- Multiple GST rates within one invoice.
- Interstate goods invoice with IGST.

### Negative Validation Testing

The validator was also tested against deliberately invalid invoice data.

It successfully identified:
- Incorrect discount amounts.
- Dependent line-item net amount mismatches.
- Grand total inconsistencies.
- Missing or ambiguous place-of-supply information.

Invoices with inconsistencies are flagged for review instead of being silently accepted.

**Evaluation note:** The 100% result represents the defined 55 end-to-end evaluation checks. It is not a guarantee of perfect extraction or validation across every real-world invoice layout.

---

## Current Limitations

- The current extraction pipeline uses deterministic Python-based parsing and OCR. It does not yet use a large language model.
- OCR quality depends on scan resolution, image clarity and document layout.
- GSTIN validation checks structural format; it does not verify live registration status against government databases.
- Additional-charge GST treatment requires explicit tax information from the invoice.
- Country-specific international tax compliance is not currently implemented.
- MongoDB persistence and ERP integration are future enhancements.

---

## Future Enhancements

- Integration of a locally hosted language model for more flexible invoice understanding.
- Improved extraction from complex and inconsistent invoice layouts.
- Expanded international invoice support.
- Database-backed invoice storage and history.
- Enhanced confidence scoring and human review workflows.
- ERP integration for downstream business processing.
- Evaluation against larger and more diverse real-world invoice datasets.

---

## Project Objective

The objective of InvoCheck is to simplify invoice processing by combining document extraction, OCR and financial validation into one locally processed workflow.

By converting invoice documents into structured data and highlighting inconsistencies, InvoCheck aims to reduce repetitive manual checks and support more reliable invoice review.

---

**Developed as an invoice automation and validation project.**

[GitHub Repository](https://github.com/Sahanaa77/InvoCheck---Invoice-Extraction-System)
