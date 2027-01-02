"""What each option in an album's question would change: its penalties, the
album's tags and each file's track (engineering/match-detail.md).

Albums are looked up in the fake metadata source (tests/conftest.py), which
offers the releases in tests.fake_releases.RELEASES: for the Pastel Blues files a
close match, a release with a track that has no file, and a poor match, in
that order.
"""

from pydantic import TypeAdapter

from beets_ui.library.sqlite import read_only_connection
from beets_ui.models.match_detail import (
    AlbumTagChange,
    FileChange,
    MatchDetail,
    NumberChange,
    ReleaseTrack,
    TextChange,
)
from tests.fake_releases import SHORT_RELEASE
from tests.importing import Areas, answer_kept, answer_settled, files, start_waiting
from tests.inbox_builder import InboxFile, build_inbox
from tests.seed import PASTEL_BLUES
lazy from beets_ui.models.imports import AlbumQuestion

CLOSE_MATCH, EXPANDED, POOR_MATCH = 0, 1, 2

BE_MY_HUSBAND = f"{PASTEL_BLUES}/01 Be My Husband.flac"
NOBODY_KNOWS = f"{PASTEL_BLUES}/02 Nobody Knows You When You're Down and Out.mp3"

_AlbumRow = TypeAdapter(list[tuple[str, str, int, str, str, str, str]])
_ItemRows = TypeAdapter(list[tuple[int, int, str, str]])


def _waiting_question(areas: Areas, folder: str) -> AlbumQuestion:
    with areas.client() as client:
        question = start_waiting(client, folder).question
        _ = answer_kept(client, {"action": "stop", "album": question.album})
    return question


def _same(value: str | None) -> TextChange:
    return TextChange(before=value, after=value, changed=False)


def _changed_tags(detail: MatchDetail) -> dict[str, tuple[str | None, str | None]]:
    return {tag.tag: (tag.before, tag.after) for tag in detail.album_tags if tag.changed}


def test_the_close_match_changes_the_title_the_release_spells_differently(areas: Areas) -> None:
    question = _waiting_question(areas, PASTEL_BLUES)

    close = question.candidates[CLOSE_MATCH]
    assert close.penalties == []
    assert _changed_tags(close.detail) == {"label": (None, "Philips")}
    assert [(file.path, file.track.after, file.title) for file in close.detail.files] == [
        (BE_MY_HUSBAND, 1, _same("Be My Husband")),
        (
            NOBODY_KNOWS,
            2,
            TextChange(
                before="Nobody Knows You When You're Down and Out",
                after="Nobody Knows You When You\u2019re Down and Out",
                changed=True,
            ),
        ),
    ]
    assert close.detail.tracks_without_file == []
    assert close.detail.files_without_track == []


def test_a_release_with_an_extra_track_lists_it_as_having_no_file(areas: Areas) -> None:
    question = _waiting_question(areas, PASTEL_BLUES)

    expanded = question.candidates[EXPANDED].detail
    assert expanded.tracks_without_file == [
        ReleaseTrack(disc=1, track=3, title="Sinnerman", length=None)
    ]
    assert [file.path for file in expanded.files] == [BE_MY_HUSBAND, NOBODY_KNOWS]
    assert _changed_tags(expanded) == {"year": ("1965", "2006"), "label": (None, "Verve")}
    assert [penalty.name for penalty in question.candidates[EXPANDED].penalties] == [
        "year",
        "missing_tracks",
    ]


def test_the_penalties_are_listed_largest_first_and_make_up_the_score(areas: Areas) -> None:
    question = _waiting_question(areas, PASTEL_BLUES)

    poor = question.candidates[POOR_MATCH]
    assert [penalty.name for penalty in poor.penalties] == ["tracks", "album", "year"]
    values = [penalty.value for penalty in poor.penalties]
    assert values == sorted(values, reverse=True)
    assert abs(sum(values) - (100 - poor.match)) < 0.2


def test_a_file_the_release_has_no_track_for_is_listed(areas: Areas) -> None:
    build_inbox(
        areas.inbox / "Trio",
        [
            InboxFile(
                f"0{number} {title}.mp3",
                "mp3",
                title=title,
                artist=SHORT_RELEASE.artist,
                album=SHORT_RELEASE.album,
                track=number,
            )
            for number, title in enumerate(("One", "Two", "Three"), start=1)
        ],
    )

    question = _waiting_question(areas, "Trio")

    [short] = question.candidates
    assert short.detail.files_without_track == ["Trio/03 Three.mp3"]
    assert [file.path for file in short.detail.files] == ["Trio/01 One.mp3", "Trio/02 Two.mp3"]
    assert short.detail.tracks_without_file == []
    assert [file.path for file in question.own_tags.files] == [
        "Trio/01 One.mp3",
        "Trio/02 Two.mp3",
        "Trio/03 Three.mp3",
    ]


