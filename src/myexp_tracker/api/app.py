"""Minimal experiment tracker API - Refactored for clean architecture.

Architecture:
- db/connection.py: Connection pool and transaction management
- services/: Business logic (projects, runs, metrics, models)
- validation/: Request payload validation
- app.py: Flask routes ONLY (minimal orchestration)
"""

from __future__ import annotations

import logging

from flask import Flask, jsonify, request
from flask.typing import ResponseReturnValue

# Database layer
from db.connection import get_connection

# Service layer
from services import metrics as metrics_service
from services import models_service, projects, runs
from services.models import format_timestamp

# Validation layer
from validation.metrics import ValidationError, validate_metric_payload, validate_model_payload
from validation.projects import validate_create_project
from validation.runs import validate_create_run, validate_finish_run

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
        201 Created with project details, or 400/500 on error.
    """
    payload = request.get_json(silent=True) or {}

    try:
        name, description = validate_create_project(payload)
        result = projects.create_project(name, description)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        logger.error(f"Failed to create project: {e}")
        return jsonify({"error": str(e)}), 500


@app.get("/projects")
def list_projects() -> ResponseReturnValue:
    """List all projects.

    Returns:
        200 OK with list of projects.
    """
    try:
        result = projects.list_projects()
        return jsonify(result)
    except Exception as e:
        logger.error(f"Failed to list projects: {e}")
        return jsonify({"error": str(e)}), 500


@app.delete("/projects/<int:project_id>")
def delete_project(project_id: int) -> ResponseReturnValue:
    """Delete a project.

    Args:
        project_id: Project ID (path parameter).

    Returns:
        200 OK with deleted status, 404 if not found, or 500 on error.
    """
    try:
        if not projects.delete_project(project_id):
            return jsonify({"error": "Project not found"}), 404
        return jsonify({"id": project_id, "deleted": True})
    except Exception as e:
        logger.error(f"Failed to delete project {project_id}: {e}")
        return jsonify({"error": str(e)}), 500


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
        201 Created with run details, or 400/500 on error.
    """
    payload = request.get_json(silent=True) or {}

    try:
        name, status, config, project_id = validate_create_run(payload)
        result = runs.create_run(project_id, name, status, config)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        logger.error(f"Failed to create run: {e}")
        return jsonify({"error": str(e)}), 500


@app.get("/runs")
def list_runs() -> ResponseReturnValue:
    """List runs, optionally filtered by project.

    Query parameters:
        project_id (int): Optional project ID to filter by.

    Returns:
        200 OK with list of runs.
    """
    try:
        project_id_str = request.args.get("project_id")
        project_id = int(project_id_str) if project_id_str else None
        result = runs.list_runs(project_id)
        return jsonify(result)
    except ValueError:
        return jsonify({"error": "project_id must be an integer"}), 400
    except Exception as e:
        logger.error(f"Failed to list runs: {e}")
        return jsonify({"error": str(e)}), 500


@app.get("/runs/<int:run_id>")
def get_run(run_id: int) -> ResponseReturnValue:
    """Get a specific run.

    Args:
        run_id: Run ID (path parameter).

    Returns:
        200 OK with run details, or 404 if not found.
    """
    try:
        result = runs.get_run(run_id)
        if result is None:
            return jsonify({"error": "Run not found"}), 404
        return jsonify(result)
    except Exception as e:
        logger.error(f"Failed to get run {run_id}: {e}")
        return jsonify({"error": str(e)}), 500


@app.patch("/runs/<int:run_id>/finish")
def finish_run(run_id: int) -> ResponseReturnValue:
    """Finish a run and set its final status.

    Enforces business invariant: Can only finish a RUNNING run.

    Request JSON:
        status (str): Final status (FINISHED, FAILED, or CANCELED).

    Returns:
        200 OK with updated run, 400 on invalid transition, 404 if not found, 500 on error.
    """
    payload = request.get_json(silent=True) or {}

    try:
        final_status = validate_finish_run(payload)
        result = runs.finish_run(run_id, final_status)
        return jsonify(result)
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except ValueError as e:
        # Business logic error (invalid transition, not found, etc.)
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        logger.error(f"Failed to finish run {run_id}: {e}")
        return jsonify({"error": str(e)}), 500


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
        201 Created with metric details, or 400/500 on error.
    """
    payload = request.get_json(silent=True) or {}

    try:
        run_id, metric_name, step, value = validate_metric_payload(payload)
        result = metrics_service.log_metric(run_id, metric_name, step, value)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        logger.error(f"Failed to log metric for run {payload.get('run_id')}: {e}")
        return jsonify({"error": str(e)}), 500


@app.get("/metrics/<int:run_id>")
def get_metrics(run_id: int) -> ResponseReturnValue:
    """List metrics for a run.

    Args:
        run_id: Run ID (path parameter).

    Query parameters:
        metric_name (str): Optional metric name filter.

    Returns:
        200 OK with list of metrics.
    """
    try:
        metric_name = request.args.get("metric_name")
        result = metrics_service.list_metrics(run_id, metric_name)
        return jsonify(result)
    except Exception as e:
        logger.error(f"Failed to get metrics for run {run_id}: {e}")
        return jsonify({"error": str(e)}), 500


# ─── Model Endpoints ─────────────────────────────────


@app.post("/models")
def save_model() -> ResponseReturnValue:
    """Save a model artifact for a run.

    Request JSON:
        run_id (int): Run ID (required).
        model_type (str): Model type/framework (optional, default "unknown").
        artifact (str): Base64-encoded model bytes (required).

    Returns:
        201 Created with model details, or 400/500 on error.
    """
    payload = request.get_json(silent=True) or {}

    try:
        run_id, model_type, artifact = validate_model_payload(payload)
        result = models_service.save_model(run_id, model_type, artifact)
        return jsonify(result), 201
    except ValidationError as e:
        return jsonify({"error": str(e)}), 400
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        logger.error(f"Failed to save model for run {payload.get('run_id')}: {e}")
        return jsonify({"error": str(e)}), 500


@app.get("/models/<int:run_id>")
def get_model(run_id: int) -> ResponseReturnValue:
    """Get a model artifact for a specific run.

    Args:
        run_id: Run ID (path parameter).

    Returns:
        200 OK with model details, or 404 if not found.
    """
    try:
        result = models_service.get_model(run_id)
        if result is None:
            return jsonify({"error": "Model not found"}), 404
        return jsonify(result)
    except Exception as e:
        logger.error(f"Failed to get model for run {run_id}: {e}")
        return jsonify({"error": str(e)}), 500


@app.get("/models/latest")
def get_latest_model() -> ResponseReturnValue:
    """Get the latest saved model across all runs.

    Returns:
        200 OK with model details, or 404 if no model exists.
    """
    try:
        result = models_service.get_latest_model()
        if result is None:
            return jsonify({"error": "Model not found"}), 404
        return jsonify(result)
    except Exception as e:
        logger.error(f"Failed to get latest model: {e}")
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8500)
