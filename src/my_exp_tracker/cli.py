"""CLI for running the experiment tracker.

Entry point: ``uv run track <group> <command>``

Command Groups
--------------
- ``project``: Manage projects.
- ``run``: Manage runs.
- ``sweep``: Manage sweeps.

Project Commands
----------------
- ``uv run track project create --name <NAME> [--description <DESC>]``: Create a new project.
- ``uv run track project list``: List all projects.
- ``uv run track project describe <PROJECT_ID>``: Describe a project.
- ``uv run track project delete <PROJECT_ID>``: Delete a project.

Run Commands
------------
- ``uv run track run create --project-id <ID> --name <NAME> [--config <CONFIG>]``: Create a new run.
- ``uv run track run list [--project-id <ID>]``: List runs (optionally filtered by project).
- ``uv run track run delete <RUN_ID>``: Delete a run.
- ``uv run track run agent <RUN_ID>``: Launch an agent for a run.

Sweep Commands
---------------
- ``uv run track sweep create --project-id <ID> --name <NAME> [--config <CONFIG>]``: Create a new sweep.
- ``uv run track sweep list [--project-id <ID>]``: List sweeps (optionally filtered by project).
- ``uv run track sweep delete <SWEEP_ID>``: Delete a sweep.
- ``uv run track sweep agent <SWEEP_ID>``: Launch an agent for a sweep.
"""

import click
from .utils.utils import send_request
import yaml
import subprocess
import sys
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


@click.group()
def cli():
    """Experiment Tracker CLI."""
    pass


@cli.group()
def project():
    """Manage projects."""
    pass


@project.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--name', type=str, required=True)
@click.option('--description', type=str, default='')
def create(tracker_url: str | None, api_token: str | None, name: str, description: str):
    """Create a new project."""
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")
    
    try:
        response = send_request(tracker_url, "POST", "projects", {"name": name, "description": description}, api_token=api_token)
    except Exception as e:
        click.echo(f"Error creating project: {e}")
        return
    click.echo(f"Project created: {response}")


@project.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
def list(tracker_url: str | None, api_token: str | None):
    """
    List all projects.

    Returns a list of projects with their IDs, names, without descriptions and creation dates.
    """
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")
    
    try:
        response = send_request(tracker_url, "GET", "projects", None, api_token=api_token)
    except Exception as e:
        click.echo(f"Error listing projects: {e}")
        return
    click.echo(f"Projects: {response}")


@project.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--project-id', type=int, required=True)
def describe(tracker_url: str | None, api_token: str | None, project_id: int):
    """
    Describe a project.
    Returns detailed information about a project, including its ID, name, description, and creation date.
    """
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")

    try:
        response = send_request(tracker_url, "GET", f"projects/{project_id}", None, api_token=api_token)
    except Exception as e:
        click.echo(f"Error describing project: {e}")
        return
    click.echo(f"Project details: {response}")


@project.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--project-id', type=int, required=True)
def delete(tracker_url: str | None, api_token: str | None, project_id: int):  
    """
    Delete a project.
    Deletes a project by its ID. This action is irreversible and will also delete all associated runs and sweeps.
    """
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")
    
    try:
        response = send_request(tracker_url, "DELETE", f"projects/{project_id}", None, api_token=api_token)
    except Exception as e:
        click.echo(f"Error deleting project: {e}")
        return
    click.echo(f"Project deleted: {response}")

@cli.group()
def run():
    """Manage runs."""
    pass


@run.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--project-id', type=int, required=True)
@click.option('--name', type=str, required=True)
@click.option('--config-path', type=str, required=True)
@click.option('--sweep-id', type=int, default=None)
def create(tracker_url: str | None, api_token: str | None, project_id: int, name: str, config_path: str, sweep_id: int | None):
    """Create a new run."""
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
    except Exception as e:
        click.echo(f"Error loading config from {config_path}: {e}")
        return
    try:
        response = send_request(tracker_url, "POST", "runs", {"project_id": project_id, "name": name, "config": config, "sweep_id": sweep_id}, api_token=api_token)
    except Exception as e:
        click.echo(f"Error creating run: {e}")
        return
    click.echo(f"Run created: {response}")


@run.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--project-id', type=int, default=None)
@click.option('--status', type=str, default=None)
def list(tracker_url: str | None, api_token: str | None, project_id: int | None, status: str | None):
    """
    List runs.

    Optionally filter by project ID. Returns a list of runs with their IDs, names, statuses, and creation dates.
    """
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")
    
    params = {"project_id": project_id, "status": status} if project_id is not None or status is not None else None
    try:
        response = send_request(tracker_url, "GET", "runs", params, api_token=api_token)
    except Exception as e:
        click.echo(f"Error listing runs: {e}")
        return
    click.echo(f"Runs: {response}")


