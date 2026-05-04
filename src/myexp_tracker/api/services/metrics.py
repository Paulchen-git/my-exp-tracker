"""Business logic for metric operations."""

from __future__ import annotations

from db.connection import get_connection
from services.models import format_metric


def log_metric(run_id: int, metric_name: str, step: int, value: float) -> dict:
    """Log a metric value for a run.

    Args:
        run_id: Run ID.
        metric_name: Name of the metric.
        step: Training step or epoch number.
        value: Metric value.

    Returns:
        Metric response dict.

    Raises:
        Exception: If run doesn't exist or DB error occurs.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Verify run exists
            cur.execute("SELECT 1 FROM RUNS WHERE id = %s", (run_id,))
            if cur.fetchone() is None:
                raise ValueError(f"Run {run_id} does not exist")

            # Insert metric
            cur.execute(
                """
                INSERT INTO METRICS(run_id, metric_name, step, value, timestamp)
                VALUES (%s, %s, %s, %s, NOW())
                RETURNING run_id, metric_name, step, value, timestamp
                """,
                (run_id, metric_name, step, value),
            )
            row = cur.fetchone()

    if row is None:
        raise RuntimeError("Failed to log metric")

    return format_metric(row)


def list_metrics(run_id: int, metric_name: str | None = None) -> list[dict]:
    """List metrics for a run.

    Args:
        run_id: Run ID.
        metric_name: Optional metric name filter.

    Returns:
        List of metric response dicts, ordered by step.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            if metric_name:
                cur.execute(
                    """
                    SELECT run_id, metric_name, step, value, timestamp
                    FROM METRICS
                    WHERE run_id = %s AND metric_name = %s
                    ORDER BY step ASC
                    """,
                    (run_id, metric_name),
                )
            else:
                cur.execute(
                    """
                    SELECT run_id, metric_name, step, value, timestamp
                    FROM METRICS
                    WHERE run_id = %s
                    ORDER BY step ASC
                    """,
                    (run_id,),
                )
            rows = cur.fetchall()

    return [format_metric(row) for row in rows]