def test_the_files_own_tags_change_nothing(areas: Areas) -> None:
    question = _waiting_question(areas, PASTEL_BLUES)

    own = question.own_tags
    assert own.album_tags == [
        AlbumTagChange(tag="albumartist", before="Nina Simone", after="Nina Simone", changed=False),
        AlbumTagChange(tag="album", before="Pastel Blues", after="Pastel Blues", changed=False),
        AlbumTagChange(tag="year", before="1965", after="1965", changed=False),
        *(
            AlbumTagChange(tag=tag, before=None, after=None, changed=False)
            for tag in ("label", "country", "media", "albumdisambig", "catalognum")
        ),
    ]
    unchanged = NumberChange(before=None, after=None, changed=False)
    assert [file.model_copy(update={"length": 0.0}) for file in own.files] == [
        FileChange(
            path=BE_MY_HUSBAND,
            disc=unchanged,
            track=NumberChange(before=1, after=1, changed=False),
            title=_same("Be My Husband"),
            artist=_same("Nina Simone"),
            length=0.0,
            track_length=None,
        ),
        FileChange(
            path=NOBODY_KNOWS,
            disc=unchanged,
            track=NumberChange(before=2, after=2, changed=False),
            title=_same("Nobody Knows You When You're Down and Out"),
            artist=_same("Nina Simone"),
            length=0.0,
            track_length=None,
        ),
    ]
    assert all(file.length > 0 for file in own.files)
    assert own.tracks_without_file == []
    assert own.files_without_track == []


def _stored(areas: Areas) -> tuple[dict[str, str | None], list[tuple[int, int, str, str]]]:
    """The imported album's tags and its tracks' disc, number, title and
    media, as the library stores them, with empty values as the question
    gives them.
    """
    with read_only_connection(areas.library) as conn:
        [album] = _AlbumRow.validate_python(
            conn.execute(
                "SELECT albumartist, album, year, label, country, albumdisambig, catalognum"
                " FROM albums"
            ).fetchall()
        )
        items = _ItemRows.validate_python(
            conn.execute(
                "SELECT disc, track, title, media FROM items WHERE album_id IS NOT NULL"
                " ORDER BY disc, track"
            ).fetchall()
        )
    names = ("albumartist", "album", "year", "label", "country", "albumdisambig", "catalognum")
    tags: dict[str, str | None] = {
        name: (str(value) if value else None) for name, value in zip(names, album, strict=True)
    }
    tags["media"] = items[0][3] or None
    return tags, items


def _shown(detail: MatchDetail) -> tuple[dict[str, str | None], list[tuple[int, int, str]]]:
    return (
        {tag.tag: tag.after for tag in detail.album_tags},
        [
            (file.disc.after or 0, file.track.after or 0, file.title.after or "")
            for file in detail.files
        ],
    )


def test_adding_a_candidate_stores_the_values_its_question_showed(areas: Areas) -> None:
    with areas.client() as client:
        question = start_waiting(client, PASTEL_BLUES).question
        status = answer_kept(
            client,
            {"action": "apply", "album": question.album, "revision": 1, "candidate": POOR_MATCH},
        )
    assert status.status == "finished", status

    tags, items = _stored(areas)
    shown_tags, shown_files = _shown(question.candidates[POOR_MATCH].detail)
    assert shown_tags["album"] == "Little Girl Blue"
    assert tags == shown_tags
    assert [(disc, track, title) for disc, track, title, _ in items] == shown_files


def test_adding_the_files_own_tags_stores_the_values_its_question_showed(areas: Areas) -> None:
    with areas.client() as client:
        question = start_waiting(client, PASTEL_BLUES).question
        status = answer_kept(client, {"action": "as_is", "album": question.album, "revision": 1})
    assert status.status == "finished", status

    tags, items = _stored(areas)
    shown_tags, shown_files = _shown(question.own_tags)
    assert tags == shown_tags
    assert [(disc, track, title) for disc, track, title, _ in items] == shown_files


def test_adding_edited_own_tags_stores_the_values_its_question_showed(areas: Areas) -> None:
    with areas.client() as client:
        first = start_waiting(client, PASTEL_BLUES).question
        edited = answer_settled(
            client,
            {
                "action": "edit_own_tags",
                "album": first.album,
                "revision": first.revision,
                "album_tags": {"albumartist": "Nina Simone Trio", "album": "Live", "year": 1966},
                "tracks": {
                    BE_MY_HUSBAND: {"title": "Husband", "track": 2, "disc": 1},
                    NOBODY_KNOWS: {"track": 1},
                },
            },
        )
        assert edited.status == "waiting", edited
        question = edited.question
        status = answer_kept(
            client, {"action": "as_is", "album": question.album, "revision": question.revision}
        )
    assert status.status == "finished", status

    tags, items = _stored(areas)
    shown_tags, shown_files = _shown(question.own_tags)
    assert shown_tags["album"] == "Live"
    assert tags == shown_tags
    assert [(disc, track, title) for disc, track, title, _ in items] == sorted(shown_files)


def test_working_out_the_detail_writes_nothing(areas: Areas) -> None:
    inbox_before = files(areas.inbox)
    config_before = files(areas.config)
    with areas.client() as client:
        question = start_waiting(client, PASTEL_BLUES).question
        assert len(question.candidates) == 3

        assert files(areas.inbox) == inbox_before
        assert files(areas.config) == config_before
        assert files(areas.music) == {}

        _ = answer_kept(client, {"action": "stop", "album": question.album})
