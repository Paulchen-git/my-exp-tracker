"""Validation for run creation and status transition payloads."""

from __future__ import annotations

from .projects import ValidationError


def validate_create_run(payload: dict) -> tuple[int, str, dict, int | None]:
    """Validate create run request.

    Args:
        payload: JSON request body.

    Returns:
        (project_id, name, config, sweep_id) tuple.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    name = payload.get("name", "unnamed-run").strip()

    config = payload.get("config", {})
    if not isinstance(config, dict):
        raise ValidationError("config must be a JSON object")

    # Validate project_id
    project_id_raw = payload.get("project_id")
    if project_id_raw is None:
        raise ValidationError("project_id is required")

    try:
        project_id = int(project_id_raw)
    except (TypeError, ValueError):
        raise ValidationError("project_id must be an integer") from None

    if project_id <= 0:
        raise ValidationError("project_id must be a positive integer")

    sweep_id_raw = payload.get("sweep_id")
    sweep_id = None
    if sweep_id_raw is not None:
        try:
            sweep_id = int(sweep_id_raw)
        except (TypeError, ValueError):
            raise ValidationError("sweep_id must be an integer") from None

        if sweep_id <= 0:
            raise ValidationError("sweep_id must be a positive integer")

    return project_id, name, config, sweep_id