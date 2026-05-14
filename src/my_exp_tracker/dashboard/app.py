"""Dashboard for experiment tracking - communicates with API."""

import logging
import os
from typing import Any

import requests
from flask import Flask, Response, jsonify, render_template, request
from flask.typing import ResponseReturnValue

from api_client import APIClient

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Initialize API client with authentication token
api_token = os.environ.get("API_TOKEN")
api_client = APIClient(api_token=api_token)



# ─── Project Endpoints ─────────────────────────────────


@app.route("/api/projects", methods=["GET"])
def list_projects() -> ResponseReturnValue:
    """Get all projects from the API."""
    try:
        projects = api_client.list_projects()
        return jsonify(projects)
    except requests.HTTPError as exc:
        logger.error(f"list_projects: HTTP error {exc}")
        return jsonify({"error": f"HTTP error {exc.response.status_code}"}), exc.response.status_code
    except Exception as exc:
        logger.error(f"list_projects: {exc}")
        return jsonify({"error": str(exc)}), 500


@app.route("/api/projects", methods=["POST"])
def create_project() -> ResponseReturnValue:
    """Create a new project via the API."""
    payload = request.get_json(silent=True) or {}
    name = payload.get("name")
    description = payload.get("description", "")

    if not name:
        return jsonify({"error": "Project name is required"}), 400

    try:
        result = api_client.create_project(name, description)
        return jsonify(result), 201
    except requests.HTTPError as exc:
        logger.error(f"create_project: HTTP error {exc}")
        return jsonify({"error": f"HTTP error {exc.response.status_code}"}), exc.response.status_code
    except Exception as exc:
        logger.error(f"create_project: {exc}")
        return jsonify({"error": str(exc)}), 500


@app.route("/api/projects/<int:project_id>", methods=["DELETE"])
def delete_project(project_id: int) -> ResponseReturnValue:
    """Delete a project via the API."""
    try:
        result = api_client.delete_project(project_id)
        return jsonify(result)
    except requests.HTTPError as exc:
        logger.error(f"delete_project: HTTP error {exc}")
        return jsonify({"error": f"HTTP error {exc.response.status_code}"}), exc.response.status_code
    except Exception as exc:
        logger.error(f"delete_project: {exc}")
        return jsonify({"error": str(exc)}), 500


# ─── HTML & State Endpoints ────────────────────────────




@app.route("/")
def index() -> str:
    """Serve the dashboard HTML."""
    return render_template("index.html")


# ─── Runs Endpoints ────────────────────────────────────


@app.route("/api/runs")
def list_runs() -> ResponseReturnValue:
    """Get all runs from the API with metric counts."""
    try:
        verb = request.args.get("verb", "full")
        runs = api_client.list_runs(verb=verb)
        
        # Fetch metric count for each run
        for run in runs:
            try:
                metrics_list = api_client.get_metrics(run["id"])
                if not isinstance(metrics_list, list):
                    metrics_list = []
                run["metric_count"] = len(metrics_list)
                
                # Calculate max step
                max_step = 0
                for metric in metrics_list:
                    step = metric.get("step", 0)
                    if step > max_step:
                        max_step = step
                run["max_step"] = max_step
            except Exception:
                # If we can't get metrics, just set defaults
                run["metric_count"] = 0
                run["max_step"] = 0
        
        return jsonify(runs)
    except requests.HTTPError as exc:
        logger.error(f"list_runs: HTTP error {exc}")
        return jsonify({"error": f"HTTP error {exc.response.status_code}"}), exc.response.status_code
    except Exception as exc:
        logger.error(f"list_runs: {exc}")
        return jsonify({"error": str(exc)}), 500


@app.route("/api/runs/<int:run_id>")
def get_run(run_id: int) -> ResponseReturnValue:
    """Get a specific run with its metrics from the API."""
    try:
        run = api_client.get_run(run_id)
        metrics_list = api_client.get_metrics(run_id)
        
        # Format metrics into the structure the frontend expects:
        # { metric_name: { steps: [...], values: [...], timestamps: [...] } }
        metrics_dict: dict[str, dict[str, list]] = {}
        if isinstance(metrics_list, list):
            for metric in metrics_list:
                metric_name = metric.get("metric_name", "unknown")
                if metric_name not in metrics_dict:
                    metrics_dict[metric_name] = {"steps": [], "values": [], "timestamps": []}
                metrics_dict[metric_name]["steps"].append(metric.get("step"))
                metrics_dict[metric_name]["values"].append(metric.get("value"))
                metrics_dict[metric_name]["timestamps"].append(metric.get("timestamp"))
        
        run["metrics"] = metrics_dict
        return jsonify(run)
    except requests.HTTPError as exc:
        if exc.response.status_code == 404:
            return jsonify({"error": "Not found"}), 404
        logger.error(f"get_run: HTTP error {exc}")
        return jsonify({"error": f"HTTP error {exc.response.status_code}"}), exc.response.status_code
    except Exception as exc:
        logger.error(f"get_run: {exc}")
        return jsonify({"error": str(exc)}), 500


@app.route("/health")
def health() -> ResponseReturnValue:
    """Health check endpoint."""
    try:
        api_client.list_projects()
        return jsonify({"status": "ok"})
    except Exception as exc:
        logger.error(f"health: {exc}")
        return jsonify({"status": "error", "error": str(exc)}), 500


if __name__ == "__main__":
    # Threaded mode keeps polling endpoints responsive under concurrent dashboard requests.
    app.run(host="0.0.0.0", port=8080, debug=False, threaded=True)

