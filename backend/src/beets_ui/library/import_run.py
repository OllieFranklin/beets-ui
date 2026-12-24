"""One import's progress, and the question it waits on.

Updated from Beets' pipeline thread (``session.py``, ``album_task.py``,
``inbox.py``), and answered from the API's threads through
:class:`~beets_ui.library.importer.Importer`. Imports nothing from Beets.
"""

from dataclasses import dataclass, field
from threading import Event, Lock
lazy from collections.abc import Iterator, Sequence
lazy from pathlib import Path

from beets_ui.library.import_errors import (
    AlbumNotCurrentError,
    CandidateNotFoundError,
    DuplicateActionNotNeededError,
    DuplicateActionRequiredError,
    NotWaitingError,
)
from beets_ui.library.paths import relative_report
from beets_ui.models.import_requests import Answer, ApplyAnswer, AsIsAnswer, StopAnswer
from beets_ui.models.imports import (
    AlbumQuestion,
    Candidate,
    FinishedAlbum,
    ImportFailed,
    ImportFinished,
    ImportRunning,
    ImportStatus,
    ImportStopped,
    ImportWaiting,
    InterruptedAlbum,
    LeftOutFile,
)
lazy from beets_ui.models.duplicates import ExistingAlbum
lazy from beets_ui.models.match_detail import MatchDetail


@dataclass
class _Waiting:
    """An album's question, and the answer it waits for."""

    question: AlbumQuestion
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
    _lock: Lock = field(default_factory=Lock)
    _albums: list[FinishedAlbum] = field(default_factory=list)
    _left_out: list[LeftOutFile] = field(default_factory=list)
    _waiting: _Waiting | None = None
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

    def ask(
        self,
        folders: list[str],
        left_out: list[LeftOutFile],
        formats: list[str],
        candidates: list[Candidate],
        own_tags: MatchDetail,
        own_tags_duplicates: list[ExistingAlbum],
        lookup_error: str | None,
    ) -> Answer | None:
        """Wait for the answer about an album, on Beets' thread. None if the
        import is stopping, whether before or while it waits. An ``apply``
        answer names one of ``candidates`` by its index, and an ``apply`` or
        ``as_is`` answer has a duplicate action if, and only if, the option it
        chooses has duplicates.
        """
        with self._lock:
            if self._stopping:
                return None
            waiting = _Waiting(
                question=AlbumQuestion(
                    album=next(self.numbers),
                    folders=folders,
                    left_out=left_out,
                    formats=formats,
                    candidates=candidates,
                    own_tags=own_tags,
                    own_tags_duplicates=own_tags_duplicates,
                    lookup_error=lookup_error,
                )
            )
            self._waiting = waiting
        waiting.answered.wait()
        return waiting.answer

    def answer(self, answer: Answer) -> None:
        """Hand ``answer`` to the album waiting. Raises the errors of
        :meth:`Importer.answer <beets_ui.library.importer.Importer.answer>`.
        """
        with self._lock:
            waiting = self._waiting
            if waiting is None:
                raise NotWaitingError
            current = waiting.question.album
            if answer.album != current:
                raise AlbumNotCurrentError(answer.album, current)
            _check_answer(waiting.question, answer)
            if isinstance(answer, StopAnswer):
                self._stopping = True
            waiting.answer = answer
            self._waiting = None
            waiting.answered.set()

    def stop(self) -> None:
        """Stop the import: the album waiting, if any, and every album after
        it are not imported. An import that has ended stays as it ended.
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
            self._failure = failure
            self._interrupted = interrupted

    def status(self) -> ImportStatus:
        with self._lock:
            folder = self.folder
            albums = list(self._albums)
            left_out = list(self._left_out)
            if not self._ended:
                if self._waiting is not None:
                    return ImportWaiting(
                        status="waiting",
                        folder=folder,
                        albums=albums,
                        left_out=left_out,
                        question=self._waiting.question,
                    )
                return ImportRunning(
                    status="running", folder=folder, albums=albums, left_out=left_out
                )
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


def _check_answer(question: AlbumQuestion, answer: Answer) -> None:
    """Refuse an answer that names a candidate ``question`` does not have, or
    whose duplicate action does not fit the duplicates of the option it chooses.
    """
    match answer:
        case ApplyAnswer(candidate=index):
            count = len(question.candidates)
            if index >= count:
                raise CandidateNotFoundError(index, count)
            duplicates = question.candidates[index].duplicates
        case AsIsAnswer():
            duplicates = question.own_tags_duplicates
        case _:
            return
    if duplicates and answer.duplicate_action is None:
        raise DuplicateActionRequiredError(len(duplicates))
    if not duplicates and answer.duplicate_action is not None:
        raise DuplicateActionNotNeededError
