import os
import json
import uuid
import html
import shutil
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from extractor import extract_pages
from chunker import chunk_document

app = FastAPI(title="Clinical Summary Assistant - Ingestion API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = os.path.join(os.path.dirname(__file__), "local_store")
os.makedirs(DATA_DIR, exist_ok=True)
DB_FILE = os.path.join(DATA_DIR, "store.json")

def load_store() -> dict:
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            pass
    return {"documents": {}, "chunks": {}}

def save_store(data: dict):
    tmp_file = f"{DB_FILE}.tmp"
    with open(tmp_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp_file, DB_FILE)

@app.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    source_type: str = Form("patient_uploaded_unverified")
):
    doc_id = f"doc_{uuid.uuid4().hex[:8]}"
    ext = os.path.splitext(file.filename or "")[1].lower()
    temp_path = os.path.join(DATA_DIR, f"{doc_id}{ext}")

    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        extracted = extract_pages(temp_path)
        pages = extracted["pages"]
        doc_date = extracted["document_date"]
        chunks = chunk_document(doc_id, pages, source_type)

        store = load_store()
        store["documents"][doc_id] = {
            "doc_id": doc_id,
            "filename": file.filename,
            "source_type": source_type,
            "document_date": doc_date,
            "pages": pages
        }
        for c in chunks:
            store["chunks"][c["chunk_id"]] = c
        save_store(store)

        return {
            "doc_id": doc_id,
            "filename": file.filename,
            "source_type": source_type,
            "document_date": doc_date,
            "total_chunks": len(chunks),
            "chunks": chunks
        }
    except ValueError as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=f"Failed to process file: {str(e)}")

@app.get("/chunk/{chunk_id}")
def get_chunk(chunk_id: str):
    store = load_store()
    chunk = store["chunks"].get(chunk_id)
    if not chunk:
        raise HTTPException(status_code=404, detail="Chunk not found")
    return chunk

@app.get("/document/{doc_id}")
def get_document(doc_id: str):
    store = load_store()
    doc = store["documents"].get(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc

@app.get("/viewer/{doc_id}", response_class=HTMLResponse)
def view_document(doc_id: str, chunk_id: str | None = Query(default=None)):
    """Renders the document with the selected chunk highlighted and auto-scrolled."""
    store = load_store()
    doc = store["documents"].get(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    target_chunk = store["chunks"].get(chunk_id) if chunk_id else None
    pages_html = []

    for p in doc["pages"]:
        p_num = p["page"]
        text = p["full_text"]
        low_badge = '<span class="badge warn">Low OCR Confidence</span>' if p.get("low_confidence") else ""

        if target_chunk and target_chunk["doc_id"] == doc_id and target_chunk["page"] == p_num:
            s, e = target_chunk["start"], target_chunk["end"]
            before = html.escape(text[:s])
            highlight = html.escape(text[s:e])
            after = html.escape(text[e:])
            rendered_text = f'{before}<mark id="active-highlight">{highlight}</mark>{after}'
        else:
            rendered_text = html.escape(text)

        pages_html.append(f"""
        <div class="page-card" id="page-{p_num}">
            <div class="page-header">Page {p_num} {low_badge}</div>
            <pre class="page-body">{rendered_text}</pre>
        </div>
        """)

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8" />
        <title>{html.escape(doc['filename'])} - Document Viewer</title>
        <style>
            body {{ font-family: system-ui, sans-serif; background: #f4f6f8; margin: 0; padding: 20px; color: #1f2937; }}
            .topbar {{ background: #fff; padding: 14px 20px; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); margin-bottom: 16px; display: flex; justify-content: space-between; align-items: center; }}
            .badge {{ background: #e0f2fe; color: #0369a1; padding: 4px 10px; border-radius: 12px; font-size: 12px; font-weight: 600; }}
            .badge.warn {{ background: #fef3c7; color: #b45309; margin-left: 8px; }}
            .page-card {{ background: #fff; border-radius: 8px; padding: 20px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
            .page-header {{ font-weight: 700; color: #4b5563; border-bottom: 1px solid #e5e7eb; padding-bottom: 8px; margin-bottom: 12px; }}
            .page-body {{ white-space: pre-wrap; font-family: inherit; line-height: 1.6; margin: 0; }}
            mark {{ background: #fef08a; padding: 2px 4px; border-radius: 4px; outline: 2px solid #eab308; }}
        </style>
    </head>
    <body>
        <div class="topbar">
            <div>
                <strong>{html.escape(doc['filename'])}</strong>
                <span style="color:#6b7280; font-size:13px; margin-left:10px;">Date: {html.escape(str(doc.get('document_date') or 'Unknown'))}</span>
            </div>
            <span class="badge">{html.escape(doc['source_type'])}</span>
        </div>
        {''.join(pages_html)}
        <script>
            const el = document.getElementById("active-highlight");
            if (el) el.scrollIntoView({{ behavior: "smooth", block: "center" }});
        </script>
    </body>
    </html>
    """