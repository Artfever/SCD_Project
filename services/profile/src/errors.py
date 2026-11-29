"""Failures that become HTTP status codes."""


class NotFoundError(Exception):
    """The record does not exist, or belongs to another user (both are 404)."""


class ConflictError(Exception):
    """The record already exists."""


class InvalidError(Exception):
    """The request contradicts itself."""


class BadCredentialsError(Exception):
    """Wrong email or password. Never says which."""
