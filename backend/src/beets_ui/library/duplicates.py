"""The albums already in the library that an album being imported duplicates,
and the answer's decision about them.

Beets looks for duplicates with ``ImportTask.find_duplicates`` once the album
is answered, by the tags of the option chosen. While the album waits, each
option is tried the same way, writing nothing, so that the question can show
them and the answer can decide. See engineering/import-duplicates.md.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
lazy from collections.abc import Iterable, Sequence

from beets.importer import Action, DuplicateAction, ImportTask

# Only annotations use these, and annotations are never evaluated.
lazy from beets.autotag import AlbumMatch
lazy from beets.library import Album, Item, Library

from beets_ui.library.fields import AlbumNames, AlbumSummary, ItemFormat
from beets_ui.models.duplicates import AlbumName, DuplicateOutcome, ExistingAlbum
lazy from beets_ui.models.import_requests import DuplicateChoice


def duplicates_if_chosen(
    task: ImportTask, lib: Library, choice: AlbumMatch | Action
) -> list[ExistingAlbum]:
    """The albums in ``lib`` Beets would find as duplicates of ``task`` if
    ``choice`` were chosen, found by Beets' own ``find_duplicates``.

    The task's choice is set for the search, as Beets sets it once the album
    is answered, and put back after it. Nothing is written: Beets builds the
    album it queries with in memory only.
    """
    flag, match = task.choice_flag, task.match
    task.set_choice(choice)
    try:
        return [_existing(album) for album in task.find_duplicates(lib)]
    finally:
        task.choice_flag, task.match = flag, match


def _existing(album: Album) -> ExistingAlbum:
    fields = AlbumSummary.model_validate(album)
    items = list(album.items())
    return ExistingAlbum(
        album_id=fields.id,
        album_artist=fields.albumartist,
        album=fields.album,
        year=fields.year or None,
        track_count=len(items),
        formats=formats(items),
        added=datetime.fromtimestamp(fields.added, UTC) if fields.added > 0 else None,
    )


def formats(items: Iterable[Item]) -> list[str]:
    """The formats of ``items``, such as FLAC, each once, sorted."""
    return sorted({ItemFormat.model_validate(item).format for item in items})


def album_name(album: object) -> AlbumName:
    """A Beets ``Album``'s ID, album artist and title."""
    names = AlbumNames.model_validate(album)
    return AlbumName(album_id=names.id, album_artist=names.albumartist, album=names.album)


@dataclass(frozen=True)
class DuplicateDecision:
    """What the answer decided about the albums its option duplicated."""

    action: DuplicateChoice
    album_ids: frozenset[int]
    """The albums the question listed for the option, which the answer saw."""

    def resolve(self, found: Sequence[AlbumName]) -> DuplicateAction:
        """Beets' action for the duplicates it found once the album was
        answered: the one decided, unless it found an album the answer did
        not see, which is then skipped as a duplicate rather than guessed at.
        """
        if not {album.album_id for album in found} <= self.album_ids:
            return DuplicateAction.SKIP
        match self.action:
            case "replace":
                return DuplicateAction.REMOVE
            case "keep_both":
                return DuplicateAction.KEEP


def replaced_albums(outcome: DuplicateOutcome | None) -> list[AlbumName]:
    """The albums an album replaced when it was added: gone for good."""
    return [] if outcome is None or outcome.action != "replace" else outcome.albums
