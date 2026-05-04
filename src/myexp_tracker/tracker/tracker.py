"""ExperimentTracker: logs run configs, metrics, and status to the tracking server.

Usage:
    from myexp_tracker import ExperimentTracker
    tracker = ExperimentTracker(tracker_url="http://localhost:8500")

    run = tracker.log_run(config={"lr": 1e-3}, name="my_run", project_name="default")
    run_id = run["id"]
    tracker.log_metrics(run_id=run_id, metric_name="train/loss", metric_value=0.5, step=1)
    tracker.log_model(model, run_id=run_id, model_type="pytorch")
    tracker.finish_run(run_id=run_id)
"""

import base64
import json
import logging
import pickle
import queue
import threading
from dataclasses import dataclass
from typing import Any
from urllib import error, request


@dataclass
class ExperimentTrackerConfig:
    tracker_url: str = "http://localhost:8500"
    project_name: str = "default"
    sweep_name: str | None = None


class ExperimentTracker:
    def __init__(self, tracker_url: str, project_name: str = "default", sweep_name: str | None = None) -> None:

        self.tracker_url = tracker_url
        self.project_name = project_name
        self.sweep_name = sweep_name
        self.project_id = self._resolve_project_id()
        self.sweep_id = self._resolve_sweep_id()

        self._queue: queue.Queue = queue.Queue()
        self._worker = threading.Thread(target=self._drain, daemon=True)
        self._worker.start()

    @classmethod
    def from_config(cls, config: ExperimentTrackerConfig) -> "ExperimentTracker":
        return cls(tracker_url=config.tracker_url, project_name=config.project_name, sweep_name=config.sweep_name)

    def _drain(self) -> None:
        while True:
            method, endpoint, payload = self._queue.get()
            try:
                self._send_json(method, endpoint, payload)
            except Exception as exc:
                logging.warning("tracker write failed (%s %s): %s", method, endpoint, exc)
            finally:
                self._queue.task_done()

    def _send_json(self, method: str, endpoint: str, payload: dict) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            f"{self.tracker_url}/{endpoint}",
            data=body,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        with request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))

    def _get_json(self, endpoint: str) -> object:
        req = request.Request(f"{self.tracker_url}/{endpoint}", method="GET")
        with request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))

    def _resolve_project_id(self) -> int:
        projects = self._get_json("projects")
        for project in projects:
            if project.get("name") == self.project_name:
                return int(project["id"])

        try:
            created = self._send_json("POST", "projects", {"name": self.project_name, "description": ""})
            return int(created["id"])
        except error.HTTPError:
            # Another process may have created the project concurrently.
            projects = self._get_json("projects")
            for project in projects:
                if project.get("name") == self.project_name:
                    return int(project["id"])
            raise

    def _resolve_sweep_id(self) -> int | None:
        if self.sweep_name is None:
            return None

        sweeps = self._get_json(f"sweeps?project_id={self.project_id}")
        for sweep in sweeps:
            if sweep.get("name") == self.sweep_name:
                return int(sweep["id"])

        try:
            created = self._send_json(
                "POST",
                "sweeps",
                {
                    "name": self.sweep_name,
                    "project_id": self.project_id,
                    "method": "grid",
                    "config": {},
                },
            )
            return int(created["id"])
        except error.HTTPError:
            # Another process may have created the sweep concurrently.
            sweeps = self._get_json(f"sweeps?project_id={self.project_id}")
            for sweep in sweeps:
                if sweep.get("name") == self.sweep_name:
                    return int(sweep["id"])
            raise

    def log_run(
        self,
        config: dict[str, Any],
        name: str = "default_run_name",
    ) -> dict[str, Any]:
        # Synchronous — caller needs the run_id before training starts.
        payload = {
            "name": name,
            "status": "RUNNING",
            "config": config,
            "project_id": self.project_id,
            "sweep_id": self.sweep_id,
        }
        return self._send_json("POST", "runs", payload)

    def log_metrics(self, run_id: str, metric_name: str, metric_value: float, step: int | None = None) -> None:
        payload = {"run_id": run_id, "metric_name": metric_name, "value": metric_value}
        if step is not None:
            payload["step"] = step
        self._queue.put(("POST", "metrics", payload))

    def log_model(self, model: object, run_id: str, model_type: str = "unknown") -> None:
        artifact_b64 = base64.b64encode(pickle.dumps(model)).decode("utf-8")
        self._queue.put(("POST", "models", {"model_type": model_type, "run_id": run_id, "artifact": artifact_b64}))

    def finish_run(self, run_id: str, status: str = "FINISHED") -> dict[str, Any]:
        # Flush all queued metrics before marking the run finished.
        self._queue.join()
        return self._send_json("PATCH", f"runs/{run_id}/finish", {"status": status})
