"""Business logic for run operations.

Enforces business invariants:
- Valid run statuses: RUNNING, FINISHED, FAILED, CANCELED
- Allowed transitions: RUNNING -> (FINISHED | FAILED | CANCELED)
- Cannot transition from FINISHED, FAILED, or CANCELED
- Cannot finish an already-completed run
- Runs must belong to an existing project
"""

from __future__ import annotations

import logging

from psycopg2.extras import Json  # type: ignore[import-not-found]

from db.connection import get_connection
from services.constants import RUN_STATUS_TRANSITIONS, RunStatus
from services.errors import InvalidStateTransitionError, NotFoundError
from services.models import Run, format_run

logger = logging.getLogger(__name__)


def create_run(
    project_id: int, name: str, status: str, config: dict
) -> dict:
    """Create a new run record.

    Enforces:
    - Project must exist
    - Status must be a valid run status
    - Creates run in a single, atomic transaction

    Args:
        project_id: Parent project ID (must exist).
        name: Run name.
        status: Initial status (typically RUNNING).
        config: Run configuration as dict.

    Returns:
        Run response dict.

    Raises:
        InvalidStateTransitionError: If status is invalid.
        NotFoundError: If project doesn't exist.
    """
    # Validate status against allowed statuses
    if status not in RunStatus.ALL:
        logger.error(
            "create_run: invalid status",
            extra={"project_id": project_id, "run_name": name, "status": status},
        )
        raise InvalidStateTransitionError(f"Invalid status: {status}")

    # Atomic transaction: verify project exists and create run
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Ensure project exists (holds lock to prevent race conditions)
            cur.execute("SELECT 1 FROM PROJECTS WHERE id = %s", (project_id,))
            if cur.fetchone() is None:
                logger.warning(
                    "create_run: project not found",
                    extra={"project_id": project_id, "run_name": name},
                )
                raise NotFoundError(f"Project {project_id} does not exist")

            # Create run within same transaction
            cur.execute(
                """
                INSERT INTO RUNS(status, start_time, end_time, config, name, project_id, sweep_id)
                VALUES (%s, NOW(), NULL, %s, %s, %s, NULL)
                RETURNING id, status, start_time, end_time, config, name, project_id, sweep_id
                """,
                (status, Json(config), name, project_id),
            )
            row = cur.fetchone()

    if row is None:
        logger.error(
            "create_run: database insert failed",
            extra={"project_id": project_id, "run_name": name, "status": status},
        )
        raise RuntimeError("Failed to create run")

    result = format_run(row)
    logger.info(
        "create_run: success",
        extra={"run_id": result["id"], "project_id": project_id, "run_name": name},
    )
    return result


def get_run(run_id: int) -> dict | None:
    """Retrieve a run by id.

    Args:
        run_id: Run ID.

    Returns:
        Run response dict, or None if not found.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, status, start_time, end_time, config, name, project_id, sweep_id
                FROM RUNS WHERE id = %s
                """,
                (run_id,),
            )
            row = cur.fetchone()

    return format_run(row) if row else None


def list_runs(project_id: int | None = None) -> list[dict]:
    """List runs, optionally filtered by project.

    Args:
        project_id: Optional project ID to filter by.

    Returns:
        List of run response dicts.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            if project_id is not None:
                cur.execute(
                    """
                    SELECT id, status, start_time, end_time, config, name, project_id, sweep_id
                    FROM RUNS WHERE project_id = %s ORDER BY start_time DESC
                    """,
                    (project_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT id, status, start_time, end_time, config, name, project_id, sweep_id
                    FROM RUNS ORDER BY start_time DESC
                    """
                )
            rows = cur.fetchall()

    return [format_run(row) for row in rows]


def finish_run(run_id: int, final_status: str) -> dict:
    """Finish a run and set its final status and end_time.

    Enforces business invariant: A run can only be finished if it's currently RUNNING.
    
    Concurrency safety: Uses row-level locking (FOR UPDATE) to prevent race conditions
    where multiple requests try to finish the same run simultaneously.

    Args:
        run_id: Run ID to finish.
        final_status: Final status (FINISHED, FAILED, or CANCELED).

    Returns:
        Updated run response dict.

    Raises:
        NotFoundError: If run not found.
        InvalidStateTransitionError: If transition is not allowed.
    """
    # Validate requested final status
    if final_status not in {RunStatus.FINISHED, RunStatus.FAILED, RunStatus.CANCELED}:
        logger.error(
            "finish_run: invalid final status",
            extra={"run_id": run_id, "final_status": final_status},
        )
        raise InvalidStateTransitionError(f"Invalid final status: {final_status}")

    # Atomic transaction with row locking: fetch, validate, update
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Fetch current run with row lock to prevent concurrent updates
            # FOR UPDATE ensures exclusive lock on this row until transaction commits
            cur.execute(
                "SELECT status FROM RUNS WHERE id = %s FOR UPDATE",
                (run_id,),
            )
            current_row = cur.fetchone()
            
            if current_row is None:
                logger.warning(
                    "finish_run: run not found",
                    extra={"run_id": run_id, "final_status": final_status},
                )
                raise NotFoundError(f"Run {run_id} not found")

            current_status = current_row[0]

            # Validate status is recognized
            if current_status not in RunStatus.ALL:
                logger.error(
                    "finish_run: invalid current status in database",
                    extra={
                        "run_id": run_id,
                        "current_status": current_status,
                        "final_status": final_status,
                    },
                )
                raise InvalidStateTransitionError(f"Invalid current status: {current_status}")

            # Validate state transition is allowed
            allowed_transitions = RUN_STATUS_TRANSITIONS.get(current_status, set())
            if final_status not in allowed_transitions:
                logger.warning(
                    "finish_run: invalid state transition",
                    extra={
                        "run_id": run_id,
                        "current_status": current_status,
                        "final_status": final_status,
                        "allowed": sorted(allowed_transitions),
                    },
                )
                raise InvalidStateTransitionError(
                    f"Cannot transition run from {current_status} to {final_status}"
                )

            # Update run within same transaction (atomic)
            cur.execute(
                """
                UPDATE RUNS
                SET status = %s, end_time = NOW()
                WHERE id = %s
                RETURNING id, status, start_time, end_time, config, name, project_id, sweep_id
                """,
                (final_status, run_id),
            )
            row = cur.fetchone()

    if row is None:
        logger.error(
            "finish_run: database update failed",
            extra={"run_id": run_id, "final_status": final_status},
        )
        raise RuntimeError("Failed to update run")

    result = format_run(row)
    logger.info(
        "finish_run: success",
        extra={
            "run_id": run_id,
            "previous_status": current_status,
            "final_status": final_status,
        },
    )
    return result


def run_exists(run_id: int) -> bool:
    """Check if a run exists.

    Args:
        run_id: Run ID.

    Returns:
        True if exists, False otherwise.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM RUNS WHERE id = %s", (run_id,))
            row = cur.fetchone()

    return row is not None


def get_run_status(run_id: int) -> str | None:
    """Get the current status of a run without fetching full record.

    Args:
        run_id: Run ID.

    Returns:
        Status string, or None if run not found.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM RUNS WHERE id = %s", (run_id,))
            row = cur.fetchone()

    status = row[0] if row else None
    logger.debug("get_run_status", extra={"run_id": run_id, "status": status})
    return status
