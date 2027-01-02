"""The steps of saving a review's edits, each with what to say if it fails
(``review_edits.py``).
"""

import logging
from contextlib import contextmanager
lazy from collections.abc import Generator

from beets.library.exceptions import FileOperationError

from beets_ui.library.reasons import exception_reason

logger = logging.getLogger(__name__)


class NotSavedError(Exception):
    """A step failed. The message names no host path."""

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


@contextmanager
def step(failure: str) -> Generator[None]:
    """Run a step. Anything it raises becomes ``failure``, with the reason."""
    try:
        yield
    except NotSavedError:
        raise
    except Exception as error:
        logger.exception("Saving a review's edits: %s", failure)
        msg = f"{failure} ({failure_reason(error)})"
        raise NotSavedError(msg) from error


def failure_reason(error: Exception) -> str:
    """Why ``error`` happened: the ``OSError`` behind Beets' own error, if any."""
    cause: BaseException | None = error
    while cause is not None:
        found = cause.reason if isinstance(cause, FileOperationError) else cause
        if isinstance(found, OSError) and found.strerror:
            return exception_reason(found)
        cause = cause.__cause__ or cause.__context__
    return exception_reason(error)
