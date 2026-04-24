import json
import os
import threading
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import psycopg2
import psycopg2.extras
import psycopg2.pool
from flask import Flask, Response, jsonify, render_template, request

app = Flask(__name__)

_DB_CONFIG = {
    "host": os.environ.get("POSTGRES_HOST", "esp-experiments-db"),
    "port": int(os.environ.get("POSTGRES_PORT", 5432)),
    "dbname": os.environ.get("POSTGRES_DB", "esp_experiments_db"),
    "user": os.environ.get("POSTGRES_USER", "postgres"),
    # dev-only default; set POSTGRES_PASSWORD in production
    "password": os.environ.get("POSTGRES_PASSWORD", "password"),
}

_pool: psycopg2.pool.ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = psycopg2.pool.ThreadedConnectionPool(1, 10, **_DB_CONFIG)
    return _pool


@contextmanager
def get_db() -> Generator:
    pool = _get_pool()
    conn = pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def serialize_run(row: psycopg2.extras.RealDictRow) -> dict[str, Any]:
    config = row["config"]
    if isinstance(config, str):
        config = json.loads(config or "{}")
    return {
        "id": row["id"],
        "name": row["name"],
        "status": row["status"],
        "start_time": row["start_time"].isoformat() if row["start_time"] else None,
        "end_time": row["end_time"].isoformat() if row["end_time"] else None,
        "config": config or {},
        "project_id": row.get("project_id"),
    }


