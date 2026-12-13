"""Pydantic v2 models matching the shared contracts in ``contracts/README.md``."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from clinical_ai.schemas._validators import (
    NonBoolInt,
    NonEmptyStr,
    NonEmptyStrList,
)

SourceType = Literal["doctor_authored", "lab_report", "patient_uploaded_unverified"]
ClaimStatus = Literal["supported", "partial", "not_found"]
ProvenanceTier = Literal["confirmed", "unverified_only", "mixed", "none"]
ProblemStatus = Literal["active", "resolved"]


class Chunk(BaseModel):
    """Source text span extracted from a patient medical document."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: NonEmptyStr
    doc_id: NonEmptyStr
    page: NonBoolInt = Field(ge=1)
    start: NonBoolInt = Field(ge=0)
    end: NonBoolInt = Field(ge=0)
    text: str
    source_type: SourceType

    # Additive metadata fields permitted by the AI subsystem
    patient_id: NonEmptyStr | None = None
    document_date: str | None = None
    doc_title: str | None = None

    @model_validator(mode="after")
    def _validate_span(self) -> Chunk:
        if self.end < self.start:
            raise ValueError("Chunk end offset must be greater than or equal to start offset.")
        return self


class Claim(BaseModel):
    """Verified or unverified clinical statement linked to supporting chunks."""

    model_config = ConfigDict(extra="forbid")

    claim_id: NonEmptyStr
    summary_version: NonEmptyStr
    text: NonEmptyStr
    chunk_ids: NonEmptyStrList
    status: ClaimStatus

    # Additive verification fields
    section: str | None = None
    provenance_tier: ProvenanceTier = "none"
    has_conflict: bool = False
    verification_note: str | None = None


class Medication(BaseModel):
    """Structured medication record linked to a source chunk."""

    model_config = ConfigDict(extra="forbid")

    drug: NonEmptyStr
    dose: str | None = None
    frequency: str | None = None
    start: str | None = None
    stop: str | None = None
    status: str | None = None
    prescribed_by: str | None = None
    reason_stopped: str | None = None
    chunk_id: NonEmptyStr


class Problem(BaseModel):
    """Structured clinical problem/diagnosis linked to a source chunk."""

    model_config = ConfigDict(extra="forbid")

    name: NonEmptyStr
    status: ProblemStatus
    first_seen: str | None = None
    chunk_id: NonEmptyStr


class Flag(BaseModel):
    """Doctor feedback flag attached to a generated claim."""

    model_config = ConfigDict(extra="forbid")

    claim_id: NonEmptyStr
    doctor_id: NonEmptyStr
    flag_type: NonEmptyStr
    reason: str | None = None
    timestamp: NonEmptyStr
    summary_version: NonEmptyStr


class PatientRecordBundle(BaseModel):
    """Top-level patient bundle matching ``contracts/examples/example-patient.json``."""

    model_config = ConfigDict(extra="forbid")

    patient_id: NonEmptyStr
    documents: list[dict[str, Any]] = Field(default_factory=list)
    chunks: list[Chunk] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    medications: list[Medication] = Field(default_factory=list)
    problems: list[Problem] = Field(default_factory=list)
    flags: list[Flag] = Field(default_factory=list)
    emergency_info: dict[str, Any] = Field(default_factory=dict)
