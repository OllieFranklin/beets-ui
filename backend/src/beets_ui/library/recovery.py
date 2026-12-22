"""Clean up an album that an import left half-imported.

Beets adds an album to the library before it copies the album's files, and
plugins act on the copies after that. Stopped in between, by a restart or a
failure, the library keeps an album that was only partly saved. While each
album saves, the importer keeps a record of it (:class:`SavingRecorder`), and
:func:`clean_up_interrupted` uses it to remove that album and the copies Beets
made. See engineering/importing.md#interrupted-imports.
"""

import logging
import os
import sqlite3
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from beets_ui.library.backup import backup_library, os_reason
from beets_ui.library.beets_db import ScopedBeetsLibrary
from beets_ui.library.errors import (
    LibraryBackupError,
    LibraryError,
    LibraryNotFoundError,
)
from beets_ui.library.paths import relative_report
from beets_ui.library.schema import pending_changes

logger = logging.getLogger(__name__)

BACKUP_PURPOSE = "before-import-cleanup"
"""Names the backup taken before a cleanup."""


class _Model(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid", frozen=True)


class InterruptedAlbum(_Model):
    """An album that an import left half-imported, and its cleanup.

    It was removed from the library with the copies Beets reported, unless
    the cleanup failed. Then nothing is imported until a restart cleans it up.
    """

    folders: list[str] = Field(
        description="Its folders in the inbox, relative to it, with forward slashes: "
        + "import them again. Empty if the record of the album could not be read."
    )
    album_artist: str | None = Field(description="Null if Beets had not added it yet.")
    album: str | None = Field(description="Null if Beets had not added it yet.")
    cleanup: Literal["done", "failed"]
    message: str | None = Field(description="Why the cleanup failed. Null when it is done.")
    leftover_folders: list[str] = Field(
        description="Folders in the music area, relative to it, with forward slashes, that "
        + "may hold a copy cut off half-way. They were left as they are."
    )


class _RecordModel(BaseModel):
    # Paths are stored as their bytes, in base64: a name may not be valid UTF-8.
    model_config: ClassVar[ConfigDict] = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        ser_json_bytes="base64",
        val_json_bytes="base64",
    )


class SavedCopy(_RecordModel):
    source: bytes
    destination: bytes


class SavingRecord(_RecordModel):
    """The record of the album being saved, as stored in the record file."""

    folders: list[str]
    """The album's folders, as the API reports them."""
    album_id: int | None
    album_artist: str | None
    album: str | None
    copies: list[SavedCopy]
    """Each copy Beets has finished, in order."""
    removed_album_ids: list[int]
    """Albums the duplicate decision removed. None can be yet: duplicates are skipped."""


class SavingRecorder:
    """Keeps the record of the one album being saved, in the file ``path``.

    Each change replaces the file whole (a new file, then a rename), so a
    process stopped at any point leaves either the old record or the new one.
    """

    def __init__(self, path: Path, folders: list[str]) -> None:
        """Write the record of a new album, before Beets adds it.

        Raises :class:`FileExistsError` if a record is already there: it names
        an album still to be cleaned up, and is never overwritten.
        """
        if path.exists():
            msg = "A record of an album being saved already exists"
            raise FileExistsError(msg)
        self._path: Path = path
        self._record: SavingRecord = SavingRecord(
            folders=folders,
            album_id=None,
            album_artist=None,
            album=None,
            copies=[],
            removed_album_ids=[],
        )
        self._write()

    def added(self, album_id: int, album_artist: str, album: str) -> None:
        """Beets added the album to the library (not yet committed)."""
        self._record = self._record.model_copy(
            update={"album_id": album_id, "album_artist": album_artist, "album": album}
        )
        self._write()

    def copied(self, source: bytes, destination: bytes) -> None:
        """Beets finished copying ``source`` to ``destination``."""
        copies = [*self._record.copies, SavedCopy(source=source, destination=destination)]
        self._record = self._record.model_copy(update={"copies": copies})
        self._write()

    def finished(self) -> None:
        """The album has saved: delete the record."""
        self._path.unlink()

    def _write(self) -> None:
        new = _new_record_path(self._path)
        with new.open("wb") as file:
            _ = file.write(self._record.model_dump_json().encode())
            file.flush()
            os.fsync(file.fileno())
        _ = new.replace(self._path)


def _new_record_path(record: Path) -> Path:
    """Where a record is written before it replaces the old one."""
    return record.with_name(record.name + ".new")


def has_record(record: Path) -> bool:
    """Whether an album still needs cleaning up."""
    return record.exists()


