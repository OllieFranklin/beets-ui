"""Read folders of the inbox as Beets' read stage would, without writing to them.

One reader for the import (:func:`read_tasks`) and for listing the inbox
(:func:`read_albums`), so the two find the same albums. Beets' own reader
(``ImportTaskFactory.read_item``) would also write into the inbox for two
kinds of file. beets-ui's leaves those out instead, with every other file
that is not imported, and reports them. See engineering/importing.md.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import override
lazy from collections.abc import Iterator, Mapping, Sequence

import mutagen
import mutagen.wave
from beets import config
from beets.importer import ImportSession, ImportTask, SentinelImportTask
from beets.importer.tasks import albums_in_dir
from beets.library import Item, ReadError
from beets.util import sorted_walk

from beets_ui.library.album_task import AlbumTask
from beets_ui.library.fields import WaveInfo
from beets_ui.library.paths import relative_report
from beets_ui.models.import_results import NotFoundAlbum
from beets_ui.models.left_out import LeftOutFile, LeftOutReason
lazy from beets_ui.library.import_run import ImportRun
lazy from beets_ui.library.import_target import ImportTarget

_WAVE_FORMAT_MPEGLAYER3 = 0x55
"""The WAV format tag of MP3 audio, which Beets would remux into a new file."""


@dataclass(frozen=True)
class ReadAlbum:
    """An album as Beets' read stage finds it: its folders, the files it
    imports, read as Beets items, and the files in its folders it leaves out.
    """

    folders: list[bytes]
    items: list[Item]
    left_out: list[LeftOutFile]


@dataclass(frozen=True)
class NoAudio:
    """Files in folders that Beets groups as an album, none of which can be
    imported, such as a ``Scans`` folder of artwork. They belong to no album.
    """

    left_out: list[LeftOutFile]


def read_albums(inbox: Path) -> Iterator[ReadAlbum | NoAudio]:
    """The albums in the resolved ``inbox``, in the order Beets' read stage
    finds them.

    Files are grouped into albums by Beets' own ``albums_in_dir``, and each is
    read with ``Item.from_path``, which only reads it.
    """
    for folders, paths in albums_in_dir(os.fsencode(inbox)):
        yield _read_album(folders, paths, inbox, Item)


def has_audio(paths: Sequence[bytes], inbox: Path) -> bool:
    """Whether any of the files at ``paths`` can be imported, so that Beets'
    grouping of them is an album. Opens them only until one can.
    """
    return any(isinstance(_read_item(path, inbox, Item), Item) for path in paths)


def reread_album(folders: Sequence[bytes], inbox: Path) -> ReadAlbum | NoAudio:
    """The album in ``folders``, folders of the resolved ``inbox``, read
    again: the files directly in each, as :func:`read_albums` found them,
    skipping those Beets' ``ignore`` settings skip. The folders are not
    grouped again, so files moved to another folder are not found.
    """
    ignore = [os.fsencode(pattern) for pattern in config["ignore"].as_str_seq()]
    ignore_hidden = config["ignore_hidden"].get(bool)
    paths: list[bytes] = []
    for folder in folders:
        # Its first level only: the folders below it are not this album's,
        # or are among ``folders`` themselves.
        for _, _, names in sorted_walk(folder, ignore=ignore, ignore_hidden=ignore_hidden):
            paths.extend(
                os.fsencode(Path(os.fsdecode(folder), os.fsdecode(name))) for name in names
            )
            break
    return _read_album(list(folders), paths, inbox, _ImportedItem)


def _read_album(
    folders: list[bytes], paths: Sequence[bytes], inbox: Path, item_type: type[Item]
) -> ReadAlbum | NoAudio:
    items: list[Item] = []
    left_out: list[LeftOutFile] = []
    for path in paths:
        item = _read_item(path, inbox, item_type)
        if isinstance(item, Item):
            items.append(item)
        else:
            left_out.append(LeftOutFile(path=relative_report(path, inbox), reason=item))
    return ReadAlbum(folders, items, left_out) if items else NoAudio(left_out)


def read_tasks(
    session: ImportSession, chosen: Sequence[bytes], run: ImportRun, target: ImportTarget
) -> Iterator[ImportTask]:
    """The albums in the session's folders that start in a ``chosen`` folder,
    as Beets' ``read_tasks`` finds them, each file read as the listing reads it.

    An album not chosen is dropped here, before it is a task, so nothing in
    Beets ever sees it, and its files are not reported. Files in a folder with
    no importable audio belong to no album, and are reported on the import.

    The inbox may change while earlier albums wait for their answers. A chosen
    album that no longer starts in its folder by the time it is read is
    reported as not found, once every other album has finished.
    """
    unread = dict.fromkeys(chosen)
    for toppath in session.paths:
        for folders, paths in albums_in_dir(toppath):
            if folders[0] not in unread and has_audio(paths, run.inbox):
                continue
            match _read_album(folders, paths, run.inbox, _ImportedItem):
                case ReadAlbum() as found:
                    unread.pop(folders[0], None)
                    task = AlbumTask(
                        toppath, found.folders, found.items, found.left_out, run, target
                    )
                    yield from task.handle_created(session)
                case NoAudio() as found:
                    run.add_left_out(found.left_out)
        yield SentinelImportTask(toppath, None)
    for start in unread:
        run.add_album(NotFoundAlbum(result="not_found", folders=[run.relative(start)], left_out=[]))


def _read_item(path: bytes, inbox: Path, item_type: type[Item]) -> Item | LeftOutReason:
    """The file at ``path`` as a Beets item, or why it is left out."""
    file = Path(os.fsdecode(path))
    if not file.resolve().is_relative_to(inbox):
        return "outside_inbox"
    if not file.suffix:
        return "no_extension"
    if _is_mp3_in_wav(file):
        return "mp3_in_wav"
    try:
        return item_type.from_path(path)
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
