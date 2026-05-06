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


