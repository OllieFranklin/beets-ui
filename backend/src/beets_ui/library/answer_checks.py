"""Whether an answer can answer the question waiting: the checks that
refuse it before anything changes. ``ImportRun.answer`` runs them under its
lock. See engineering/importing.md.
"""

lazy from collections.abc import Callable

lazy from pydantic import MISSING

from beets_ui.library.import_errors import (
    BlankSearchError,
    BlankTagError,
    CandidateNotFoundError,
    DuplicateActionNotNeededError,
    DuplicateActionRequiredError,
    InvalidNumberError,
    InvalidReleaseIdError,
    RevisionNotCurrentError,
    TrackNotFoundError,
)
from beets_ui.models.import_requests import (
    MAX_TRACK_NUMBER,
    MAX_YEAR,
    Answer,
    ApplyAnswer,
    AsIsAnswer,
    EditOwnTagsAnswer,
    ReleaseIdAnswer,
    SearchAnswer,
)
lazy from beets_ui.models.imports import AlbumQuestion


def check_question_answer(
    answer: Answer, question: AlbumQuestion, is_release_id: Callable[[str], bool]
) -> None:
    """Refuse ``answer`` if it cannot answer ``question``, the one waiting.
    Raises the errors of
    :meth:`Importer.answer <beets_ui.library.importer.Importer.answer>` about
    an answer's contents. Which album and revision it is for, and whether a
    question or a review waits, are checked by the import run.
    """
    match answer:
        case ApplyAnswer() | AsIsAnswer():
            _check_adding(answer, question)
        case EditOwnTagsAnswer():
            _check_edits(answer, question)
        case SearchAnswer(search_artist=artist, search_album=album):
            if not artist.strip() or not album.strip():
                raise BlankSearchError
        case ReleaseIdAnswer(release_id=release_id):
            if not is_release_id(release_id.strip()):
                raise InvalidReleaseIdError
        case _:
            pass


def _check_adding(answer: ApplyAnswer | AsIsAnswer, question: AlbumQuestion) -> None:
    """Refuse an answer that adds the album unless it is for the question's
    current revision, names a candidate it has, and has a duplicate action if,
    and only if, the option it chooses has duplicates.
    """
    if answer.revision != question.revision:
        raise RevisionNotCurrentError(answer.revision, question.revision)
    if isinstance(answer, ApplyAnswer):
        count = len(question.candidates)
        if answer.candidate >= count:
            raise CandidateNotFoundError(answer.candidate, count)
        duplicates = question.candidates[answer.candidate].duplicates
    else:
        duplicates = question.own_tags_duplicates
    if duplicates and answer.duplicate_action is None:
        raise DuplicateActionRequiredError(len(duplicates))
    if not duplicates and answer.duplicate_action is not None:
        raise DuplicateActionNotNeededError


def _check_edits(answer: EditOwnTagsAnswer, question: AlbumQuestion) -> None:
    """Refuse edits unless they are for the question's current revision, name
    only the album's files, leave no required tag blank, and give only
    numbers from 1 to a maximum every format can hold. A number too large
    would fail the write only once the album is saved: with ``replace``,
    after the albums it replaces are removed.
    """
    if answer.revision != question.revision:
        raise RevisionNotCurrentError(answer.revision, question.revision)
    album = answer.album_tags
    _check_text("album artist", album.albumartist, None)
    _check_text("album title", album.album, None)
    _check_number("year", album.year, MAX_YEAR, None)
    paths = {file.path for file in question.own_tags.files}
    for path, track in answer.tracks.items():
        if path not in paths:
            raise TrackNotFoundError(path)
        _check_text("title", track.title, path)
        _check_text("artist", track.artist, path)
        _check_number("track number", track.track, MAX_TRACK_NUMBER, path)
        _check_number("disc number", track.disc, MAX_TRACK_NUMBER, path)


def _check_text(tag: str, value: str | MISSING, path: str | None) -> None:
    if value is not MISSING and not value.strip():
        raise BlankTagError(tag, path)


def _check_number(tag: str, value: int | MISSING | None, maximum: int, path: str | None) -> None:
    if isinstance(value, int) and not 1 <= value <= maximum:
        raise InvalidNumberError(tag, maximum, path)
