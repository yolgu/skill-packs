"""Errors raised by the service functions."""


class NotFound(Exception):
    """The record does not exist, or the caller may not learn that it exists."""


class Forbidden(Exception):
    """The caller is known but lacks the permission the operation needs."""
