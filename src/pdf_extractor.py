
from pathlib import Path
import argparse
import sys
from io import BytesIO

import pymupdf


MIN_TEXT_CHARACTERS = 30
OCR_RENDER_SCALE = 2.0
OCR_LANGUAGE = "eng"
OCR_CONFIG = "--oem 3 --psm 6"


def run_ocr(page):
    """
    Render one PDF page and extract text using local Tesseract OCR.
    """

    try:
        import pytesseract
        from PIL import Image

    except ImportError as error:
        raise RuntimeError(
            "OCR dependencies are missing. Run: "
            "python -m pip install pytesseract Pillow"
        ) from error

    matrix = pymupdf.Matrix(
        OCR_RENDER_SCALE,
        OCR_RENDER_SCALE
    )

    pixmap = page.get_pixmap(
        matrix=matrix,
        alpha=False
    )

    image_bytes = pixmap.tobytes("png")

    with Image.open(BytesIO(image_bytes)) as image:
        text = pytesseract.image_to_string(
            image,
            lang=OCR_LANGUAGE,
            config=OCR_CONFIG,
            timeout=60
        )

    return text.strip()


def extract_pdf(
    pdf_path: str,
    output_dir: str = "data/outputs"
) -> dict:
    """
    Extract text from every page of a PDF invoice.

    Digital text extraction is attempted first.
    Tesseract OCR is used as a fallback for pages
    containing little or no selectable text.

    Saves the combined extracted text as a .txt file.
    """

    pdf_file = Path(pdf_path)

    if not pdf_file.exists():
        raise FileNotFoundError(
            f"PDF not found: {pdf_file}"
        )

    if pdf_file.suffix.lower() != ".pdf":
        raise ValueError(
            "Input file must be a PDF."
        )

    output_path = Path(output_dir)
    output_path.mkdir(
        parents=True,
        exist_ok=True
    )

    page_results = []
    all_text = []

    with pymupdf.open(pdf_file) as document:

        if document.needs_pass:
            raise ValueError(
                "This PDF is password-protected."
            )

        if len(document) == 0:
            raise ValueError(
                "The PDF contains no pages."
            )

        for page_number, page in enumerate(
            document,
            start=1
        ):

            # First attempt: native digital text extraction.
            text = page.get_text("text").strip()

            extraction_method = "digital"

            # Second attempt: OCR if the page has insufficient text.
            if len(text) < MIN_TEXT_CHARACTERS:

                try:
                    text = run_ocr(page)
                    extraction_method = "ocr"

                except Exception as error:
                    raise RuntimeError(
                        f"OCR failed on page {page_number}: {error}"
                    ) from error

            page_results.append({
                "page": page_number,
                "characters": len(text),
                "has_text": bool(text),
                "extraction_method": extraction_method
            })

            all_text.append(
                f"--- PAGE {page_number} ---\n{text}"
            )

    extracted_text = "\n\n".join(
        all_text
    ).strip()

    output_file = (
        output_path /
        f"{pdf_file.stem}_extracted.txt"
    )

    output_file.write_text(
        extracted_text,
        encoding="utf-8"
    )

    total_characters = len(extracted_text)

    ocr_pages = sum(
        1
        for page in page_results
        if page["extraction_method"] == "ocr"
    )

    if total_characters < MIN_TEXT_CHARACTERS:
        status = "little_or_no_text_found"

    elif ocr_pages == 0:
        status = "text_extracted"

    elif ocr_pages == len(page_results):
        status = "ocr_extracted"

    else:
        status = "text_extracted_with_ocr"

    result = {
        "source_file": pdf_file.name,
        "total_pages": len(page_results),
        "total_characters": total_characters,
        "ocr_pages": ocr_pages,
        "digital_pages": len(page_results) - ocr_pages,
        "page_details": page_results,
        "output_file": str(output_file),
        "status": status
    }

    return result


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Extract text from digital and scanned "
            "invoice PDFs using PyMuPDF and Tesseract OCR."
        )
    )

    parser.add_argument(
        "pdf",
        help="Path to the invoice PDF"
    )

    args = parser.parse_args()

    try:

        result = extract_pdf(args.pdf)

        print("\nINVOICE PDF EXTRACTION REPORT")
        print("=" * 45)

        print(f"File: {result['source_file']}")
        print(f"Pages: {result['total_pages']}")
        print(f"Characters: {result['total_characters']}")
        print(f"Digital pages: {result['digital_pages']}")
        print(f"OCR pages: {result['ocr_pages']}")
        print(f"Status: {result['status']}")
        print(f"Saved text: {result['output_file']}")

        print("\nPAGE DETAILS")

        for page in result["page_details"]:

            print(
                f"Page {page['page']}: "
                f"{page['characters']} characters "
                f"({page['extraction_method']})"
            )

        if result["status"] == "little_or_no_text_found":

            print(
                "\nWARNING: Very little text was extracted. "
                "The PDF may be blank or difficult to read."
            )

    except Exception as error:

        print(f"\nERROR: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
