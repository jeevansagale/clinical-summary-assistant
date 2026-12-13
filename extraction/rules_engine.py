import re
from collections import defaultdict


def _sort_date_key(record: dict, primary_field: str) -> str:
    """Orders chronologically using explicit event date first, then document_date."""
    ev = record.get(primary_field, "not documented")
    if ev and ev != "not documented":
        return ev
    doc_d = record.get("source", {}).get("document_date", "not documented")
    if doc_d and doc_d != "not documented":
        return doc_d
    return "9999-99-99"


def _normalize_dose_str(dose: str) -> str:
    return re.sub(r"\s+", "", (dose or "").lower())


def build_medication_history(medications: list[dict]) -> list[dict]:
    """
    Groups affirmed medications by canonical_drug in chronological order.
    Creates a new longitudinal entry whenever dose or frequency changes.
    """
    affirmed_meds = [m for m in medications if m.get("assertion") == "affirmed"]
    grouped: dict[str, list[dict]] = defaultdict(list)
    for m in affirmed_meds:
        key = m["canonical_drug"] if m["canonical_drug"] != "not documented" else m["drug"].lower()
        grouped[key].append(m)

    history_entries = []
    for canonical_drug, entries in grouped.items():
        ordered = sorted(entries, key=lambda x: _sort_date_key(x, "start_date"))
        prev_dose = None
        prev_freq = None

        for idx, entry in enumerate(ordered):
            curr_dose = entry["dose"]
            curr_freq = entry["frequency"]
            change_type = "initial_record"

            if idx > 0:
                dose_changed = (
                    prev_dose not in (None, "not documented")
                    and curr_dose != "not documented"
                    and _normalize_dose_str(prev_dose) != _normalize_dose_str(curr_dose)
                )
                freq_changed = (
                    prev_freq not in (None, "not documented")
                    and curr_freq != "not documented"
                    and prev_freq.lower() != curr_freq.lower()
                )
                if entry["status"] == "stopped":
                    change_type = "stopped"
                elif dose_changed or freq_changed or entry["status"] == "changed":
                    change_type = "dose_or_regimen_changed"
                else:
                    change_type = "continued_same_regimen"

            history_entries.append({
                "canonical_drug": canonical_drug,
                "drug": entry["drug"],
                "dose": curr_dose,
                "frequency": curr_freq,
                "route": entry["route"],
                "start_date": entry["start_date"],
                "stop_date": entry["stop_date"],
                "status": entry["status"],
                "reason_stopped": entry["reason_stopped"],
                "prescribed_vs_patient_reported": entry["prescribed_vs_patient_reported"],
                "history_event": change_type,
                "previous_dose": prev_dose if idx > 0 else "not documented",
                "source": entry["source"],
            })

            if curr_dose != "not documented":
                prev_dose = curr_dose
            if curr_freq != "not documented":
                prev_freq = curr_freq

    return history_entries


def detect_conflicts(medications: list[dict], allergies: list[dict]) -> list[dict]:
    """
    Detects:
      1. Dose or frequency disagreements for the same active drug across different documents/chunks.
      2. Active medication matching a documented allergy.
    """
    conflicts = []
    active_meds = [
        m for m in medications
        if m.get("assertion") == "affirmed" and m.get("status") != "stopped"
    ]

    by_drug: dict[str, list[dict]] = defaultdict(list)
    for m in active_meds:
        by_drug[m["canonical_drug"]].append(m)

    for canonical_drug, items in by_drug.items():
        if canonical_drug == "not documented" or len(items) < 2:
            continue

        # Compare pairs across different documents (or different chunks if doc_id differs)
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a["source"]["doc_id"] == b["source"]["doc_id"]:
                    continue

                dose_a, dose_b = _normalize_dose_str(a["dose"]), _normalize_dose_str(b["dose"])
                if (
                    a["dose"] != "not documented"
                    and b["dose"] != "not documented"
                    and dose_a != dose_b
                ):
                    conflicts.append({
                        "conflict_type": "medication_dose_mismatch",
                        "severity": "high",
                        "drug": canonical_drug,
                        "message": (
                            f"Conflicting doses for {canonical_drug}: "
                            f"{a['dose']} ({a['source']['source_type']}, doc {a['source']['doc_id']}) vs. "
                            f"{b['dose']} ({b['source']['source_type']}, doc {b['source']['doc_id']})."
                        ),
                        "evidence_a": a["source"],
                        "evidence_b": b["source"],
                    })

    # Drug-Allergy conflict check
    affirmed_allergies = [
        a for a in allergies
        if a.get("assertion") == "affirmed" and "nkda" not in a["substance"].lower()
    ]
    for al in affirmed_allergies:
        al_sub = al["substance"].lower()
        for m in active_meds:
            if al_sub in m["canonical_drug"].lower() or al_sub in m["drug"].lower():
                conflicts.append({
                    "conflict_type": "active_medication_matches_allergy",
                    "severity": "critical",
                    "drug": m["canonical_drug"],
                    "message": f"Active medication '{m['drug']}' conflicts with documented allergy '{al['substance']}'.",
                    "evidence_a": m["source"],
                    "evidence_b": al["source"],
                })

    return conflicts


