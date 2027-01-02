"""What became of each album an import finished: part of the import's status
in ``imports.py``.
"""

from typing import Annotated, Literal

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.duplicates import AlbumName, DuplicateOutcome
lazy from beets_ui.models.left_out import AlbumFolders, AlbumLeftOut

TagsUsed = Literal["candidate", "own", "own_edited"]
"""Which tags an album was added with."""


class ImportedAlbum(StrictModel):
    """An album added to the library.

    - ``candidate``: with the tags of the candidate you chose. Its files were
      written with them: if one cannot be, the import fails and the album is
      cleaned up. Files the release has no track for are not imported.
    - ``own``: with its files' own tags. Its files were copied unchanged, and
      written only with any edits made in its review.
    - ``own_edited``: with its files' own tags, as you edited them. Its files
      were written with them, as for a candidate.
    """

    result: Literal["imported"]
    folders: AlbumFolders
    tags: TagsUsed
    edited: bool = Field(description="Whether you edited its tags in its review.")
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


class NotFoundAlbum(StrictModel):
    """A chosen album that was not asked about, because no album started in
    its folder any more when its turn came: the inbox changed after the
    import started. ``folders`` holds only the folder it was chosen by.
    """

    result: Literal["not_found"]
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


type LeftReason = Literal["outside_music", "in_inbox", "not_deleted"]


class LeftFile(StrictModel):
    """A file of a removed album that was not deleted from the music folder."""

    path: str | None = Field(
        description=(
            "Relative to the music folder, with forward slashes. Null for a file stored "
            "outside it, which is never named by its host path."
        )
    )
    reason: LeftReason = Field(
        description=(
            "outside_music: it is outside the music folder, such as through a link, so it "
            "is never deleted. in_inbox: it is in the inbox, which is never changed. "
            "not_deleted: deleting it failed (error)."
        )
    )
    error: str | None = Field(description="Why deleting it failed. Null unless not_deleted.")


class FailedAlbum(StrictModel):
    """An album added to the library, whose review could not be shown or
    whose removal failed. The import fails with it, and says why.
    """

    result: Literal["failed"]
    folders: AlbumFolders
    left_out: AlbumLeftOut
    failure: Literal["review_unavailable", "removal_failed", "album_gone"] = Field(
        description=(
            "Why: its review could not be shown; removing it failed; or it had already "
            "left the library when its review answered remove, so none of its files were "
            "deleted, and they may still be in the music folder."
        )
    )
    in_library: bool = Field(
        description=(
            "Whether the album is still in the library. If it is, none of its files were deleted."
        )
    )
    album_id: int | None = Field(description="Its ID in the library. Null if not in_library.")
    files_left: list[LeftFile] = Field(
        description=(
            "Its files left in the music folder after it was removed from the library. "
            "Empty if it is still in the library, or if it was album_gone."
        )
    )
    replaced: list[AlbumName] = Field(
        description=(
            "Albums already in the library that it replaced when it was added. They are "
            "gone, whatever became of it."
        )
    )


type FinishedAlbum = (
    ImportedAlbum
    | RemovedAlbum
    | FailedAlbum
    | SkippedAlbum
    | SkippedByAnswer
    | NotImportedAlbum
    | NotFoundAlbum
)

type AlbumResult = Annotated[FinishedAlbum, Field(discriminator="result")]
