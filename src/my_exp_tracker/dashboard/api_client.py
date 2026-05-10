"""HTTP client for dashboard to communicate with the API."""

import os
from typing import Any

import requests


class APIClient:
    """Client for making HTTP requests to the experiment tracker API."""

    def __init__(self, base_url: str | None = None):
        """Initialize the API client.

        Args:
            base_url: Base URL for the API. Defaults to API service hostname from environment.
        """
        if base_url is None:
            api_host = os.environ.get("API_HOST", "localhost")
            api_port = os.environ.get("API_PORT", "8500")
            base_url = f"http://{api_host}:{api_port}"

        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, endpoint: str, **kwargs: Any) -> Any:
        """Make an HTTP request to the API.

        Args:
            method: HTTP method (GET, POST, DELETE, etc.)
            endpoint: API endpoint (e.g., "/projects", "/sweeps/1")
            **kwargs: Additional arguments to pass to requests (json, params, etc.)

        Returns:
            Parsed JSON response.

        Raises:
            requests.HTTPError: If the response status code indicates an error.
        """
        url = f"{self.base_url}{endpoint}"
        response = requests.request(method, url, **kwargs)
        response.raise_for_status()
        return response.json()

    # Projects
    def list_projects(self) -> list[dict[str, Any]]:
        """Get all projects."""
        return self._request("GET", "/projects")

    def create_project(self, name: str, description: str = "") -> dict[str, Any]:
        """Create a new project."""
        return self._request("POST", "/projects", json={"name": name, "description": description})

    def delete_project(self, project_id: int) -> dict[str, Any]:
        """Delete a project."""
        return self._request("DELETE", f"/projects/{project_id}")

    # Runs
    def list_runs(self, verb: str = "full") -> list[dict[str, Any]]:
        """Get all runs.
        
        Args:
            verb: Response format ("light" or "full"). Defaults to "full".
        """
        return self._request("GET", "/runs", params={"verb": verb})

    def create_run(
        self, name: str, config: dict[str, Any], project_id: int, sweep_id: int | None = None
    ) -> dict[str, Any]:
        """Create a new run."""
        payload: dict[str, Any] = {"name": name, "config": config, "project_id": project_id}
        if sweep_id is not None:
            payload["sweep_id"] = sweep_id
        return self._request("POST", "/runs", json=payload)

    def get_run(self, run_id: int) -> dict[str, Any]:
        """Get a specific run."""
        return self._request("GET", f"/runs/{run_id}")

    # Metrics
    def get_metrics(self, run_id: int) -> dict[str, Any]:
        """Get all metrics for a run."""
        return self._request("GET", f"/metrics/{run_id}")

    def add_metrics(self, run_id: int, metrics: list[dict[str, Any]]) -> dict[str, Any]:
        """Add metrics to a run."""
        return self._request("POST", "/metrics", json={"run_id": run_id, "metrics": metrics})

    # Models
    def get_models(self, run_id: int) -> dict[str, Any]:
        """Get models for a run."""
        return self._request("GET", f"/models/{run_id}")

    def get_latest_model(self) -> dict[str, Any]:
        """Get the latest model."""
        return self._request("GET", "/models/latest")

    def add_model(self, run_id: int, model_name: str, path: str) -> dict[str, Any]:
        """Add a model to a run."""
        return self._request("POST", "/models", json={"run_id": run_id, "model_name": model_name, "path": path})
