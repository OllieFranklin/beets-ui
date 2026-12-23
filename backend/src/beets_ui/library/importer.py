"""Import albums from the inbox into the library, one import at a time.

An import is a Beets import session (``session.py``), run on a background
thread, that waits for an answer about each album (``import_run.py``). See
engineering/importing.md.
"""

import logging
from itertools import count
from threading import Lock, Thread
lazy from collections.abc import Iterator
lazy from pathlib import Path

from beets_ui.library.album_task import ImportTarget
from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.config import load_plugins
from beets_ui.library.errors import (
    ImportCleanupPendingError,
    ImportRunningError,
    LibrarySchemaMismatchError,
    NotWaitingError,
)
from beets_ui.library.import_run import ImportRun
from beets_ui.library.inbox import resolve_folder
from beets_ui.library.saving import has_record
from beets_ui.library.schema import pending_changes
from beets_ui.library.session import run_import
from beets_ui.models.imports import Answer, ImportInterrupted, ImportRunning, ImportStatus
lazy from beets_ui.models.imports import InterruptedAlbum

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
        self._numbers: Iterator[int] = count(1)

    def interrupted(self, album: InterruptedAlbum) -> None:
        """Report ``album``, cleaned up at startup, until the next import starts."""
        with self._lock:
            self._interrupted = album

    def start(
        self, *, library: Path, record: Path, music_dir: Path, inbox_dir: Path, folder: str
    ) -> ImportRunning:
        """Start importing ``folder`` (relative to ``inbox_dir``) on a
        background thread, and return its status as it starts. ``record`` is
        the file that records each album while it saves.

        Raises :class:`ImportRunningError` while another import runs (or
        waits),
        :class:`ImportCleanupPendingError` while an album an earlier import
        left half-imported is still to be cleaned up, the errors of
        :func:`~beets_ui.library.inbox.resolve_folder`, and those of opening
        the library: :class:`LibraryNotFoundError`,
        :class:`LibrarySchemaMismatchError` (the library needs migrating,
        which only startup does), :class:`LibraryNewerThanBeetsError` and
        :class:`LibraryUnreadableError`. Nothing is written before it returns.
        """
        with self._lock:
            if self._run is not None and self._run.is_running():
                raise ImportRunningError
            # Its album would be found as a duplicate of the broken one.
            if has_record(record):
                raise ImportCleanupPendingError
            source = resolve_folder(inbox_dir, folder)
            # Checked before Beets opens the library for writing, because
            # Beets would migrate it on opening. Only startup migrates.
            changes = pending_changes(library)
            if changes:
                raise LibrarySchemaMismatchError(library, changes)
            load_plugins()
            beets_library = ScopedBeetsLibrary(library, mode="rw", music_dir=music_dir)
            run = ImportRun(inbox=inbox_dir.resolve(), folder=folder, numbers=self._numbers)
            target = ImportTarget(
                beets_library=beets_library,
                library=library,
                record=record,
                music_dir=music_dir,
                inbox_dir=inbox_dir,
            )
            thread = Thread(
                target=run_import,
                args=(target, source, run),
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
            return ImportRunning(status="running", folder=folder, albums=[], left_out=[])

    def status(self) -> ImportStatus | None:
        """The current or last import, or None if there has been none."""
        with self._lock:
            if self._run is not None:
                return self._run.status()
            if self._interrupted is not None:
                return ImportInterrupted(status="interrupted", interrupted=self._interrupted)
            return None

    def answer(self, answer: Answer) -> ImportRunning:
        """Answer the waiting album's question, and return the import's status
        as it goes on.

        Raises :class:`NotWaitingError` if no album is waiting,
        :class:`AlbumNotCurrentError` if the answer names another album, and
        :class:`CandidateNotFoundError` if it names a candidate the album does
        not have. A refused answer changes nothing.
        """
        with self._lock:
            if self._run is None:
                raise NotWaitingError
            self._run.answer(answer)
            return ImportRunning(
                status="running",
                folder=self._run.folder,
                albums=self._run.albums(),
                left_out=self._run.left_out(),
            )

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
            logger.warning("The import of %s did not stop within %s s", run.folder, timeout)
