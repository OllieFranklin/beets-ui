"""The API's error bodies, and the error codes each can carry.

Each code is defined once, here. The error that carries it
(``library/errors.py``, ``areas.py``) sets it with its message, and
``api/errors.py`` gives each code its HTTP status.
"""

from typing import Literal

from pydantic import BaseModel

ConfigDirProblem = Literal["config_dir_not_configured", "config_dir_not_found"]

LibraryProblem = Literal[
    "library_not_found",
    "library_schema_mismatch",
    "library_newer_than_beets",
    "library_migration_unsupported",
    "library_backup_failed",
    "library_migration_failed",
    "library_unreadable",
]

UnavailableReason = Literal[ConfigDirProblem, LibraryProblem]

AreaUnavailableReason = Literal[
    "music_dir_not_configured",
    "music_dir_not_found",
    "music_dir_not_writable",
    "inbox_dir_not_configured",
    "inbox_dir_not_found",
    "library_not_writable",
]

InboxUnavailableReason = Literal["inbox_dir_not_configured", "inbox_dir_not_found"]

ImportRefusal = Literal[
    "no_albums_chosen",
    "album_repeated",
    "album_not_in_inbox",
    "album_name_not_usable",
    "import_running",
    "cleanup_pending",
]

CreationUnavailableReason = Literal[
    "config_dir_not_configured",
    "config_dir_not_found",
    "config_dir_not_writable",
    "music_dir_not_configured",
    "music_dir_not_found",
    "music_dir_not_writable",
]

CreationRefusal = Literal["library_exists", "music_dir_not_empty"]

AnswerRefusal = Literal[
    "not_waiting",
    "album_not_current",
    "not_reviewing",
    "review_waiting",
    "revision_not_current",
    "candidate_not_found",
    "duplicate_action_required",
    "duplicate_action_not_needed",
    "blank_search",
    "invalid_release_id",
    "blank_tag",
    "invalid_number",
    "track_not_found",
    "tag_not_editable",
    "invalid_value",
    "copy_unreadable",
]

InvalidDataProblem = Literal["invalid_library_data"]

CreationFailure = Literal["library_creation_failed"]

ErrorCode = Literal[
    UnavailableReason,
    AreaUnavailableReason,
    InboxUnavailableReason,
    ImportRefusal,
    AnswerRefusal,
    CreationUnavailableReason,
    CreationRefusal,
    CreationFailure,
    InvalidDataProblem,
]
"""Every error code the API reports."""


class LibraryUnavailable(BaseModel):
    """The library cannot be opened. Nothing about its contents is known.

    Messages never include a host path; it is logged on the server.
    """

    error: UnavailableReason
    message: str


class InvalidLibraryData(BaseModel):
    """An item is not a valid track. No tracks are returned.

    ``item_id`` is null when the id itself is invalid, and ``field`` is null
    when the error is not about one field.
    """

    error: InvalidDataProblem
    message: str
    item_id: int | None
    field: str | None


class ImportUnavailable(BaseModel):
    """An import cannot start: a data area or the library is unavailable.
    Nothing was written.

    Messages never include a host path; it is logged on the server.
    """

    error: UnavailableReason | AreaUnavailableReason
    message: str


class InboxUnavailable(BaseModel):
    """The inbox cannot be listed: it is not configured, or not an accessible
    folder.

    Messages never include a host path; it is logged on the server.
    """

    error: InboxUnavailableReason
    message: str


class ImportRefused(BaseModel):
    """An import was not started. Nothing was written."""

    error: ImportRefusal
    message: str


class AnswerRefused(BaseModel):
    """An answer was refused. The import is unchanged: whatever waited still waits."""

    error: AnswerRefusal
    message: str


class LibraryCreationUnavailable(BaseModel):
    """A library cannot be created: a data area is unavailable. Nothing was
    written.

    Messages never include a host path; it is logged on the server.
    """

    error: CreationUnavailableReason
    message: str


class LibraryCreationRefused(BaseModel):
    """A library was not created, to avoid one in the wrong place: one exists
    already, or the music area already holds music. Nothing was written.
    """

    error: CreationRefusal
    message: str


class LibraryCreationFailed(BaseModel):
    """Building the library failed. Nothing was left behind."""

    error: CreationFailure
    message: str
