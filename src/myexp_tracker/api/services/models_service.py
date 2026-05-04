"""Business logic for model artifact operations.

Enforces business invariants:
- Models must reference an existing run
- One model per run (upsert semantics on conflict)
"""

from __future__ import annotations

import base64
import logging

import psycopg2  # type: ignore[import-not-found]
from db.connection import get_connection

from services.errors import NotFoundError
from services.models import format_model

logger = logging.getLogger(__name__)


def save_model(run_id: int, model_type: str, artifact: bytes) -> dict:
    """Save or update a model artifact for a run.

    Enforces:
    - Run must exist
    - One model per run (upsert on conflict)

    Args:
        run_id: Run ID.
        model_type: Type/framework of the model.
        artifact: Binary model data.

    Returns:
        Model response dict with base64-encoded artifact.

    Raises:
        NotFoundError: If run doesn't exist.
    """
    artifact_b64 = base64.b64encode(artifact).decode("utf-8")

    # Atomic transaction: verify run exists, then insert/update model
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Verify run exists
            cur.execute("SELECT 1 FROM RUNS WHERE id = %s", (run_id,))
            if cur.fetchone() is None:
                logger.warning(
                    "save_model: run not found",
                    extra={"run_id": run_id, "model_type": model_type},
                )
                raise NotFoundError(f"Run {run_id} does not exist")

            # Insert or update model (upsert on unique constraint)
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
        logger.error(
            "save_model: database upsert failed",
            extra={"run_id": run_id, "model_type": model_type},
        )
        raise RuntimeError("Failed to save model")

    result = format_model(row, artifact_b64)
    logger.info(
        "save_model: success",
        extra={"run_id": run_id, "model_type": model_type, "artifact_size": len(artifact)},
    )
    return result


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
        logger.debug("get_model: not found", extra={"run_id": run_id})
        return None

    artifact_b64 = base64.b64encode(bytes(row[3])).decode("utf-8")
    result = format_model(row, artifact_b64)
    logger.debug(
        "get_model: success",
        extra={"run_id": run_id, "artifact_size": len(row[3])},
    )
    return result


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
        logger.debug("get_latest_model: no models found")
        return None

    artifact_b64 = base64.b64encode(bytes(row[3])).decode("utf-8")
    result = format_model(row, artifact_b64)
    logger.debug(
        "get_latest_model: success",
        extra={"run_id": row[1], "artifact_size": len(row[3])},
    )
    return result
