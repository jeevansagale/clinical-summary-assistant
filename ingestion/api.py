import os
import json
import uuid
import shutil
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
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
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"documents": {}, "chunks": {}}

def save_store(data: dict):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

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

        pages = extract_pages(temp_path)
        chunks = chunk_document(doc_id, pages, source_type)

        store = load_store()
        store["documents"][doc_id] = {
            "doc_id": doc_id,
            "filename": file.filename,
            "source_type": source_type,
            "pages": pages
        }
        for c in chunks:
            store["chunks"][c["chunk_id"]] = c
        save_store(store)

        return {
            "doc_id": doc_id,
            "filename": file.filename,
            "source_type": source_type,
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