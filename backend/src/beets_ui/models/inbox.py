"""The inbox listing's models: the albums an import would find, and the
folders as a tree. Served by ``GET /api/inbox`` (``api/inbox.py``).
"""

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.imports import LeftOutFile


class InboxAlbum(StrictModel):
    """An album the import would find, and ask about."""

    folders: list[str] = Field(
        description=(
            "Its folders, relative to the inbox, with forward slashes, as the "
            "import reports them. The first is where it starts: the folder of a "
            "multi-disc album's discs, or its first disc."
        )
    )
    track_count: int = Field(description="The files it would import.")
    formats: list[str] = Field(description="Its files' formats, such as FLAC and MP3, sorted.")
    disc_count: int = Field(
        description="The different disc numbers its files' tags give; 1 if none do."
    )
    left_out: list[LeftOutFile] = Field(description="Files in its folders it would not import.")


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
