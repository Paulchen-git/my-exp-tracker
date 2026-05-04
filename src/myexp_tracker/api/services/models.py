"""Data models and response formatting utilities."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class Project:
    """Project domain model."""

    id: int
    name: str
    description: str | None
    created_at: datetime


@dataclass
class Run:
    """Run domain model with business logic."""

    id: int
    status: str
    start_time: datetime
    end_time: datetime | None
    config: dict[str, Any]
    name: str
    project_id: int
    sweep_id: int | None = None

    # Allowed run statuses
    ALLOWED_STATUSES = {"RUNNING", "FINISHED", "FAILED", "CANCELED"}

    # Valid status transitions: from_status -> set of allowed to_status
    VALID_TRANSITIONS = {
        "RUNNING": {"FINISHED", "FAILED", "CANCELED"},
        "FINISHED": set(),
        "FAILED": set(),
        "CANCELED": set(),
    }

    def can_transition_to(self, new_status: str) -> bool:
        """Check if transition from current status to new_status is allowed."""
        if new_status not in self.ALLOWED_STATUSES:
            return False
        allowed = self.VALID_TRANSITIONS.get(self.status, set())
        return new_status in allowed

    def transition_to(self, new_status: str) -> None:
        """Update status, validating transition rules."""
        if not self.can_transition_to(new_status):
            raise ValueError(
                f"Cannot transition run from {self.status} to {new_status}"
            )
        self.status = new_status


@dataclass
class Metric:
    """Metric domain model."""

    run_id: int
    metric_name: str
    step: int
    value: float
    timestamp: datetime


@dataclass
class Model:
    """Model artifact domain model."""

    id: int
    run_id: int
    model_type: str
    artifact: bytes
    timestamp: datetime


@dataclass
class Sweep:
    """Sweep domain model."""

    id: int
    name: str
    config: dict[str, Any]
    method: str
    status: str
    project_id: int
    created_at: datetime


@dataclass
class SweepJob:
    """Sweep job domain model."""

    id: int
    sweep_id: int
    config: dict[str, Any]
    status: str
    assigned_at: datetime | None
    run_id: int | None
    worker_id: str | None
    created_at: datetime


def format_timestamp(value: datetime | object) -> str | object:
    """Format a datetime to ISO format string for JSON responses.

    Args:
        value: A datetime or other object.

    Returns:
        ISO format string if datetime, otherwise the original object.
    """
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    return value


def format_project(row: tuple) -> dict:
    """Convert project database row to response dict."""
    return {
        "id": row[0],
        "name": row[1],
        "description": row[2],
        "created_at": format_timestamp(row[3]),
    }


def format_run(row: tuple) -> dict:
    """Convert run database row to response dict.

    Expects row format: (id, status, start_time, end_time, config, name, project_id, sweep_id)
    """
    return {
        "id": row[0],
        "status": row[1],
        "start_time": format_timestamp(row[2]),
        "end_time": format_timestamp(row[3]) if row[3] else None,
        "config": row[4],
        "name": row[5],
        "project_id": row[6],
        "sweep_id": row[7] if len(row) > 7 else None,
    }


def format_sweep(row: tuple) -> dict:
    """Convert sweep database row to response dict."""
    return {
        "id": row[0],
        "name": row[1],
        "config": row[2],
        "method": row[3],
        "status": row[4],
        "project_id": row[5],
        "created_at": format_timestamp(row[6]),
    }


def format_sweep_job(row: tuple) -> dict:
    """Convert sweep job database row to response dict."""
    return {
        "id": row[0],
        "sweep_id": row[1],
        "config": row[2],
        "status": row[3],
        "assigned_at": format_timestamp(row[4]) if row[4] else None,
        "run_id": row[5],
        "worker_id": row[6],
        "created_at": format_timestamp(row[7]),
    }


def format_metric(row: tuple) -> dict:
    """Convert metric database row to response dict."""
    return {
        "run_id": row[0],
        "metric_name": row[1],
        "step": row[2],
        "value": row[3],
        "timestamp": format_timestamp(row[4]),
    }


def format_model(row: tuple, artifact_b64: str) -> dict:
    """Convert model database row to response dict."""
    return {
        "id": row[0],
        "run_id": row[1],
        "model_type": row[2],
        "artifact": artifact_b64,
        "timestamp": format_timestamp(row[4]),
    }
