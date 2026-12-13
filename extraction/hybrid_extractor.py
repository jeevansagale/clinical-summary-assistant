import json
import os
import re
import time
from pathlib import Path
from typing import Callable, Literal

try:
    from .lexicon import (
        find_candidate_hints,
        canonicalize_drug,
        STOPPED_RE,
        CHANGED_RE,
    )
    from .verifier import (
        verify_quote_in_chunk,
        parse_clinical_date,
        classify_clinical_assertion,
    )
except ImportError:
    from lexicon import (
        find_candidate_hints,
        canonicalize_drug,
        STOPPED_RE,
        CHANGED_RE,
    )
    from verifier import (
        verify_quote_in_chunk,
        parse_clinical_date,
        classify_clinical_assertion,
    )


def _load_env_file() -> None:
    """Loads GEMINI_API_KEY from .env in repo root or current directory."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    if os.getenv("GEMINI_API_KEY"):
        return

    for candidate in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if candidate.exists():
            for line in candidate.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            break


_load_env_file()

ExtractionMode = Literal["rules_only", "llm_only", "hybrid"]

SYSTEM_PROMPT = """You are a clinical information extraction engine.
Extract ONLY facts explicitly stated in TARGET_CHUNK.
Rules:
1. Every extracted item MUST include a verbatim `quote` copied character-for-character from TARGET_CHUNK.
2. NEVER guess or infer missing values. If a field is not explicitly stated in TARGET_CHUNK, output `"not documented"`.
3. Do NOT treat `document_date` as `start_date`, `stop_date`, `first_seen_date`, or `lab_date` unless the text explicitly says the event happened on that date.
4. Distinguish negated findings (`assertion`: "negated"), family history (`assertion`: "family_history"), and uncertain/suspected conditions like "?pneumonia" (`assertion`: "uncertain") from confirmed patient facts (`assertion`: "affirmed").
5. Return ONLY valid JSON matching the schema below:

