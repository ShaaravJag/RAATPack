"""Errors whose message is shown to the engineer as it is written."""


class LibraryError(Exception):
    """The request cannot be done, and the message says why and what to do."""


class NotFound(LibraryError):
    """The thing asked for is not in this library."""
