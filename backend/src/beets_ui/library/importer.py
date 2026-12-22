"""Import albums from the inbox into the library, with their files' own tags.

An import is a Beets import session, run on a background thread as
``beet import -A <folder>`` would run it, except that beets-ui reads the
files itself (see :func:`_read_tasks`), so that Beets never writes into the
inbox. See engineering/importing.md.

While an album saves, a record of it is kept next to the library, so that
an album a restart or a failure leaves half-imported can be cleaned up
(``recovery.py``).
"""

import logging
import os
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from threading import Lock, Thread
from typing import Annotated, ClassVar, Literal, Unpack, override
lazy from collections.abc import Iterator, Sequence

import mutagen
import mutagen.wave
from beets import config
from beets.importer import DuplicateAction, ImportSession, ImportTask, SentinelImportTask
from beets.importer import stages as beets_stages
from beets.importer.tasks import albums_in_dir
from beets.library import Album, Item, Library, ReadError
from beets.plugins import BeetsPlugin
from beets.util import MoveOperation, pipeline
from pydantic import BaseModel, ConfigDict, Field

# Defined by Beets for type checking only. Annotations are never evaluated.
lazy from beets.events import ItemPathEventArgs
lazy from beets.importer.stages import StageCoro, StageMessage

from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import (
    ImportCleanupPendingError,
    ImportFolderNotFoundError,
    ImportRunningError,
    InvalidImportFolderError,
    LibrarySchemaMismatchError,
)
from beets_ui.library.paths import relative_report
from beets_ui.library.recovery import (
    InterruptedAlbum,
    SavingRecorder,
    clean_up_interrupted,
    has_record,
)
from beets_ui.library.schema import pending_changes

logger = logging.getLogger(__name__)

_WAVE_FORMAT_MPEGLAYER3 = 0x55
"""The WAV format tag of MP3 audio, which Beets would remux into a new file."""

type LeftOutReason = Literal[
    "not_audio", "no_extension", "mp3_in_wav", "unreadable", "outside_inbox"
]


