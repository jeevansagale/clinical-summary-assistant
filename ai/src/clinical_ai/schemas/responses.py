"""Boundary response DTOs, summary sections, conflict records, and trace models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from clinical_ai.schemas._validators import (
    NonBoolFloat,
    NonBoolInt,
    NonEmptyStr,
    NonEmptyStrList,
)
from clinical_ai.schemas.contracts import (
    Claim,
    ClaimStatus,
    Medication,
    Problem,
    ProvenanceTier,
    SourceType,
)

NOT_FOUND_SENTINEL = "Not found in records"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class IndexResult(BaseModel):
    """Outcome returned after indexing patient document chunks."""

    model_config = ConfigDict(extra="forbid")

    patient_id: NonEmptyStr
    indexed_chunks: NonBoolInt = Field(ge=0)
    indexed_doc_ids: NonEmptyStrList = Field(default_factory=list)
    skipped_doc_ids: NonEmptyStrList = Field(default_factory=list)
    status: Literal["indexed", "partial", "empty"] = "indexed"


class ConflictEntry(BaseModel):
    """One competing statement participating in a clinical record conflict."""

    model_config = ConfigDict(extra="forbid")

    value: NonEmptyStr
    chunk_ids: NonEmptyStrList = Field(default_factory=list)
    source_types: list[SourceType] = Field(default_factory=list)
    document_date: str | None = None


class ConflictRecord(BaseModel):
    """Detected contradiction across patient documents."""

    model_config = ConfigDict(extra="forbid")

    topic: NonEmptyStr
    description: NonEmptyStr
    entries: list[ConflictEntry] = Field(default_factory=list)
    severity: Literal["high", "medium", "low"] = "medium"


class SummarySections(BaseModel):
    """Seven predefined clinical summary sections."""

    model_config = ConfigDict(extra="forbid")

    active_problems: list[Claim] = Field(default_factory=list)
    medications: list[Claim] = Field(default_factory=list)
    resolved_problems: list[Claim] = Field(default_factory=list)
    lab_and_diagnostic_findings: list[Claim] = Field(default_factory=list)
    patient_uploaded_unverified_notes: list[Claim] = Field(default_factory=list)
    conflicting_records: list[Claim] = Field(default_factory=list)
    missing_information: list[Claim] = Field(default_factory=list)

    def section_or_sentinel(self, section_name: str) -> list[Claim] | str:
        """Return claims for ``section_name`` or ``NOT_FOUND_SENTINEL`` when empty."""
        if section_name not in type(self).model_fields:
            raise KeyError(f"Unknown summary section: {section_name}")
        claims: list[Claim] = getattr(self, section_name)
        return claims if claims else NOT_FOUND_SENTINEL


class AIInvocationTrace(BaseModel):
    """Audit and observability trace emitted per AI subsystem invocation."""

    model_config = ConfigDict(extra="forbid")

    trace_id: NonEmptyStr
    operation: Literal["index", "summarize", "qa"]
    patient_id: NonEmptyStr
    use_mocks: bool
    llm_provider: NonEmptyStr
    llm_model: NonEmptyStr
    entailment_backend: NonEmptyStr
    retrieved_chunk_ids: NonEmptyStrList = Field(default_factory=list)
    authorized_doc_count: NonBoolInt = Field(default=0, ge=0)
    latency_ms: NonBoolFloat = Field(default=0.0, ge=0.0)
    timestamp: NonEmptyStr = Field(default_factory=_utc_now_iso)


class SummaryResponse(BaseModel):
    """Structured, citation-verified clinical summary returned to callers."""

    model_config = ConfigDict(extra="forbid")

    patient_id: NonEmptyStr
    summary_version: NonEmptyStr
    sections: SummarySections = Field(default_factory=SummarySections)
    claims: list[Claim] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)
    problems: list[Problem] = Field(default_factory=list)
    conflicts: list[ConflictRecord] = Field(default_factory=list)
    not_found_sentinel: str = NOT_FOUND_SENTINEL
    trace: AIInvocationTrace | None = None


class QAResponse(BaseModel):
    """Citation-verified clinical question-answering response."""

    model_config = ConfigDict(extra="forbid")

    patient_id: NonEmptyStr
    question: NonEmptyStr
    answer: NonEmptyStr
    claims: list[Claim] = Field(default_factory=list)
    status: ClaimStatus
    provenance_tier: ProvenanceTier = "none"
    conflicts: list[ConflictRecord] = Field(default_factory=list)
    trace: AIInvocationTrace | None = None
