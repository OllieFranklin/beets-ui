"""Import albums from the inbox into the library, one import at a time.

An import is a Beets import session (``session.py``), run on a background
thread, that waits for an answer about each album (``import_run.py``). See
engineering/importing.md.
"""

import logging
import time
from itertools import count
from threading import Lock, Thread
lazy from collections.abc import Iterator, Sequence

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.chosen_albums import choose_albums
from beets_ui.library.config import load_plugins
from beets_ui.library.import_errors import (
    ImportCleanupPendingError,
    ImportRunningError,
    NotWaitingError,
)
from beets_ui.library.import_run import ImportRun
from beets_ui.library.import_target import ImportAreas, ImportTarget
from beets_ui.library.relookup import is_release_id
from beets_ui.library.saving import has_record
from beets_ui.library.schema import require_current
from beets_ui.library.session import run_import
from beets_ui.models.imports import ImportRunning, ImportStatus
from beets_ui.models.interrupted import ImportInterrupted
lazy from beets_ui.models.import_requests import Answer
lazy from beets_ui.models.interrupted import InterruptedAlbum

logger = logging.getLogger(__name__)


class Importer:
    """Runs one import at a time, and keeps the current or last one's status.

    The status lives in memory only: after a restart there is no last import,
    unless the restart interrupted one (:meth:`interrupted`).
    """

    def __init__(self) -> None:
        self._lock: Lock = Lock()
        self._run: ImportRun | None = None
        self._interrupted: InterruptedAlbum | None = None
        self._thread: Thread | None = None
        # Shared by every import, so that no two questions have one number.
        # From the time the app started, in milliseconds, so that an answer
        # meant for an album of an earlier run of the app, such as from a
        # page left open across a restart, names no album of this run: it
        # is refused, not applied to another album (engineering/importing.md).
        self._numbers: Iterator[int] = count(time.time_ns() // 1_000_000)

    def interrupted(self, album: InterruptedAlbum) -> None:
        """Report ``album``, cleaned up at startup, until the next import starts."""
        with self._lock:
            self._interrupted = album

    def start(self, areas: ImportAreas, albums: Sequence[str]) -> ImportRunning:
        """Start importing ``albums`` on a background thread, each named by the
        folder it starts in (relative to the inbox), and return the import's
        status as it starts.

        Raises :class:`ImportRunningError` while another import runs (or
        waits),
        :class:`ImportCleanupPendingError` while an album an earlier import
        left half-imported is still to be cleaned up, the errors of
        :func:`~beets_ui.library.chosen_albums.choose_albums`, and those of opening
        the library: :class:`LibraryNotFoundError`,
        :class:`LibrarySchemaMismatchError` (the library needs migrating,
        which only startup does), :class:`LibraryNewerThanBeetsError` and
        :class:`LibraryUnreadableError`. Nothing is written before it returns.
        """
        with self._lock:
            if self._run is not None and self._run.is_running():
                raise ImportRunningError
            # Its album would be found as a duplicate of the broken one.
            if has_record(areas.record):
                raise ImportCleanupPendingError
            chosen = choose_albums(areas.inbox_dir, albums)
            require_current(areas.library)
            load_plugins()
            beets_library = ScopedBeetsLibrary(areas.library, mode="rw", music_dir=areas.music_dir)
            run = ImportRun(
                inbox=areas.inbox_dir.resolve(),
                chosen=chosen.names,
                numbers=self._numbers,
                is_release_id=is_release_id,
            )
            target = ImportTarget(areas=areas, beets_library=beets_library)
            thread = Thread(
                target=run_import,
                args=(target, chosen, run),
                name="beets-ui-import",
                daemon=True,
            )
            try:
                thread.start()
            except BaseException:
                # Nothing was imported: the last import stays the last one.
                beets_library.close()
                raise
            self._run = run
            self._thread = thread
            self._interrupted = None
            return ImportRunning(
                status="running",
                chosen=chosen.names,
                albums=[],
                left_out=[],
                looking_up=None,
                editing=None,
                saving=None,
            )

    def status(self) -> ImportStatus | None:
        """The current or last import, or None if there has been none."""
        with self._lock:
            if self._run is not None:
                return self._run.status()
            if self._interrupted is not None:
                return ImportInterrupted(status="interrupted", interrupted=self._interrupted)
            return None

    def answer(self, answer: Answer) -> ImportRunning:
        """Answer the waiting album's question, or its review once it is saved,
        and return the import's status as it goes on.

        Raises :class:`NotWaitingError` if no album is waiting,
        :class:`AlbumNotCurrentError` if the answer names another album,
        :class:`NotReviewingError` for keep or remove while a question waits,
        :class:`ReviewWaitingError` for a question's answer while a review
        waits,
        :class:`RevisionNotCurrentError` if it adds the album, or edits its
        tags, as an earlier revision showed them,
        :class:`CandidateNotFoundError` if it names a candidate the album does
        not have, :class:`BlankSearchError` for a search with a blank artist
        or album, :class:`InvalidReleaseIdError` for a release ID no metadata
        source can read, and :class:`BlankTagError`,
        :class:`InvalidNumberError` or :class:`TrackNotFoundError` for edits
        that leave a required tag blank, give a number below 1, or name a file
        the album does not have. A keep's edits are refused with
        :class:`CopyUnreadableError` while a copy can't be read, and with
        :class:`TagNotEditableError`, :class:`InvalidValueError`,
        :class:`BlankTagError` or :class:`TrackNotFoundError` for a tag, value
        or track its review does not allow. A refused answer changes nothing.
        """
        with self._lock:
            if self._run is None:
                raise NotWaitingError
            return self._run.answer(answer)

    def shutdown(self, timeout: float) -> None:
        """Stop the import, if one runs, and wait up to ``timeout`` seconds
        for it to end. For the app shutting down.

        An album waiting for an answer is not imported. An album being looked
        up or saved finishes first; one that takes longer than ``timeout`` is
        cut off when the process exits, which can leave it half-imported.
        """
        with self._lock:
            run, thread = self._run, self._thread
        if run is None or thread is None:
            return
        run.stop()
        thread.join(timeout)
        if thread.is_alive():
            logger.warning("The import of %s did not stop within %s s", run.chosen, timeout)
