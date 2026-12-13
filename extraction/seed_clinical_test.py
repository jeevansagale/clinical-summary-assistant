import json
import sys
from pathlib import Path

# Import Role 1's exact chunker so chunk_ids and offsets match production
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ingestion"))
from chunker import chunk_document  # noqa: E402


def build_test_files():
    docs_input = [
        {
            "doc_id": "doc_opd_jan",
            "filename": "OPD_Consultation_Jan2026.pdf",
            "source_type": "doctor_authored",
            "document_date": "12/01/2026",
            "pages": [
                {
                    "page": 1,
                    "low_confidence": False,
                    "full_text": (
                        "OUTPATIENT CLINIC NOTE - Date: 12/01/2026\n"
                        "Patient diagnosed with HTN and T2DM since 10/06/2023. "
                        "Denies bronchial asthma. Father had CAD.\n"
                        "Allergies: Penicillin (skin rash).\n"
                        "Rx:\n"
                        "1. Tab. Telma 40 mg OD oral\n"
                        "2. Tab. Glycomet 500 mg BD oral\n"
                        "3. Tab. Atorva 10 mg HS oral\n"
                        "Assessment: ?pneumonia ruled out after chest exam."
                    ),
                }
            ],
        },
        {
            "doc_id": "doc_lab_feb",
            "filename": "Pathology_Report_Feb2026.pdf",
            "source_type": "lab_report",
            "document_date": "20/02/2026",
            "pages": [
                {
                    "page": 1,
                    "low_confidence": False,
                    "full_text": (
                        "DIAGNOSTIC LAB REPORT - Sample Date: 20/02/2026\n"
                        "HbA1c: 8.4 %\n"
                        "FBS: 168 mg/dL\n"
                        "Sr. Creatinine: 1.5 mg/dL\n"
                        "Hemoglobin: 11.8 g/dL"
                    ),
                }
            ],
        },
        {
            "doc_id": "doc_fu_mar",
            "filename": "FollowUp_Note_Mar2026.pdf",
            "source_type": "doctor_authored",
            "document_date": "15/03/2026",
            "pages": [
                {
                    "page": 1,
                    "low_confidence": False,
                    "full_text": (
                        "FOLLOW-UP VISIT - 15/03/2026\n"
                        "BP remains elevated. Increased Telmisartan to 80 mg OD.\n"
                        "Stopped Tab. Atorva 10 mg.\n"
                        "Continue Metformin 500 mg BD."
                    ),
                }
            ],
        },
        {
            "doc_id": "doc_pt_upload",
            "filename": "Patient_Home_Med_List.jpg",
            "source_type": "patient_uploaded_unverified",
            "document_date": "18/03/2026",
            "pages": [
                {
                    "page": 1,
                    "low_confidence": True,
                    "full_text": (
                        "Patient reports taking at home:\n"
                        "Telma 40 mg once daily and Dolo 650 mg SOS."
                    ),
                }
            ],
        },
    ]

    store = {"documents": {}, "chunks": {}}
    for d in docs_input:
        chunks = chunk_document(d["doc_id"], d["pages"], d["source_type"])
        store["documents"][d["doc_id"]] = d
        for c in chunks:
            store["chunks"][c["chunk_id"]] = c

    out_dir = Path(__file__).resolve().parent
    store_path = out_dir / "sample_store.json"
    store_path.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Created {store_path} with {len(store['documents'])} documents and {len(store['chunks'])} chunks.")


if __name__ == "__main__":
    build_test_files()