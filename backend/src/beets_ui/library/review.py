"""The review of an album an import has just saved: every tag Beets manages,
read from the inbox original and from the library copy.

See engineering/import-review.md.
"""

import logging
import os
from dataclasses import dataclass
lazy from collections.abc import Callable, Sequence
lazy from pathlib import Path

from beets.library import Album, Item, ReadError
from pydantic import TypeAdapter, ValidationError

from beets_ui.library.editable_tags import EDITABLE_TAGS
from beets_ui.library.fields import AlbumNames, AlbumRelease, ItemPath
from beets_ui.library.paths import relative_report
from beets_ui.library.reasons import ExplainedError, exception_reason
from beets_ui.models.review import AlbumReview, ReviewedTrack, TagChange, TagComparison, TagValue
lazy from beets_ui.models.duplicates import DuplicateOutcome
lazy from beets_ui.models.import_results import TagsUsed
lazy from beets_ui.models.left_out import LeftOutFile

logger = logging.getLogger(__name__)

_NOT_COMPARED = frozenset({"lyrics"})
"""Tags left out of the review for now: lyrics come with the lyrics plugin."""

type _MaybeValue = TagValue | None
_VALUE = TypeAdapter[_MaybeValue](_MaybeValue, config={"strict": True})

type _Tags = dict[str, TagValue]
"""A file's tags that have a value."""


def _compared_tags() -> list[str]:
    """The tags Beets reads from a file and writes to it, by name."""
    return sorted(Item.writable_media_fields - _NOT_COMPARED)


def stored_value(holder: Album | Item, tag: str) -> TagValue | None:
    """``holder``'s value for ``tag``, as Beets has it."""
    try:
        return _VALUE.validate_python(holder.get(tag))
    except ValidationError:
        logger.exception("Tag %s of %r has a value the review cannot show", tag, holder)
        raise


def tag_value(item: Item, tag: str) -> TagValue | None:
    """``item``'s value for ``tag``, or None if Beets reads it as empty."""
    value = stored_value(item, tag)
    if value is None or value == "" or value == [] or value is False:
        return None
    if not isinstance(value, bool) and value == 0:
        return None
    return value


def _read(path: bytes, tags: list[str]) -> _Tags:
    item = Item.from_path(path)
    return {tag: value for tag in tags if (value := tag_value(item, tag)) is not None}


def _compare(tag: str, before: TagValue | None, now: TagValue | None) -> TagComparison | None:
    change: TagChange
    if before is None and now is None:
        return None
    if before is None:
        change = "added"
    elif now is None:
        change = "removed"
    else:
        change = "unchanged" if before == now else "changed"
    return TagComparison(tag=tag, before=before, now=now, change=change)


def _agreed(tags: Sequence[_Tags], tag: str) -> bool:
    """Whether every file has the same value for ``tag``, or none."""
    return len({repr(file.get(tag)) for file in tags}) <= 1


@dataclass(frozen=True)
class _Read:
    """A file that was read, with its tags."""

    tags: _Tags


@dataclass(frozen=True)
class _Unread:
    """A file that could not be read, and why: its tags are unknown, not empty."""

    reason: str


type _FileTags = _Read | _Unread


@dataclass(frozen=True)
class _BothRead:
    """A track whose original and copy were both read."""

    before: _Tags
    now: _Tags


class _TrackTags:
    """A track's original and copy, each read or not."""

    def __init__(self, original: bytes, copy: bytes, tags: list[str]) -> None:
        self.original: bytes = original
        self.copy: bytes = copy
        # The inbox may have changed since the album was read, and the copy
        # since it was written.
        self.before: _FileTags = _read_file(original, tags)
        self.now: _FileTags = _read_file(copy, tags)

    @property
    def both(self) -> _BothRead | None:
        """Its tags before and now, or None if either file was not read."""
        match self.before, self.now:
            case _Read(tags=before), _Read(tags=now):
                return _BothRead(before, now)
            case _:
                return None


