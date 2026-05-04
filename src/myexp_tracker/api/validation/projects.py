"""Validation for project creation payloads."""

from __future__ import annotations


class ValidationError(Exception):
    """Raised when payload validation fails."""

    pass


def validate_create_project(payload: dict) -> tuple[str, str]:
    """Validate create project request.

    Args:
        payload: JSON request body.

    Returns:
        (name, description) tuple.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    name = payload.get("name", "").strip()
    if not name:
        raise ValidationError("Project name is required and must not be empty")

    description = payload.get("description", "").strip()

    return name, description
