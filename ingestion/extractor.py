import os
from pypdf import PdfReader
import easyocr

# Initialize EasyOCR reader once (English)
_ocr_reader = None

def get_ocr_reader():
    global _ocr_reader
    if _ocr_reader is None:
        _ocr_reader = easyocr.Reader(['en'], gpu=False)
    return _ocr_reader

def extract_pages(file_path: str) -> list[dict]:
    """
    Extracts text page by page from PDF, image, or TXT files.
    Returns a list of dicts: [{"page": 1, "full_text": "...", "low_confidence": False}]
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
        for idx, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            # If digital text is missing/minimal, mark as needing OCR / low confidence
            low_conf = len(text) < 15
            pages.append({
                "page": idx + 1,
                "full_text": text,
                "low_confidence": low_conf
            })

    elif ext in [".jpg", ".jpeg", ".png"]:
        ocr = get_ocr_reader()
        results = ocr.readtext(file_path)
        if not results:
            raise ValueError("No text detected in image.")
        lines = []
        confidences = []
        for (_, text, conf) in results:
            lines.append(text)
            confidences.append(conf)
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        pages.append({
            "page": 1,
            "full_text": "\n".join(lines),
            "low_confidence": avg_conf < 0.70
        })

    else:
        raise ValueError(f"Unsupported file format: {ext}. Use PDF, JPG, PNG, or TXT.")

    return pages