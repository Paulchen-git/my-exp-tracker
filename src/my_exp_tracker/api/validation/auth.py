"""API authentication validation.

Provides token extraction and validation from HTTP headers.
"""

from __future__ import annotations


class AuthenticationError(Exception):
    """Raised when authentication fails."""

    pass


def extract_token(authorization_header: str | None) -> str:
    """Extract Bearer token from Authorization header.

    Args:
        authorization_header: The Authorization header value.

    Returns:
        The extracted token.

    Raises:
        AuthenticationError: If header is missing or malformed.

    Examples:
        >>> extract_token("Bearer my-secret-token")
        'my-secret-token'
        >>> extract_token(None)
        Traceback (most recent call last):
            ...
        AuthenticationError: Missing Authorization header
    """
    if not authorization_header:
        raise AuthenticationError("Missing Authorization header")

    parts = authorization_header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AuthenticationError(
            "Invalid Authorization header. Expected: 'Bearer <token>'"
        )

    return parts[1]
