"""One import's progress, and the question it waits on.

Updated from Beets' pipeline thread (``session.py``, ``album_task.py``,
``inbox.py``), and answered from the API's threads through
:class:`~beets_ui.library.importer.Importer`. Imports nothing from Beets.
"""

from dataclasses import dataclass, field
from threading import Event, Lock
from typing import Literal
lazy from collections.abc import Callable, Iterator, Sequence
lazy from pathlib import Path

lazy from pydantic import MISSING

from beets_ui.library.import_errors import (
    AlbumNotCurrentError,
    BlankSearchError,
    BlankTagError,
    CandidateNotFoundError,
    DuplicateActionNotNeededError,
    DuplicateActionRequiredError,
    InvalidNumberError,
    InvalidReleaseIdError,
    NotReviewingError,
    NotWaitingError,
    ReviewWaitingError,
    RevisionNotCurrentError,
    TrackNotFoundError,
)
from beets_ui.library.paths import relative_report
from beets_ui.models.import_requests import (
    MAX_TRACK_NUMBER,
    MAX_YEAR,
    Answer,
    ApplyAnswer,
    AsIsAnswer,
    EditOwnTagsAnswer,
    KeepAnswer,
    ReleaseIdAnswer,
    RemoveAnswer,
    RescanAnswer,
    SearchAnswer,
    StopAnswer,
)
from beets_ui.models.imports import (
    ImportFailed,
    ImportFinished,
    ImportReviewing,
    ImportRunning,
    ImportStatus,
    ImportStopped,
    ImportWaiting,
)
lazy from beets_ui.models.import_results import FinishedAlbum
lazy from beets_ui.models.imports import AlbumQuestion
lazy from beets_ui.models.interrupted import InterruptedAlbum
lazy from beets_ui.models.left_out import LeftOutFile
lazy from beets_ui.models.review import AlbumReview

type ReviewDecision = Literal["keep", "remove"]


@dataclass
class _Waiting:
    """An album's question or review, and the answer it waits for."""

    asked: AlbumQuestion | AlbumReview
    answered: Event = field(default_factory=Event)
    answer: Answer | None = None


