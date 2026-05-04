"""Business logic for metric operations.

Enforces business invariants:
- Metrics must reference an existing run
- Metrics can only be logged while run is in RUNNING status (configurable constraint)
"""

from __future__ import annotations

import logging

from db.connection import get_connection
from services.constants import ALLOW_METRICS_AFTER_RUN_COMPLETION, RunStatus
from services.errors import ConstraintViolationError, NotFoundError
from services.models import format_metric

logger = logging.getLogger(__name__)


def log_metric(run_id: int, metric_name: str, step: int, value: float) -> dict:
    """Log a metric value for a run.

    Enforces:
    - Run must exist
    - If ALLOW_METRICS_AFTER_RUN_COMPLETION is False, run must still be RUNNING

    Args:
        run_id: Run ID.
        metric_name: Name of the metric.
        step: Training step or epoch number.
        value: Metric value.

    Returns:
        Metric response dict.

    Raises:
        NotFoundError: If run doesn't exist.
        ConstraintViolationError: If metrics cannot be logged for current run state.
    """
    # Atomic transaction: verify run exists and check state, then insert metric
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Verify run exists and get its status
            cur.execute("SELECT status FROM RUNS WHERE id = %s", (run_id,))
            run_row = cur.fetchone()
            
            if run_row is None:
                logger.warning(
                    "log_metric: run not found",
                    extra={"run_id": run_id, "metric_name": metric_name},
                )
                raise NotFoundError(f"Run {run_id} does not exist")

            run_status = run_row[0]

            # Enforce constraint: metrics only during RUNNING (unless configured otherwise)
            if not ALLOW_METRICS_AFTER_RUN_COMPLETION and run_status != RunStatus.RUNNING:
                logger.warning(
                    "log_metric: run not in RUNNING state",
                    extra={
                        "run_id": run_id,
                        "metric_name": metric_name,
                        "run_status": run_status,
                    },
                )
                raise ConstraintViolationError(
                    f"Cannot log metrics for run {run_id} in {run_status} state"
                )

            # Insert metric within same transaction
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
        logger.error(
            "log_metric: database insert failed",
            extra={"run_id": run_id, "metric_name": metric_name, "step": step},
        )
        raise RuntimeError("Failed to log metric")

    result = format_metric(row)
    logger.info(
        "log_metric: success",
        extra={"run_id": run_id, "metric_name": metric_name, "step": step},
    )
    return result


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

    result = [format_metric(row) for row in rows]
    logger.debug(
        "list_metrics",
        extra={"run_id": run_id, "metric_name": metric_name, "count": len(result)},
    )
    return result
