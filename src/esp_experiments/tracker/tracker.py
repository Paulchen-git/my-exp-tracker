"""ExperimentTracker: logs run configs, metrics, and status to the tracking server.

Usage:
    from tracker import ExperimentTracker
    tracker = ExperimentTracker(tracker_url="http://localhost:8000")

    # Some training code here...

    tracker.log_config(config)
    tracker.log_metrics(metrics)
    tracker.log_model(model)
"""

import json
import queue
import threading
from typing import Any
from urllib import request


class ExperimentTracker:
    def __init__(self, tracker_url: str) -> None:
        self.tracker_url = tracker_url
        self._queue: queue.Queue = queue.Queue()
        self._worker = threading.Thread(target=self._drain, daemon=True)
        self._worker.start()

    def _drain(self) -> None:
        while True:
            method, endpoint, payload = self._queue.get()
            try:
                self._send_json(method, endpoint, payload)
            except Exception:
                pass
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

    def log_run(self, config: dict[str, Any], name: str = "default_run_name") -> dict[str, Any]:
        # Synchronous — caller needs the run_id before training starts.
        return self._send_json("POST", "runs", {"name": name, "status": "RUNNING", "config": config})

    def log_metrics(self, run_id: str, metric_name: str, metric_value: float, step: int | None = None) -> None:
        payload = {"run_id": run_id, "metric_name": metric_name, "value": metric_value}
        if step is not None:
            payload["step"] = step
        self._queue.put(("POST", "metrics", payload))

    def log_model(self, model: object, run_id: str, artifact: str) -> None:
        self._queue.put(("POST", "models", {"model": model, "run_id": run_id, "artifact": artifact}))

    def finish_run(self, run_id: str, status: str = "FINISHED") -> dict[str, Any]:
        # Flush all queued metrics before marking the run finished.
        self._queue.join()
        return self._send_json("PATCH", f"runs/{run_id}/finish", {"status": status})
