"""Typed errors, error codes, and safe fallback response envelope."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

SAFE_FALLBACK_TEXT = "Unable to generate verified clinical output"


class AIErrorCode(str, Enum):
    """Stable error codes returned by the clinical AI subsystem."""

    UNAUTHORIZED_CONTEXT = "UNAUTHORIZED_CONTEXT"
    INVALID_INPUT = "INVALID_INPUT"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    STORAGE_FAILED = "STORAGE_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ClinicalAIError(Exception):
    """Base exception for all clinical AI subsystem errors."""

    error_code: AIErrorCode = AIErrorCode.INTERNAL_ERROR
    retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        error_code: AIErrorCode | None = None,
        retryable: bool | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        if retryable is not None:
            self.retryable = retryable
        self.details = details or {}


class AuthorizationError(ClinicalAIError):
    """Raised when actor authorization context is missing or insufficient."""

    error_code = AIErrorCode.UNAUTHORIZED_CONTEXT
    retryable = False


class IsolationViolationError(AuthorizationError):
    """Raised when cross-patient or unauthorized document access is attempted."""

    error_code = AIErrorCode.UNAUTHORIZED_CONTEXT
    retryable = False


class InputValidationError(ClinicalAIError):
    """Raised when caller inputs violate schema or domain validation rules."""

    error_code = AIErrorCode.INVALID_INPUT
    retryable = False


class ModelUnavailableError(ClinicalAIError):
    """Raised when an LLM, embedding, or entailment backend cannot be reached."""

    error_code = AIErrorCode.MODEL_UNAVAILABLE
    retryable = True


class StorageError(ClinicalAIError):
    """Raised when local index or metadata persistence fails."""

    error_code = AIErrorCode.STORAGE_FAILED
    retryable = True


class AIErrorResponse(BaseModel):
    """Structured error envelope with safe clinical fallback text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    error_code: AIErrorCode
    message: str
    safe_fallback_text: str = SAFE_FALLBACK_TEXT
    retryable: bool


def to_error_response(exc: Exception) -> AIErrorResponse:
    """Convert an exception into a sanitized ``AIErrorResponse``."""
    if isinstance(exc, ClinicalAIError):
        return AIErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
            retryable=exc.retryable,
        )
    if isinstance(exc, ValidationError):
        return AIErrorResponse(
            error_code=AIErrorCode.INVALID_INPUT,
            message=f"Input validation failed ({exc.error_count()} error(s)).",
            retryable=False,
        )
    return AIErrorResponse(
        error_code=AIErrorCode.INTERNAL_ERROR,
        message="An internal error occurred while processing the clinical AI request.",
        retryable=False,
    )
