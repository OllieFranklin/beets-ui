"""Read the folder an import names in the inbox, without writing to it.

Beets' own reader (``ImportTaskFactory.read_item``) would also write into
the inbox for two kinds of file. beets-ui's leaves those out instead, with
every other file that is not imported, and reports them. See
engineering/importing.md.
"""

import os
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import override
lazy from collections.abc import Iterator, Mapping

import mutagen
import mutagen.wave
from beets.importer import ImportSession, ImportTask, SentinelImportTask
from beets.importer.tasks import albums_in_dir
from beets.library import Item, ReadError

from beets_ui.library.album_task import AlbumTask, ImportTarget
from beets_ui.library.errors import ImportFolderNotFoundError, InvalidImportFolderError
from beets_ui.library.fields import WaveInfo
from beets_ui.models.imports import LeftOutFile, LeftOutReason
lazy from beets_ui.library.import_run import ImportRun

_WAVE_FORMAT_MPEGLAYER3 = 0x55
"""The WAV format tag of MP3 audio, which Beets would remux into a new file."""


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


def read_tasks(
    session: ImportSession, run: ImportRun, target: ImportTarget
) -> Iterator[ImportTask]:
    """The albums in the session's folder, as Beets' ``read_tasks`` finds them.

    Files are grouped into albums by Beets' own ``albums_in_dir``, and each is
    read with ``Item.from_path``, which only reads it. Files in a folder with
    no importable audio belong to no album, and are reported on the import.
    """
    [toppath] = session.paths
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
            task = AlbumTask(toppath, dirs, items, left_out, run, target)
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
        return _ImportedItem.from_path(path)
    except ReadError as error:
        return "not_audio" if _is_unsupported_type(error) else "unreadable"


class _ImportedItem(Item):
    """A file being imported, as a Beets item whose tags must be written."""

    @override
    def try_write(
        self,
        path: bytes | None = None,
        tags: Mapping[str, object] | None = None,
        id3v23: bool | None = None,
    ) -> bool:
        """Beets writes the chosen candidate's tags to each copy with this.
        Beets' own logs a failure and goes on, which would leave the library
        and the file disagreeing; here it fails the import, so the album is
        cleaned up.
        """
        self.write(path=path, tags=tags, id3v23=id3v23)
        return True


def _is_mp3_in_wav(file: Path) -> bool:
    """Whether ``file`` is a WAV file holding MP3 audio, as Beets decides it."""
    try:
        wave = mutagen.wave.WAVE(file)
    except mutagen.MutagenError:
        return False
    return WaveInfo.model_validate(wave.info).audio_format == _WAVE_FORMAT_MPEGLAYER3


def _is_unsupported_type(error: ReadError) -> bool:
    """Whether Beets could not read a file because it is not audio of a type
    it supports, rather than because the audio is unreadable.

    That is mediafile's ``FileTypeError``, matched by name: mediafile ships no
    type information, so beets-ui's type checking refuses to import it. The
    tests pin both outcomes, so a rename is noticed.
    """
    return type(error.reason).__name__ == "FileTypeError"
