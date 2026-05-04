"""Business logic for sweep operations and sweep job assignment."""

from __future__ import annotations

import logging
from itertools import product

from db.connection import get_connection
from psycopg2.extras import Json  # type: ignore[import-not-found]

from services.constants import SUPPORTED_SWEEP_METHODS, SweepJobStatus, SweepStatus
from services.errors import ConflictError, InvalidStateTransitionError, NotFoundError
from services.models import format_sweep, format_sweep_job

logger = logging.getLogger(__name__)


def _normalize_parameter_space(config: dict) -> dict:
    """Extract the parameter space from a sweep config."""
    parameter_space = config.get("parameters")
    if isinstance(parameter_space, dict):
        return parameter_space

    return {
        key: value
        for key, value in config.items()
        if isinstance(value, dict) and "values" in value
    }


def _generate_grid_jobs(config: dict) -> list[dict]:
    """Generate one job config per grid-search combination."""
    parameter_space = _normalize_parameter_space(config)
    if not parameter_space:
        return [{}]

    parameter_names: list[str] = []
    parameter_values: list[list] = []

    for parameter_name, specification in parameter_space.items():
        if isinstance(specification, dict):
            values = specification.get("values")
        else:
            values = specification

        if not isinstance(values, list) or not values:
            raise InvalidStateTransitionError(
                f"Sweep parameter '{parameter_name}' must define a non-empty values list"
            )

        parameter_names.append(parameter_name)
        parameter_values.append(values)

    jobs: list[dict] = []
    for combination in product(*parameter_values):
        jobs.append(dict(zip(parameter_names, combination, strict=True)))

    return jobs


def _fetch_sweep_row(cur, sweep_id: int) -> tuple | None:
    """Fetch a sweep row by id within an existing cursor."""
    cur.execute(
        "SELECT id, name, config, method, status, project_id, created_at FROM SWEEPS WHERE id = %s",
        (sweep_id,),
    )
    return cur.fetchone()


def _job_rows_for_sweep(cur, sweep_id: int) -> list[tuple]:
    """Fetch all sweep job rows for a sweep."""
    cur.execute(
        """
        SELECT id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
        FROM SWEEP_JOBS
        WHERE sweep_id = %s
        ORDER BY created_at ASC, id ASC
        """,
        (sweep_id,),
    )
    return cur.fetchall()


def _update_sweep_status(cur, sweep_id: int, status: str) -> dict:
    """Update a sweep status and return the resulting sweep row."""
    cur.execute(
        """
        UPDATE SWEEPS
        SET status = %s
        WHERE id = %s
        RETURNING id, name, config, method, status, project_id, created_at
        """,
        (status, sweep_id),
    )
    row = cur.fetchone()
    if row is None:
        raise NotFoundError(f"Sweep {sweep_id} not found")
    return format_sweep(row)


def _maybe_complete_sweep(cur, sweep_id: int) -> None:
    """Mark a sweep completed if all jobs are terminal."""
    cur.execute("SELECT status FROM SWEEPS WHERE id = %s FOR UPDATE", (sweep_id,))
    sweep_row = cur.fetchone()
    if sweep_row is None:
        raise NotFoundError(f"Sweep {sweep_id} not found")

    current_status = sweep_row[0]
    if current_status in SweepStatus.TERMINAL:
        return

    cur.execute(
        """
        SELECT 1
        FROM SWEEP_JOBS
        WHERE sweep_id = %s AND status NOT IN (%s, %s)
        LIMIT 1
        """,
        (sweep_id, SweepJobStatus.COMPLETED, SweepJobStatus.FAILED),
    )
    pending_job = cur.fetchone()
    if pending_job is None:
        _update_sweep_status(cur, sweep_id, SweepStatus.COMPLETED)


