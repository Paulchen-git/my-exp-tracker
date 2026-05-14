"""ExperimentTracker: logs metrics to the tracking server.

Usage:
    from my_exp_tracker import ExperimentTracker
    tracker = ExperimentTracker(tracker_url="http://localhost:8500", run_id=123, api_token="your-secret-token")

    # Log metrics
    tracker.log_metrics(metric_name="accuracy", metric_value=0.95, step=1)
"""

from __future__ import annotations

import os
from ..utils.utils import send_request


class ExperimentTracker:
    """Client for logging metrics to a run on the experiment tracking server."""

    def __init__(self, tracker_url: str, run_id: int, api_token: str | None = None) -> None:
        """Initialize the ExperimentTracker.

        Args:
            tracker_url: Base URL of the tracking server (e.g., http://localhost:8500).
            run_id: ID of the run to log metrics to.
            api_token: Authentication token for the API (optional, can be set via API_TOKEN env var).
        """
        self.tracker_url = tracker_url
        self.run_id = run_id
        # Use provided token or fall back to environment variable
        self.api_token = api_token or os.getenv("API_TOKEN")
        self._verify_run_exists()

    def _verify_run_exists(self) -> None:
        """Verify that the run exists on the server."""
        try:
            send_request(self.tracker_url, "GET", f"runs/{self.run_id}", None, api_token=self.api_token)
        except Exception as e:
            raise RuntimeError(
                f"Run {self.run_id} does not exist or cannot be accessed: {e}"
            ) from e

    def log_metrics(
        self, metric_name: str, metric_value: float, step: int
    ) -> None:
        """Log a metric value for the run.

        Args:
            metric_name: Name of the metric (e.g., "train/loss").
            metric_value: Value of the metric.
            step: Training step or epoch number.
        """
        try:
            send_request(
                self.tracker_url,
                "POST",
                f"metrics",
                {
                    "metric_name": metric_name,
                    "value": metric_value,
                    "step": step,
                    "run_id": self.run_id,
                },
                api_token=self.api_token,
            )
        except Exception as e:
            raise RuntimeError(f"Failed to log metric: {e}") from e

