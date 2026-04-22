import json
import os
import time
from collections.abc import Generator
from typing import Any

import psycopg2
import psycopg2.extensions
import psycopg2.extras
from flask import Flask, Response, jsonify, render_template, stream_with_context

app = Flask(__name__)

DB_CONFIG = {
    "host": os.environ.get("POSTGRES_HOST", "esp-experiments-db"),
    "port": int(os.environ.get("POSTGRES_PORT", 5432)),
    "dbname": os.environ.get("POSTGRES_DB", "esp_experiments_db"),
    "user": os.environ.get("POSTGRES_USER", "postgres"),
    "password": os.environ.get("POSTGRES_PASSWORD", "password"),
}


def get_db() -> psycopg2.extensions.connection:
    return psycopg2.connect(**DB_CONFIG)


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
    }


@app.route("/")
def index() -> str:
    return render_template("index.html")


@app.route("/api/runs")
def list_runs() -> Response | tuple[Response, int]:
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("""
                    SELECT r.id, r.name, r.status, r.start_time, r.end_time, r.config,
                           COUNT(m.id) AS metric_count,
                           MAX(m.step)  AS max_step
                    FROM runs r
                    LEFT JOIN metrics m ON r.id = m.run_id
                    GROUP BY r.id, r.name, r.status, r.start_time, r.end_time, r.config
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


@app.route("/api/runs/<int:run_id>/stream")
def stream_run(run_id: int) -> Response:
    def generate() -> Generator[str, None, None]:
        last_steps: dict[str, int] = {}
        while True:
            try:
                with get_db() as conn:
                    with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                        cur.execute("SELECT status FROM runs WHERE id = %s", (run_id,))
                        run_row = cur.fetchone()
                        if not run_row:
                            yield f"data: {json.dumps({'error': 'Not found'})}\n\n"
                            return

                        status = run_row["status"]

                        cur.execute(
                            "SELECT DISTINCT metric_name FROM metrics WHERE run_id = %s",
                            (run_id,),
                        )
                        names = [r["metric_name"] for r in cur.fetchall()]

                        new_metrics: dict = {}
                        for name in names:
                            last = last_steps.get(name, -1)
                            cur.execute(
                                """
                                SELECT step, value, timestamp
                                FROM metrics
                                WHERE run_id = %s AND metric_name = %s AND step > %s
                                ORDER BY step
                            """,
                                (run_id, name, last),
                            )
                            rows = cur.fetchall()
                            if rows:
                                new_metrics[name] = {
                                    "steps": [r["step"] for r in rows],
                                    "values": [float(r["value"]) for r in rows],
                                    "timestamps": [
                                        r["timestamp"].isoformat() if r["timestamp"] else None for r in rows
                                    ],
                                }
                                last_steps[name] = rows[-1]["step"]

                        yield f"data: {json.dumps({'status': status, 'new_metrics': new_metrics})}\n\n"

                        if status in ("finished", "failed"):
                            return
            except Exception as exc:
                yield f"data: {json.dumps({'error': str(exc)})}\n\n"
                return
            time.sleep(2)

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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
    app.run(host="0.0.0.0", port=8080, debug=False)
