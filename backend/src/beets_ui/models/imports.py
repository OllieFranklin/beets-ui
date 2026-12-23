"""The import's models: its status, each album's question and result, and
the answers. Served by ``/api/import`` (``api/imports.py``).
"""

from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from beets_ui.models.base import StrictModel

type LeftOutReason = Literal[
    "not_audio",
    "no_extension",
    "mp3_in_wav",
    "unreadable",
    "outside_inbox",
    "no_track_in_release",
]


class LeftOutFile(StrictModel):
    """A file in the imported folder that was not imported.

    - ``not_audio``: Beets cannot read it as audio, such as cover art or a log.
    - ``no_extension``: Beets would probe it with ``ffprobe`` and write a copy
      with an extension into the inbox.
    - ``mp3_in_wav``: a WAV file holding MP3 audio. Beets would write the MP3
      stream next to it and delete the WAV. Rename or convert it to ``.mp3``.
    - ``unreadable``: an audio file Beets could not read.
    - ``outside_inbox``: a link to a file outside the inbox.
    - ``no_track_in_release``: the album was added with a candidate's tags,
      and the release has no track for this file.
    """

    path: str = Field(
        description=(
            "Relative to the inbox, with forward slashes. Bytes of a name that "
            "is not valid UTF-8 are escaped, as in caf\\xe9.jpg."
        )
    )
    reason: LeftOutReason


class ImportedAlbum(StrictModel):
    """An album added to the library.

    - ``candidate``: with the tags of the candidate you chose. Its files were
      written with them: if one cannot be, the import fails and the album is
      cleaned up. Files the release has no track for are not imported.
    - ``own``: with its files' own tags. Its files were copied unchanged.
    """

    result: Literal["imported"]
    folders: list[str] = Field(description="Relative to the inbox, with forward slashes.")
    tags: Literal["candidate", "own"]
    album_id: int
    track_count: int
    left_out: list[LeftOutFile] = Field(description="Files in its folders that were not imported.")


class SkippedAlbum(StrictModel):
    """An album not imported because the library already has it.

    Beets finds it by album artist and album title. The library is unchanged.
    """

    result: Literal["skipped_duplicate"]
    folders: list[str] = Field(description="Relative to the inbox, with forward slashes.")
    left_out: list[LeftOutFile] = Field(description="Files in its folders that were not imported.")


class SkippedByAnswer(StrictModel):
    """An album not imported because you answered skip."""

    result: Literal["skipped"]
    folders: list[str] = Field(description="Relative to the inbox, with forward slashes.")
    left_out: list[LeftOutFile] = Field(description="Files in its folders that were not imported.")


class NotImportedAlbum(StrictModel):
    """An album not imported because the import was stopped before it was
    added: the one waiting at the time, and every album after it.
    """

    result: Literal["not_imported"]
    folders: list[str] = Field(description="Relative to the inbox, with forward slashes.")
    left_out: list[LeftOutFile] = Field(description="Files in its folders that were not imported.")


type FinishedAlbum = ImportedAlbum | SkippedAlbum | SkippedByAnswer | NotImportedAlbum

type AlbumResult = Annotated[FinishedAlbum, Field(discriminator="result")]


class Candidate(StrictModel):
    """A release a metadata source offers for the waiting album."""

    artist: str | None
    album: str | None
    year: int | None
    track_count: int = Field(description="The release's tracks, whether or not a file matches.")
    match: float = Field(
        ge=0,
        le=100,
        description=(
            "How well the album's files match the release, as a percentage, "
            "rounded to one decimal place, as beet shows it."
        ),
    )
    data_source: str | None = Field(description="The metadata source, such as MusicBrainz.")


class AlbumQuestion(StrictModel):
    """An album waiting for an answer: ``POST /api/import/answer``."""

    album: int = Field(
        description=(
            "The album's number, from 1, counted across every import since the app "
            "started. An answer names it, so an answer meant for another import's album is "
            "refused."
        )
    )
    folders: list[str] = Field(description="Relative to the inbox, with forward slashes.")
    candidates: list[Candidate] = Field(description="Best first. An answer names one by index.")
    lookup_error: str | None = Field(
        description=(
            "Why looking the album up failed, such as ConnectionError, or null. "
            "Its candidates are then empty; trying again later may find some."
        )
    )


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


class _ImportFields(StrictModel):
    folder: str = Field(description="The imported folder, relative to the inbox.")
    albums: list[AlbumResult] = Field(
        description="Each album Beets found that has finished, in Beets' order."
    )
    left_out: list[LeftOutFile] = Field(
        description="Files in folders that held no importable audio, so belong to no album."
    )


class ImportRunning(_ImportFields):
    status: Literal["running"]


class ImportWaiting(_ImportFields):
    """An album waits for an answer. The import goes on once it has one."""

    status: Literal["waiting"]
    question: AlbumQuestion


class ImportFinished(_ImportFields):
    status: Literal["finished"]


class ImportStopped(_ImportFields):
    """The import was stopped, by the stop answer or by the app shutting down.
    Albums imported before it stay in the library; the rest are listed as not
    imported.
    """

    status: Literal["stopped"]


class ImportFailed(_ImportFields):
    """The import stopped. Albums listed were finished before it did."""

    status: Literal["failed"]
    message: str
    interrupted: InterruptedAlbum | None = Field(
        description=(
            "The album being saved when it stopped, which was left half-imported "
            "and cleaned up. Null if no album was being saved."
        )
    )


class ImportInterrupted(StrictModel):
    """beets-ui restarted while an album was being saved. At startup the album
    was cleaned up. Reported until the next import starts.
    """

    status: Literal["interrupted"]
    interrupted: InterruptedAlbum


type ImportStatus = Annotated[
    ImportRunning
    | ImportWaiting
    | ImportFinished
    | ImportStopped
    | ImportFailed
    | ImportInterrupted,
    Field(discriminator="status"),
]


class ApplyAnswer(StrictModel):
    """Add the album to the library with a candidate's tags (Beets' ``APPLY``)."""

    action: Literal["apply"]
    album: int
    candidate: int = Field(ge=0, description="The candidate's index in the question.")


class AsIsAnswer(StrictModel):
    """Add the album to the library with its files' own tags (Beets' ``ASIS``)."""

    action: Literal["as_is"]
    album: int


class SkipAnswer(StrictModel):
    """Leave the album out, and go on with the next (Beets' ``SKIP``)."""

    action: Literal["skip"]
    album: int


class StopAnswer(StrictModel):
    """Stop the whole import. Albums already imported stay. An album being
    saved finishes first.
    """

    action: Literal["stop"]
    album: int


type Answer = Annotated[
    ApplyAnswer | AsIsAnswer | SkipAnswer | StopAnswer, Field(discriminator="action")
]


class ImportRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")

    folder: str = Field(
        description=(
            "The folder to import, relative to the inbox. Every album Beets finds "
            "in it, and in the folders below it, is imported."
        )
    )
