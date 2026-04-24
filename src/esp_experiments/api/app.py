"""Minimal experiment tracker API."""

from __future__ import annotations

import base64
import binascii
import os
import threading
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime

import psycopg2  # type: ignore[import-not-found]
import psycopg2.pool  # type: ignore[import-not-found]
from flask import Flask, jsonify, request
from flask.typing import ResponseReturnValue
from psycopg2.extras import Json  # type: ignore[import-not-found]

app = Flask(__name__)

_pool: psycopg2.pool.ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = psycopg2.pool.ThreadedConnectionPool(
                    1,
                    10,
                    host=os.getenv("POSTGRES_HOST", "esp-experiments-db"),
                    port=int(os.getenv("POSTGRES_PORT", "5432")),
                    dbname=os.getenv("POSTGRES_DB", "esp_experiments_db"),
                    user=os.getenv("POSTGRES_USER", "postgres"),
                    # dev-only default; set POSTGRES_PASSWORD in production
                    password=os.getenv("POSTGRES_PASSWORD", "password"),
                )
    return _pool


@contextmanager
def get_connection() -> Generator:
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


def _format_ts(value: datetime | object) -> str | object:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ", timespec="seconds")
    return value


# ─── Project CRUD Endpoints ─────────────────────────────


@app.post("/projects")
def create_project() -> ResponseReturnValue:
    payload = request.get_json(silent=True) or {}
    name = payload.get("name")
    description = payload.get("description", "")
    if not name:
        return jsonify({"error": "Project name is required"}), 400
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO PROJECTS(name, description)
                    VALUES (%s, %s)
                    RETURNING id, name, description, created_at
                    """,
                    (name, description),
                )
                row = cur.fetchone()
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify(
        {
            "id": row[0],
            "name": row[1],
            "description": row[2],
            "created_at": _format_ts(row[3]),
        }
    )


@app.get("/projects")
def list_projects() -> ResponseReturnValue:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id, name, description, created_at FROM PROJECTS ORDER BY created_at DESC")
                rows = cur.fetchall()
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify([{"id": r[0], "name": r[1], "description": r[2], "created_at": _format_ts(r[3])} for r in rows])


@app.delete("/projects/<int:project_id>")
def delete_project(project_id: int) -> ResponseReturnValue:
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM PROJECTS WHERE id = %s RETURNING id", (project_id,))
                row = cur.fetchone()
                if not row:
                    return jsonify({"error": "Project not found"}), 404
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500
    return jsonify({"id": row[0], "deleted": True})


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
        return jsonify({"status": "error", "error": str(exc)}), 500

    return jsonify({"status": "ok"})


@app.post("/runs")
def create_run() -> ResponseReturnValue:
    """Create a run record.

    Returns:
        JSON payload containing the created run fields.
    """
    payload = request.get_json(silent=True) or {}
    name = payload.get("name", "unnamed-run")
    status = payload.get("status", "RUNNING")
    config = payload.get("config", {})
    project_id_raw = payload.get("project_id")

    try:
        project_id = int(project_id_raw)
    except (TypeError, ValueError):
        return jsonify({"error": "project_id is required and must be an integer"}), 400

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM PROJECTS WHERE id = %s", (project_id,))
                if cur.fetchone() is None:
                    return jsonify({"error": f"project_id {project_id} does not exist"}), 400

                cur.execute(
                    """
                    INSERT INTO RUNS(status, start_time, end_time, config, name, project_id)
                    VALUES (%s, NOW(), NULL, %s, %s, %s)
                    RETURNING id, status, start_time, end_time, config, name, project_id
                    """,
                    (status, Json(config), name, project_id),
                )
                row = cur.fetchone()
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

    return jsonify(
        {
            "id": row[0],
            "status": row[1],
            "start_time": _format_ts(row[2]),
            "end_time": _format_ts(row[3]) if row[3] else None,
            "config": row[4],
            "name": row[5],
            "project_id": row[6],
        }
    )


@app.patch("/runs/<int:run_id>/finish")
def finish_run(run_id: int) -> ResponseReturnValue:
    """Finish a run and set end_time.

    Returns:
        JSON payload for the updated run, or 404 if not found.
    """
    payload = request.get_json(silent=True) or {}
    status = payload.get("status", "FINISHED")

    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE RUNS
                    SET status = %s, end_time = NOW()
                    WHERE id = %s
                    RETURNING id, status, start_time, end_time, config, name
                    """,
                    (status, run_id),
                )
                row = cur.fetchone()
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500

    if row is None:
        return jsonify({"error": "run not found"}), 404

    return jsonify(
        {
            "id": row[0],
            "status": row[1],
            "start_time": _format_ts(row[2]),
            "end_time": _format_ts(row[3]) if row[3] else None,
            "config": row[4],
            "name": row[5],
        }
    )