class _CleanupError(Exception):
    """Why a cleanup cannot go on. The message names no host path."""


def clean_up_interrupted(
    *, record: Path, library: Path, music_dir: Path | None, inbox_dir: Path | None
) -> InterruptedAlbum | None:
    """Clean up the album named by the record file ``record``, if there is one.

    Returns None, without writing anything, when there is no record. Otherwise
    backs the library up, removes the album and its tracks from it, deletes
    the copies the record lists and the album's art file, removes the folders
    in the music area left empty, and deletes the record. Never deletes a file
    outside ``music_dir``, in ``inbox_dir``, or that another album's track or
    art points at.

    Never raises: a failure is logged and returned, and the record and the
    backup are kept.
    """
    try:
        saved = SavingRecord.model_validate_json(record.read_bytes())
    except FileNotFoundError:
        # A stop while the first record was being written leaves only its
        # new file: nothing had been added yet. It is overwritten anyway.
        with suppress(OSError):
            _new_record_path(record).unlink(missing_ok=True)
        return None
    except OSError, ValidationError:
        logger.exception("The record of an album being saved could not be read")
        return _set_aside(record)
    try:
        return _clean_up(
            saved, record=record, library=library, music_dir=music_dir, inbox_dir=inbox_dir
        )
    except _CleanupError as error:
        logger.exception("The half-imported album in %s was not cleaned up", saved.folders)
        return _failed(saved, str(error))
    except LibraryBackupError as error:
        logger.exception("The half-imported album in %s was not cleaned up", saved.folders)
        return _failed(saved, f"the library could not be backed up: {error.reason}")
    except LibraryError as error:
        logger.exception("The half-imported album in %s was not cleaned up", saved.folders)
        return _failed(saved, f"the library could not be opened: {type(error).__name__}")
    except sqlite3.Error as error:
        # SQLite's messages name no path.
        logger.exception("The half-imported album in %s was not cleaned up", saved.folders)
        return _failed(saved, f"the library could not be changed: {error}")
    except OSError as error:
        logger.exception("The half-imported album in %s was not cleaned up", saved.folders)
        return _failed(saved, f"{type(error).__name__}: {os_reason(error)}")
    except Exception as error:
        # Beets' code is not beets-ui's, and may raise anything. Its message
        # may name a host path, so only the type is reported.
        logger.exception("The half-imported album in %s was not cleaned up", saved.folders)
        return _failed(saved, type(error).__name__)


def _set_aside(record: Path) -> InterruptedAlbum:
    """Move an unreadable record aside, so that it does not refuse imports
    for good: every restart would fail to read it again.
    """
    aside = record.with_name(f"{record.name}.{datetime.now(UTC):%Y-%m-%dT%H%M%S%fZ}.invalid")
    try:
        _ = record.rename(aside)
    except OSError:
        logger.exception("The unreadable record %s could not be moved aside", record)
        return _failed(
            None,
            f"the record of the album, {record.name} in the config directory, could not be "
            + "read or moved aside. Imports are refused until it is deleted.",
        )
    logger.error(
        "The unreadable record of an album being saved was moved to %s. The album it named "
        + "was not cleaned up, and may still be in the library, half-imported.",
        aside,
    )
    return _failed(
        None,
        "the record of the album could not be read, so the album was not cleaned up and "
        + f"may still be in the library. The record was moved to {aside.name} in the config "
        + "directory.",
    )


def _failed(saved: SavingRecord | None, message: str) -> InterruptedAlbum:
    return InterruptedAlbum(
        folders=[] if saved is None else saved.folders,
        album_artist=None if saved is None else saved.album_artist,
        album=None if saved is None else saved.album,
        cleanup="failed",
        message=message,
        leftover_folders=[],
    )


def _clean_up(
    saved: SavingRecord,
    *,
    record: Path,
    library: Path,
    music_dir: Path | None,
    inbox_dir: Path | None,
) -> InterruptedAlbum:
    if music_dir is None or not music_dir.is_dir():
        msg = "the music directory is not configured or does not exist"
        raise _CleanupError(msg)
    if not library.is_file():
        raise LibraryNotFoundError(library)
    # Beets would migrate a library it opens for writing. Only startup's
    # migration does, and it has failed if anything is pending.
    if pending_changes(library):
        msg = "the library needs migrating first"
        raise _CleanupError(msg)
    backup = backup_library(library, BACKUP_PURPOSE)
    deleted, leftovers = _remove_album(saved, library, music_dir, inbox_dir)
    record.unlink()
    _new_record_path(record).unlink(missing_ok=True)
    logger.warning(
        "Cleaned up the album %s - %s (library album %s), left half-imported from %s: "
        + "removed it from the library and deleted %s files (%s). Import it again from the "
        + "inbox. Folders that may hold a copy cut off half-way: %s. The library was backed "
        + "up first to %s",
        saved.album_artist,
        saved.album,
        saved.album_id,
        saved.folders,
        len(deleted),
        [str(path) for path in deleted],
        leftovers or "none",
        backup,
    )
    return InterruptedAlbum(
        folders=saved.folders,
        album_artist=saved.album_artist,
        album=saved.album,
        cleanup="done",
        message=None,
        leftover_folders=leftovers,
    )


