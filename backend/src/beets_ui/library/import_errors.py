"""The import's refusals: of a request to start an import, and of an answer.

Each has its error code (``models/errors.py``) and a message that names no
host path.
"""

from typing import ClassVar, Literal, final

from beets_ui.library.errors import CodedError
lazy from beets_ui.models.errors import AnswerRefusal, ImportRefusal


class ImportRefusedError(CodedError, abstract=True):
    """An import was not started. Nothing was written. The message names no
    host path.
    """

    code: ClassVar[ImportRefusal]

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


@final
class ImportRunningError(ImportRefusedError):
    """Another import is running. One import runs at a time."""

    code = "import_running"

    def __init__(self) -> None:
        super().__init__("Another import is running. Wait until it has finished.")


@final
class ImportCleanupPendingError(ImportRefusedError):
    """An album an earlier import left half-imported has not been cleaned up:
    its cleanup failed. A restart tries again. Imported again before that, it
    would be found as a duplicate of the broken album.
    """

    code = "cleanup_pending"

    def __init__(self) -> None:
        message = (
            "An album an earlier import left half-imported could not be cleaned up, "
            "so it would be found as a duplicate. The import's status says why. "
            "Restart beets-ui to try again."
        )
        super().__init__(message)


@final
class InvalidImportFolderError(ImportRefusedError):
    """The folder to import is not a folder inside the inbox, by its name:
    it is absolute, contains ``..``, or resolves outside the inbox.
    """

    code = "invalid_folder"

    def __init__(self, problem: Literal["absolute", "parent", "outside"]) -> None:
        match problem:
            case "absolute":
                reason = "it is an absolute path"
            case "parent":
                reason = "it contains '..'"
            case "outside":
                reason = "it resolves to a folder outside the inbox"
        super().__init__(f"The folder must be inside the inbox, given relative to it: {reason}.")


@final
class ImportFolderNotFoundError(ImportRefusedError):
    """The inbox has no folder by that name."""

    code = "folder_not_found"

    def __init__(self, folder: str) -> None:
        super().__init__(f"The inbox has no folder {folder!r}.")


class ImportAnswerRefusedError(CodedError, abstract=True):
    """An answer to an import's question was refused. The import is unchanged:
    whatever was waiting still waits.
    """

    code: ClassVar[AnswerRefusal]

    def __init__(self, message: str) -> None:
        self.message: str = message
        super().__init__(message)


@final
class NotWaitingError(ImportAnswerRefusedError):
    """No import is waiting for an answer."""

    code = "not_waiting"

    def __init__(self) -> None:
        super().__init__("No import is waiting for an answer.")


@final
class AlbumNotCurrentError(ImportAnswerRefusedError):
    """The answer is for an album other than the one waiting."""

    code = "album_not_current"

    def __init__(self, album: int, current: int) -> None:
        super().__init__(f"Album {album} is not waiting for an answer; album {current} is.")


@final
class CandidateNotFoundError(ImportAnswerRefusedError):
    """The waiting album has no candidate with that index."""

    code = "candidate_not_found"

    def __init__(self, candidate: int, count: int) -> None:
        super().__init__(f"The album has no candidate {candidate}; it has {count}.")


@final
class DuplicateActionRequiredError(ImportAnswerRefusedError):
    """The chosen option has albums already in the library as duplicates, and
    the answer does not say whether to replace them or keep both.
    """

    code = "duplicate_action_required"

    def __init__(self, count: int) -> None:
        albums = "an album" if count == 1 else f"{count} albums"
        super().__init__(
            f"The library already has {albums} this option duplicates. "
            "Give duplicate_action: replace or keep_both, or skip the album."
        )


@final
class DuplicateActionNotNeededError(ImportAnswerRefusedError):
    """The answer gives a duplicate action, but the chosen option has no
    albums already in the library as duplicates.
    """

    code = "duplicate_action_not_needed"

    def __init__(self) -> None:
        super().__init__(
            "The library has no album this option duplicates, so it takes no duplicate_action."
        )