@app.route("/api/projects", methods=["GET"])
def list_projects() -> Response | tuple[Response, int]:
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT id, name, description, created_at
                    FROM projects
                    ORDER BY created_at DESC
                    """
                )
                rows = cur.fetchall()
        return jsonify(
            [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "description": row["description"],
                    "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                }
                for row in rows
            ]
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/projects", methods=["POST"])
def create_project() -> Response | tuple[Response, int]:
    payload = request.get_json(silent=True) or {}
    name = payload.get("name")
    description = payload.get("description", "")

    if not name:
        return jsonify({"error": "Project name is required"}), 400

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO projects (name, description)
                    VALUES (%s, %s)
                    RETURNING id, name, description, created_at
                    """,
                    (name, description),
                )
                row = cur.fetchone()
        return jsonify(
            {
                "id": row["id"],
                "name": row["name"],
                "description": row["description"],
                "created_at": row["created_at"].isoformat() if row["created_at"] else None,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/projects/<int:project_id>", methods=["DELETE"])
def delete_project(project_id: int) -> Response | tuple[Response, int]:
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM projects WHERE id = %s RETURNING id", (project_id,))
                row = cur.fetchone()
        if not row:
            return jsonify({"error": "Project not found"}), 404
        return jsonify({"id": row[0], "deleted": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.route("/api/state")
def api_state() -> Response | tuple[Response, int]:
    """Return complete dashboard state: runs list + detailed data for selected run.

    Returns:
        Dict with keys:
        - runs: List of runs with basic info (id, name, status, start_time, end_time, config, metric_count, max_step).
        - selected_id: ID of the currently selected run (or null if none).
        - selected_run: Detailed info for the selected run (id, name, status, start_time, end_time, config) or null if
        no run selected.
        - metrics: List of all metrics for the selected run, each with (id, run_id, metric_name, step, value, timestamp
        ).
        - series: Dict mapping metric_name to list of {step, value, timestamp} for that metric, for easier plotting.
    """
    try:
        selected_id = None
        try:
            selected_id = int(request.args.get("run_id") or "")
        except (TypeError, ValueError):
            pass

        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                # Fetch all runs for sidebar
                cur.execute("""
                    SELECT r.id, r.name, r.status, r.start_time, r.end_time, r.config, r.project_id,
                           COUNT(m.id) AS metric_count,
                           MAX(m.step)  AS max_step
                    FROM runs r
                    LEFT JOIN metrics m ON r.id = m.run_id
                    GROUP BY r.id, r.name, r.status, r.start_time, r.end_time, r.config, r.project_id
                    ORDER BY r.start_time DESC
                """)
                runs_rows = cur.fetchall()

                # Fetch selected run detail if specified
                selected_run = None
                metrics = []
                series = {}

                if selected_id is not None:
                    cur.execute("SELECT * FROM runs WHERE id = %s", (selected_id,))
                    selected_run = cur.fetchone()
                    if selected_run:
                        # Fetch metrics for this run
                        cur.execute(
                            """
                            SELECT metric_name, step, value, timestamp
                            FROM metrics
                            WHERE run_id = %s
                            ORDER BY metric_name, step, timestamp
                            """,
                            (selected_id,),
                        )
                        metrics_rows = cur.fetchall()
                        metrics = [
                            {
                                "id": i,
                                "run_id": selected_id,
                                "metric_name": m["metric_name"],
                                "step": m["step"],
                                "value": float(m["value"]),
                                "timestamp": m["timestamp"].isoformat() if m["timestamp"] else None,
                            }
                            for i, m in enumerate(metrics_rows)
                        ]

                        # Build series dict: {metricName: [{step, value, timestamp}, ...]}
                        for m in metrics_rows:
                            name = m["metric_name"]
                            if name not in series:
                                series[name] = []
                            series[name].append(
                                {
                                    "step": m["step"],
                                    "value": float(m["value"]),
                                    "timestamp": m["timestamp"].isoformat() if m["timestamp"] else None,
                                }
                            )

        # Serialize runs for sidebar
        runs_list = []
        for row in runs_rows:
            run = serialize_run(row)
            run["metric_count"] = row["metric_count"] or 0
            run["max_step"] = row["max_step"] or 0
            runs_list.append(run)

        # Auto-select first run if none selected.
        if selected_id is None and runs_list:
            selected_id = runs_list[0]["id"]
            with get_db() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute("SELECT * FROM runs WHERE id = %s", (selected_id,))
                    selected_run = cur.fetchone()
                    if selected_run:
                        cur.execute(
                            """
                            SELECT metric_name, step, value, timestamp
                            FROM metrics
                            WHERE run_id = %s
                            ORDER BY metric_name, step, timestamp
                            """,
                            (selected_id,),
                        )
                        metrics_rows = cur.fetchall()
                        metrics = [
                            {
                                "id": i,
                                "run_id": selected_id,
                                "metric_name": m["metric_name"],
                                "step": m["step"],
                                "value": float(m["value"]),
                                "timestamp": m["timestamp"].isoformat() if m["timestamp"] else None,
                            }
                            for i, m in enumerate(metrics_rows)
                        ]
                        series = {}
                        for m in metrics_rows:
                            name = m["metric_name"]
                            if name not in series:
                                series[name] = []
                            series[name].append(
                                {
                                    "step": m["step"],
                                    "value": float(m["value"]),
                                    "timestamp": m["timestamp"].isoformat() if m["timestamp"] else None,
                                }
                            )

        return jsonify(
            {
                "runs": runs_list,
                "selected_id": selected_id,
                "selected_run": serialize_run(selected_run) if selected_run else None,
                "metrics": metrics,
                "series": series,
            }
        )
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/runs")
def list_runs() -> Response | tuple[Response, int]:
    """Legacy endpoint: returns just the runs list.

    Returns:
        List of runs with basic info (id, name, status, start_time, end_time, config, metric_count, max_step).
    """
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("""
                    SELECT r.id, r.name, r.status, r.start_time, r.end_time, r.config, r.project_id,
                           COUNT(m.id) AS metric_count,
                           MAX(m.step)  AS max_step
                    FROM runs r
                    LEFT JOIN metrics m ON r.id = m.run_id
                    GROUP BY r.id, r.name, r.status, r.start_time, r.end_time, r.config, r.project_id
                    ORDER BY r.start_time DESC
                """)
                rows = cur.fetchall()
        result = []
        for row in rows:
            run = serialize_run(row)
            run["metric_count"] = row["metric_count"] or 0
            run["max_step"] = row["max_step"] or 0
            result.append(run)
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/runs/<int:run_id>")
def get_run(run_id: int) -> Response | tuple[Response, int]:
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT * FROM runs WHERE id = %s", (run_id,))
                row = cur.fetchone()
                if not row:
                    return jsonify({"error": "Not found"}), 404
                cur.execute(
                    """
                    SELECT metric_name, step, value, timestamp
                    FROM metrics
                    WHERE run_id = %s
                    ORDER BY metric_name, step
                """,
                    (run_id,),
                )
                metric_rows = cur.fetchall()

        run = serialize_run(row)
        metrics: dict = {}
        for m in metric_rows:
            name = m["metric_name"]
            if name not in metrics:
                metrics[name] = {"steps": [], "values": [], "timestamps": []}
            metrics[name]["steps"].append(m["step"])
            metrics[name]["values"].append(float(m["value"]))
            metrics[name]["timestamps"].append(m["timestamp"].isoformat() if m["timestamp"] else None)
        run["metrics"] = metrics
        return jsonify(run)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/health")
def health() -> Response | tuple[Response, int]:
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return jsonify({"status": "ok"})
    except Exception as exc:
        return jsonify({"status": "error", "error": str(exc)}), 500


if __name__ == "__main__":
    # Threaded mode keeps polling endpoints responsive under concurrent dashboard requests.
    app.run(host="0.0.0.0", port=8080, debug=False, threaded=True)