@dataclass
class ImportRun:
    """One import's progress. Updated from Beets' pipeline threads, and
    answered from the API's.
    """

    inbox: Path
    folder: str
    numbers: Iterator[int]
    """Numbers the albums asked about. Shared with every other import."""
    is_release_id: Callable[[str], bool]
    """Whether a metadata source can read the text as a release ID or link."""
    _lock: Lock = field(default_factory=Lock)
    _albums: list[FinishedAlbum] = field(default_factory=list)
    _left_out: list[LeftOutFile] = field(default_factory=list)
    _waiting: _Waiting | None = None
    _looking_up: AlbumQuestion | None = None
    _editing: AlbumQuestion | None = None
    _stopping: bool = False
    _ended: bool = False
    _failure: str | None = None
    _interrupted: InterruptedAlbum | None = None

    def is_running(self) -> bool:
        with self._lock:
            return not self._ended

    def is_stopping(self) -> bool:
        with self._lock:
            return self._stopping

    def relative(self, path: bytes) -> str:
        """``path``, a file or folder in the inbox, as the API reports it."""
        return relative_report(path, self.inbox)

    def add_album(self, album: FinishedAlbum) -> None:
        with self._lock:
            self._albums.append(album)

    def add_left_out(self, files: Sequence[LeftOutFile]) -> None:
        with self._lock:
            self._left_out.extend(files)

    def albums(self) -> list[FinishedAlbum]:
        with self._lock:
            return list(self._albums)

    def left_out(self) -> list[LeftOutFile]:
        with self._lock:
            return list(self._left_out)

    def new_album(self) -> int:
        """The number of the next album to be asked about."""
        return next(self.numbers)

    def ask(self, question: AlbumQuestion) -> Answer | None:
        """Wait for the answer to ``question``, on Beets' thread. None if the
        import is stopping, whether before or while it waits. An ``apply``
        answer names one of its candidates by its index.
        """
        with self._lock:
            self._looking_up = None
            self._editing = None
            if self._stopping:
                return None
            waiting = _Waiting(asked=question)
            self._waiting = waiting
        waiting.answered.wait()
        return waiting.answer

    def review(self, review: AlbumReview) -> ReviewDecision:
        """Wait for the answer to ``review``, on Beets' thread. A stop, before
        or while it waits, keeps the album: it is saved, as killing
        ``beet import`` would leave it.
        """
        with self._lock:
            if self._stopping:
                return "keep"
            waiting = _Waiting(asked=review)
            self._waiting = waiting
        waiting.answered.wait()
        return "remove" if isinstance(waiting.answer, RemoveAnswer) else "keep"

    def answer(self, answer: Answer) -> ImportRunning:
        """Hand ``answer`` to the album waiting, and return the import's status
        as it goes on. Raises the errors of
        :meth:`Importer.answer <beets_ui.library.importer.Importer.answer>`.
        """
        with self._lock:
            waiting = self._waiting
            if waiting is None:
                raise NotWaitingError
            asked = waiting.asked
            if answer.album != asked.album:
                raise AlbumNotCurrentError(answer.album, asked.album)
            if isinstance(asked, AlbumReview):
                if not isinstance(answer, KeepAnswer | RemoveAnswer | StopAnswer):
                    raise ReviewWaitingError
            elif isinstance(answer, KeepAnswer | RemoveAnswer):
                raise NotReviewingError
            else:
                _check(answer, asked, self.is_release_id)
            if isinstance(answer, StopAnswer):
                self._stopping = True
            if isinstance(asked, AlbumQuestion):
                if isinstance(answer, SearchAnswer | ReleaseIdAnswer | RescanAnswer):
                    self._looking_up = asked
                if isinstance(answer, EditOwnTagsAnswer):
                    self._editing = asked
            waiting.answer = answer
            self._waiting = None
            waiting.answered.set()
            return self._running()

    def _running(self) -> ImportRunning:
        return ImportRunning(
            status="running",
            folder=self.folder,
            albums=list(self._albums),
            left_out=list(self._left_out),
            looking_up=self._looking_up,
            editing=self._editing,
        )

    def stop(self) -> None:
        """Stop the import: the album waiting for its question's answer, if
        any, and every album after it are not imported. An album in its review
        is kept. An import that has ended stays as it ended.
        """
        with self._lock:
            if self._ended:
                return
            self._stopping = True
            waiting, self._waiting = self._waiting, None
        if waiting is not None:
            waiting.answered.set()

    def end(self, failure: str | None, interrupted: InterruptedAlbum | None = None) -> None:
        with self._lock:
            self._ended = True
            self._waiting = None
            self._looking_up = None
            self._editing = None
            self._failure = failure
            self._interrupted = interrupted

    def status(self) -> ImportStatus:
        with self._lock:
            folder = self.folder
            albums = list(self._albums)
            left_out = list(self._left_out)
            if not self._ended:
                asked = None if self._waiting is None else self._waiting.asked
                if isinstance(asked, AlbumReview):
                    return ImportReviewing(
                        status="reviewing",
                        folder=folder,
                        albums=albums,
                        left_out=left_out,
                        review=asked,
                    )
                if asked is not None:
                    return ImportWaiting(
                        status="waiting",
                        folder=folder,
                        albums=albums,
                        left_out=left_out,
                        question=asked,
                    )
                return self._running()
            if self._failure is not None:
                return ImportFailed(
                    status="failed",
                    folder=folder,
                    albums=albums,
                    left_out=left_out,
                    message=self._failure,
                    interrupted=self._interrupted,
                )
            if self._stopping:
                return ImportStopped(
                    status="stopped", folder=folder, albums=albums, left_out=left_out
                )
            return ImportFinished(
                status="finished", folder=folder, albums=albums, left_out=left_out
            )


def _check(answer: Answer, question: AlbumQuestion, is_release_id: Callable[[str], bool]) -> None:
    """Refuse ``answer`` if it cannot answer ``question``, the one waiting."""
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
