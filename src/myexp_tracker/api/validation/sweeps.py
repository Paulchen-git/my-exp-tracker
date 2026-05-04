"""Validation for sweep management and sweep job payloads."""

from __future__ import annotations

from typing import Any

import yaml  # type: ignore[import-not-found]

from .projects import ValidationError


def _parse_sweep_config(raw_config: Any) -> dict:
    """Parse a sweep config payload into a dictionary."""
    if raw_config is None:
        return {}

    if isinstance(raw_config, dict):
        return raw_config

    if isinstance(raw_config, str):
        try:
            parsed = yaml.safe_load(raw_config)
        except yaml.YAMLError as exc:  # type: ignore[attr-defined]
            raise ValidationError(f"Invalid sweep config YAML: {exc}") from exc

        if parsed is None:
            return {}
        if not isinstance(parsed, dict):
            raise ValidationError("Sweep config YAML must define a mapping")
        return parsed

    raise ValidationError("config must be a JSON object or YAML string")


def validate_create_sweep(payload: dict) -> tuple[int, str, str, dict]:
    """Validate create sweep request.

    Args:
        payload: JSON request body.

    Returns:
        (project_id, name, method, config) tuple.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    name = payload.get("name", "").strip()
    if not name:
        raise ValidationError("Sweep name is required and must not be empty")

    method = payload.get("method", "grid").strip().lower()
    if not method:
        raise ValidationError("Sweep method is required and must not be empty")

    project_id_raw = payload.get("project_id")
    if project_id_raw is None:
        raise ValidationError("project_id is required")

    try:
        project_id = int(project_id_raw)
    except (TypeError, ValueError):
        raise ValidationError("project_id must be an integer") from None

    if project_id <= 0:
        raise ValidationError("project_id must be a positive integer")

    config = _parse_sweep_config(payload.get("config", {}))

    return project_id, name, method, config


def validate_next_job_request(payload: dict) -> str:
    """Validate next-job request payload.

    Args:
        payload: JSON request body.

    Returns:
        Worker identifier.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    worker_id = payload.get("worker_id", "").strip()
    if not worker_id:
        raise ValidationError("worker_id is required and must not be empty")

    return worker_id


def validate_job_start_request(payload: dict) -> int:
    """Validate job start request payload.

    Args:
        payload: JSON request body.

    Returns:
        Run identifier.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    run_id_raw = payload.get("run_id")
    if run_id_raw is None:
        raise ValidationError("run_id is required")

    try:
        run_id = int(run_id_raw)
    except (TypeError, ValueError):
        raise ValidationError("run_id must be an integer") from None

    if run_id <= 0:
        raise ValidationError("run_id must be a positive integer")

    return run_id
