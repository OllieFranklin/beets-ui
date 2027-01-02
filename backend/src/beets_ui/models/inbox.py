"""The inbox listing's models: the albums an import would find, and the
folders as a tree. Served by ``GET /api/inbox`` (``api/inbox.py``).
"""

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
    name_usable: bool = Field(
        description=(
            "Whether it can be imported by its first folder's name. Not when that "
            "name is not valid UTF-8 (possible on Linux): the folder must be renamed."
        )
    )
    mixed_album_tags: bool = Field(
        description=(
            "Whether its files disagree on their album tag: some differ, or some "
            "have none. It may then be a folder of unrelated tracks, which Beets "
            "imports as one album."
        )
    )


class InboxFolder(StrictModel):
    """A folder of the inbox that holds an album, or files left out, or the
    inbox itself (path ``.``), which is the tree's top folder."""

    path: str = Field(description="Relative to the inbox, with forward slashes.")
    name: str
    album: int | None = Field(
        description="The position in the inbox's albums of the album that starts here."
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
