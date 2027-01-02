"""The import's refusals: of a request to start an import, and of an answer.

Each has its error code (``models/errors.py``) and a message that names no
host path.
"""

from typing import ClassVar, final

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
class NoAlbumsChosenError(ImportRefusedError):
    """The request names no album."""

    code = "no_albums_chosen"

    def __init__(self) -> None:
        super().__init__("Choose at least one album to import.")


@final
class AlbumRepeatedError(ImportRefusedError):
    """The request names an album more than once."""

    code = "album_repeated"

    def __init__(self, name: str) -> None:
        super().__init__(f"The album {name!r} is chosen more than once.")


@final
class AlbumNotInInboxError(ImportRefusedError):
    """No album starts in a folder of the inbox by that name, now."""

    code = "album_not_in_inbox"

    def __init__(self, name: str) -> None:
        super().__init__(f"The inbox has no album that starts in a folder {name!r}.")


@final
class AlbumNameNotUsableError(ImportRefusedError):
    """An album starts in a folder that can't be found by the name reported
    for it, such as one that is not valid UTF-8.
    """

    code = "album_name_not_usable"

    def __init__(self, name: str) -> None:
        super().__init__(f"The folder {name!r} has a name that is not valid text: rename it.")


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
class NotReviewingError(ImportAnswerRefusedError):
    """A keep or remove answer, while the album waiting has not been added
    yet: it waits for its question's answer.
    """

    code = "not_reviewing"

    def __init__(self) -> None:
        super().__init__(
            "No album is waiting in its review: the album waiting has not been added yet."
        )


@final
class ReviewWaitingError(ImportAnswerRefusedError):
    """An answer to an album's question, while an album waits in its review:
    it is in the library already, and can only be kept or removed.
    """

    code = "review_waiting"

    def __init__(self) -> None:
        super().__init__(
            "The album waiting is in the library already, in its review: keep it or remove it."
        )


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


@final
class RevisionNotCurrentError(ImportAnswerRefusedError):
    """The answer adds the album as an earlier revision of its question
    showed it: its candidates, or its files after a rescan, have changed
    since.
    """

    code = "revision_not_current"

    def __init__(self, revision: int, current: int) -> None:
        super().__init__(
            f"The album's candidates have changed since revision {revision}; "
            f"they are at revision {current}. Choose again."
        )


@final
class BlankSearchError(ImportAnswerRefusedError):
    """A search left the artist or the album blank. Beets searches only with both."""

    code = "blank_search"

    def __init__(self) -> None:
        super().__init__("Give both an artist and an album to search for.")


@final
class InvalidReleaseIdError(ImportAnswerRefusedError):
    """No metadata source can read the text given as a release ID or link."""

    code = "invalid_release_id"

    def __init__(self) -> None:
        super().__init__(
            "That is not a MusicBrainz release ID or link, such as "
            "https://musicbrainz.org/release/<ID>."
        )


def _tag_place(path: str | None) -> str:
    return "the album" if path is None else f"the track of {path!r}"


@final
class BlankTagError(ImportAnswerRefusedError):
    """An edit leaves blank a tag that can't be: the album artist, the
    album's title, or a track's title or artist.
    """

    code = "blank_tag"

    def __init__(self, tag: str, path: str | None) -> None:
        super().__init__(f"The {tag} of {_tag_place(path)} can't be blank.")


@final
class InvalidNumberError(ImportAnswerRefusedError):
    """An edit gives a year, track or disc number below 1 or above its
    maximum.
    """

    code = "invalid_number"

    def __init__(self, tag: str, maximum: int, path: str | None) -> None:
        super().__init__(
            f"The {tag} of {_tag_place(path)} must be a whole number from 1 to {maximum}, or empty."
        )


@final
class TrackNotFoundError(ImportAnswerRefusedError):
    """An edit names a file the waiting album does not have."""

    code = "track_not_found"

    def __init__(self, path: str) -> None:
        super().__init__(f"The album has no track from the file {path!r}.")