class _AlbumFields(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    id: int
    artpath: bytes | None


class _ItemAlbum(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    album_id: int | None


class _ItemPath(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    path: bytes


def _remove_album(
    saved: SavingRecord, library: Path, music_dir: Path, inbox_dir: Path | None
) -> tuple[list[Path], list[str]]:
    """Delete the album's files, then remove it, if Beets committed it, and its
    tracks from the library. Returns the files deleted, and the folders that
    may hold a copy cut off half-way, relative to the music area.

    The album's rows are removed last: they hold its art path and where its
    uncopied tracks would go, so a cleanup stopped before then finds them
    again when it is run again.
    """
    music = music_dir.resolve()
    beets_library = ScopedBeetsLibrary(library, mode="rw", music_dir=music_dir)
    try:
        with beets_library.music_dir_context():
            # Missing if the restart came before Beets committed it.
            album = None if saved.album_id is None else beets_library.get_album(saved.album_id)
            files = [copy.destination for copy in saved.copies]
            uncopied_folders: list[Path] = []
            if album is not None:
                artpath = _AlbumFields.model_validate(album).artpath
                if artpath:
                    files.append(artpath)
                copied = {path for copy in saved.copies for path in (copy.source, copy.destination)}
                for item in album.items():
                    if _ItemPath.model_validate(item).path not in copied:
                        uncopied_folders.append(_path(item.destination()).parent)
            referenced = _referenced(beets_library, saved.album_id)
            deleted = _delete_files(files, music=music, inbox=inbox_dir, referenced=referenced)
            _prune([*(path.parent for path in deleted), *uncopied_folders], music)
            leftovers = sorted(
                {
                    relative_report(os.fsencode(folder), music)
                    for folder in uncopied_folders
                    if folder.is_dir()
                }
            )
            if album is not None:
                with beets_library.transaction():
                    album.remove(delete=False, with_items=True)
    finally:
        beets_library.close()
    return deleted, leftovers


def _referenced(beets_library: ScopedBeetsLibrary, album_id: int | None) -> set[Path]:
    """Every file a track or the art of an album other than ``album_id`` points at."""
    referenced = {
        _path(_ItemPath.model_validate(item).path)
        for item in beets_library.items()
        if _ItemAlbum.model_validate(item).album_id != album_id
    }
    for other in beets_library.albums():
        fields = _AlbumFields.model_validate(other)
        if fields.id != album_id and fields.artpath:
            referenced.add(_path(fields.artpath))
    return referenced


def _path(path: bytes) -> Path:
    return Path(os.fsdecode(path)).resolve()


def _delete_files(
    files: list[bytes], *, music: Path, inbox: Path | None, referenced: set[Path]
) -> list[Path]:
    """Delete each of ``files`` that is safe to delete, and return those deleted."""
    inbox_root = None if inbox is None else inbox.resolve()
    deleted: list[Path] = []
    for raw in files:
        path = _path(raw)
        if not path.is_relative_to(music) or path == music:
            logger.warning("Cleanup: not deleting %s, which is outside the music area", path)
        elif inbox_root is not None and path.is_relative_to(inbox_root):
            logger.warning("Cleanup: not deleting %s, which is in the inbox", path)
        elif path in referenced:
            logger.warning("Cleanup: not deleting %s, which another album points at", path)
        elif path.is_file():
            path.unlink()
            deleted.append(path)
    return deleted


def _prune(folders: list[Path], music: Path) -> None:
    """Remove each of ``folders``, and then its parents, while they are empty,
    up to but not including the music area.
    """
    for start in sorted(set(folders), key=lambda folder: len(folder.parts), reverse=True):
        folder = start
        while folder != music and folder.is_relative_to(music):
            try:
                folder.rmdir()
            except FileNotFoundError:
                pass
            except OSError:
                # Not empty, or not a folder.
                break
            folder = folder.parent