def create_sweep(project_id: int, config: dict) -> dict:
    """Create a sweep and generate its jobs.

    Args:
        project_id: Parent project ID.
        config: Sweep payload containing name, method, and config.

    Returns:
        Sweep response dict.

    Raises:
        NotFoundError: If the project does not exist.
        InvalidStateTransitionError: If the sweep method or config is invalid.
    """
    name = config.get("name", "").strip()
    method = config.get("method", "grid").strip().lower()
    sweep_config = config.get("config") or {}

    if method not in SUPPORTED_SWEEP_METHODS:
        raise InvalidStateTransitionError(f"Unsupported sweep method: {method}")

    jobs = _generate_grid_jobs(sweep_config)

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM PROJECTS WHERE id = %s", (project_id,))
            if cur.fetchone() is None:
                raise NotFoundError(f"Project {project_id} does not exist")

            cur.execute(
                """
                INSERT INTO SWEEPS(name, config, method, status, project_id)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, name, config, method, status, project_id, created_at
                """,
                (name, Json(sweep_config), method, SweepStatus.CREATED, project_id),
            )
            sweep_row = cur.fetchone()
            if sweep_row is None:
                raise RuntimeError("Failed to create sweep")

            sweep_id = int(sweep_row[0])
            for job_config in jobs:
                cur.execute(
                    """
                    INSERT INTO SWEEP_JOBS(sweep_id, config, status, assigned_at, run_id, worker_id, created_at)
                    VALUES (%s, %s, %s, NULL, NULL, NULL, NOW())
                    RETURNING id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                    """,
                    (sweep_id, Json(job_config), SweepJobStatus.PENDING),
                )

    result = format_sweep(sweep_row)
    result["jobs_created"] = len(jobs)
    logger.info(
        "create_sweep",
        extra={"sweep_id": result["id"], "project_id": project_id, "method": method, "jobs_created": len(jobs)},
    )
    return result


def get_sweep(sweep_id: int) -> dict | None:
    """Retrieve a sweep and its jobs by id."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            sweep_row = _fetch_sweep_row(cur, sweep_id)
            if sweep_row is None:
                return None

            job_rows = _job_rows_for_sweep(cur, sweep_id)

    result = format_sweep(sweep_row)
    result["jobs"] = [format_sweep_job(row) for row in job_rows]
    return result


def list_sweeps(project_id: int | None = None) -> list[dict]:
    """List sweeps, optionally filtered by project."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            if project_id is None:
                cur.execute(
                    """
                    SELECT id, name, config, method, status, project_id, created_at
                    FROM SWEEPS
                    ORDER BY created_at DESC, id DESC
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT id, name, config, method, status, project_id, created_at
                    FROM SWEEPS
                    WHERE project_id = %s
                    ORDER BY created_at DESC, id DESC
                    """,
                    (project_id,),
                )
            rows = cur.fetchall()

    return [format_sweep(row) for row in rows]


def _change_sweep_state(sweep_id: int, new_status: str, allowed_statuses: set[str]) -> dict:
    """Transition a sweep into a new status if its current state allows it."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, config, method, status, project_id, created_at FROM SWEEPS WHERE id = %s FOR UPDATE",
                (sweep_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError(f"Sweep {sweep_id} not found")

            current_status = row[4]
            if current_status == new_status:
                return format_sweep(row)

            if current_status not in allowed_statuses:
                raise InvalidStateTransitionError(
                    f"Cannot transition sweep from {current_status} to {new_status}"
                )

            return _update_sweep_status(cur, sweep_id, new_status)


def pause_sweep(sweep_id: int) -> dict:
    """Pause a sweep so that it stops assigning new jobs."""
    return _change_sweep_state(sweep_id, SweepStatus.PAUSED, {SweepStatus.CREATED, SweepStatus.RUNNING})


def resume_sweep(sweep_id: int) -> dict:
    """Resume a paused sweep."""
    return _change_sweep_state(sweep_id, SweepStatus.RUNNING, {SweepStatus.CREATED, SweepStatus.PAUSED})


def cancel_sweep(sweep_id: int) -> dict:
    """Cancel a sweep and prevent new job assignment."""
    return _change_sweep_state(
        sweep_id,
        SweepStatus.CANCELED,
        {SweepStatus.CREATED, SweepStatus.RUNNING, SweepStatus.PAUSED},
    )


def get_next_job(sweep_id: int, worker_id: str) -> dict | None:
    """Atomically assign the next pending job for a sweep."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT status FROM SWEEPS WHERE id = %s FOR UPDATE", (sweep_id,))
            sweep_row = cur.fetchone()
            if sweep_row is None:
                return None

            if sweep_row[0] not in {SweepStatus.CREATED, SweepStatus.RUNNING}:
                return None

            cur.execute(
                """
                UPDATE SWEEP_JOBS
                SET status = %s,
                    worker_id = %s,
                    assigned_at = NOW()
                WHERE id = (
                    SELECT id FROM SWEEP_JOBS
                    WHERE sweep_id = %s AND status = %s
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                )
                RETURNING id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                """,
                (SweepJobStatus.ASSIGNED, worker_id, sweep_id, SweepJobStatus.PENDING),
            )
            row = cur.fetchone()

    return format_sweep_job(row) if row else None


