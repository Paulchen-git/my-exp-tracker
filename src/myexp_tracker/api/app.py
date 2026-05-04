"""Minimal experiment tracker API - Refactored for clean architecture.

Architecture:
- db/connection.py: Connection pool and transaction management
- services/: Business logic (projects, runs, metrics, models)
- validation/: Request payload validation
- app.py: Flask routes ONLY (minimal orchestration)

Error handling:
- Validation errors (ValidationError) -> 400
- Domain errors (DomainError) -> HTTP status from exception.http_status
  - NotFoundError -> 404
  - ConflictError -> 409
  - InvalidStateTransitionError -> 400
  - Other DomainError -> 400
"""

from __future__ import annotations

import logging

# Database layer
from db.connection import get_connection
from flask import Flask, jsonify, request
from flask.typing import ResponseReturnValue

# Service layer
from services import metrics as metrics_service
from services import models_service, projects, runs
from services import sweeps as sweeps_service
from services.errors import DomainError

# Validation layer
from validation.metrics import ValidationError, validate_metric_payload, validate_model_payload
from validation.projects import validate_create_project
from validation.runs import validate_create_run, validate_finish_run
from validation.sweeps import (
    validate_create_sweep,
    validate_job_start_request,
    validate_next_job_request,
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)


# ─── Health & Status ─────────────────────────────────────


@app.get("/health")
def health() -> ResponseReturnValue:
    """Basic health endpoint with DB check.

    Returns:
        Health response JSON with status and optional error details.
    """
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                _ = cur.fetchone()
    except Exception as exc:  # pragma: no cover
        logger.error(f"Health check failed: {exc}")
        return jsonify({"status": "error", "error": str(exc)}), 500

    return jsonify({"status": "ok"})


# ─── Project Endpoints ─────────────────────────────────


