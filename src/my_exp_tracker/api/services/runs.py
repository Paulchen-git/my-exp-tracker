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

from db.connection import get_connection
from psycopg2.extras import Json  # type: ignore[import-not-found]

from services.constants import RunStatus, RUN_STATUS_TRANSITIONS
from services.errors import InvalidStateTransitionError, NotFoundError
from services.services import format_run

logger = logging.getLogger(__name__)


def create_run(
    project_id: int, name: str, config: dict, sweep_id: int | None = None
) -> dict:
    """Create a new run record.

    Enforces:
    - Project must exist
    - Creates run in a single, atomic transaction

    Args:
        project_id: Parent project ID (must exist).
        name: Run name.
        config: Run configuration as dict.
        sweep_id: Optional sweep identifier.

    Returns:
        Run response dict.

    Raises:
        InvalidStateTransitionError: If status is invalid.
        NotFoundError: If project doesn't exist.
    """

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

            if sweep_id is not None:
                cur.execute(
                    "SELECT 1 FROM SWEEPS WHERE id = %s AND project_id = %s",
                    (sweep_id, project_id),
                )
                if cur.fetchone() is None:
                    raise NotFoundError(
                        f"Sweep {sweep_id} does not exist for project {project_id}"
                    )

            # Create run within same transaction
            cur.execute(
                """
                INSERT INTO RUNS(status, start_time, end_time, config, name, project_id, sweep_id)
                VALUES (%s, NOW(), NULL, %s, %s, %s, %s)
                RETURNING id, status, start_time, end_time, config, name, project_id, sweep_id
                """,
                (RunStatus.PENDING, Json(config), name, project_id, sweep_id),
            )
            row = cur.fetchone()

    if row is None:
        logger.error(
            "create_run",
            extra={"project_id": project_id, "run_name": name, "status": RunStatus.PENDING, "error": "db_insert_failed"},
        )
        raise RuntimeError("Failed to create run")

    result = format_run(row, verb="full")
    logger.info(
        "create_run",
        extra={"run_id": result["id"], "project_id": project_id, "run_name": name, "status": result["status"]},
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

    return format_run(row, verb="full") if row else None


def list_runs(project_id: int | None = None, status: str | None = None, verb: str = "light") -> list[dict]:
    """List runs, optionally filtered by project and status.

    Args:
        project_id: Optional project ID to filter by.
        status: Optional status to filter by.
        verb: Response format ("light" or "full"). Defaults to "light".

    Returns:
        List of run response dicts.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            if project_id is not None:
                if status is not None:
                    cur.execute(
                        """
                        SELECT id, status, start_time, end_time, config, name, project_id, sweep_id
                        FROM RUNS WHERE project_id = %s AND status = %s ORDER BY start_time DESC
                        """,
                        (project_id, status),
                    )
                else:
                    cur.execute(
                        """
                        SELECT id, status, start_time, end_time, config, name, project_id, sweep_id
                        FROM RUNS WHERE project_id = %s ORDER BY start_time DESC
                    """,
                    (project_id,),
                )
            else:
                if status is not None:
                    cur.execute(
                        """
                        SELECT id, status, start_time, end_time, config, name, project_id, sweep_id
                        FROM RUNS WHERE status = %s ORDER BY start_time DESC
                        """,
                        (status,),
                    )
                else:
                    cur.execute(
                        """
                        SELECT id, status, start_time, end_time, config, name, project_id, sweep_id
                        FROM RUNS ORDER BY start_time DESC
                        """
                    )
            rows = cur.fetchall()

    return [format_run(row, verb=verb) for row in rows]


def delete_run(run_id: int) -> bool:
    """Delete a run by id.
    Should only be used for runs in non-active states (e.g. PENDING, FINISHED, FAILED, CANCELED).

    Args:
        run_id: Run ID to delete.

    Returns:
        True if run was successfully deleted, False if not found.

    Raises:
        NotFoundError: If run doesn't exist.
        InvalidStateTransitionError: If run is in an active state (e.g. RUNNING).
    """
    with get_connection() as conn:
        with conn.cursor() as cur:


            # Check if run exists and get status
            cur.execute("SELECT status FROM RUNS WHERE id = %s", (run_id,))
            row = cur.fetchone()
            if row is None:
                logger.warning(
                    "delete_run: run not found",
                    extra={"run_id": run_id},
                )
                raise NotFoundError(f"Run {run_id} does not exist")
            else:
                status = row[0]
                if status == RunStatus.RUNNING:
                    logger.warning(
                        "delete_run: cannot delete active run",
                        extra={"run_id": run_id, "status": status},
                    )
                    raise InvalidStateTransitionError(f"Cannot delete active run {run_id} with status {status}")
            cur.execute("DELETE FROM RUNS WHERE id = %s", (run_id,))
            
    logger.info(
        "delete_run",
        extra={"run_id": run_id},
    )
    return True

def update_run_status(run_id: int, new_status: str) -> dict:
    """Update the status of a run, enforcing valid transitions.

    Args:
        run_id: Run ID to update.
        new_status: New status to transition to.
    Returns:
        Updated run response dict.
    Raises:
        NotFoundError: If run doesn't exist.
        InvalidStateTransitionError: If transition is not allowed.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            # Check if run exists and get current status
            cur.execute("SELECT status FROM RUNS WHERE id = %s", (run_id,))
            row = cur.fetchone()
            if row is None:
                logger.warning(
                    "update_run_status: run not found",
                    extra={"run_id": run_id},
                )
                raise NotFoundError(f"Run {run_id} does not exist")
            else:
                current_status = row[0]
                if new_status not in RUN_STATUS_TRANSITIONS.get(current_status, set()):
                    logger.warning(
                        "update_run_status: invalid status transition",
                        extra={"run_id": run_id, "current_status": current_status, "new_status": new_status},
                    )
                    raise InvalidStateTransitionError(f"Cannot transition run {run_id} from {current_status} to {new_status}")
            # Perform update
            cur.execute(
                """
                UPDATE RUNS SET status = %s, end_time = CASE WHEN %s IN ('FINISHED', 'FAILED', 'CANCELED') THEN NOW() ELSE NULL END
                WHERE id = %s RETURNING id, status, start_time, end_time, config, name, project_id, sweep_id
                """,
                (new_status, new_status, run_id),
            )
            updated_row = cur.fetchone()

    if updated_row is None:
        logger.error(
            "update_run_status: failed to update run",
            extra={"run_id": run_id, "new_status": new_status},
        )
        raise RuntimeError(f"Failed to update run {run_id} to status {new_status}")

    result = format_run(updated_row)
    logger.info(
        "update_run_status",
        extra={"run_id": run_id, "new_status": new_status},
    )
    return result
