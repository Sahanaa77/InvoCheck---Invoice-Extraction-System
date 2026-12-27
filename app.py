
import json
import sys
import tempfile
from pathlib import Path

import streamlit as st

# Make existing backend scripts importable.
BASE_DIR = Path(__file__).resolve().parent
SRC_DIR = BASE_DIR / "src"
sys.path.insert(0, str(SRC_DIR))

from pdf_extractor import extract_pdf
from invoice_extractor import extract_invoice
from invoice_validator import validate_invoice


st.set_page_config(
    page_title="InvoiceSense",
    page_icon="🧾",
    layout="wide"
)


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def format_currency(value):
    """Format a numeric value as Indian Rupees."""
    if value is None:
        return "Not available"

    try:
        return f"₹{float(value):,.2f}"
    except (ValueError, TypeError):
        return "Not available"


def safe_number(value):
    """Return a number or None."""
    try:
        return float(value) if value is not None else None
    except (ValueError, TypeError):
        return None


# --------------------------------------------------
# PAGE HEADER
# --------------------------------------------------

st.title("🧾 InvoiceSense")
st.subheader("Invoice Extraction & Validation System")

st.write(
    "Extract structured information from invoices, "
    "verify financial calculations, and export validated JSON."
)

st.info(
    "Processing happens locally on your computer. "
    "Digital and scanned PDF invoices are supported using "
    "PyMuPDF and Tesseract OCR."
)


# --------------------------------------------------
# 1. FILE UPLOAD
# --------------------------------------------------

st.header("1. Upload Invoice")

uploaded_file = st.file_uploader(
    "Choose an invoice PDF or TXT file",
    type=["pdf", "txt"],
    accept_multiple_files=False
)

if uploaded_file:
    st.success(f"Selected file: {uploaded_file.name}")


# --------------------------------------------------
# 2. PROCESS INVOICE
# --------------------------------------------------

if st.button(
    "Extract and Validate Invoice",
    type="primary",
    disabled=uploaded_file is None
):

    try:
        with st.spinner("Processing invoice..."):

            with tempfile.TemporaryDirectory(
                prefix="invoicesense_"
            ) as temporary_directory:

                work_dir = Path(temporary_directory)

                uploaded_path = work_dir / Path(
                    uploaded_file.name
                ).name

                uploaded_path.write_bytes(
                    uploaded_file.getvalue()
                )

                # Step 1: Extract text from PDF or TXT.
                if uploaded_path.suffix.lower() == ".pdf":

                    pdf_result = extract_pdf(
                        str(uploaded_path),
                        output_dir=str(work_dir)
                    )

                    if pdf_result["status"] == "little_or_no_text_found":
                        raise ValueError(
                            "No readable text could be extracted from this PDF, "
                            "even after OCR. Please check the document quality."
                        )

                    extracted_text_path = Path(
                        pdf_result["output_file"]
                    )

                    invoice_text = extracted_text_path.read_text(
                        encoding="utf-8-sig"
                    )

                    page_count = pdf_result["total_pages"]

                else:
                    invoice_text = uploaded_path.read_text(
                        encoding="utf-8-sig"
                    )

                    page_count = None
                    pdf_result = None

                # Step 2: Extract structured invoice information.
                invoice = extract_invoice(invoice_text)

                # Step 3: Validate invoice calculations.
                validation = validate_invoice(invoice)

                invoice["validation"] = validation

                # Store results in Streamlit session state.
                st.session_state["invoice_result"] = invoice
                st.session_state["source_filename"] = uploaded_file.name
                st.session_state["page_count"] = page_count

                if pdf_result is not None:
                    st.session_state["pdf_result"] = pdf_result
                else:
                    st.session_state.pop("pdf_result", None)

        st.success("Invoice processing completed!")

    except Exception as error:
        st.session_state.pop("invoice_result", None)
        st.error(f"Processing failed: {error}")


# --------------------------------------------------
# 3. DISPLAY RESULTS
# --------------------------------------------------

