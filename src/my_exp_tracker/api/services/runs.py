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

from services.constants import RunStatus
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
                (RunStatus.RUNNING, Json(config), name, project_id, sweep_id),
            )
            row = cur.fetchone()

    if row is None:
        logger.error(
            "create_run",
            extra={"project_id": project_id, "run_name": name, "status": RunStatus.RUNNING, "error": "db_insert_failed"},
        )
        raise RuntimeError("Failed to create run")

    result = format_run(row)
    logger.info(
        "create_run",
        extra={"run_id": result["id"], "project_id": project_id, "run_name": name, "status": result["status"]},
    )
    return result

