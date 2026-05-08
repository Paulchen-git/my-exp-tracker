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
import json


@click.group()
def cli():
    """Experiment Tracker CLI."""
    pass


@cli.group()
def project():
    """Manage projects."""
    pass


@project.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.option('--name', type=str, required=True)
@click.option('--description', type=str, default='')
def create(tracker_url: str, name: str, description: str):
    """Create a new project."""
    try:
        response = send_request(tracker_url, "POST", "projects", {"name": name, "description": description})
    except Exception as e:
        click.echo(f"Error creating project: {e}")
        return
    click.echo(f"Project created: {response}")


@project.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
def list(tracker_url: str):
    """
    List all projects.

    Returns a list of projects with their IDs, names, without descriptions and creation dates.
    """
    try:
        response = send_request(tracker_url, "GET", "projects", None)
    except Exception as e:
        click.echo(f"Error listing projects: {e}")
        return
    click.echo(f"Projects: {response}")


@project.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.argument('project_id')
def describe(tracker_url: str, project_id: str):
    """
    Describe a project.
    Returns detailed information about a project, including its ID, name, description, and creation date.
    """

    try:
        response = send_request(tracker_url, "GET", f"projects/{project_id}", None)
    except Exception as e:
        click.echo(f"Error describing project: {e}")
        return
    click.echo(f"Project details: {response}")


@project.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.argument('project_id')
def delete(tracker_url: str, project_id: str):  
    """
    Delete a project.
    Deletes a project by its ID. This action is irreversible and will also delete all associated runs and sweeps.
    """
    try:
        response = send_request(tracker_url, "DELETE", f"projects/{project_id}", None)
    except Exception as e:
        click.echo(f"Error deleting project: {e}")
        return
    click.echo(f"Project deleted: {response}")

@cli.group()
def run():
    """Manage runs."""
    pass


@run.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.option('--project-id', type=int, required=True)
@click.option('--name', type=str, required=True)
@click.option('--config_path', type=str, default=None)
@click.option('--sweep-id', type=int, default=None)
def create(tracker_url: str, project_id: int, name: str, config_path: str | None, sweep_id: int | None):
    """Create a new run."""
    config = {}
    if config_path is not None:
        try:
            with open(config_path, 'r') as f:
                config = json.load(f)
        except Exception as e:
            click.echo(f"Error loading config from {config_path}: {e}")
            return
    try:
        response = send_request(tracker_url, "POST", "runs", {"project_id": project_id, "name": name, "config": config, "sweep_id": sweep_id})
    except Exception as e:
        click.echo(f"Error creating run: {e}")
        return
    click.echo(f"Run created: {response}")


@run.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.option('--project-id', type=int, default=None)
def list(tracker_url: str, project_id: int | None):
    """
    List runs.

    Optionally filter by project ID. Returns a list of runs with their IDs, names, statuses, and creation dates.
    """
    params = {"project_id": project_id} if project_id is not None else None
    try:
        response = send_request(tracker_url, "GET", "runs", params)
    except Exception as e:
        click.echo(f"Error listing runs: {e}")
        return
    click.echo(f"Runs: {response}")


@run.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.option('--run-id', type=int, required=True)
def delete(tracker_url: str, run_id: int):
    """Delete a run."""
    try:
        response = send_request(tracker_url, "DELETE", f"runs/{run_id}", None)
    except Exception as e:
        click.echo(f"Error deleting run: {e}")
        return
    click.echo(f"Run deleted: {response}")


@cli.group()
def sweep():
    """Manage sweeps."""
    pass


@sweep.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.option('--project-id', type=int, required=True)
@click.option('--name', type=str, required=True)
@click.option('--config_path', type=str, default=None)
def create(tracker_url: str, project_id: int, name: str, config_path: str | None):
    """Create a new sweep."""
    # Not implemented yet - placeholder for future sweep creation logic
    click.echo("Sweep creation not implemented yet.")


@sweep.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.option('--project-id', type=int, default=None)
def list(tracker_url: str, project_id: int | None):
    """
    List sweeps.

    Optionally filter by project ID. Returns a list of sweeps with their IDs, names, and creation dates.
    """
    # Not implemented yet - placeholder for future sweep listing logic
    click.echo("Sweep listing not implemented yet.")

@sweep.command()
@click.option('--tracker-url', type=str, default='http://localhost:8500')
@click.option('--sweep-id', type=int, required=True)
def delete(tracker_url: str, sweep_id: int):
    """Delete a sweep."""
    # Not implemented yet - placeholder for future sweep deletion logic
    click.echo("Sweep deletion not implemented yet.")


if __name__ == "__main__":
    cli()