def _error(tags: _FileTags) -> str | None:
    return tags.reason if isinstance(tags, _Unread) else None


def _read_file(path: bytes, tags: list[str]) -> _FileTags:
    """The tags of the file at ``path``, or why it could not be read."""
    try:
        return _Read(_read(path, tags))
    except ReadError as error:
        logger.exception("%s could not be read for the review", path)
        return _Unread(exception_reason(error))


@dataclass(frozen=True)
class SavedAlbum:
    """An album an import has just saved, as its review needs it."""

    number: int
    """Its number, as its question had it."""
    album: Album
    copies: Sequence[tuple[bytes, Item]]
    """Each inbox original, with the track in the library copied from it."""
    folders: list[str]
    left_out: list[LeftOutFile]
    duplicates: DuplicateOutcome | None
    tags: TagsUsed
    """Which tags it was added with: a release's, or its files' own."""


def album_review(
    saved: SavedAlbum, relative: Callable[[bytes], str], music_dir: Path, save_error: str | None
) -> AlbumReview:
    """The review of ``saved``. ``relative`` reports an inbox path as the API
    does, and ``music_dir`` is the music area as Beets has it, which each
    copy's path starts with. ``save_error`` is why its last edits were not saved.
    """
    tags = _compared_tags()
    tracks = [
        _TrackTags(original, ItemPath.model_validate(item).path, tags)
        for original, item in saved.copies
    ]
    album_level = frozenset(Album.item_keys)
    # A change is worked out only where both files were read.
    read = [both for track in tracks if (both := track.both) is not None]
    album_tags = [
        tag
        for tag in tags
        if tag in album_level
        and _agreed([both.before for both in read], tag)
        and _agreed([both.now for both in read], tag)
    ]
    first = read[0] if read else None
    names = AlbumNames.model_validate(saved.album)
    return AlbumReview(
        album=saved.number,
        album_id=names.id,
        album_artist=names.albumartist,
        album_title=names.album,
        # From the album as saved, not a file: a copy may be unreadable, and
        # files' own tags may carry an ID too, such as Picard writes.
        release_id=(AlbumRelease.model_validate(saved.album).mb_albumid or None)
        if saved.tags == "candidate"
        else None,
        track_count=len(tracks),
        folders=saved.folders,
        path=_folder([track.copy for track in tracks], music_dir),
        duplicates=saved.duplicates,
        tags=_comparisons(album_tags, first),
        editable=list(EDITABLE_TAGS),
        save_error=save_error,
        tracks=[
            ReviewedTrack(
                original=relative(track.original),
                path=relative_report(track.copy, music_dir),
                original_error=_error(track.before),
                copy_error=_error(track.now),
                tags=_comparisons([tag for tag in tags if tag not in album_tags], track.both),
            )
            for track in tracks
        ],
    )


def _comparisons(tags: list[str], track: _BothRead | None) -> list[TagComparison]:
    """How each of ``tags`` changed, or none if a file was not read."""
    if track is None:
        return []
    compared = (_compare(tag, track.before.get(tag), track.now.get(tag)) for tag in tags)
    return [comparison for comparison in compared if comparison is not None]


def _folder(copies: list[bytes], music_dir: Path) -> str:
    """The folder that holds every copy, relative to the music area."""
    if not copies:
        return "."
    # Decoded as Beets does, so that encoding them again gives back their bytes.
    folder = os.path.commonpath([Path(os.fsdecode(copy)).parent for copy in copies])
    return relative_report(os.fsencode(folder), music_dir)


def review_unavailable(album: Album, error: Exception) -> ExplainedError:
    """The failure to report when ``album``'s review cannot be built: it is
    saved, and its record deleted, so nothing will clean it up.
    """
    names = AlbumNames.model_validate(album)
    return ExplainedError(
        f"{names.albumartist} - {names.album} was added to the library, and stays "
        f"there, but its review could not be shown: {exception_reason(error)}"
    )