@run.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--run-id', type=int, required=True)
def describe(tracker_url: str | None, api_token: str | None, run_id: str):
    """
    Describe a run.
    Returns detailed information about a run, including its ID, name, status, config, and timestamps.
    """
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")
    
    try:
        response = send_request(tracker_url, "GET", f"runs/{run_id}", None, api_token=api_token)
    except Exception as e:
        click.echo(f"Error describing run: {e}")
        return
    click.echo(f"Run details: {response}")


@run.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--run-id', type=int, required=True)
def delete(tracker_url: str | None, api_token: str | None, run_id: int):
    """Delete a run."""
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")
    
    try:
        response = send_request(tracker_url, "DELETE", f"runs/{run_id}", None, api_token=api_token)
    except Exception as e:
        click.echo(f"Error deleting run: {e}")
        return
    click.echo(f"Run deleted: {response}")


@run.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--run-id', type=int, required=True)
def agent(tracker_url: str | None, api_token: str | None, run_id: int):
    """Launch an agent for a run."""
    # Use environment variables if not provided as options
    tracker_url = tracker_url or os.getenv("TRACKER_URL", "http://localhost:8500")
    api_token = api_token or os.getenv("API_TOKEN")

    # get the config for the run
    try:
        run = send_request(tracker_url, "GET", f"runs/{run_id}", None, api_token=api_token)
    except Exception as e:
        click.echo(f"Error fetching run details: {e}")
        return

    script = run.get("config", {}).get("program")
    if not script:
        click.echo(f"No program specified in run config for run {run_id}")
        return
    
    parameters = run.get("config", {}).get("parameters", {})
    # Convert parameters dict to env variables
    env = os.environ.copy()  # Preserve parent environment
    env["CONFIG"] = yaml.dump(parameters)  # Pass parameters as YAML string in CONFIG env variable

    # Add run ID, tracker URL and API token to env variables
    env["RUN_ID"] = str(run_id)
    env["TRACKER_URL"] = tracker_url
    if api_token:
        env["API_TOKEN"] = api_token
    
    
    try:
        send_request(tracker_url, "PUT", f"runs/{run_id}/status", {"status": "RUNNING"}, api_token=api_token)
        proc = subprocess.run([sys.executable, script], env=env)
        if proc.returncode != 0:
            click.echo(f"Experiment script exited with code {proc.returncode}")
            send_request(tracker_url, "PUT", f"runs/{run_id}/status", {"status": "FAILED"}, api_token=api_token)
        else:
            click.echo(f"Experiment script completed successfully")
            send_request(tracker_url, "PUT", f"runs/{run_id}/status", {"status": "FINISHED"}, api_token=api_token)
    except Exception as e:
        click.echo(f"Error running experiment script: {e}")
        return

@cli.group()
def sweep():
    """Manage sweeps.(NOT IMPLEMENTED YET)"""
    pass


@sweep.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--project-id', type=int, required=True)
@click.option('--name', type=str, required=True)
@click.option('--config_path', type=str, required=True)
def create(tracker_url: str | None, api_token: str | None, project_id: int, name: str, config_path: str):
    """Create a new sweep.(NOT IMPLEMENTED YET)"""
    # Not implemented yet - placeholder for future sweep creation logic
    click.echo("Sweep creation not implemented yet.")


@sweep.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--project-id', type=int, default=None)
def list(tracker_url: str | None, api_token: str | None, project_id: int | None):
    """
    List sweeps.(NOT IMPLEMENTED YET)

    Optionally filter by project ID. Returns a list of sweeps with their IDs, names, and creation dates.
    """
    # Not implemented yet - placeholder for future sweep listing logic
    click.echo("Sweep listing not implemented yet.")

@sweep.command()
@click.option('--tracker-url', type=str, default=None)
@click.option('--api-token', type=str, default=None)
@click.option('--sweep-id', type=int, required=True)
def delete(tracker_url: str | None, api_token: str | None, sweep_id: int):
    """Delete a sweep.(NOT IMPLEMENTED YET)"""
    # Not implemented yet - placeholder for future sweep deletion logic
    click.echo("Sweep deletion not implemented yet.")


if __name__ == "__main__":
    cli()