if "invoice_result" in st.session_state:

    invoice = st.session_state["invoice_result"]
    validation = invoice.get("validation", {})

    st.divider()
    st.header("2. Extraction Results")

    # PDF processing information.
    if st.session_state.get("page_count") is not None:

        st.caption(
            f"PDF pages processed: {st.session_state['page_count']}"
        )

        pdf_info = st.session_state.get("pdf_result", {})

        if pdf_info:
            st.caption(
                f"Digital pages: {pdf_info.get('digital_pages', 0)} "
                f"| OCR pages: {pdf_info.get('ocr_pages', 0)}"
            )

    # Key invoice metrics.
    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Invoice Number",
        invoice.get("invoice_number") or "Not found"
    )

    col2.metric(
        "Subtotal",
        format_currency(invoice.get("subtotal"))
    )

    col3.metric(
        "Grand Total",
        format_currency(invoice.get("grand_total"))
    )

    # Invoice details.
    st.subheader("Invoice Details")

    details_col1, details_col2 = st.columns(2)

    with details_col1:
        st.markdown("**Vendor**")
        st.write(invoice.get("vendor") or "Not found")

        st.markdown("**Seller GSTIN / Tax ID**")
        st.write(invoice.get("tax_identifier") or "Not found")

        st.markdown("**Invoice Date**")
        st.write(invoice.get("invoice_date") or "Not found")

        st.markdown("**Place of Supply**")
        st.write(invoice.get("place_of_supply") or "Not found")

    with details_col2:
        st.markdown("**Buyer**")
        st.write(invoice.get("buyer") or "Not found")

        st.markdown("**Buyer GSTIN**")
        st.write(invoice.get("buyer_tax_identifier") or "Not found")

        st.markdown("**Invoice Number**")
        st.write(invoice.get("invoice_number") or "Not found")

        st.markdown("**Extraction Status**")
        status = invoice.get("extraction_status", "unknown").upper()

        if status == "COMPLETE":
            st.success(status)
        else:
            st.warning(status)

    if invoice.get("missing_fields"):
        st.warning(
            "Missing fields: "
            + ", ".join(invoice["missing_fields"])
        )

    # --------------------------------------------------
    # 4. LINE ITEMS
    # --------------------------------------------------

    st.divider()
    st.header("3. Extracted Line Items")

    items = invoice.get("line_items", [])

    if items:

        item_rows = []

        for item in items:
            item_rows.append({
                "Description": item.get("description"),
                "HSN / SAC": item.get("hsn"),
                "Code Type": item.get("code_type"),
                "Quantity": item.get("quantity"),
                "Unit Price (₹)": safe_number(item.get("unit_price")),
                "Gross Amount (₹)": safe_number(item.get("gross_amount")),
                "Discount (₹)": safe_number(item.get("discount_amount")),
                "GST Rate": item.get("gst_rate"),
                "Net Amount (₹)": safe_number(item.get("amount"))
            })

        st.dataframe(
            item_rows,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Unit Price (₹)": st.column_config.NumberColumn(
                    format="₹ %.2f"
                ),
                "Gross Amount (₹)": st.column_config.NumberColumn(
                    format="₹ %.2f"
                ),
                "Discount (₹)": st.column_config.NumberColumn(
                    format="₹ %.2f"
                ),
                "Net Amount (₹)": st.column_config.NumberColumn(
                    format="₹ %.2f"
                )
            }
        )

        st.caption(f"Total line items extracted: {len(items)}")

    else:
        st.warning("No line items were extracted.")

    # --------------------------------------------------
    # 5. ADDITIONAL CHARGES
    # --------------------------------------------------

    st.divider()
    st.header("4. Additional Charges")

    additional_charges = invoice.get("additional_charges", [])

    if additional_charges:

        charge_rows = []

        for charge in additional_charges:
            charge_rows.append({
                "Description": charge.get("description"),
                "Amount (₹)": safe_number(charge.get("amount")),
                "GST Rate": (
                    charge.get("gst_rate")
                    if charge.get("gst_rate") is not None
                    else "Not stated"
                ),
                "GST Amount (₹)": (
                    safe_number(charge.get("gst_amount"))
                    if charge.get("gst_amount") is not None
                    else None
                )
            })

        st.dataframe(
            charge_rows,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Amount (₹)": st.column_config.NumberColumn(
                    format="₹ %.2f"
                ),
                "GST Amount (₹)": st.column_config.NumberColumn(
                    format="₹ %.2f"
                )
            }
        )

        total_additional_charges = sum(
            safe_number(charge.get("amount")) or 0
            for charge in additional_charges
        )

        st.metric(
            "Total Additional Charges",
            format_currency(total_additional_charges)
        )

        if validation.get("additional_charge_tax_unverified"):
            st.warning(
                "The GST treatment of one or more additional charges "
                "has not been verified. No GST rate has been assumed."
            )

    else:
        st.caption("No separate additional charges were identified.")

    # --------------------------------------------------
    # 6. TAX SUMMARY
    # --------------------------------------------------

    st.divider()
    st.header("5. Tax Summary")

    components = invoice.get("tax_components", {})

    tax_col1, tax_col2, tax_col3, tax_col4 = st.columns(4)

    tax_col1.metric(
        "CGST",
        format_currency(components.get("cgst", 0))
    )

    tax_col2.metric(
        "SGST",
        format_currency(components.get("sgst", 0))
    )

    tax_col3.metric(
        "IGST",
        format_currency(components.get("igst", 0))
    )

    tax_col4.metric(
        "Total Invoice Tax",
        format_currency(invoice.get("tax_amount"))
    )

    # --------------------------------------------------
    # 7. GST RECONCILIATION
    # --------------------------------------------------

    st.subheader("GST Reconciliation")

    calculated_gst = safe_number(
        validation.get("calculated_gst_total")
    )

    invoice_gst = safe_number(
        invoice.get("tax_amount")
    )

    reconciliation_col1, reconciliation_col2, reconciliation_col3 = (
        st.columns(3)
    )

    reconciliation_col1.metric(
        "Calculated Product GST",
        format_currency(calculated_gst)
    )

    reconciliation_col2.metric(
        "Invoice GST",
        format_currency(invoice_gst)
    )

    if calculated_gst is not None and invoice_gst is not None:

        difference = invoice_gst - calculated_gst

        reconciliation_col3.metric(
            "Unreconciled Difference",
            format_currency(difference)
        )

        if validation.get("additional_charge_tax_unverified"):
            st.warning(
                "This difference cannot yet be fully explained because "
                "the GST treatment of additional charges is unspecified. "
                "It is not automatically classified as an incorrect "
                "product GST calculation."
            )

    else:
        reconciliation_col3.metric(
            "Unreconciled Difference",
            "Not available"
        )

    # --------------------------------------------------
    # 8. VALIDATION RESULTS
    # --------------------------------------------------

    st.divider()
    st.header("6. Invoice Validation")

    validation_status = validation.get(
        "validation_status",
        "unknown"
    )

    checks = validation.get("checks", [])

    passed_count = sum(
        1 for check in checks if check.get("passed")
    )

    review_count = len(checks) - passed_count

    summary_col1, summary_col2, summary_col3 = st.columns(3)

    summary_col1.metric(
        "Total Checks",
        len(checks)
    )

    summary_col2.metric(
        "Passed",
        passed_count
    )

    summary_col3.metric(
        "Needs Review",
        review_count
    )

    if validation_status == "passed":
        st.success("All validation checks passed.")

    elif validation_status == "needs_review":
        st.warning(
            "Invoice requires review. Some checks need additional "
            "information or manual verification."
        )

    else:
        st.error(
            "Invoice validation did not pass. Review the checks below."
        )

    # Display validation checks.
    st.subheader("Validation Check Details")

    check_rows = []

    for check in checks:
        check_rows.append({
            "Status": (
                "PASS" if check.get("passed") else "REVIEW"
            ),
            "Check": check.get("check", "Unknown"),
            "Details": check.get("message", "")
        })

    if check_rows:
        st.dataframe(
            check_rows,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Status": st.column_config.TextColumn(
                    "Status",
                    width="small"
                ),
                "Check": st.column_config.TextColumn(
                    "Check",
                    width="medium"
                ),
                "Details": st.column_config.TextColumn(
                    "Details",
                    width="large"
                )
            }
        )

    # Warnings.
    warnings = validation.get("warnings", [])

    if warnings:
        st.subheader("Warnings and Manual Review")

        for warning in warnings:
            st.warning(warning)

    # --------------------------------------------------
    # 9. EXPORT RESULTS
    # --------------------------------------------------

    st.divider()
    st.header("7. Export Results")

    json_output = json.dumps(
        invoice,
        indent=4,
        ensure_ascii=False
    )

    st.download_button(
        label="Download Invoice JSON",
        data=json_output,
        file_name="invoice_result.json",
        mime="application/json",
        type="primary"
    )

    with st.expander("View Complete JSON"):
        st.json(invoice)


# --------------------------------------------------
# FOOTER
# --------------------------------------------------

st.divider()

st.caption(
    "InvoiceSense | Local invoice extraction and validation | "
    "Version 1.0"
)
