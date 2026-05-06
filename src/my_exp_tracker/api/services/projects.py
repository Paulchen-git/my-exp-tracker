"""Business logic for project operations.

Enforces business invariants:
- Project names must be unique
- Projects can only be deleted if not referenced by runs (foreign key constraint)
"""

from __future__ import annotations

import logging

import psycopg2  # type: ignore[import-not-found]
from db.connection import get_connection, get_cursor

from services.errors import ConflictError
from services.services import format_project

logger = logging.getLogger(__name__)


def create_project(name: str, description: str) -> dict:
    """Create a new project in the database.

    Enforces:
    - Project name must be unique
    - Creates project in a single, atomic transaction

    Args:
        name: Project name (must be unique).
        description: Project description.

    Returns:
        Project response dict with id, name, description, created_at.

    Raises:
        ConflictError: If project name already exists.
    """
    with get_connection() as conn:
        with get_cursor(conn) as cur:
            try:
                cur.execute(
                    """
                    INSERT INTO PROJECTS(name, description)
                    VALUES (%s, %s)
                    RETURNING id, name, description, created_at
                    """,
                    (name, description),
                )
                row = cur.fetchone()
            except psycopg2.IntegrityError as e:
                logger.warning(
                    "create_project: unique constraint violation",
                    extra={"project_name": name, "error": str(e)},
                )
                raise ConflictError(f"Project name '{name}' already exists")

    if row is None:
        logger.error(
            "create_project: database insert failed",
            extra={"project_name": name},
        )
        raise RuntimeError("Failed to create project")

    result = format_project(row)
    logger.info(
        "create_project: success",
        extra={"project_id": result["id"], "project_name": name},
    )
    return result


def get_project(project_id: int) -> dict | None:
    """Retrieve a project by id.

    Args:
        project_id: Project ID.

    Returns:
        Project response dict, or None if not found.
    """
    with get_connection() as conn:
        with get_cursor(conn) as cur:
            cur.execute(
                "SELECT id, name, description, created_at FROM PROJECTS WHERE id = %s",
                (project_id,),
            )
            row = cur.fetchone()

    result = format_project(row) if row else None
    logger.debug("get_project", extra={"project_id": project_id, "found": result is not None})
    return result


def list_projects() -> list[dict]:
    """List all projects ordered by creation time (newest first).

    Returns:
        List of project response dicts.
    """
    with get_connection() as conn:
        with get_cursor(conn) as cur:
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
        ConflictError: If foreign key constraints prevent deletion (project has runs).
    """
    with get_connection() as conn:
        with get_cursor(conn) as cur:
            try:
                cur.execute("DELETE FROM PROJECTS WHERE id = %s RETURNING id", (project_id,))
                row = cur.fetchone()
            except psycopg2.IntegrityError as e:
                logger.warning(
                    "delete_project: foreign key constraint violation",
                    extra={"project_id": project_id, "error": str(e)},
                )
                raise ConflictError(
                    f"Cannot delete project {project_id}: it has associated runs"
                )

    deleted = row is not None
    if deleted:
        logger.info("delete_project: success", extra={"project_id": project_id})
    else:
        logger.warning("delete_project: project not found", extra={"project_id": project_id})

    return deleted


def project_exists(project_id: int) -> bool:
    """Check if a project exists.

    Args:
        project_id: Project ID.

    Returns:
        True if exists, False otherwise.
    """
    with get_connection() as conn:
        with get_cursor(conn) as cur:
            cur.execute("SELECT 1 FROM PROJECTS WHERE id = %s", (project_id,))
            row = cur.fetchone()

    return row is not None