{
  "medications": [
    {
      "drug": "string (generic or brand as written)",
      "dose": "string or 'not documented'",
      "frequency": "string or 'not documented'",
      "route": "string or 'not documented'",
      "start_date": "string or 'not documented'",
      "stop_date": "string or 'not documented'",
      "status": "active | changed | stopped | not documented",
      "reason_stopped": "string or 'not documented'",
      "assertion": "affirmed | negated | uncertain | family_history",
      "quote": "exact substring from TARGET_CHUNK"
    }
  ],
  "problems": [
    {
      "diagnosis": "string",
      "status": "active | resolved | not documented",
      "first_seen_date": "string or 'not documented'",
      "assertion": "affirmed | negated | uncertain | family_history",
      "quote": "exact substring from TARGET_CHUNK"
    }
  ],
  "allergies": [
    {
      "substance": "string (or 'No Known Drug Allergies (NKDA)')",
      "reaction": "string or 'not documented'",
      "assertion": "affirmed | negated | uncertain",
      "quote": "exact substring from TARGET_CHUNK"
    }
  ],
  "labs": [
    {
      "test_name": "string",
      "value": "string",
      "unit": "string or 'not documented'",
      "lab_date": "string or 'not documented'",
      "quote": "exact substring from TARGET_CHUNK"
    }
  ],
  "timeline_events": [
    {
      "event_type": "admission | discharge | procedure | consultation | lab_test | medication_change | other",
      "description": "string",
      "event_date": "string or 'not documented'",
      "quote": "exact substring from TARGET_CHUNK"
    }
  ]
}"""


def default_llm_caller(system_prompt: str, user_prompt: str) -> str:
    """
    Calls Google Gemini API using GEMINI_API_KEY loaded from .env or environment.
    Retries briefly on free-tier 429 rate-limit responses.
    """
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        raise RuntimeError(
            "GEMINI_API_KEY not found. Add GEMINI_API_KEY=AIzaSy... to your .env file."
        )

    from google import genai
    from google.genai import types

    client = genai.Client(api_key=gemini_key)
    model_name = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")

    for attempt in range(3):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            return resp.text or "{}"
        except Exception as exc:
            err_str = str(exc)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                time.sleep(2 ** (attempt + 1))
                continue
            raise

    return "{}"


def _clean_json_text(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _derive_provenance_type(source_type: str, chunk_text: str) -> str:
    low = chunk_text.lower()
    if source_type == "patient_uploaded_unverified" or re.search(
        r"\b(?:patient\s+reports|self[\-\s]?reported|pt\s+takes|taking\s+at\s+home)\b", low
    ):
        return "patient_reported"
    if source_type in {"doctor_authored", "lab_report"}:
        return "prescribed"
    return "not documented"


def _extract_rules_only_for_chunk(chunk: dict, hints: dict) -> dict:
    """Pure deterministic baseline extractor built from lexicon hints."""
    out = {"medications": [], "problems": [], "allergies": [], "labs": [], "timeline_events": []}

    for med in hints["medications"]:
        status = "active"
        if STOPPED_RE.search(med["snippet"]):
            status = "stopped"
        elif CHANGED_RE.search(med["snippet"]):
            status = "changed"
        out["medications"].append({
            "drug": med["matched_term"],
            "dose": med["dose_hint"],
            "frequency": med["frequency_hint"],
            "route": "not documented",
            "start_date": "not documented",
            "stop_date": "not documented",
            "status": status,
            "reason_stopped": "not documented",
            "assertion": "affirmed",
            "quote": med["snippet"],
        })

    for prob in hints["problems"]:
        status = "resolved" if re.search(r"\b(?:resolved|past|history\s+of|h/o)\b", prob["snippet"], re.I) else "active"
        out["problems"].append({
            "diagnosis": prob["canonical_name"],
            "status": status,
            "first_seen_date": "not documented",
            "assertion": "affirmed",
            "quote": prob["snippet"],
        })

    for al in hints["allergies"]:
        out["allergies"].append({
            "substance": al["substance"],
            "reaction": "not documented",
            "assertion": "affirmed",
            "quote": al["snippet"],
        })

    for lab in hints["labs"]:
        out["labs"].append({
            "test_name": lab["test_name"],
            "value": lab["value"],
            "unit": lab["unit"],
            "lab_date": "not documented",
            "quote": lab["snippet"],
        })

    for ev in hints["events"]:
        out["timeline_events"].append({
            "event_type": "other",
            "description": ev["snippet"],
            "event_date": "not documented",
            "quote": ev["snippet"],
        })

    return out


def extract_from_chunks(
    chunks: list[dict],
    documents_by_id: dict[str, dict],
    mode: ExtractionMode = "hybrid",
    llm_fn: Callable[[str, str], str] | None = None,
) -> dict:
    """
    Runs extraction across all chunks and returns verified, source-linked facts + telemetry.
    """
    caller = llm_fn or default_llm_caller
    verified_records = {
        "medications": [],
        "problems": [],
        "allergies": [],
        "labs": [],
        "timeline_events": [],
    }
    stats = {
        "mode": mode,
        "total_chunks": len(chunks),
        "chunks_sent_to_llm": 0,
        "total_raw_candidates": 0,
        "total_verified": 0,
        "total_dropped_unverified": 0,
    }

    by_doc_page: dict[tuple[str, int], list[dict]] = {}
    for ch in chunks:
        by_doc_page.setdefault((ch["doc_id"], ch["page"]), []).append(ch)

    for (doc_id, page_num), page_chunks in by_doc_page.items():
        doc_meta = documents_by_id.get(doc_id, {})
        raw_doc_date = doc_meta.get("document_date")
        norm_doc_date = parse_clinical_date(raw_doc_date)

        page_low_conf = False
        for p_obj in doc_meta.get("pages", []):
            if p_obj.get("page") == page_num:
                page_low_conf = bool(p_obj.get("low_confidence", False))
                break

        for idx, chunk in enumerate(page_chunks):
            chunk_text = chunk["text"]
            hints = find_candidate_hints(chunk_text)

            if mode == "rules_only":
                raw_extracted = _extract_rules_only_for_chunk(chunk, hints)
            else:
                if mode == "hybrid" and not hints["has_candidates"]:
                    continue

                prev_text = page_chunks[idx - 1]["text"] if idx > 0 else ""
                next_text = page_chunks[idx + 1]["text"] if idx + 1 < len(page_chunks) else ""

                user_payload = {
                    "chunk_id": chunk["chunk_id"],
                    "source_type": chunk["source_type"],
                    "document_date": norm_doc_date,
                    "read_only_prev_chunk": prev_text[-120:] if prev_text else "",
                    "TARGET_CHUNK": chunk_text,
                    "read_only_next_chunk": next_text[:120] if next_text else "",
                }
                if mode == "hybrid":
                    user_payload["lexicon_candidate_hints"] = hints

                stats["chunks_sent_to_llm"] += 1
                raw_json_str = caller(SYSTEM_PROMPT, json.dumps(user_payload, ensure_ascii=False))
                try:
                    raw_extracted = json.loads(_clean_json_text(raw_json_str))
                except json.JSONDecodeError:
                    raw_extracted = _extract_rules_only_for_chunk(chunk, hints) if mode == "hybrid" else {}

            for category in verified_records.keys():
                items = raw_extracted.get(category, [])
                if not isinstance(items, list):
                    continue

                for item in items:
                    if not isinstance(item, dict):
                        continue
                    stats["total_raw_candidates"] += 1
                    q_check = verify_quote_in_chunk(item.get("quote", ""), chunk_text)
                    if not q_check["verified"]:
                        stats["total_dropped_unverified"] += 1
                        continue

                    stats["total_verified"] += 1
                    assertion = classify_clinical_assertion(
                        q_check["matched_quote"],
                        chunk_text,
                        q_check["rel_start"],
                        q_check["rel_end"],
                    )
                    llm_assertion = item.get("assertion", "affirmed")
                    if assertion == "affirmed" and llm_assertion in {"negated", "family_history", "uncertain"}:
                        assertion = llm_assertion

                    page_quote_start = (
                        chunk["start"] + q_check["rel_start"]
                        if q_check["rel_start"] is not None
                        else chunk["start"]
                    )
                    page_quote_end = (
                        chunk["start"] + q_check["rel_end"]
                        if q_check["rel_end"] is not None
                        else chunk["end"]
                    )

                    provenance = {
                        "chunk_id": chunk["chunk_id"],
                        "doc_id": doc_id,
                        "page": page_num,
                        "chunk_start": chunk["start"],
                        "chunk_end": chunk["end"],
                        "quote_start": page_quote_start,
                        "quote_end": page_quote_end,
                        "quote": q_check["matched_quote"],
                        "quote_match_type": q_check["match_type"],
                        "source_type": chunk["source_type"],
                        "document_date": norm_doc_date,
                        "low_ocr_confidence": page_low_conf,
                        "viewer_url": f"/viewer/{doc_id}?chunk_id={chunk['chunk_id']}",
                    }

                    if category == "medications":
                        raw_drug = (item.get("drug") or "").strip() or "not documented"
                        verified_records["medications"].append({
                            "drug": raw_drug,
                            "canonical_drug": canonicalize_drug(raw_drug),
                            "dose": (item.get("dose") or "").strip() or "not documented",
                            "frequency": (item.get("frequency") or "").strip() or "not documented",
                            "route": (item.get("route") or "").strip() or "not documented",
                            "start_date": parse_clinical_date(item.get("start_date")),
                            "stop_date": parse_clinical_date(item.get("stop_date")),
                            "status": item.get("status") if item.get("status") in {"active", "changed", "stopped"} else "not documented",
                            "reason_stopped": (item.get("reason_stopped") or "").strip() or "not documented",
                            "prescribed_vs_patient_reported": _derive_provenance_type(chunk["source_type"], chunk_text),
                            "assertion": assertion,
                            "source": provenance,
                        })

                    elif category == "problems":
                        verified_records["problems"].append({
                            "diagnosis": (item.get("diagnosis") or "").strip() or "not documented",
                            "status": item.get("status") if item.get("status") in {"active", "resolved"} else "not documented",
                            "first_seen_date": parse_clinical_date(item.get("first_seen_date")),
                            "assertion": assertion,
                            "source": provenance,
                        })

                    elif category == "allergies":
                        verified_records["allergies"].append({
                            "substance": (item.get("substance") or "").strip() or "not documented",
                            "reaction": (item.get("reaction") or "").strip() or "not documented",
                            "assertion": assertion,
                            "source": provenance,
                        })

                    elif category == "labs":
                        verified_records["labs"].append({
                            "test_name": (item.get("test_name") or "").strip() or "not documented",
                            "value": str(item.get("value") or "not documented").strip(),
                            "unit": (item.get("unit") or "").strip() or "not documented",
                            "lab_date": parse_clinical_date(item.get("lab_date")),
                            "source": provenance,
                        })

                    elif category == "timeline_events":
                        verified_records["timeline_events"].append({
                            "event_type": (item.get("event_type") or "other").strip(),
                            "description": (item.get("description") or "").strip() or "not documented",
                            "event_date": parse_clinical_date(item.get("event_date")),
                            "source": provenance,
                        })

    verification_rate = (
        round((stats["total_verified"] / stats["total_raw_candidates"]) * 100, 2)
        if stats["total_raw_candidates"] > 0
        else 100.0
    )
    stats["quote_verification_rate_pct"] = verification_rate
    return {"records": verified_records, "stats": stats}