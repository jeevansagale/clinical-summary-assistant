"""Runtime configuration for the clinical AI subsystem."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from clinical_ai.errors import InputValidationError
from clinical_ai.schemas._validators import NonBoolFloat, NonBoolInt, NonEmptyStr


def _parse_bool_env(raw: str, name: str) -> bool:
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise InputValidationError(f"Invalid boolean value for environment variable {name}: {raw!r}")


def _parse_int_env(raw: str, name: str) -> int:
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise InputValidationError(
            f"Invalid integer value for environment variable {name}: {raw!r}"
        ) from exc


def _parse_float_env(raw: str, name: str) -> float:
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise InputValidationError(
            f"Invalid float value for environment variable {name}: {raw!r}"
        ) from exc


class AISettings(BaseModel):
    """Typed configuration for LLM, embeddings, entailment, and storage."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    use_mocks: bool = True
    llm_provider: NonEmptyStr = "google-genai"
    llm_model: NonEmptyStr = "gemini-2.5-flash"
    embedding_model: NonEmptyStr = "BAAI/bge-small-en-v1.5"
    entailment_backend: NonEmptyStr = "llm_judge"
    sqlite_db_path: NonEmptyStr = "clinical_ai.db"
    top_k_default: NonBoolInt = Field(default=8, ge=1)
    entailment_threshold: NonBoolFloat = Field(default=0.70, ge=0.0, le=1.0)
    max_context_chars: NonBoolInt = Field(default=24000, ge=1)
    gemini_api_key: str | None = Field(default=None, repr=False)

    @field_validator("gemini_api_key", mode="after")
    @classmethod
    def _normalize_api_key(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped if stripped else None

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> AISettings:
        """Build ``AISettings`` from environment variables without logging secrets."""
        env = os.environ if environ is None else environ
        kwargs: dict[str, Any] = {}

        if "USE_MOCKS" in env and env["USE_MOCKS"].strip() != "":
            kwargs["use_mocks"] = _parse_bool_env(env["USE_MOCKS"], "USE_MOCKS")
        if "LLM_PROVIDER" in env and env["LLM_PROVIDER"].strip() != "":
            kwargs["llm_provider"] = env["LLM_PROVIDER"]
        if "LLM_MODEL" in env and env["LLM_MODEL"].strip() != "":
            kwargs["llm_model"] = env["LLM_MODEL"]
        if "EMBEDDING_MODEL" in env and env["EMBEDDING_MODEL"].strip() != "":
            kwargs["embedding_model"] = env["EMBEDDING_MODEL"]
        if "ENTAILMENT_BACKEND" in env and env["ENTAILMENT_BACKEND"].strip() != "":
            kwargs["entailment_backend"] = env["ENTAILMENT_BACKEND"]
        if "SQLITE_DB_PATH" in env and env["SQLITE_DB_PATH"].strip() != "":
            kwargs["sqlite_db_path"] = env["SQLITE_DB_PATH"]
        if "TOP_K_DEFAULT" in env and env["TOP_K_DEFAULT"].strip() != "":
            kwargs["top_k_default"] = _parse_int_env(env["TOP_K_DEFAULT"], "TOP_K_DEFAULT")
        if "ENTAILMENT_THRESHOLD" in env and env["ENTAILMENT_THRESHOLD"].strip() != "":
            kwargs["entailment_threshold"] = _parse_float_env(
                env["ENTAILMENT_THRESHOLD"], "ENTAILMENT_THRESHOLD"
            )
        if "MAX_CONTEXT_CHARS" in env and env["MAX_CONTEXT_CHARS"].strip() != "":
            kwargs["max_context_chars"] = _parse_int_env(
                env["MAX_CONTEXT_CHARS"], "MAX_CONTEXT_CHARS"
            )

        raw_api_key = env.get("GEMINI_API_KEY")
        if raw_api_key is not None and raw_api_key.strip() != "":
            kwargs["gemini_api_key"] = raw_api_key.strip()

        return cls(**kwargs)

    def safe_summary(self) -> dict[str, Any]:
        """Return a log-safe dictionary representation excluding secrets."""
        data = self.model_dump(exclude={"gemini_api_key"})
        data["has_gemini_api_key"] = bool(self.gemini_api_key)
        return data
