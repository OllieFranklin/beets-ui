"""The record of the album an import is saving.

Beets adds an album to the library before it copies the album's files, and
plugins act on the copies after that. While each album saves, the importer
keeps a record of it in a file next to the library (:class:`SavingRecorder`),
so that an album a restart or a failure leaves half-imported can be cleaned
up (``recovery.py``). See engineering/import-recovery.md.
"""

import os
from contextvars import ContextVar
from typing import ClassVar, Unpack
lazy from pathlib import Path

from beets.plugins import BeetsPlugin
from pydantic import BaseModel, ConfigDict, Field

# Defined by Beets for type checking only. Annotations are never evaluated.
lazy from beets.events import ItemPathEventArgs

lazy from beets_ui.models.duplicates import AlbumName

RECORD_NAME = "import-saving.json"
"""The record's file name. It sits next to the library database, and is
written as ``import-saving.json.new`` and then renamed.
"""


def record_path(library: Path) -> Path:
    """The record of the album an import is saving into ``library``."""
    return library.with_name(RECORD_NAME)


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


class ReplacedAlbum(_RecordModel):
    """An album already in the library that the album being saved replaces."""

    album_id: int
    album_artist: str
    album: str


class SavingRecord(_RecordModel):
    """The record of the album being saved, as stored in the record file."""

    folders: list[str]
    """The album's folders, as the API reports them."""
    album_id: int | None
    album_artist: str | None
    album: str | None
    copies: list[SavedCopy]
    """Each copy Beets has finished, in order."""
    replaced: list[ReplacedAlbum] = Field(default_factory=list)
    """The albums Beets removes, or has removed, because this one replaces
    them. Missing from a record written before replacing was possible.
    """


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
        )
        self._write()

    def added(self, album_id: int, album_artist: str, album: str) -> None:
        """Beets added the album to the library (not yet committed)."""
        self._record = self._record.model_copy(
            update={"album_id": album_id, "album_artist": album_artist, "album": album}
        )
        self._write()

    def replacing(self, albums: list[AlbumName]) -> None:
        """Beets is about to remove ``albums``, which the album replaces."""
        replaced = [
            *self._record.replaced,
            *(
                ReplacedAlbum(
                    album_id=album.album_id, album_artist=album.album_artist, album=album.album
                )
                for album in albums
            ),
        ]
        self._record = self._record.model_copy(update={"replaced": replaced})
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
        new = new_record_path(self._path)
        with new.open("wb") as file:
            _ = file.write(self._record.model_dump_json().encode())
            file.flush()
            os.fsync(file.fileno())
        _ = new.replace(self._path)


def new_record_path(record: Path) -> Path:
    """Where a record is written before it replaces the old one."""
    return record.with_name(record.name + ".new")


def has_record(record: Path) -> bool:
    """Whether an album still needs cleaning up."""
    return record.exists()


saving_now: ContextVar[SavingRecorder | None] = ContextVar("beets_ui_saving", default=None)
"""The record of the album being saved on this thread, if one is. The album
task sets it while Beets adds and copies the album."""


def _record_copy(**event: Unpack[ItemPathEventArgs]) -> None:
    """Beets' ``item_copied`` event: a copy has finished. Every copy belongs to
    an album being saved, so one that does not is a bug.
    """
    recorder = saving_now.get()
    if recorder is None:
        msg = "Beets copied a file with no album being saved"
        raise RuntimeError(msg)
    recorder.copied(event["source"], event["destination"])


# Beets sends events only to the listeners in this registry. Plugins add
# theirs with ``BeetsPlugin.register_listener``, whose overloads Beets 2.15
# annotates so that no function type-checks against them, so beets-ui adds
# its own directly. It is a listener, not a plugin: none is ever loaded.
BeetsPlugin.listeners["item_copied"].append(_record_copy)
