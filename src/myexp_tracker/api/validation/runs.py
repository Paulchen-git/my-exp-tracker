"""Validation for run creation and status transition payloads."""

from __future__ import annotations

from .projects import ValidationError


def validate_create_run(payload: dict) -> tuple[str, str, dict, int, int | None]:
    """Validate create run request.

    Args:
        payload: JSON request body.

    Returns:
        (name, status, config, project_id, sweep_id) tuple.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    name = payload.get("name", "unnamed-run").strip()
    status = payload.get("status", "RUNNING").upper()

    # Validate status
    allowed_statuses = {"RUNNING", "FINISHED", "FAILED", "CANCELED"}
    if status not in allowed_statuses:
        raise ValidationError(
            f"Invalid status '{status}'. Must be one of {allowed_statuses}"
        )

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

    return name, status, config, project_id, sweep_id


def validate_finish_run(payload: dict) -> str:
    """Validate finish run request.

    Args:
        payload: JSON request body.

    Returns:
        Final status (FINISHED or FAILED).

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    status = payload.get("status", "FINISHED").upper()

    # Only allow finishing with FINISHED or FAILED
    allowed_finish_statuses = {"FINISHED", "FAILED", "CANCELED"}
    if status not in allowed_finish_statuses:
        raise ValidationError(
            f"Invalid finish status '{status}'. Must be one of {allowed_finish_statuses}"
        )

    return status
