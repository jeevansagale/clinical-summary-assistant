"""Shared Pydantic field validators for clinical_ai schemas and config."""

from __future__ import annotations

import math
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator


def _strip_non_empty(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("Value must be a non-empty, non-whitespace string.")
    return stripped


def _reject_bool(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("Boolean value is not valid for a numeric field.")
    return value


def _require_finite_float(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("Float value must be finite.")
    return value


def validate_str_sequence(value: Any, *, field_name: str = "items") -> list[str]:
    """Validate an explicit list/tuple of non-empty strings without coercing scalars or sets."""
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"{field_name} must be a list or tuple of strings.")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"All entries in {field_name} must be strings.")
        stripped = item.strip()
        if not stripped:
            raise ValueError(f"Entries in {field_name} must not be empty or whitespace.")
        result.append(stripped)
    return result


NonEmptyStr = Annotated[str, AfterValidator(_strip_non_empty)]
NonBoolInt = Annotated[int, BeforeValidator(_reject_bool)]
NonBoolFloat = Annotated[
    float,
    BeforeValidator(_reject_bool),
    AfterValidator(_require_finite_float),
]
NonEmptyStrList = Annotated[list[NonEmptyStr], BeforeValidator(validate_str_sequence)]