class _Model(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid", frozen=True)


class LeftOutFile(_Model):
    """A file in the imported folder that was not imported.

    - ``not_audio``: Beets cannot read it as audio, such as cover art or a log.
    - ``no_extension``: Beets would probe it with ``ffprobe`` and write a copy
      with an extension into the inbox.
    - ``mp3_in_wav``: a WAV file holding MP3 audio. Beets would write the MP3
      stream next to it and delete the WAV. Rename or convert it to ``.mp3``.
    - ``unreadable``: an audio file Beets could not read.
    - ``outside_inbox``: a link to a file outside the inbox.
    """

    path: str = Field(
        description="Relative to the inbox, with forward slashes. Bytes of a name that "
        + "is not valid UTF-8 are escaped, as in caf\\xe9.jpg."
    )
    reason: LeftOutReason


class ImportedAlbum(_Model):
    """An album added to the library."""

    result: Literal["imported"]
    folders: list[str] = Field(description="Relative to the inbox, with forward slashes.")
    album_id: int
    track_count: int
    left_out: list[LeftOutFile] = Field(description="Files in its folders that were not imported.")


class SkippedAlbum(_Model):
    """An album not imported because the library already has it.

    Beets finds it by album artist and album title. The library is unchanged.
    """

    result: Literal["skipped_duplicate"]
    folders: list[str] = Field(description="Relative to the inbox, with forward slashes.")
    left_out: list[LeftOutFile] = Field(description="Files in its folders that were not imported.")


type AlbumResult = Annotated[ImportedAlbum | SkippedAlbum, Field(discriminator="result")]


class _ImportFields(_Model):
    folder: str = Field(description="The imported folder, relative to the inbox.")
    albums: list[AlbumResult] = Field(
        description="Each album Beets found that has finished, in Beets' order."
    )
    left_out: list[LeftOutFile] = Field(
        description="Files in folders that held no importable audio, so belong to no album."
    )


class ImportRunning(_ImportFields):
    status: Literal["running"]


class ImportFinished(_ImportFields):
    status: Literal["finished"]


class ImportFailed(_ImportFields):
    """The import stopped. Albums listed were finished before it did."""

    status: Literal["failed"]
    message: str
    interrupted: InterruptedAlbum | None = Field(
        description="The album being saved when it stopped, which was left half-imported "
        + "and cleaned up. Null if no album was being saved."
    )


class ImportInterrupted(_Model):
    """beets-ui restarted while an album was being saved. At startup the album
    was cleaned up. Reported until the next import starts.
    """

    status: Literal["interrupted"]
    interrupted: InterruptedAlbum


type ImportStatus = Annotated[
    ImportRunning | ImportFinished | ImportFailed | ImportInterrupted,
    Field(discriminator="status"),
]


def resolve_folder(inbox_dir: Path, folder: str) -> Path:
    """The folder to import: ``folder``, relative to the inbox.

    Raises :class:`InvalidImportFolderError` if it is absolute, contains
    ``..``, or resolves outside the inbox (through a link), and
    :class:`ImportFolderNotFoundError` if it is not a folder.
    """
    # Checked for both kinds of path, whatever the server's platform, so a
    # client cannot rely on one being read as relative.
    if PurePosixPath(folder).is_absolute() or PureWindowsPath(folder).anchor:
        raise InvalidImportFolderError(folder, "it is an absolute path")
    if ".." in PureWindowsPath(folder).parts:
        raise InvalidImportFolderError(folder, "it contains '..'")
    inbox = inbox_dir.resolve()
    resolved = (inbox / folder).resolve()
    if not resolved.is_relative_to(inbox):
        raise InvalidImportFolderError(folder, "it resolves to a folder outside the inbox")
    if not resolved.is_dir():
        raise ImportFolderNotFoundError(folder)
    return resolved


def report_path(path: bytes, inbox: Path) -> str:
    """``path``, a file or folder in ``inbox``, as the API reports it: relative
    to the inbox, with forward slashes.

    A name that is not valid UTF-8 (possible on Linux) has its invalid bytes
    escaped, such as ``caf\\xe9.jpg``, so the status can always be sent as
    JSON. Beets keeps the real bytes. Beets' paths start with the resolved
    inbox, as given to it.
    """
    return relative_report(path, inbox)


class Importer:
    """Runs one import at a time, and keeps the current or last one's status.

    The status lives in memory only: after a restart there is no last import,
    unless the restart interrupted one (:meth:`interrupted`).
    """

    def __init__(self) -> None:
        self._lock: Lock = Lock()
        self._run: _Run | None = None
        self._interrupted: InterruptedAlbum | None = None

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

        Raises :class:`ImportRunningError` while another import runs,
        :class:`ImportCleanupPendingError` while an album an earlier import
        left half-imported is still to be cleaned up, the errors of
        :func:`resolve_folder`, and those of opening the library:
        :class:`LibraryNotFoundError`, :class:`LibrarySchemaMismatchError` (the
        library needs migrating, which only startup does),
        :class:`LibraryNewerThanBeetsError` and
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
            beets_library = ScopedBeetsLibrary(library, mode="rw", music_dir=music_dir)
            run = _Run(inbox=inbox_dir.resolve(), folder=folder)
            target = _Target(
                beets_library=beets_library,
                library=library,
                record=record,
                music_dir=music_dir,
                inbox_dir=inbox_dir,
            )
            thread = Thread(
                target=_import,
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


@dataclass(frozen=True)
class _Target:
    """Where an import saves albums."""

    beets_library: ScopedBeetsLibrary
    """The library, opened for writing, for this import only."""
    library: Path
    record: Path
    music_dir: Path
    inbox_dir: Path


@dataclass
class _Run:
    """One import's progress. Updated from Beets' pipeline threads."""

    inbox: Path
    folder: str
    _lock: Lock = field(default_factory=Lock)
    _albums: list[ImportedAlbum | SkippedAlbum] = field(default_factory=list)
    _left_out: list[LeftOutFile] = field(default_factory=list)
    _ended: bool = False
    _failure: str | None = None
    _interrupted: InterruptedAlbum | None = None

    def is_running(self) -> bool:
        with self._lock:
            return not self._ended

    def relative(self, path: bytes) -> str:
        return report_path(path, self.inbox)

    def add_album(self, album: ImportedAlbum | SkippedAlbum) -> None:
        with self._lock:
            self._albums.append(album)

    def add_left_out(self, files: Sequence[LeftOutFile]) -> None:
        with self._lock:
            self._left_out.extend(files)

    def end(self, failure: str | None, interrupted: InterruptedAlbum | None = None) -> None:
        with self._lock:
            self._ended = True
            self._failure = failure
            self._interrupted = interrupted

    def status(self) -> ImportStatus:
        with self._lock:
            albums = list(self._albums)
            left_out = list(self._left_out)
            if not self._ended:
                return ImportRunning(
                    status="running", folder=self.folder, albums=albums, left_out=left_out
                )
            if self._failure is None:
                return ImportFinished(
                    status="finished", folder=self.folder, albums=albums, left_out=left_out
                )
            return ImportFailed(
                status="failed",
                folder=self.folder,
                albums=albums,
                left_out=left_out,
                message=self._failure,
                interrupted=self._interrupted,
            )


def _import(target: _Target, source: Path, run: _Run) -> None:
    """Run the import session to the end, and record how it ended.

    If it fails while an album is saving, that album is cleaned up at once.
    """
    try:
        with target.beets_library.music_dir_context():
            _Session(target, source, run).run()
    except Exception as error:
        # Beets' import code is not beets-ui's, and may raise anything. The
        # message may name a host path, so only a reason without one is
        # reported; the server log has the full error.
        logger.exception("The import of %s failed", source)
        target.beets_library.close()
        interrupted = clean_up_interrupted(
            record=target.record,
            library=target.library,
            music_dir=target.music_dir,
            inbox_dir=target.inbox_dir,
        )
        run.end(_reason(error), interrupted)
    else:
        run.end(None)
    finally:
        target.beets_library.close()


def _reason(error: Exception) -> str:
    if isinstance(error, OSError) and error.strerror:
        return f"{type(error).__name__}: {error.strerror}"
    return type(error).__name__


_saving: ContextVar[SavingRecorder | None] = ContextVar("beets_ui_saving", default=None)
"""The record of the album being saved on this thread, if one is."""


def _record_copy(**event: Unpack[ItemPathEventArgs]) -> None:
    """Beets' ``item_copied`` event: a copy has finished. Every copy belongs to
    an album being saved, so one that does not is a bug.
    """
    recorder = _saving.get()
    if recorder is None:
        msg = "Beets copied a file with no album being saved"
        raise RuntimeError(msg)
    recorder.copied(event["source"], event["destination"])


# Beets sends events only to the listeners in this registry. Plugins add
# theirs with ``BeetsPlugin.register_listener``, whose overloads Beets 2.15
# annotates so that no function type-checks against them, so beets-ui adds
# its own directly. It is a listener, not a plugin: none is ever loaded.
BeetsPlugin.listeners["item_copied"].append(_record_copy)


class _AlbumTask(ImportTask):
    """An album, as Beets' own reader would create it, that reports its result
    and keeps a record of itself while it saves.
    """

    def __init__(
        self,
        toppath: bytes,
        paths: Sequence[bytes],
        items: Sequence[Item],
        left_out: Sequence[LeftOutFile],
        run: _Run,
        target: _Target,
    ) -> None:
        super().__init__(toppath, paths, items)
        self._left_out: tuple[LeftOutFile, ...] = tuple(left_out)
        self._import_run: _Run = run
        self._target: _Target = target

    @override
    def add(self, lib: Library) -> None:
        """Beets adds the album to the library: saving starts. The record is
        written first, and names the album before Beets commits it.
        """
        recorder = SavingRecorder(
            self._target.record, [self._import_run.relative(path) for path in self.paths]
        )
        _ = _saving.set(recorder)
        with lib.transaction():
            try:
                super().add(lib)
                album = _AlbumFields.model_validate(self.album)
                recorder.added(album.id, album.albumartist, album.album)
            except BaseException:
                # Beets commits a transaction even when an exception leaves
                # it, and its add goes on after inserting the album's row. The
                # whole add is undone, so the library never holds an album, or
                # part of one, that the record does not name.
                self._target.beets_library.sqlite_connection().rollback()
                raise

    @override
    def manipulate_files(
        self,
        session: ImportSession,
        operation: MoveOperation | None = None,
        write: bool = False,
    ) -> None:
        """Beets copies the files, stores their paths and runs the
        ``import_task_files`` handlers. Then the album has saved.
        """
        super().manipulate_files(session, operation, write)
        recorder = _saving.get()
        if recorder is None:
            msg = "No record of the album being saved"
            raise RuntimeError(msg)
        recorder.finished()
        _ = _saving.set(None)

    @override
    def finalize(self, session: ImportSession) -> None:
        """Beets' last step for the album: report its result."""
        super().finalize(session)
        folders = [self._import_run.relative(path) for path in self.paths]
        left_out = list(self._left_out)
        if self.duplicate_action is DuplicateAction.SKIP:
            self._import_run.add_album(
                SkippedAlbum(result="skipped_duplicate", folders=folders, left_out=left_out)
            )
            return
        if self.skip:
            msg = "Beets skipped an album for a reason other than a duplicate"
            raise RuntimeError(msg)
        album: Album = self.album
        self._import_run.add_album(
            ImportedAlbum(
                result="imported",
                folders=folders,
                album_id=_AlbumId.model_validate(album).id,
                track_count=len(self.imported_items()),
                left_out=left_out,
            )
        )


class _AlbumId(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    id: int


class _AlbumFields(_AlbumId):
    albumartist: str
    album: str


class _Session(ImportSession):
    """``beet import -A <folder>``, with beets-ui's reader and no questions."""

    def __init__(self, target: _Target, source: Path, run: _Run) -> None:
        super().__init__(target.beets_library, None, [os.fsencode(source)])
        self.import_run: _Run = run
        self.target: _Target = target

    @override
    def run(self) -> None:
        """Beets' pipeline for an import without autotagging or plugins, as
        ``ImportSession.run`` builds it, with beets-ui's reader first.

        Run on one thread, as Beets runs it with ``threaded: no``: each album
        goes through every stage before the next is read. So only one album
        is ever saving, between being added and its files' last handler, and
        the record names it.
        """
        self.set_config(config["import"])
        pl: pipeline.Pipeline[StageMessage, StageCoro] = pipeline.Pipeline(
            [
                _read_tasks(self),
                beets_stages.import_asis(self),
                beets_stages.manipulate_files(self),
            ]
        )
        pl.run_sequential()

    @override
    def get_duplicate_action(
        self, task: ImportTask, found_duplicates: Sequence[object]
    ) -> DuplicateAction:
        """Albums already in the library are skipped. Deciding about them is a
        later story.
        """
        return DuplicateAction.SKIP


def _read_tasks(session: _Session) -> Iterator[ImportTask]:
    """The albums in the session's folder, as Beets' ``read_tasks`` finds them.

    Files are grouped into albums by Beets' own ``albums_in_dir``, and each is
    read with ``Item.from_path``, which only reads it. Beets' own reader
    (``ImportTaskFactory.read_item``) would also write into the inbox for two
    kinds of file; those are left out instead, with every other file that is
    not imported, and reported.
    """
    [toppath] = session.paths
    run = session.import_run
    for dirs, paths in albums_in_dir(toppath):
        items: list[Item] = []
        left_out: list[LeftOutFile] = []
        for path in paths:
            item = _read_item(path, run.inbox)
            if isinstance(item, Item):
                items.append(item)
            else:
                left_out.append(LeftOutFile(path=run.relative(path), reason=item))
        if items:
            task = _AlbumTask(toppath, dirs, items, left_out, run, session.target)
            yield from task.handle_created(session)
        else:
            run.add_left_out(left_out)
    yield SentinelImportTask(toppath, None)


def _read_item(path: bytes, inbox: Path) -> Item | LeftOutReason:
    """The file at ``path`` as a Beets item, or why it is left out."""
    file = Path(os.fsdecode(path))
    if not file.resolve().is_relative_to(inbox):
        return "outside_inbox"
    if not file.suffix:
        return "no_extension"
    if _is_mp3_in_wav(file):
        return "mp3_in_wav"
    try:
        return Item.from_path(path)
    except ReadError as error:
        return "not_audio" if _is_unsupported_type(error) else "unreadable"


def _is_mp3_in_wav(file: Path) -> bool:
    """Whether ``file`` is a WAV file holding MP3 audio, as Beets decides it."""
    try:
        wave = mutagen.wave.WAVE(file)
    except mutagen.MutagenError:
        return False
    return _WaveInfo.model_validate(wave.info).audio_format == _WAVE_FORMAT_MPEGLAYER3


def _is_unsupported_type(error: ReadError) -> bool:
    """Whether Beets could not read a file because it is not audio of a type
    it supports, rather than because the audio is unreadable.

    That is mediafile's ``FileTypeError``, matched by name: mediafile ships no
    type information, so beets-ui's type checking refuses to import it. The
    tests pin both outcomes, so a rename is noticed.
    """
    return type(error.reason).__name__ == "FileTypeError"


class _WaveInfo(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    audio_format: int
