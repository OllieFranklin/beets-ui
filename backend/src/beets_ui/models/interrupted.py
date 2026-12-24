"""An album an import left half-imported, and its cleanup, as ``/api/import``
reports it: in a failed import's status (``imports.py``), or after a restart
that interrupted one. See engineering/import-recovery.md.
"""

from typing import Literal

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.duplicates import AlbumName


class InterruptedAlbum(StrictModel):
    """An album that an import left half-imported, and its cleanup.

    It was removed from the library with the copies Beets reported, unless
    the cleanup failed. Then nothing is imported until a restart cleans it up.
    """

    folders: list[str] = Field(
        description=(
            "Its folders in the inbox, relative to it, with forward slashes: "
            "import them again. Empty if the record of the album could not be read."
        )
    )
    album_artist: str | None = Field(description="Null if Beets had not added it yet.")
    album: str | None = Field(description="Null if Beets had not added it yet.")
    cleanup: Literal["done", "failed"]
    message: str | None = Field(description="Why the cleanup failed. Null when it is done.")
    leftover_folders: list[str] = Field(
        description=(
            "Folders in the music area, relative to it, with forward slashes, that "
            "may hold a copy cut off half-way. They were left as they are."
        )
    )
    replaced: list[AlbumName] = Field(
        description=(
            "Albums already in the library that this album was replacing. Removing "
            "them had begun, so their files in the music area are gone, or partly "
            "gone, for good: the cleanup cannot bring them back."
        )
    )


class ImportInterrupted(StrictModel):
    """beets-ui restarted while an album was being saved. At startup the album
    was cleaned up. Reported until the next import starts.
    """

    status: Literal["interrupted"]
    interrupted: InterruptedAlbum