def generate_missing_info_alerts(records: dict, documents_by_id: dict[str, dict]) -> list[dict]:
    """
    Deterministic clinical completeness and data-quality alerts.
    """
    alerts = []

    # 1. Allergies not recorded anywhere
    if len(records["allergies"]) == 0:
        alerts.append({
            "alert_type": "missing_allergy_status",
            "severity": "high",
            "message": "Not found in records: Allergy status (including NKDA) is not documented in any uploaded file.",
            "source": None,
        })

    # 2. Medication completeness & provenance alerts
    for med in records["medications"]:
        if med.get("assertion") != "affirmed":
            continue
        if med["dose"] == "not documented":
            alerts.append({
                "alert_type": "missing_medication_dose",
                "severity": "medium",
                "message": f"Medication '{med['drug']}' has no documented dose.",
                "source": med["source"],
            })
        if med["frequency"] == "not documented":
            alerts.append({
                "alert_type": "missing_medication_frequency",
                "severity": "medium",
                "message": f"Medication '{med['drug']}' has no documented frequency.",
                "source": med["source"],
            })
        if med["status"] == "stopped" and med["reason_stopped"] == "not documented":
            alerts.append({
                "alert_type": "missing_stop_reason",
                "severity": "medium",
                "message": f"Stopped medication '{med['drug']}' has no documented reason for discontinuation.",
                "source": med["source"],
            })
        if med["prescribed_vs_patient_reported"] == "patient_reported":
            alerts.append({
                "alert_type": "unverified_patient_reported_med",
                "severity": "info",
                "message": f"Medication '{med['drug']}' originates from an unverified patient-reported source.",
                "source": med["source"],
            })

    # 3. Low OCR confidence pages warning
    for doc_id, doc in documents_by_id.items():
        for p in doc.get("pages", []):
            if p.get("low_confidence"):
                alerts.append({
                    "alert_type": "low_ocr_confidence_page",
                    "severity": "medium",
                    "message": f"Document '{doc.get('filename', doc_id)}' Page {p['page']} had low OCR confidence (<0.70); verify numbers manually.",
                    "source": {"doc_id": doc_id, "page": p["page"], "viewer_url": f"/viewer/{doc_id}"},
                })

    return alerts


def assemble_patient_summary(
    patient_id: str,
    extraction_result: dict,
    documents_by_id: dict[str, dict],
) -> dict:
    """
    Produces the final contract payload for the Doctor & Patient Portals.
    """
    records = extraction_result["records"]
    med_history = build_medication_history(records["medications"])
    conflicts = detect_conflicts(records["medications"], records["allergies"])
    alerts = generate_missing_info_alerts(records, documents_by_id)

    # Separate affirmed vs non-affirmed (negated / family_history / uncertain)
    affirmed_problems = [p for p in records["problems"] if p["assertion"] == "affirmed"]
    contextual_notes = [
        p for p in records["problems"] if p["assertion"] in {"negated", "family_history", "uncertain"}
    ] + [
        m for m in records["medications"] if m["assertion"] in {"negated", "family_history", "uncertain"}
    ]

    return {
        "patient_id": patient_id,
        "clinical_disclaimer": "Decision-support summary only. Every fact is linked to source text; verify against original documents.",
        "medications": records["medications"] if records["medications"] else "Not found in records",
        "medication_history": med_history if med_history else "Not found in records",
        "problem_list": affirmed_problems if affirmed_problems else "Not found in records",
        "allergies": records["allergies"] if records["allergies"] else "Not found in records",
        "key_labs": records["labs"] if records["labs"] else "Not found in records",
        "timeline_events": records["timeline_events"] if records["timeline_events"] else "Not found in records",
        "negated_family_or_uncertain_mentions": contextual_notes,
        "conflicts": conflicts,
        "missing_info_alerts": alerts,
        "extraction_telemetry": extraction_result["stats"],
    }