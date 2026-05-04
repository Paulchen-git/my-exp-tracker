"""Small CLI for creating and running sweep jobs against MyExpTracker API."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from urllib import error, request

import click
import yaml  # type: ignore[import-not-found]


def _http_json(method: str, url: str, payload: dict | None = None) -> object:
    """Send a JSON HTTP request and return decoded JSON response."""
    body = None
    headers: dict[str, str] = {}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = request.Request(url, data=body, method=method, headers=headers)
    with request.urlopen(req) as response:
        raw = response.read()

    if not raw:
        return None

    return json.loads(raw.decode("utf-8"))


def _normalize_base_url(tracker_url: str) -> str:
    """Normalize tracker URL by trimming a trailing slash."""
    return tracker_url.rstrip("/")


def _get_project_id(base_url: str, project_name: str) -> int:
    """Get existing project id or create a new project when missing."""
    projects = _http_json("GET", f"{base_url}/projects")
    if not isinstance(projects, list):
        raise RuntimeError("Unexpected response from /projects")

    for project in projects:
        if isinstance(project, dict) and project.get("name") == project_name:
            return int(project["id"])

    created = _http_json(
        "POST",
        f"{base_url}/projects",
        {"name": project_name, "description": ""},
    )
    if not isinstance(created, dict) or "id" not in created:
        raise RuntimeError("Unexpected response while creating project")

    return int(created["id"])


def _get_project_name_by_id(base_url: str, project_id: int) -> str:
    """Resolve a project id to its project name."""
    projects = _http_json("GET", f"{base_url}/projects")
    if not isinstance(projects, list):
        raise RuntimeError("Unexpected response from /projects")

    for project in projects:
        if isinstance(project, dict) and int(project.get("id", -1)) == project_id:
            return str(project["name"])

    raise RuntimeError(f"Project {project_id} not found")


def _load_sweep_yaml(path: Path) -> dict:
    """Load a sweep YAML file into a dictionary payload."""
    with path.open("r", encoding="utf-8") as handle:
        parsed = yaml.safe_load(handle)

    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise RuntimeError("Sweep config must be a YAML mapping")
    return parsed


def _make_worker_id() -> str:
    """Build a default worker id for agent identification."""
    host = socket.gethostname() or "localhost"
    return f"agent-{host}-{uuid.uuid4().hex[:8]}"


def _create_sweep_impl(
    tracker_url: str,
    project_name: str,
    sweep_name: str,
    config_path: str,
) -> int:
    """Create a sweep from YAML and print resulting sweep id."""
    base_url = _normalize_base_url(tracker_url)
    sweep_payload = _load_sweep_yaml(Path(config_path))
    project_id = _get_project_id(base_url, project_name)

    method = str(sweep_payload.get("method", "grid")).lower()

    created = _http_json(
        "POST",
        f"{base_url}/sweeps",
        {
            "project_id": project_id,
            "name": sweep_name,
            "method": method,
            "config": sweep_payload,
        },
    )

    if not isinstance(created, dict):
        raise RuntimeError("Unexpected response while creating sweep")

    sweep_id = int(created["id"])
    jobs_created = int(created.get("jobs_created", 0))
    click.echo(f"created sweep_id={sweep_id} jobs={jobs_created}")
    return 0


def _run_agent_impl(
    tracker_url: str,
    sweep_id: int,
    worker_id: str | None,
    max_jobs: int,
    script: str,
    python_executable: str,
) -> int:
    """Run a polling agent that consumes sweep jobs with dummy experiment."""
    base_url = _normalize_base_url(tracker_url)
    sweep_obj = _http_json("GET", f"{base_url}/sweeps/{sweep_id}")
    if not isinstance(sweep_obj, dict):
        raise RuntimeError(f"Sweep {sweep_id} not found")

    sweep_name = str(sweep_obj.get("name"))
    project_id = int(sweep_obj.get("project_id"))
    project_name = _get_project_name_by_id(base_url, project_id)

    worker_id = worker_id or _make_worker_id()
    max_jobs = int(max_jobs)
    jobs_done = 0

    click.echo(
        f"agent worker_id={worker_id} sweep_id={sweep_id} "
        f"project={project_name} sweep={sweep_name}"
    )

    while True:
        if max_jobs > 0 and jobs_done >= max_jobs:
            click.echo(f"stopping after max_jobs={max_jobs}")
            break

        job = _http_json(
            "POST",
            f"{base_url}/sweeps/{sweep_id}/next-job",
            {"worker_id": worker_id},
        )

        if job is None:
            click.echo("no more jobs")
            break

        if not isinstance(job, dict):
            raise RuntimeError("Unexpected response from next-job endpoint")

        job_id = int(job["id"])
        job_config = job.get("config")
        if not isinstance(job_config, dict):
            job_config = {}

        run_id_file = tempfile.NamedTemporaryFile(prefix="myexp-run-", suffix=".txt", delete=False)
        run_id_file_path = run_id_file.name
        run_id_file.close()

        env = os.environ.copy()
        env["TRACKER_URL"] = base_url
        env["PROJECT_NAME"] = project_name
        env["SWEEP_NAME"] = sweep_name
        env["DUMMY_CONFIG_JSON"] = json.dumps(job_config)
        env["RUN_ID_OUTPUT_FILE"] = run_id_file_path

        click.echo(f"running job_id={job_id} config={job_config}")
        proc = subprocess.run(
            [python_executable, script],
            env=env,
            check=False,
        )

        run_id: int | None = None
        run_id_path = Path(run_id_file_path)
        try:
            if run_id_path.exists():
                content = run_id_path.read_text(encoding="utf-8").strip()
                if content:
                    run_id = int(content)
        finally:
            if run_id_path.exists():
                run_id_path.unlink()

        if run_id is not None:
            try:
                _http_json(
                    "POST",
                    f"{base_url}/jobs/{job_id}/start",
                    {"run_id": run_id},
                )
            except error.HTTPError as exc:
                click.echo(f"warning: failed to mark start for job_id={job_id}: {exc}")

        if proc.returncode == 0:
            _http_json("POST", f"{base_url}/jobs/{job_id}/complete")
            click.echo(f"completed job_id={job_id} run_id={run_id}")
        else:
            _http_json("POST", f"{base_url}/jobs/{job_id}/fail")
            click.echo(f"failed job_id={job_id} run_id={run_id} returncode={proc.returncode}")

        jobs_done += 1

    return 0


@click.group()
def cli() -> None:
    """MyExpTracker sweep helper CLI."""


@cli.command(name="create")
@click.option("--tracker-url", required=True, help="Tracker API base URL, e.g. http://localhost:8500")
@click.option("--project-name", required=True, help="Project name")
@click.option("--sweep-name", required=True, help="Sweep name")
@click.option(
    "--config",
    "config_path",
    default="configs/sweep.yaml",
    show_default=True,
    help="Path to YAML sweep config",
)
def create_command(tracker_url: str, project_name: str, sweep_name: str, config_path: str) -> None:
    """Create a sweep from YAML config."""
    try:
        _create_sweep_impl(tracker_url, project_name, sweep_name, config_path)
    except error.HTTPError as exc:
        response_body = ""
        try:
            response_body = exc.read().decode("utf-8")
        except Exception:
            response_body = ""
        raise click.ClickException(f"HTTP error {exc.code}: {response_body}") from exc
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc


@cli.command(name="agent")
@click.option("--tracker-url", required=True, help="Tracker API base URL, e.g. http://localhost:8500")
@click.option("--sweep-id", required=True, type=int, help="Sweep id to consume")
@click.option("--worker-id", default=None, help="Optional custom worker id")
@click.option("--max-jobs", default=0, show_default=True, type=int, help="Stop after N jobs (0 means all)")
@click.option(
    "--script",
    default="scripts/dummy_experiment.py",
    show_default=True,
    help="Path to the dummy experiment script",
)
@click.option(
    "--python-executable",
    default=sys.executable,
    show_default=True,
    help="Python executable used to run the experiment script",
)
def agent_command(
    tracker_url: str,
    sweep_id: int,
    worker_id: str | None,
    max_jobs: int,
    script: str,
    python_executable: str,
) -> None:
    """Run sweep agent using dummy experiment."""
    try:
        _run_agent_impl(tracker_url, sweep_id, worker_id, max_jobs, script, python_executable)
    except error.HTTPError as exc:
        response_body = ""
        try:
            response_body = exc.read().decode("utf-8")
        except Exception:
            response_body = ""
        raise click.ClickException(f"HTTP error {exc.code}: {response_body}") from exc
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc


if __name__ == "__main__":
    cli()
