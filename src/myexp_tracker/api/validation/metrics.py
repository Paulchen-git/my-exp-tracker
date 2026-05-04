"""Validation for metric and model payloads."""

from __future__ import annotations

import base64
import binascii

from .projects import ValidationError


def validate_metric_payload(payload: dict) -> tuple[int, str, int, float]:
    """Validate log metric request.

    Args:
        payload: JSON request body.

    Returns:
        (run_id, metric_name, step, value) tuple.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    # Validate run_id
    try:
        run_id = int(payload["run_id"])
    except (KeyError, TypeError, ValueError):
        raise ValidationError("run_id is required and must be an integer")

    # Validate metric_name
    metric_name = payload.get("metric_name", "").strip()
    if not metric_name:
        raise ValidationError("metric_name is required and must not be empty")

    # Validate step
    try:
        step = int(payload.get("step", 0))
    except (TypeError, ValueError):
        raise ValidationError("step must be an integer")

    # Validate value
    try:
        value = float(payload["value"])
    except (KeyError, TypeError, ValueError):
        raise ValidationError("value is required and must be a number")

    return run_id, metric_name, step, value


def validate_model_payload(payload: dict) -> tuple[int, str, bytes]:
    """Validate save model request.

    Args:
        payload: JSON request body.

    Returns:
        (run_id, model_type, artifact_bytes) tuple.

    Raises:
        ValidationError: If payload is invalid.
    """
    if not isinstance(payload, dict):
        raise ValidationError("Payload must be a JSON object")

    # Validate run_id
    try:
        run_id = int(payload["run_id"])
    except (KeyError, TypeError, ValueError):
        raise ValidationError("run_id is required and must be an integer")

    # Validate model_type
    model_type = payload.get("model_type", "unknown").strip()

    # Validate and decode artifact
    try:
        artifact_b64 = payload["artifact"]
        artifact = base64.b64decode(artifact_b64, validate=True)
    except KeyError:
        raise ValidationError("artifact is required")
    except (TypeError, binascii.Error):
        raise ValidationError("artifact must be valid base64")

    return run_id, model_type, artifact
