import os
import re
from pypdf import PdfReader
import pypdfium2 as pdfium
import easyocr
import numpy as np

_ocr_reader = None

def get_ocr_reader():
    global _ocr_reader
    if _ocr_reader is None:
        _ocr_reader = easyocr.Reader(['en'], gpu=False)
    return _ocr_reader

def extract_document_date(text: str) -> str | None:
    """Finds the first date-like string in the document text."""
    patterns = [
        r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b',
        r'\b\d{4}[/-]\d{1,2}[/-]\d{1,2}\b',
        r'\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b',
        r'\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?,?\s+\d{4}\b',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(0)
    return None

def _ocr_image_data(img_input) -> tuple[str, bool]:
    ocr = get_ocr_reader()
    results = ocr.readtext(img_input)
    if not results:
        return "", True
    lines = [text for (_, text, _) in results]
    confidences = [float(conf) for (_, _, conf) in results]
    avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return "\n".join(lines), bool(avg_conf < 0.70)

def extract_pages(file_path: str) -> dict:
    """
    Extracts text page-by-page from PDF (digital or scanned), image, or TXT.
    Returns: {"document_date": str | None, "pages": [...]}
    """
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        raise ValueError("File is missing or empty.")

    ext = os.path.splitext(file_path)[1].lower()
    pages = []

    if ext == ".txt":
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read().strip()
        if not text:
            raise ValueError("Text file contains no readable characters.")
        pages.append({"page": 1, "full_text": text, "low_confidence": False})

    elif ext == ".pdf":
        reader = PdfReader(file_path)
        if len(reader.pages) == 0:
            raise ValueError("PDF has 0 pages.")
        pdf_doc = None
        try:
            for idx, page in enumerate(reader.pages):
                text = (page.extract_text() or "").strip()
                if len(text) < 20:
                    if pdf_doc is None:
                        pdf_doc = pdfium.PdfDocument(file_path)
                    bitmap = pdf_doc[idx].render(scale=2)
                    pil_img = bitmap.to_pil().convert("RGB")
                    ocr_text, low_conf = _ocr_image_data(np.array(pil_img))
                    pages.append({
                        "page": idx + 1,
                        "full_text": ocr_text,
                        "low_confidence": low_conf
                    })
                else:
                    pages.append({
                        "page": idx + 1,
                        "full_text": text,
                        "low_confidence": False
                    })
        finally:
            if pdf_doc is not None:
                pdf_doc.close()

    elif ext in [".jpg", ".jpeg", ".png"]:
        ocr_text, low_conf = _ocr_image_data(file_path)
        if not ocr_text:
            raise ValueError("No text detected in image.")
        pages.append({
            "page": 1,
            "full_text": ocr_text,
            "low_confidence": low_conf
        })

    else:
        raise ValueError(f"Unsupported file format: {ext}. Use PDF, JPG, PNG, or TXT.")

    combined_text = "\n".join(p["full_text"] for p in pages)
    doc_date = extract_document_date(combined_text)

    return {"document_date": doc_date, "pages": pages}