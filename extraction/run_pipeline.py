# extraction/run_pipeline.py
import argparse
import json
from pathlib import Path
from hybrid_extractor import extract_from_chunks
from rules_engine import assemble_patient_summary


def main():
    parser = argparse.ArgumentParser(description="Role 2 Hybrid Clinical Extraction Pipeline")
    parser.add_argument(
        "--store",
        default=str(Path(__file__).resolve().parent.parent / "ingestion" / "local_store" / "store.json"),
        help="Path to Role 1 store.json",
    )
    parser.add_argument("--patient-id", default="patient_001", help="Patient ID to attach to output")
    parser.add_argument("--mode", choices=["rules_only", "llm_only", "hybrid"], default="hybrid")
    parser.add_argument("--out", default="verified_clinical_summary.json", help="Output JSON path")
    args = parser.parse_args()

    with open(args.store, "r", encoding="utf-8") as f:
        store = json.load(f)

    documents_by_id = store.get("documents", {})
    chunks = list(store.get("chunks", {}).values())

    extraction_result = extract_from_chunks(chunks, documents_by_id, mode=args.mode)
    summary = assemble_patient_summary(args.patient_id, extraction_result, documents_by_id)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"[{args.mode}] Extracted {extraction_result['stats']['total_verified']} verified facts "
          f"(Dropped unverified: {extraction_result['stats']['total_dropped_unverified']}, "
          f"Quote verification rate: {extraction_result['stats']['quote_verification_rate_pct']}%)")
    print(f"Saved output to {args.out}")


if __name__ == "__main__":
    main()