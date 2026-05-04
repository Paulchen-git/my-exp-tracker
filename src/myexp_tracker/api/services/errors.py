"""Domain-specific exception hierarchy for business logic validation.

This module defines explicit exceptions for business logic violations,
enabling:
- Type-safe error handling in services
- Precise HTTP response mapping in routes
- Clear semantics of error conditions
"""

from __future__ import annotations


class DomainError(Exception):
    """Base exception for business logic violations.
    
    Maps to HTTP 400 Bad Request by default.
    Subclasses may override to provide different HTTP status codes.
    """

    http_status: int = 400

    def __init__(self, message: str):
        """Initialize domain error.
        
        Args:
            message: Human-readable error description.
        """
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    """Resource does not exist.
    
    Maps to HTTP 404 Not Found.
    """

    http_status: int = 404


class ConflictError(DomainError):
    """Resource state conflicts with request (e.g., unique constraint violation).
    
    Maps to HTTP 409 Conflict.
    """

    http_status: int = 409


class InvalidStateTransitionError(DomainError):
    """Requested state transition is not allowed.
    
    Maps to HTTP 400 Bad Request.
    Used for invariant violations in finite state machines (e.g., run status transitions).
    """

    http_status: int = 400


class InvalidOperationError(DomainError):
    """Operation cannot be performed on the current resource state.
    
    Maps to HTTP 400 Bad Request.
    More general than InvalidStateTransitionError for non-FSM constraints.
    """

    http_status: int = 400


class ConstraintViolationError(DomainError):
    """Business constraint is violated (e.g., metric logged after run completion).
    
    Maps to HTTP 400 Bad Request.
    """

    http_status: int = 400
