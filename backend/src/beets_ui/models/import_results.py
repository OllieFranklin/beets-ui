"""What became of each album an import finished: part of the import's status
in ``imports.py``.
"""

from typing import Annotated, Literal

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.duplicates import AlbumName, DuplicateOutcome
lazy from beets_ui.models.left_out import AlbumFolders, AlbumLeftOut


class ImportedAlbum(StrictModel):
    """An album added to the library.

    - ``candidate``: with the tags of the candidate you chose. Its files were
      written with them: if one cannot be, the import fails and the album is
      cleaned up. Files the release has no track for are not imported.
    - ``own``: with its files' own tags. Its files were copied unchanged.
    - ``own_edited``: with its files' own tags, as you edited them. Its files
      were written with them, as for a candidate.
    """

    result: Literal["imported"]
    folders: AlbumFolders
    tags: Literal["candidate", "own", "own_edited"]
    album_id: int
    track_count: int
    left_out: AlbumLeftOut
    duplicates: DuplicateOutcome | None = Field(
        description="Null if the library had no album it duplicated."
    )


class SkippedAlbum(StrictModel):
    """An album not imported because the library already has it, and the
    answer did not decide about every album Beets found: one was added to the
    library after the question was asked.

    Beets finds it by album artist and album title. The library is unchanged.
    """

    result: Literal["skipped_duplicate"]
    folders: AlbumFolders
    left_out: AlbumLeftOut


class SkippedByAnswer(StrictModel):
    """An album not imported because you answered skip."""

    result: Literal["skipped"]
    folders: AlbumFolders
    left_out: AlbumLeftOut


class NotImportedAlbum(StrictModel):
    """An album not imported because the import was stopped before it was
    added: the one waiting at the time, and every album after it.
    """

    result: Literal["not_imported"]
    folders: AlbumFolders
    left_out: AlbumLeftOut


class RemovedAlbum(StrictModel):
    """An album added to the library, then removed from it in its review: its
    rows, its copies in the music folder, its art and its emptied folders are
    gone. Its originals stay in the inbox, to import again.
    """

    result: Literal["removed"]
    folders: AlbumFolders
    left_out: AlbumLeftOut
    replaced: list[AlbumName] = Field(
        description=(
            "Albums already in the library that it replaced when it was added. They are "
            "gone for good: removing it did not bring them back."
        )
    )


type FinishedAlbum = (
    ImportedAlbum | RemovedAlbum | SkippedAlbum | SkippedByAnswer | NotImportedAlbum
)

type AlbumResult = Annotated[FinishedAlbum, Field(discriminator="result")]
