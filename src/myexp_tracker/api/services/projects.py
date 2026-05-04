"""Business logic for project operations."""

from __future__ import annotations

from db.connection import get_connection
from services.models import format_project


def create_project(name: str, description: str) -> dict:
    """Create a new project in the database.

    Args:
        name: Project name (must be unique).
        description: Project description.

    Returns:
        Project response dict with id, name, description, created_at.

    Raises:
        Exception: If project name already exists or DB error occurs.
    """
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

    if row is None:
        raise RuntimeError("Failed to create project")

    return format_project(row)


def get_project(project_id: int) -> dict | None:
    """Retrieve a project by id.

    Args:
        project_id: Project ID.

    Returns:
        Project response dict, or None if not found.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, description, created_at FROM PROJECTS WHERE id = %s",
                (project_id,),
            )
            row = cur.fetchone()

    return format_project(row) if row else None


def list_projects() -> list[dict]:
    """List all projects ordered by creation time (newest first).

    Returns:
        List of project response dicts.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, description, created_at FROM PROJECTS ORDER BY created_at DESC"
            )
            rows = cur.fetchall()

    return [format_project(row) for row in rows]


def delete_project(project_id: int) -> bool:
    """Delete a project.

    Args:
        project_id: Project ID to delete.

    Returns:
        True if deleted, False if not found.

    Raises:
        Exception: If foreign key constraints prevent deletion.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM PROJECTS WHERE id = %s RETURNING id", (project_id,))
            row = cur.fetchone()

    return row is not None


def project_exists(project_id: int) -> bool:
    """Check if a project exists.

    Args:
        project_id: Project ID.

    Returns:
        True if exists, False otherwise.
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM PROJECTS WHERE id = %s", (project_id,))
            row = cur.fetchone()

    return row is not None
