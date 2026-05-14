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
import os

# Database layer
from db.connection import get_connection, get_cursor
from flask import Flask, jsonify, request
from flask.typing import ResponseReturnValue

# Services layer
from services.errors import DomainError
from services import projects, runs, metrics

# Validation layer
from validation.projects import ValidationError, validate_create_project
from validation.runs import validate_create_run
from validation.metrics import validate_metric_payload
from validation.auth import AuthenticationError, extract_token

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Get API token from environment
API_TOKEN = os.getenv("API_TOKEN")
if not API_TOKEN:
    raise ValueError("API_TOKEN environment variable is not set")


# ─── Authentication Middleware ──────────────────────────


@app.before_request
def authenticate_request() -> ResponseReturnValue | None:
    """Validate API token for all endpoints except /health.

    Returns:
        401 Unauthorized if token is missing or invalid.
        None if authentication succeeds.
    """
    # Allow health check without authentication
    if request.path == "/health":
        return None

    try:
        token = extract_token(request.headers.get("Authorization"))
        if token != API_TOKEN:
            return jsonify({"error": "Invalid API token"}), 401
    except AuthenticationError as e:
        return jsonify({"error": str(e)}), 401

    return None


# ─── Health & Status ─────────────────────────────────────


@app.get("/health")
def health() -> ResponseReturnValue:
    """Basic health endpoint with DB check.

    Returns:
        Health response JSON with status and optional error details.
    """
    try:
        with get_connection() as conn:
            with get_cursor(conn) as cur:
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

@app.get("/projects/<int:project_id>")
def get_project(project_id: int) -> ResponseReturnValue:
    """Get project details by ID.

    Args:
        project_id: Project ID (path parameter).

    Returns:
        200 OK with project details.
        404 Not Found if project doesn't exist.
        500 Internal Server Error on DB failure.
    """
    try:
        result = projects.get_project(project_id)
        if result is None:
            return jsonify({"error": "Project not found"}), 404
        return jsonify(result)
    except Exception:
        logger.exception(
            "get_project: unexpected error"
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


# ─── Runs Endpoints ─────────────────────────────────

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
        project_id, name, config, sweep_id = validate_create_run(payload)
        result = runs.create_run(project_id, name, config, sweep_id)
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


@app.get("/runs")
def list_runs() -> ResponseReturnValue:
    """List runs, optionally filtered by project and status.

    Query Parameters:
        project_id (int, optional): Filter runs by project ID.
        status (str, optional): Filter runs by status.
        verb (str, optional): Response format ("light" or "full"). Defaults to "light".

    Returns:
        200 OK with list of runs.
        500 Internal Server Error on DB failure.
    """
    project_id = request.args.get("project_id", type=int)
    status = request.args.get("status", type=str)
    verb = request.args.get("verb", "light")

    try:
        result = runs.list_runs(project_id, status, verb)
        return jsonify(result)
    except Exception:
        logger.exception(
            "list_runs: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.delete("/runs/<int:run_id>")
def delete_run(run_id: int) -> ResponseReturnValue:
    """Delete a run.

    Args:
        run_id: Run ID (path parameter).

    Returns:
        200 OK with deleted confirmation.
        404 Not Found if run doesn't exist.
        500 Internal Server Error on DB failure.
    """
    try:
        if not runs.delete_run(run_id):
            return jsonify({"error": "Run not found"}), 404
        return jsonify({"id": run_id, "deleted": True})
    except Exception:
        logger.exception(
            "delete_run: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


@app.get("/runs/<int:run_id>")
def get_run(run_id: int) -> ResponseReturnValue:
    """Get run details by ID.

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


@app.put("/runs/<int:run_id>/status")
def update_run_status(run_id: int) -> ResponseReturnValue:
    """Update the status of a run.

    Args:
        run_id: Run ID (path parameter).

    Returns:
        200 OK with updated run details.
        400 Bad Request if status is invalid.
        404 Not Found if run doesn't exist.
        500 Internal Server Error on DB failure.
    """
    payload = request.get_json(silent=True) or {}
    new_status = payload.get("status")

    if not new_status:
        return jsonify({"error": "Status is required"}), 400

    try:
        result = runs.update_run_status(run_id, new_status)
        return jsonify(result)
    except DomainError as e:
        return jsonify({"error": e.message}), e.http_status
    except Exception:
        logger.exception(
            "update_run_status: unexpected error"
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
        result = metrics.log_metric(run_id, metric_name, step, value)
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
        result = metrics.list_metrics(run_id, metric_name)
        return jsonify(result)
    except Exception:
        logger.exception(
            "get_metrics: unexpected error"
        )
        return jsonify({"error": "Internal server error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8500)