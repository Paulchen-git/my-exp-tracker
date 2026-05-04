"""Business logic for model artifact operations."""

from __future__ import annotations

import base64

import psycopg2  # type: ignore[import-not-found]

from db.connection import get_connection
from services.models import format_model


def save_model(run_id: int, model_type: str, artifact: bytes) -> dict:
    """Save or update a model artifact for a run.

    Args:
        run_id: Run ID.
        model_type: Type/framework of the model.
        artifact: Binary model data.

    Returns:
        Model response dict with base64-encoded artifact.

    Raises:
        Exception: If run doesn't exist or DB error occurs.
    """
    artifact_b64 = base64.b64encode(artifact).decode("utf-8")

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Verify run exists
            cur.execute("SELECT 1 FROM RUNS WHERE id = %s", (run_id,))
            if cur.fetchone() is None:
                raise ValueError(f"Run {run_id} does not exist")

            # Insert or update model
            cur.execute(
                """
                INSERT INTO MODELS(run_id, model_type, artifact, timestamp)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (run_id)
                DO UPDATE SET model_type = EXCLUDED.model_type,
                              artifact = EXCLUDED.artifact,
                              timestamp = NOW()
                RETURNING id, run_id, model_type, artifact, timestamp
                """,
                (run_id, model_type, psycopg2.Binary(artifact)),
            )
            row = cur.fetchone()

    if row is None:
        raise RuntimeError("Failed to save model")

    return format_model(row, artifact_b64)


def get_model(run_id: int) -> dict | None:
    """Retrieve a model artifact for a specific run.

    Args:
        run_id: Run ID.

    Returns:
        Model response dict with base64-encoded artifact, or None if not found.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, run_id, model_type, artifact, timestamp
                FROM MODELS WHERE run_id = %s
                """,
                (run_id,),
            )
            row = cur.fetchone()

    if row is None:
        return None

    artifact_b64 = base64.b64encode(bytes(row[3])).decode("utf-8")
    return format_model(row, artifact_b64)


def get_latest_model() -> dict | None:
    """Retrieve the most recently saved model (across all runs).

    Returns:
        Model response dict with base64-encoded artifact, or None if no model exists.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, run_id, model_type, artifact, timestamp
                FROM MODELS
                ORDER BY timestamp DESC, id DESC
                LIMIT 1
                """
            )
            row = cur.fetchone()

    if row is None:
        return None

    artifact_b64 = base64.b64encode(bytes(row[3])).decode("utf-8")
    return format_model(row, artifact_b64)
