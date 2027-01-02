"""Why an operation failed, without the host paths its error may name.

The API reports these. The server log has the full error.
"""

from beets_ui.library.errors import (
    LibraryError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
)


class ExplainedError(Exception):
    """A failure whose message is written for the owner and names no host
    path, so the API reports it as it is, rather than only its type.
    """

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


def os_reason(error: OSError) -> str:
    """The reason for ``error``, without the path it names."""
    return error.strerror or type(error).__name__


def exception_reason(error: Exception) -> str:
    """``error``'s type, and an ``OSError``'s reason: Beets' and plugins'
    messages may name a host path, so only those are reported.
    """
    if isinstance(error, OSError) and error.strerror:
        return f"{type(error).__name__}: {error.strerror}"
    return type(error).__name__


def library_reason(error: LibraryError) -> str:
    """The reason for ``error``, without the library's path that it names."""
    match error:
        case LibraryUnreadableError():
            return error.reason
        case LibrarySchemaMismatchError():
            return "; ".join(error.differences)
        case _:
            return type(error).__name__
