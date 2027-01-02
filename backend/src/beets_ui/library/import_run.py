"""One import's progress, and the question it waits on.

Updated from Beets' pipeline thread (``session.py``, ``album_task.py``,
``inbox.py``), and answered from the API's threads through
:class:`~beets_ui.library.importer.Importer`. Imports nothing from Beets.
"""

from dataclasses import dataclass, field
from threading import Event, Lock
lazy from collections.abc import Callable, Iterator, Sequence
lazy from pathlib import Path

from beets_ui.library.answer_checks import check_question_answer, check_review_edits
from beets_ui.library.import_errors import (
    AlbumNotCurrentError,
    NotReviewingError,
    NotWaitingError,
    ReviewWaitingError,
)
from beets_ui.library.paths import relative_report
from beets_ui.models.import_requests import (
    Answer,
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
lazy from beets_ui.models.import_requests import ReviewAnswer
lazy from beets_ui.models.import_results import FinishedAlbum
lazy from beets_ui.models.imports import AlbumQuestion
lazy from beets_ui.models.interrupted import InterruptedAlbum
lazy from beets_ui.models.left_out import LeftOutFile
lazy from beets_ui.models.review import AlbumReview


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
    chosen: list[str]
    """The folder each album to import starts in, in import order."""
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
    _saving: AlbumReview | None = None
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
            self._saving = None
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

    def review(self, review: AlbumReview) -> ReviewAnswer | None:
        """Wait for the answer to ``review``, on Beets' thread. None for a stop,
        before or while it waits, which keeps the album as it is: it is saved,
        as killing ``beet import`` would leave it.
        """
        with self._lock:
            self._saving = None
            if self._stopping:
                return None
            waiting = _Waiting(asked=review)
            self._waiting = waiting
        waiting.answered.wait()
        answer = waiting.answer
        return answer if isinstance(answer, KeepAnswer | RemoveAnswer) else None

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
            self._check(answer, asked)
            if isinstance(answer, StopAnswer):
                self._stopping = True
            if isinstance(asked, AlbumQuestion):
                if isinstance(answer, SearchAnswer | ReleaseIdAnswer | RescanAnswer):
                    self._looking_up = asked
                if isinstance(answer, EditOwnTagsAnswer):
                    self._editing = asked
            elif isinstance(answer, KeepAnswer) and answer.has_edits():
                self._saving = asked
            waiting.answer = answer
            self._waiting = None
            waiting.answered.set()
            return self._running()

    def _check(self, answer: Answer, asked: AlbumQuestion | AlbumReview) -> None:
        """Refuse ``answer`` if it cannot answer ``asked``, what waits."""
        if answer.album != asked.album:
            raise AlbumNotCurrentError(answer.album, asked.album)
        if isinstance(asked, AlbumReview):
            if not isinstance(answer, KeepAnswer | RemoveAnswer | StopAnswer):
                raise ReviewWaitingError
            if isinstance(answer, KeepAnswer):
                check_review_edits(answer, asked)
        elif isinstance(answer, KeepAnswer | RemoveAnswer):
            raise NotReviewingError
        else:
            check_question_answer(answer, asked, self.is_release_id)

    def _running(self) -> ImportRunning:
        return ImportRunning(
            status="running",
            chosen=self.chosen,
            albums=list(self._albums),
            left_out=list(self._left_out),
            looking_up=self._looking_up,
            editing=self._editing,
            saving=self._saving,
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
            self._saving = None
            self._failure = failure
            self._interrupted = interrupted

    def status(self) -> ImportStatus:
        with self._lock:
            chosen = self.chosen
            albums = list(self._albums)
            left_out = list(self._left_out)
            if not self._ended:
                asked = None if self._waiting is None else self._waiting.asked
                if isinstance(asked, AlbumReview):
                    return ImportReviewing(
                        status="reviewing",
                        chosen=chosen,
                        albums=albums,
                        left_out=left_out,
                        review=asked,
                    )
                if asked is not None:
                    return ImportWaiting(
                        status="waiting",
                        chosen=chosen,
                        albums=albums,
                        left_out=left_out,
                        question=asked,
                    )
                return self._running()
            if self._failure is not None:
                return ImportFailed(
                    status="failed",
                    chosen=chosen,
                    albums=albums,
                    left_out=left_out,
                    message=self._failure,
                    interrupted=self._interrupted,
                )
            if self._stopping:
                return ImportStopped(
                    status="stopped", chosen=chosen, albums=albums, left_out=left_out
                )
            return ImportFinished(
                status="finished", chosen=chosen, albums=albums, left_out=left_out
            )
