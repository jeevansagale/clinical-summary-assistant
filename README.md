cat > README.md <<'EOF'
# Clinical Summary Assistant

An AI-assisted clinical documentation system that converts patient medical
records into concise, source-linked clinical summaries for authorized doctors.

## Core Features

- Patient document uploads
- OCR and document processing
- Structured medical information extraction
- RAG-based clinical summarization
- Source-linked claims and citations
- Doctor feedback and claim flagging
- QR-based temporary patient record access
- Audit logging and access control

## Project Structure

| Directory | Responsibility |
|---|---|
| contracts | Shared schemas and example data |
| ingestion | Document upload, OCR, chunking |
| extraction | Medical information extraction |
| ai | RAG, summaries, citation verification |
| backend | APIs, authentication, database, security |
| frontend | Patient and doctor portals |
| evaluation | Test datasets and evaluation metrics |
| docs | Architecture and project documentation |
