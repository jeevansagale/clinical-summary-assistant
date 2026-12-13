"""Shared test helpers and pytest fixtures for clinical_ai."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from clinical_ai.schemas import (
    AuthorizationContext,
    Chunk,
    Claim,
    Flag,
    Medication,
    PatientRecordBundle,
    Problem,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_PATIENT_PATH = REPO_ROOT / "contracts" / "examples" / "example-patient.json"


def load_example_patient_raw() -> dict[str, Any]:
    """Load the shared example patient JSON payload from ``contracts/examples``."""
    return json.loads(EXAMPLE_PATIENT_PATH.read_text(encoding="utf-8"))


def build_synthetic_patient_payload() -> dict[str, Any]:
    """Return a synthetic populated ``SYNTH-101`` patient bundle payload."""
    return {
        "patient_id": "SYNTH-101",
        "documents": [
            {
                "doc_id": "doc-note-1",
                "patient_id": "SYNTH-101",
                "source_type": "doctor_authored",
                "title": "Primary Care Progress Note",
                "document_date": "2026-01-10",
            },
            {
                "doc_id": "doc-lab-1",
                "patient_id": "SYNTH-101",
                "source_type": "lab_report",
                "title": "Basic Metabolic Panel",
                "document_date": "2026-01-12",
            },
            {
                "doc_id": "doc-pat-1",
                "patient_id": "SYNTH-101",
                "source_type": "patient_uploaded_unverified",
                "title": "Patient Home Log",
                "document_date": "2026-01-14",
            },
        ],
        "chunks": [
            {
                "chunk_id": "chk-1",
                "doc_id": "doc-note-1",
                "page": 1,
                "start": 0,
                "end": 62,
                "text": "Assessment: Type 2 diabetes mellitus. Continue metformin 500mg.",
                "source_type": "doctor_authored",
                "patient_id": "SYNTH-101",
                "document_date": "2026-01-10",
                "doc_title": "Primary Care Progress Note",
            },
            {
                "chunk_id": "chk-2",
                "doc_id": "doc-lab-1",
                "page": 1,
                "start": 0,
                "end": 28,
                "text": "Hemoglobin A1c: 7.4% (high).",
                "source_type": "lab_report",
                "patient_id": "SYNTH-101",
            },
            {
                "chunk_id": "chk-3",
                "doc_id": "doc-pat-1",
                "page": 2,
                "start": 10,
                "end": 54,
                "text": "Stopped taking lisinopril due to dry cough.",
                "source_type": "patient_uploaded_unverified",
            },
        ],
        "claims": [
            {
                "claim_id": "clm-1",
                "summary_version": "v1",
                "text": "Patient has active Type 2 diabetes mellitus.",
                "chunk_ids": ["chk-1"],
                "status": "supported",
                "section": "active_problems",
                "provenance_tier": "confirmed",
            }
        ],
        "medications": [
            {
                "drug": "metformin",
                "dose": "500mg",
                "frequency": "BID",
                "start": "2024-03-01",
                "stop": None,
                "status": "active",
                "prescribed_by": "Dr. Synth",
                "reason_stopped": None,
                "chunk_id": "chk-1",
            }
        ],
        "problems": [
            {
                "name": "Type 2 diabetes mellitus",
                "status": "active",
                "first_seen": "2024-03-01",
                "chunk_id": "chk-1",
            }
        ],
        "flags": [
            {
                "claim_id": "clm-1",
                "doctor_id": "doc-reviewer-1",
                "flag_type": "verified",
                "reason": "Confirmed in progress note",
                "timestamp": "2026-01-15T10:00:00Z",
                "summary_version": "v1",
            }
        ],
        "emergency_info": {"allergies": ["Penicillin"]},
    }


try:
    import pytest
except ImportError:  # pragma: no cover - allows unittest runs without pytest installed
    pytest = None

if pytest is not None:

    @pytest.fixture
    def example_patient_bundle() -> PatientRecordBundle:
        return PatientRecordBundle.model_validate(load_example_patient_raw())

    @pytest.fixture
    def synthetic_patient_bundle() -> PatientRecordBundle:
        return PatientRecordBundle.model_validate(build_synthetic_patient_payload())

    @pytest.fixture
    def sample_auth_context() -> AuthorizationContext:
        return AuthorizationContext(
            patient_id="SYNTH-101",
            actor_id="dr-synth-1",
            actor_role="doctor",
            authorized_doc_ids=["doc-note-1", "doc-lab-1"],
        )

    @pytest.fixture
    def sample_chunk() -> Chunk:
        return Chunk(**build_synthetic_patient_payload()["chunks"][0])

    @pytest.fixture
    def sample_claim() -> Claim:
        return Claim(**build_synthetic_patient_payload()["claims"][0])

    @pytest.fixture
    def sample_medication() -> Medication:
        return Medication(**build_synthetic_patient_payload()["medications"][0])

    @pytest.fixture
    def sample_problem() -> Problem:
        return Problem(**build_synthetic_patient_payload()["problems"][0])

    @pytest.fixture
    def sample_flag() -> Flag:
        return Flag(**build_synthetic_patient_payload()["flags"][0])