def mark_job_running(job_id: int, run_id: int) -> dict:
    """Attach a run to a sweep job and mark it running."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                FROM SWEEP_JOBS
                WHERE id = %s
                FOR UPDATE
                """,
                (job_id,),
            )
            job_row = cur.fetchone()
            if job_row is None:
                raise NotFoundError(f"Job {job_id} not found")

            if job_row[3] == SweepJobStatus.RUNNING and job_row[5] == run_id:
                return format_sweep_job(job_row)

            if job_row[3] not in {SweepJobStatus.ASSIGNED, SweepJobStatus.RUNNING}:
                raise InvalidStateTransitionError(
                    f"Cannot transition job {job_id} from {job_row[3]} to {SweepJobStatus.RUNNING}"
                )

            cur.execute(
                (
                    "SELECT id, status, start_time, end_time, config, name, project_id, sweep_id "
                    "FROM RUNS WHERE id = %s FOR UPDATE"
                ),
                (run_id,),
            )
            run_row = cur.fetchone()
            if run_row is None:
                raise NotFoundError(f"Run {run_id} not found")

            if run_row[7] != job_row[1]:
                raise ConflictError(f"Run {run_id} does not belong to sweep {job_row[1]}")

            if run_row[1] != "RUNNING":
                raise InvalidStateTransitionError(
                    f"Run {run_id} must be RUNNING before a job can be started"
                )

            cur.execute(
                """
                UPDATE SWEEP_JOBS
                SET status = %s,
                    run_id = %s
                WHERE id = %s
                RETURNING id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                """,
                (SweepJobStatus.RUNNING, run_id, job_id),
            )
            updated_row = cur.fetchone()

    if updated_row is None:
        raise RuntimeError("Failed to mark job as running")

    return format_sweep_job(updated_row)


def mark_job_completed(job_id: int) -> dict:
    """Mark a sweep job completed and finalize the sweep if needed."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE SWEEP_JOBS
                SET status = %s
                WHERE id = %s AND status IN (%s, %s)
                RETURNING id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                """,
                (SweepJobStatus.COMPLETED, job_id, SweepJobStatus.ASSIGNED, SweepJobStatus.RUNNING),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    """
                    SELECT id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                    FROM SWEEP_JOBS
                    WHERE id = %s
                    """,
                    (job_id,),
                )
                existing = cur.fetchone()
                if existing is None:
                    raise NotFoundError(f"Job {job_id} not found")
                if existing[3] == SweepJobStatus.COMPLETED:
                    return format_sweep_job(existing)
                raise InvalidStateTransitionError(
                    f"Cannot transition job {job_id} from {existing[3]} to {SweepJobStatus.COMPLETED}"
                )

            _maybe_complete_sweep(cur, row[1])

    return format_sweep_job(row)


def mark_job_failed(job_id: int) -> dict:
    """Mark a sweep job failed and finalize the sweep if needed."""
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE SWEEP_JOBS
                SET status = %s
                WHERE id = %s AND status IN (%s, %s)
                RETURNING id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                """,
                (SweepJobStatus.FAILED, job_id, SweepJobStatus.ASSIGNED, SweepJobStatus.RUNNING),
            )
            row = cur.fetchone()
            if row is None:
                cur.execute(
                    """
                    SELECT id, sweep_id, config, status, assigned_at, run_id, worker_id, created_at
                    FROM SWEEP_JOBS
                    WHERE id = %s
                    """,
                    (job_id,),
                )
                existing = cur.fetchone()
                if existing is None:
                    raise NotFoundError(f"Job {job_id} not found")
                if existing[3] == SweepJobStatus.FAILED:
                    return format_sweep_job(existing)
                raise InvalidStateTransitionError(
                    f"Cannot transition job {job_id} from {existing[3]} to {SweepJobStatus.FAILED}"
                )

            _maybe_complete_sweep(cur, row[1])

    return format_sweep_job(row)