@app.post("/projects")
def create_project() -> ResponseReturnValue:
    """Create a new project.

    Request JSON:
        name (str): Project name (required, unique).
        description (str): Project description (optional).

    Returns:
        201 Created with project details.
        400 Bad Request if validation fails.
        409 Conflict if project name already exists.
        500 Internal Server Error on DB failure.
    """
    payload = request.get_json(silent=True) or {}

    try:
        name, description = validate_create_project(payload)
        result = projects.create_project(name, description)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception(
            "create_project: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.get("/projects")
def list_projects() -> ResponseReturnValue:
    """List all projects.

    Returns:
        200 OK with list of projects.
        500 Internal Server Error on DB failure.
    """
    try:
        result = projects.list_projects()
        return jsonify(result)
    except Exception:
        logger.exception(
            "list_projects: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.delete("/projects/<int:project_id>")
def delete_project(project_id: int) -> ResponseReturnValue:
    """Delete a project.

    Args:
        project_id: Project ID (path parameter).

    Returns:
        200 OK with deleted confirmation.
        404 Not Found if project doesn't exist.
        409 Conflict if project has associated runs.
        500 Internal Server Error on DB failure.
    """
    try:
        if not projects.delete_project(project_id):
            return jsonify({"error": "Project not found"}), 404
        return jsonify({"id": project_id, "deleted": True})
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception(
            "delete_project: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


# ─── Run Endpoints ─────────────────────────────────────


@app.post("/runs")
def create_run() -> ResponseReturnValue:
    """Create a new run.

    Request JSON:
        project_id (int): Parent project ID (required).
        name (str): Run name (optional, default "unnamed-run").
        status (str): Initial status (optional, default "RUNNING").
        config (dict): Run configuration (optional).

    Returns:
        201 Created with run details.
        400 Bad Request if validation fails or status is invalid.
        404 Not Found if project doesn't exist.
        500 Internal Server Error on DB failure.
    """
    payload = request.get_json(silent=True) or {}

    try:
        name, status, config, project_id, sweep_id = validate_create_run(payload)
        result = runs.create_run(project_id, name, status, config, sweep_id)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception(
            "create_run: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500

# ─── Sweep Endpoints ───────────────────────────────────


@app.post("/sweeps")
def create_sweep() -> ResponseReturnValue:
    """Create a new sweep and its jobs.

    Returns:
        201 Created with sweep details.
        400 Bad Request if validation fails.
        404 Not Found if project does not exist.
    """
    payload = request.get_json(silent=True) or {}

    try:
        project_id, name, method, config = validate_create_sweep(payload)
        result = sweeps_service.create_sweep(
            project_id,
            {"name": name, "method": method, "config": config},
        )
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("create_sweep: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.get("/sweeps")
def list_sweeps() -> ResponseReturnValue:
    """List sweeps, optionally filtered by project.

    Returns:
        200 OK with list of sweeps.
        400 Bad Request if query parameters are invalid.
    """
    try:
        project_id_str = request.args.get("project_id")
        project_id = int(project_id_str) if project_id_str else None
        result = sweeps_service.list_sweeps(project_id)
        return jsonify(result)
    except ValueError:
        return jsonify({"error": "project_id must be an integer"}), 400
    except Exception:
        logger.exception("list_sweeps: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.get("/sweeps/<int:sweep_id>")
def get_sweep(sweep_id: int) -> ResponseReturnValue:
    """Get a specific sweep and its jobs.

    Returns:
        200 OK with sweep details.
        404 Not Found if sweep does not exist.
    """
    try:
        result = sweeps_service.get_sweep(sweep_id)
        if result is None:
            return jsonify({"error": "Sweep not found"}), 404
        return jsonify(result)
    except Exception:
        logger.exception("get_sweep: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.post("/sweeps/<int:sweep_id>/pause")
def pause_sweep(sweep_id: int) -> ResponseReturnValue:
    """Pause a sweep.

    Returns:
        200 OK with updated sweep.
    """
    try:
        result = sweeps_service.pause_sweep(sweep_id)
        return jsonify(result)
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("pause_sweep: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.post("/sweeps/<int:sweep_id>/resume")
def resume_sweep(sweep_id: int) -> ResponseReturnValue:
    """Resume a paused sweep.

    Returns:
        200 OK with updated sweep.
    """
    try:
        result = sweeps_service.resume_sweep(sweep_id)
        return jsonify(result)
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("resume_sweep: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.post("/sweeps/<int:sweep_id>/cancel")
def cancel_sweep(sweep_id: int) -> ResponseReturnValue:
    """Cancel a sweep.

    Returns:
        200 OK with updated sweep.
    """
    try:
        result = sweeps_service.cancel_sweep(sweep_id)
        return jsonify(result)
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("cancel_sweep: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.post("/sweeps/<int:sweep_id>/next-job")
def next_sweep_job(sweep_id: int) -> ResponseReturnValue:
    """Assign the next pending job for a sweep to a worker.

    Returns:
        200 OK with a job payload, or null when no job is available.
    """
    payload = request.get_json(silent=True) or {}

    try:
        worker_id = validate_next_job_request(payload)
        result = sweeps_service.get_next_job(sweep_id, worker_id)
        return jsonify(result)
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("next_sweep_job: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.post("/jobs/<int:job_id>/start")
def start_sweep_job(job_id: int) -> ResponseReturnValue:
    """Attach a run to a sweep job and mark it running.

    Returns:
        200 OK with updated job.
    """
    payload = request.get_json(silent=True) or {}

    try:
        run_id = validate_job_start_request(payload)
        result = sweeps_service.mark_job_running(job_id, run_id)
        return jsonify(result)
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("start_sweep_job: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.post("/jobs/<int:job_id>/complete")
def complete_sweep_job(job_id: int) -> ResponseReturnValue:
    """Mark a sweep job completed.

    Returns:
        200 OK with updated job.
    """
    try:
        result = sweeps_service.mark_job_completed(job_id)
        return jsonify(result)
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("complete_sweep_job: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.post("/jobs/<int:job_id>/fail")
def fail_sweep_job(job_id: int) -> ResponseReturnValue:
    """Mark a sweep job failed.

    Returns:
        200 OK with updated job.
    """
    try:
        result = sweeps_service.mark_job_failed(job_id)
        return jsonify(result)
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception("fail_sweep_job: unexpected error")
        return jsonify({"error": "Internal server error"}), 500


@app.get("/runs")
def list_runs() -> ResponseReturnValue:
    """List runs, optionally filtered by project.

    Query parameters:
        project_id (int): Optional project ID to filter by.

    Returns:
        200 OK with list of runs.
        400 Bad Request if query parameters are invalid.
        500 Internal Server Error on DB failure.
    """
    try:
        project_id_str = request.args.get("project_id")
        project_id = int(project_id_str) if project_id_str else None
        result = runs.list_runs(project_id)
        return jsonify(result)
    except ValueError:
        return jsonify({"error": "project_id must be an integer"}), 400
    except Exception:
        logger.exception(
            "list_runs: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.get("/runs/<int:run_id>")
def get_run(run_id: int) -> ResponseReturnValue:
    """Get a specific run.

    Args:
        run_id: Run ID (path parameter).

    Returns:
        200 OK with run details.
        404 Not Found if run doesn't exist.
        500 Internal Server Error on DB failure.
    """
    try:
        result = runs.get_run(run_id)
        if result is None:
            return jsonify({"error": "Run not found"}), 404
        return jsonify(result)
    except Exception:
        logger.exception(
            "get_run: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.patch("/runs/<int:run_id>/finish")
def finish_run(run_id: int) -> ResponseReturnValue:
    """Finish a run and set its final status.

    Enforces business invariant: Can only transition RUNNING to FINISHED/FAILED/CANCELED.

    Request JSON:
        status (str): Final status (FINISHED, FAILED, or CANCELED).

    Returns:
        200 OK with updated run.
        400 Bad Request if validation fails or transition is invalid.
        404 Not Found if run doesn't exist.
        500 Internal Server Error on DB failure.
    """
    payload = request.get_json(silent=True) or {}

    try:
        final_status = validate_finish_run(payload)
        result = runs.finish_run(run_id, final_status)
        return jsonify(result)
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception(
            "finish_run: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


# ─── Metric Endpoints ─────────────────────────────────


@app.post("/metrics")
def log_metric() -> ResponseReturnValue:
    """Log a metric value for a run.

    Request JSON:
        run_id (int): Run ID (required).
        metric_name (str): Metric name (required).
        step (int): Training step (optional, default 0).
        value (float): Metric value (required).

    Returns:
        201 Created with metric details.
        400 Bad Request if validation fails or constraint violated.
        404 Not Found if run doesn't exist.
        500 Internal Server Error on DB failure.
    """
    payload = request.get_json(silent=True) or {}

    try:
        run_id, metric_name, step, value = validate_metric_payload(payload)
        result = metrics_service.log_metric(run_id, metric_name, step, value)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception(
            "log_metric: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.get("/metrics/<int:run_id>")
def get_metrics(run_id: int) -> ResponseReturnValue:
    """List metrics for a run.

    Args:
        run_id: Run ID (path parameter).

    Query parameters:
        metric_name (str): Optional metric name filter.

    Returns:
        200 OK with list of metrics.
        500 Internal Server Error on DB failure.
    """
    try:
        metric_name = request.args.get("metric_name")
        result = metrics_service.list_metrics(run_id, metric_name)
        return jsonify(result)
    except Exception:
        logger.exception(
            "get_metrics: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


# ─── Model Endpoints ─────────────────────────────────


@app.post("/models")
def save_model() -> ResponseReturnValue:
    """Save a model artifact for a run.

    Request JSON:
        run_id (int): Run ID (required).
        model_type (str): Model type/framework (optional, default "unknown").
        artifact (str): Base64-encoded model bytes (required).

    Returns:
        201 Created with model details.
        400 Bad Request if validation fails.
        404 Not Found if run doesn't exist.
        500 Internal Server Error on DB failure.
    """
    payload = request.get_json(silent=True) or {}

    try:
        run_id, model_type, artifact = validate_model_payload(payload)
        result = models_service.save_model(run_id, model_type, artifact)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception(
            "save_model: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.get("/models/<int:run_id>")
def get_model(run_id: int) -> ResponseReturnValue:
    """Get a model artifact for a specific run.

    Args:
        run_id: Run ID (path parameter).

    Returns:
        200 OK with model details.
        404 Not Found if model doesn't exist.
        500 Internal Server Error on DB failure.
    """
    try:
        result = models_service.get_model(run_id)
        if result is None:
            return jsonify({"error": "Model not found"}), 404
        return jsonify(result)
    except Exception:
        logger.exception(
            "get_model: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.get("/models/latest")
def get_latest_model() -> ResponseReturnValue:
    """Get the latest saved model across all runs.

    Returns:
        200 OK with model details.
        404 Not Found if no models exist.
        500 Internal Server Error on DB failure.
    """
    try:
        result = models_service.get_latest_model()
        if result is None:
            return jsonify({"error": "Model not found"}), 404
        return jsonify(result)
    except Exception:
        logger.exception(
            "get_latest_model: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8500)
