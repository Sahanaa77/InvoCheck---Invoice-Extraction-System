# InvoCheck - Invoice Intelligence

Invoice extraction and verification system for Indian GST invoices.

## Features
- Digital and scanned PDF processing
- Multi-page invoice extraction
- Tesseract OCR
- Local AI-assisted extraction using Ollama and Qwen2.5 1.5B
- GSTIN and invoice data extraction
- Line-item, discount, tax and total validation
- GST reconciliation with Rs. 0.20 tolerance
- Exact duplicate detection using SHA256
- Possible duplicate identification using seller GSTIN and invoice number
- MongoDB storage
- Invoice review, correction and revision history
- JSON export
- React dashboard

## Technology
- Frontend: React, Vite, JavaScript
- Backend: Python, FastAPI
- PDF: PyMuPDF
- OCR: Tesseract
- AI: Ollama, Qwen2.5 1.5B
- Database: MongoDB

## Requirements
- Python 3.14
- Node.js and npm
- MongoDB connection
- Tesseract OCR
- Ollama with qwen2.5:1.5b

## Run the Backend
From the project root:

    .\.venv\Scripts\Activate.ps1
    python -m uvicorn backend.main:app --reload

Backend: http://127.0.0.1:8000

## Run the Frontend
Open another terminal:

    cd frontend
    npm install
    npm run dev

Frontend: http://localhost:5173

## Tests
Backend:

    python -m unittest discover -s tests -v

GST regression:

    python .\tests\run_invoice_regression.py

Frontend:

    cd frontend
    npm run lint
    npm run build

## Validation
AI-assisted extraction is followed by deterministic Python validation. Financial calculations and GST reconciliation are independently checked.

Possible duplicate warnings require human review. They do not prove fraud or establish an exact duplicate.

## Data and Privacy
AI extraction is designed to run locally. Invoice records are stored in the configured MongoDB database. Keep credentials and environment-specific settings outside source control.

## Project Status
Version 1.0 - Development
