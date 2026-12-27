
import pymupdf
import re

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "data" / "documents"


def clean_page_text(text):
    """Remove Devanagari characters for the English-only V1 corpus."""
    text = re.sub(r"[\u0900-\u097F]+", " ", text)
    return text.strip()


def load_documents():

    pages = []

    pdf_files = sorted(DOCUMENTS_DIR.rglob("*.pdf"))

    if not pdf_files:
        raise FileNotFoundError("No PDF documents found.")

    for pdf_path in pdf_files:

        category = pdf_path.parent.name
        loaded_pages = 0
        skipped_pages = 0

        with pymupdf.open(pdf_path) as doc:

            for page_number, page in enumerate(doc, start=1):

                page_text = clean_page_text(page.get_text())

                english_chars = sum(
                    char.isascii() and char.isalpha()
                    for char in page_text
                )

                if english_chars < 30:
                    skipped_pages += 1
                    continue

                pages.append({
                    "page_content": page_text,
                    "metadata": {
                        "source": pdf_path.name,
                        "page": page_number,
                        "category": category
                    }
                })

                loaded_pages += 1

        print(
            f"{pdf_path.name}: "
            f"{loaded_pages} pages loaded, "
            f"{skipped_pages} pages skipped"
        )

    print(f"\nTotal PDF files: {len(pdf_files)}")
    print(f"Total pages loaded: {len(pages)}")

    return pages
