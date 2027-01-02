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
        edited = [item.copy() for item in items]
        self._edit(edited, relative)
        if all(_tags(new) == _tags(old) for new, old in zip(edited, aligned, strict=True)):
            return None
        return edited

    def apply(self, items: list[Item], relative: Relative) -> None:
        """Set the edits on ``items``, the album's own, to add it with them."""
        self._edit(items, relative)

    def _edit(self, items: list[Item], relative: Relative) -> None:
        """Set on ``items`` every tag that adding them with the edits stores.

        The tracks' edits come first, then the album artist is set on every
        track as ``ASIS`` would set it, so that, where the files have none,
        it is worked out from the edited track artists, and various artists
        are still recognised. Then the album's edits, then the tags that
        follow from a changed one (``_follow``). ``RETAG`` aligns nothing
        more (``AlbumTask.align_album_level_fields``), so what the question
        shows is what is stored.
        """
        files = [_tags(item) for item in items]
        for item in items:
            item.update(self.tracks.get(relative(ItemPath.model_validate(item).path), {}))
        align_album_fields(Action.ASIS, items)
        for item, file in zip(items, files, strict=True):
            item.update(self.album)
            _follow(item, file)


_ARTIST_DETAILS = ("sort", "credit")
"""The tags beside an artist that repeat its name in another form."""


def _follow(item: Item, file: EditableTags) -> None:
    """Set the tags that would otherwise still say what ``item``'s file did,
    though the edited or aligned tags they follow no longer do.
    """
    now = _tags(item)
    if now.year != file.year:
        # The file's month and day belong to the date the year replaced.
        item.update({"month": 0, "day": 0})
    if now.artist != file.artist:
        item.update(_artist_tags("artist", now.artist))
    # On every track, whatever its file said, or the alignment guessed from
    # the files' album artists before the edits.
    item.update({"comp": now.albumartist == config["va_name"].as_str()})
    if now.albumartist != file.albumartist:
        item.update(_artist_tags("albumartist", now.albumartist))
    elif not AlbumArtists.model_validate(item).albumartists:
        item.update({"albumartists": _names(now.albumartist)})


def _names(name: str) -> list[str]:
    """A multi-valued artist tag holding ``name`` alone, or nothing for no name."""
    return [name] if name else []


def _artist_tags(tag: str, name: str) -> dict[str, object]:
    """An artist tag of Beets' (``artist`` or ``albumartist``) set to
    ``name``, with its multi-valued tag holding ``name`` alone, and the
    tags that named the one it replaced (sort, credit and MusicBrainz IDs)
    cleared.
    """
    mb_id = "mb_artistid" if tag == "artist" else "mb_albumartistid"
    return {
        f"{tag}s": _names(name),
        **{f"{tag}_{detail}": "" for detail in _ARTIST_DETAILS},
        **{f"{tag}s_{detail}": [] for detail in _ARTIST_DETAILS},
        mb_id: "",
        f"{mb_id}s": [],
    }


def _tags(item: Item) -> EditableTags:
    return EditableTags.model_validate(item)


def _given(values: dict[str, str | int | MISSING]) -> _Values:
    return {tag: value for tag, value in values.items() if value is not MISSING}


def _text(value: str | MISSING) -> str | MISSING:
    return value if value is MISSING else value.strip()


def _number(value: int | MISSING | None) -> int | MISSING:
    return 0 if value is None else value
