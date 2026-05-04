"""Business logic for run operations.

Enforces business invariants:
- Valid run statuses: RUNNING, FINISHED, FAILED, CANCELED
- Allowed transitions: RUNNING -> (FINISHED | FAILED | CANCELED)
- Cannot transition from FINISHED, FAILED, or CANCELED
- Cannot finish an already-completed run
"""

from __future__ import annotations

from psycopg2.extras import Json  # type: ignore[import-not-found]

from db.connection import get_connection
from services.models import Run, format_run


def create_run(
    project_id: int, name: str, status: str, config: dict
) -> dict:
    """Create a new run record.

    Args:
        project_id: Parent project ID (must exist).
        name: Run name.
        status: Initial status (typically RUNNING).
        config: Run configuration as dict.

    Returns:
        Run response dict.

    Raises:
        ValueError: If status is invalid.
        Exception: If project doesn't exist or DB error occurs.
    """
    # Validate status
    if status not in Run.ALLOWED_STATUSES:
        raise ValueError(f"Invalid status: {status}")

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Ensure project exists
            cur.execute("SELECT 1 FROM PROJECTS WHERE id = %s", (project_id,))
            if cur.fetchone() is None:
                raise ValueError(f"Project {project_id} does not exist")

            # Create run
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
        raise RuntimeError("Failed to create run")

    return format_run(row)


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

    Args:
        run_id: Run ID to finish.
        final_status: Final status (FINISHED, FAILED, or CANCELED).

    Returns:
        Updated run response dict.

    Raises:
        ValueError: If transition is invalid (e.g., already finished).
        Exception: If run not found or DB error occurs.
    """
    if final_status not in {"FINISHED", "FAILED", "CANCELED"}:
        raise ValueError(f"Invalid final status: {final_status}")

    with get_connection() as conn:
        with conn.cursor() as cur:
            # Fetch current run to check status
            cur.execute(
                "SELECT status FROM RUNS WHERE id = %s FOR UPDATE",
                (run_id,),
            )
            current_row = cur.fetchone()
            if current_row is None:
                raise ValueError(f"Run {run_id} not found")

            current_status = current_row[0]

            # Validate state transition
            if current_status not in Run.ALLOWED_STATUSES:
                raise ValueError(f"Invalid current status: {current_status}")

            if final_status not in Run.VALID_TRANSITIONS.get(current_status, set()):
                raise ValueError(
                    f"Cannot transition run from {current_status} to {final_status}"
                )

            # Update run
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
        raise RuntimeError("Failed to update run")

    return format_run(row)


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

    return row[0] if row else None
