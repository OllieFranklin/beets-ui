"""What each option for a waiting album would store, worked out without
writing anything.

Each option is applied, as Beets applies it when the album is added, to
in-memory copies of the album's files (``Item.copy``), which are never
stored or written. See engineering/match-detail.md.
"""

lazy from collections.abc import Callable, Sequence

from beets.importer import Action, ImportTask
from beets.library import Album

# Only annotations use these, and annotations are never evaluated.
lazy from beets.autotag import AlbumMatch
lazy from beets.library import Item

from beets_ui.library.fields import (
    AlbumInfo,
    AlbumTagValues,
    Distance,
    ItemMedia,
    ItemPath,
    TrackPlace,
)
from beets_ui.models.candidates import Candidate
from beets_ui.models.match_detail import (
    AlbumTag,
    AlbumTagChange,
    FileChange,
    MatchDetail,
    NumberChange,
    Penalty,
    ReleaseTrack,
    TextChange,
)
lazy from beets_ui.models.candidates import CandidateOrigin
lazy from beets_ui.models.duplicates import ExistingAlbum

type Relative = Callable[[bytes], str]
"""A file's path as the API reports it."""

type _AlbumTags = dict[AlbumTag, str | None]


def own_tags_detail(
    items: Sequence[Item], relative: Relative, edited: Sequence[Item] | None = None
) -> MatchDetail:
    """What adding the album with its files' own tags would store: nothing
    changes (``ASIS``), or, if they were edited, the ``edited`` copies of
    ``items``, as Beets would add them (``RETAG``).
    """
    before = _own_album_tags(items)
    after, stored = before, items
    if edited is not None:
        copies = [item.copy() for item in edited]
        align_album_fields(Action.RETAG, copies)
        after, stored = _album_tags(_album(copies), copies[0]), edited
    files = [
        _file_change(relative, item, new, track_length=None)
        for item, new in zip(items, stored, strict=True)
    ]
    return MatchDetail(
        album_tags=_album_changes(before, after),
        files=files,
        tracks_without_file=[],
        files_without_track=[],
    )


def release_candidate(
    match: AlbumMatch,
    items: Sequence[Item],
    relative: Relative,
    origin: CandidateOrigin,
    duplicates: list[ExistingAlbum],
) -> Candidate:
    """A release offered for the album whose files are ``items``, found as
    ``origin`` says, with what adding the album with it (``APPLY``) would
    store, and the albums already in the library it would duplicate.
    """
    info = AlbumInfo.model_validate(match.info)
    distance = Distance.model_validate(match.distance).distance
    return Candidate(
        artist=info.artist,
        album=info.album,
        year=info.year,
        track_count=len(info.tracks),
        match=round((1 - distance) * 100, 1),
        data_source=info.data_source,
        label=info.label,
        country=info.country,
        media=info.media,
        catalog_number=info.catalognum,
        penalties=[
            Penalty(name=name, value=round(value * 100, 1))
            for name, value in match.distance.items()
        ],
        detail=_candidate_detail(match, items, relative),
        origin=origin,
        duplicates=duplicates,
    )


def _candidate_detail(match: AlbumMatch, items: Sequence[Item], relative: Relative) -> MatchDetail:
    # As ``AlbumMatch.apply_metadata``, on copies of the matched files.
    applied: dict[Item, Item] = {}
    for item, data in match.merged_pairs:
        copy = item.copy()
        if match.from_scratch(None):
            copy.clear()
        copy.update(data)
        applied[item] = copy
    # Beets aligns the album's tags across every file of the task, matched or not.
    align_album_fields(
        Action.APPLY, [applied[item] if item in applied else item.copy() for item in items]
    )
    # A release whose tracks no file matches would fail Beets' add, but its
    # question is still shown: its album is then built from the files.
    imported = list(applied.values()) or [item.copy() for item in items]
    album = _album(imported)
    # As ``AlbumMatch.apply_album_metadata``, once the album is added.
    album.update(match.info.item_data)
    files = [
        _file_change(relative, item, copy, track_length=TrackPlace.model_validate(track).length)
        for (item, track), copy in zip(match.mapping.items(), applied.values(), strict=True)
    ]
    files.sort(key=lambda file: (file.disc.after or 0, file.track.after or 0))
    return MatchDetail(
        album_tags=_album_changes(_own_album_tags(items), _album_tags(album, imported[0])),
        files=files,
        tracks_without_file=[
            _release_track(TrackPlace.model_validate(track.merge_with_album(match.info)))
            for track in match.extra_tracks
        ],
        files_without_track=[
            relative(ItemPath.model_validate(item).path) for item in match.extra_items
        ],
    )


def _own_album_tags(items: Sequence[Item]) -> _AlbumTags:
    copies = [item.copy() for item in items]
    align_album_fields(Action.ASIS, copies)
    return _album_tags(_album(copies), copies[0])


def align_album_fields(action: Action, items: list[Item]) -> None:
    """Beets' ``ImportTask.align_album_level_fields`` for ``action``, on
    ``items``: a task that is never run holds them.
    """
    task = ImportTask(None, None, items)
    task.choice_flag = action
    task.align_album_level_fields()


def _album(items: Sequence[Item]) -> Album:
    """The album ``Library.add_album`` would create for ``items``, never stored."""
    album = Album()
    album.update({key: items[0][key] for key in Album.item_keys})
    return album


def _album_tags(album: Album, first: Item) -> _AlbumTags:
    values = AlbumTagValues.model_validate(album)
    return {
        "albumartist": _text(values.albumartist),
        "album": _text(values.album),
        "year": None if values.year == 0 else str(values.year),
        "label": _text(values.label),
        "country": _text(values.country),
        "media": _text(ItemMedia.model_validate(first).media),
        "albumdisambig": _text(values.albumdisambig),
        "catalognum": _text(values.catalognum),
    }


def _album_changes(before: _AlbumTags, after: _AlbumTags) -> list[AlbumTagChange]:
    return [
        AlbumTagChange(tag=tag, before=value, after=after[tag], changed=value != after[tag])
        for tag, value in before.items()
    ]


def _file_change(
    relative: Relative, before: Item, after: Item, track_length: float | None
) -> FileChange:
    old = TrackPlace.model_validate(before)
    new = TrackPlace.model_validate(after)
    return FileChange(
        path=relative(ItemPath.model_validate(before).path),
        disc=_number_change(old.disc, new.disc),
        track=_number_change(old.track, new.track),
        title=_text_change(old.title, new.title),
        artist=_text_change(old.artist, new.artist),
        length=old.length or 0.0,
        track_length=track_length,
    )


def _release_track(place: TrackPlace) -> ReleaseTrack:
    return ReleaseTrack(
        disc=_number(place.disc),
        track=_number(place.track),
        title=_text(place.title),
        length=place.length,
    )


def _text(value: str | None) -> str | None:
    return value or None


def _number(value: int | None) -> int | None:
    return value or None


def _text_change(before: str | None, after: str | None) -> TextChange:
    old, new = _text(before), _text(after)
    return TextChange(before=old, after=new, changed=old != new)


def _number_change(before: int | None, after: int | None) -> NumberChange:
    old, new = _number(before), _number(after)
    return NumberChange(before=old, after=new, changed=old != new)
