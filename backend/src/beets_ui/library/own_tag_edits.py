"""Edits to a waiting album's own tags, kept apart from its files' tags until
the album is added with them.

The album's files (Beets' items, read from the inbox and held in memory)
keep the tags read from the files while it waits, so its candidates are
unchanged. The edits are applied to copies to show them, and to the items
themselves only when the album is added with them, as Beets' ``RETAG``. See
engineering/question-revisions.md#editing-the-files-own-tags.
"""

from dataclasses import dataclass, field
lazy from collections.abc import Sequence

from beets import config
from beets.importer import Action
from pydantic import MISSING

# Only annotations use this, and annotations are never evaluated.
lazy from beets.library import Item

from beets_ui.library.fields import AlbumArtists, EditableTags, ItemPath
from beets_ui.library.match_detail import align_album_fields
lazy from beets_ui.library.match_detail import Relative
lazy from beets_ui.models.import_requests import EditOwnTagsAnswer

type _Values = dict[str, str | int]
"""Tags by their Beets names, as Beets stores them: 0 for no number."""


@dataclass
class OwnTagEdits:
    """The edits made so far to a waiting album's own tags."""

    album: _Values = field(default_factory=dict[str, str | int])
    """Set on every track."""
    tracks: dict[str, _Values] = field(default_factory=dict[str, _Values])
    """By each file's path, as the question reports it."""

    def add(self, answer: EditOwnTagsAnswer) -> None:
        """Add the answer's edits to those made before. An answer is checked
        before it is handed over (``import_run.py``).
        """
        tags = answer.album_tags
        self.album.update(
            _given(
                {
                    "albumartist": _text(tags.albumartist),
                    "album": _text(tags.album),
                    "year": _number(tags.year),
                }
            )
        )
        for path, track in answer.tracks.items():
            self.tracks.setdefault(path, {}).update(
                _given(
                    {
                        "title": _text(track.title),
                        "artist": _text(track.artist),
                        "track": _number(track.track),
                        "disc": _number(track.disc),
                    }
                )
            )

    def edited(self, items: Sequence[Item], relative: Relative) -> list[Item] | None:
        """Copies of ``items`` as adding the album with the edits would store
        them, or None if the edits change nothing that adding the files' own
        tags would store.
        """
        aligned = [item.copy() for item in items]
        align_album_fields(Action.ASIS, aligned)
        edited = [item.copy() for item in aligned]
        self._apply(edited, relative)
        if all(_tags(new) == _tags(old) for new, old in zip(edited, aligned, strict=True)):
            return None
        return edited

    def apply(self, items: list[Item], relative: Relative) -> None:
        """Set the edits on ``items``, the album's own, to add it with them.

        The album artist and compilation flag are first set on every track as
        ``ASIS`` would set them, so that ``RETAG``, which takes the album
        artist from the first track, stores what the question showed. The
        tags that follow from an edited tag are set with it (``_follow``).
        """
        align_album_fields(Action.ASIS, items)
        self._apply(items, relative)

    def _apply(self, items: Sequence[Item], relative: Relative) -> None:
        for item in items:
            before = _tags(item)
            item.update(self.album)
            item.update(self.tracks.get(relative(ItemPath.model_validate(item).path), {}))
            _follow(item, before)


def _follow(item: Item, before: EditableTags) -> None:
    """Set the tags ``RETAG`` would otherwise write from ``item``'s files, or
    fill from its first track, though they no longer match the edited ones.
    """
    after = _tags(item)
    if after.year != before.year:
        # The files' month and day belong to the date the year replaced.
        item.update({"month": 0, "day": 0})
    if after.albumartist != before.albumartist:
        item.update({"comp": after.albumartist == config["va_name"].as_str()})
    if (
        after.albumartist != before.albumartist
        or not AlbumArtists.model_validate(item).albumartists
    ):
        # RETAG would fill an empty list from the first track's artist.
        item.update({"albumartists": [after.albumartist]})


def _tags(item: Item) -> EditableTags:
    return EditableTags.model_validate(item)


def _given(values: dict[str, str | int | MISSING]) -> _Values:
    return {tag: value for tag, value in values.items() if value is not MISSING}


def _text(value: str | MISSING) -> str | MISSING:
    return value if value is MISSING else value.strip()


def _number(value: int | MISSING | None) -> int | MISSING:
    return 0 if value is None else value
