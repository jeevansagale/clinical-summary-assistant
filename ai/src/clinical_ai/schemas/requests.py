"""Boundary request DTOs and immutable authorization context."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from clinical_ai.schemas._validators import (
    NonBoolInt,
    NonEmptyStr,
    NonEmptyStrList,
    validate_str_sequence,
)
from clinical_ai.schemas.contracts import Chunk, SourceType

ActorRole = Literal["patient", "doctor", "system"]


class AuthorizationContext(BaseModel):
    """Immutable authorization scope enforced across retrieval and generation."""

    model_config = ConfigDict(frozen=True, strict=False, extra="forbid")

    patient_id: NonEmptyStr
    actor_id: NonEmptyStr
    actor_role: ActorRole
    authorized_doc_ids: tuple[NonEmptyStr, ...]

    @field_validator("authorized_doc_ids", mode="before")
    @classmethod
    def _validate_and_dedupe_doc_ids(cls, value: Any) -> tuple[str, ...]:
        items = validate_str_sequence(value, field_name="authorized_doc_ids")
        return tuple(dict.fromkeys(items))


class DocumentMetadata(BaseModel):
    """Metadata describing an uploaded or authored patient document."""

    model_config = ConfigDict(extra="forbid")

    doc_id: NonEmptyStr
    patient_id: NonEmptyStr
    source_type: SourceType
    title: str | None = None
    document_date: str | None = None
    filename: str | None = None
    page_count: NonBoolInt | None = Field(default=None, ge=1)


class IndexRequest(BaseModel):
    """Request to index patient document chunks into the isolated vector/FTS store."""

    model_config = ConfigDict(extra="forbid")

    auth_context: AuthorizationContext
    chunks: list[Chunk] = Field(default_factory=list)
    documents: list[DocumentMetadata] = Field(default_factory=list)
    replace_existing: bool = False


class SummaryRequest(BaseModel):
    """Request to generate a structured, source-linked clinical summary."""

    model_config = ConfigDict(extra="forbid")

    auth_context: AuthorizationContext
    summary_version: NonEmptyStr = "v1"
    top_k: NonBoolInt = Field(default=8, ge=1, le=50)
    include_unverified: bool = True
    focus_sections: NonEmptyStrList | None = None


class QARequest(BaseModel):
    """Request to answer a clinical question grounded in authorized patient records."""

    model_config = ConfigDict(extra="forbid")

    auth_context: AuthorizationContext
    question: NonEmptyStr
    top_k: NonBoolInt = Field(default=8, ge=1, le=50)
    summary_version: NonEmptyStr | None = None