@app.post("/metrics")
def log_metric() -> ResponseReturnValue:
    """Log one metric point for a run.

    Returns:
        JSON payload containing the created metric fields.
    """
    payload = request.get_json(silent=True) or {}
    try:
        run_id = int(payload["run_id"])
        metric_name = payload["metric_name"]
        step = int(payload.get("step", 0))
        value = float(payload["value"])
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify({"error": f"invalid metric payload: {exc}"}), 400

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO METRICS(run_id, metric_name, step, value, timestamp)
                VALUES (%s, %s, %s, %s, NOW())
                RETURNING id, run_id, metric_name, step, value, timestamp
                """,
                (run_id, metric_name, step, value),
            )
            row = cur.fetchone()

    return jsonify(
        {
            "id": row[0],
            "run_id": row[1],
            "metric_name": row[2],
            "step": row[3],
            "value": row[4],
            "timestamp": _format_ts(row[5]),
        }
    )


@app.post("/models")
def save_model() -> ResponseReturnValue:
    """Persist a fitted model artifact for a run.

    Returns:
        JSON payload containing the stored model artifact metadata.
    """
    payload = request.get_json(silent=True) or {}
    try:
        run_id = int(payload["run_id"])
        model_type = payload.get("model_type", "unknown")
        artifact_b64 = payload["artifact"]
        artifact = base64.b64decode(artifact_b64, validate=True)
    except (KeyError, TypeError, ValueError, binascii.Error) as exc:
        return jsonify({"error": f"invalid model payload: {exc}"}), 400

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO MODELS(run_id, model_type, artifact, timestamp)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (run_id)
                DO UPDATE SET model_type = EXCLUDED.model_type,
                              artifact = EXCLUDED.artifact,
                              timestamp = NOW()
                RETURNING id, run_id, model_type, artifact, timestamp
                """,
                (run_id, model_type, psycopg2.Binary(artifact)),
            )
            row = cur.fetchone()

    return jsonify(
        {
            "id": row[0],
            "run_id": row[1],
            "model_type": row[2],
            "artifact": base64.b64encode(bytes(row[3])).decode("utf-8"),
            "timestamp": _format_ts(row[4]),
        }
    )


@app.get("/models/latest")
def get_latest_model() -> ResponseReturnValue:
    """Fetch the latest saved model artifact.

    Returns:
        JSON payload for the latest model, or 404 if no model exists.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, run_id, model_type, artifact, timestamp
                FROM MODELS
                ORDER BY timestamp DESC, id DESC
                LIMIT 1
                """
            )
            row = cur.fetchone()

    if row is None:
        return jsonify({"error": "model not found"}), 404

    return jsonify(
        {
            "id": row[0],
            "run_id": row[1],
            "model_type": row[2],
            "artifact": base64.b64encode(bytes(row[3])).decode("utf-8"),
            "timestamp": _format_ts(row[4]),
        }
    )


@app.get("/models/<int:run_id>")
def get_model(run_id: int) -> ResponseReturnValue:
    """Fetch a saved model artifact for a specific run.

    Returns:
        JSON payload for the model associated with the run, or 404.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, run_id, model_type, artifact, timestamp
                FROM MODELS
                WHERE run_id = %s
                """,
                (run_id,),
            )
            row = cur.fetchone()

    if row is None:
        return jsonify({"error": "model not found"}), 404

    return jsonify(
        {
            "id": row[0],
            "run_id": row[1],
            "model_type": row[2],
            "artifact": base64.b64encode(bytes(row[3])).decode("utf-8"),
            "timestamp": _format_ts(row[4]),
        }
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8500)
