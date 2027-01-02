"""The inbox listing's models: the albums an import would find, and the
folders as a tree. Served by ``GET /api/inbox`` (``api/inbox.py``).
"""

from typing import Literal

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.left_out import LeftOutFile


class InboxAlbum(StrictModel):
    """An album the import would find, and ask about."""

    folders: list[str] = Field(
        description=(
            "Its folders, relative to the inbox, with forward slashes, as the "
            "import reports them. The first is where it starts: the folder of a "
            "multi-disc album's discs, or its first disc."
        )
    )
    disc_folders: list[str] = Field(
        description=(
            "Its discs' folders, when each disc is a folder: either folders right "
            "below its first folder (CD1, CD2), or its first folder and the folders "
            "beside it (Set Disc 1, Set Disc 2). Folders below a disc, such as "
            "CD1/Scans, are not discs. Empty if its discs are not folders."
        )
    )
    track_count: int = Field(description="The files it would import.")
    formats: list[str] = Field(description="Its files' formats, such as FLAC and MP3, sorted.")
    disc_count: int = Field(
        description="The different disc numbers its files' tags give; 1 if none do."
    )
    left_out: list[LeftOutFile] = Field(description="Files in its folders it would not import.")


NotImportableReason = Literal[
    "whole_inbox", "part_of_album", "part_of_album_at_top", "no_album", "name_not_usable"
]
"""Why a folder can't be imported on its own.

- ``whole_inbox``: it is the inbox; importing all of it in one go is a later story.
- ``part_of_album``: it holds part of an album, such as one of two disc
  folders side by side; the folder above holds all of it.
- ``part_of_album_at_top``: the same, at the top of the inbox, which can't
  be imported.
- ``no_album``: no album lies inside it.
- ``name_not_usable``: ``POST /api/import`` can't find it by the name the
  listing reports, such as a name that is not valid UTF-8 (possible on
  Linux), or a link to a folder outside the inbox.
"""


class InboxFolder(StrictModel):
    """A folder of the inbox that holds an album, or files left out, or the
    inbox itself (path ``.``), which is the tree's top folder."""

    path: str = Field(description="Relative to the inbox, with forward slashes.")
    name: str
    importable: bool = Field(
        description=(
            "Whether importing it (POST /api/import) imports only whole albums: "
            "at least one album lies inside it, and none lies partly outside it. "
            "The inbox itself, the tree's one top folder, never is: importing all of "
            "it in one go is a later story."
        )
    )
    not_importable: NotImportableReason | None = Field(
        description="Why it can't be imported on its own; null if it can."
    )
    album: int | None = Field(
        description="The position in the inbox's albums of the album that starts here."
    )
    albums: list[int] = Field(
        description=(
            "The positions in the inbox's albums of the albums importing it would "
            "import, in import order. Empty if it cannot be imported."
        )
    )
    folders: list[InboxFolder] = Field(description="Its folders, sorted by name.")


class Inbox(StrictModel):
    """The inbox as an import of all of it would find it."""

    albums: list[InboxAlbum] = Field(description="In the order an import would ask about them.")
    left_out: list[LeftOutFile] = Field(
        description=(
            "Files in folders with no audio that can be imported. They belong to no album."
        )
    )
    folders: list[InboxFolder] = Field(description="Its top folders, sorted by name.")
