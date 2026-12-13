# Document Ingestion & Evidence Viewer Service (Role 1)

FastAPI service responsible for extracting text from clinical documents (digital PDFs, scanned PDFs, images, and TXT), indexing citation-ready chunks with character offsets, and rendering an interactive highlight viewer for source verification.

## Features
- **Multi-Format & Scanned OCR Extraction (`extractor.py`):** Digital PDFs (`pypdf`), scanned PDFs (`pypdfium2` + `EasyOCR`), images (`.jpg`, `.jpeg`, `.png`), and `.txt` files with automatic date detection and low-confidence OCR flagging.
- **Citation-Ready Chunking (`chunker.py`):** Splits extracted text into sentence/paragraph chunks with exact `page`, `start`, and `end` character offsets.
- **REST API & Evidence Viewer (`api.py`):** Atomic JSON persistence (`local_store/store.json`) and an interactive HTML highlight viewer that auto-scrolls to any cited `chunk_id`.

## Setup & Running Locally

1. Navigate to the `ingestion` directory:

       cd ingestion

2. Install dependencies:

       pip install -r requirements.txt

3. Start the FastAPI server:

       python -m uvicorn api:app --reload --port 8001

4. Open interactive API docs (Swagger UI): `http://127.0.0.1:8001/docs`

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/upload` | Upload a file (`PDF`, `JPG`, `PNG`, `TXT`) + optional `source_type`. Returns `doc_id`, `document_date`, and indexed `chunks`. |
| `GET` | `/chunk/{chunk_id}` | Retrieve a single indexed chunk by ID (e.g., `doc_a1b2c3d4_p1_c1`). |
| `GET` | `/document/{doc_id}` | Retrieve full document metadata and extracted pages. |
| `GET` | `/viewer/{doc_id}?chunk_id=...` | Opens the document in a web viewer, highlights the cited chunk in yellow, and auto-scrolls to the passage. |

## Chunk Schema

    {
      "chunk_id": "doc_d9278177_p1_c1",
      "doc_id": "doc_d9278177",
      "page": 1,
      "start": 0,
      "end": 142,
      "text": "Patient presented with...",
      "source_type": "patient_uploaded_unverified"
    }