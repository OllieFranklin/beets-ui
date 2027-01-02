"""The refusals of an answer that edits tags: the files' own before the album
is added, or any in its review. Each leaves everything unchanged.
"""

from typing import final

from beets_ui.library.import_errors import ImportAnswerRefusedError
lazy from beets_ui.models.review import EditableTag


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


@final
class TagNotEditableError(ImportAnswerRefusedError):
    """A review's edit names a tag that does not exist, can't be edited, or
    belongs to the album rather than a track, or the other way round.
    """

    code = "tag_not_editable"

    def __init__(self, tag: str, path: str | None) -> None:
        super().__init__(f"The tag {tag!r} can't be edited on {_tag_place(path)}.")


@final
class InvalidValueError(ImportAnswerRefusedError):
    """A review's edit gives a tag a value of the wrong kind, or a number
    outside its range.
    """

    code = "invalid_value"

    def __init__(self, tag: EditableTag, path: str | None) -> None:
        match tag.kind:
            case "text":
                needs = "text"
            case "list":
                needs = "a list of texts"
            case "yes_no":
                needs = "true or false"
            case "whole_number":
                needs = f"a whole number from {tag.minimum:g} to {tag.maximum:g}"
            case "decimal":
                needs = f"a number from {tag.minimum:g} to {tag.maximum:g}"
        super().__init__(f"The {tag.tag} of {_tag_place(path)} must be {needs}, or null.")


@final
class CopyUnreadableError(ImportAnswerRefusedError):
    """A review's edits while one of the album's copies can't be read: what
    it holds is unknown, and it could not be written.
    """

    code = "copy_unreadable"

    def __init__(self, path: str) -> None:
        super().__init__(f"The copy {path!r} can't be read, so the album's tags can't be edited.")
