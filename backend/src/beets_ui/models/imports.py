"""The import's status, and each album's question. Served by ``/api/import``
(``api/imports.py``). Each album's result is in ``import_results.py``, its
review in ``review.py``, and what a client sends in ``import_requests.py``.
"""

from typing import Annotated, Literal

from pydantic import Field

from beets_ui.models.base import StrictModel
lazy from beets_ui.models.candidates import Candidate
lazy from beets_ui.models.duplicates import AlbumDuplicates, AlbumName
lazy from beets_ui.models.import_results import AlbumResult
lazy from beets_ui.models.left_out import AlbumFolders, LeftOutFile
lazy from beets_ui.models.match_detail import MatchDetail
lazy from beets_ui.models.review import AlbumReview


class SearchKept(StrictModel):
    """A search or a release ID found no release, or looking it up failed, so
    the candidates shown were kept.

    - ``nothing_found``: no metadata source has a release for it.
    - ``lookup_failed``: a metadata source failed; ``lookup_error`` says how.
    """

    answer: Literal["search", "release_id"]
    reason: Literal["nothing_found", "lookup_failed"]
    lookup_error: str | None = Field(
        description="Why looking it up failed, such as ConnectionError, or null."
    )


class RescanKept(StrictModel):
    """Reading the album's folders again found no file that can be imported,
    so the album waits as it was.
    """

    answer: Literal["rescan"]
    reason: Literal["no_audio"]
    left_out: list[LeftOutFile] = Field(
        description="The files the rescan found, each with why it cannot be imported."
    )


type KeptCandidates = Annotated[SearchKept | RescanKept, Field(discriminator="answer")]


class AlbumQuestion(StrictModel):
    """An album waiting for an answer: ``POST /api/import/answer``."""

    album: int = Field(
        description=(
            "The album's number, from 1, counted across every import since the app "
            "started. An answer names it, so an answer meant for another import's album is "
            "refused."
        )
    )
    revision: int = Field(
        description=(
            "Changes whenever the candidates change, such as after a search or a "
            "rescan. An apply or as_is answer names it, so an answer for an earlier "
            "revision is refused."
        )
    )
    folders: AlbumFolders
    left_out: list[LeftOutFile] = Field(
        description="Files in its folders that will not be imported, whatever the answer."
    )
    formats: list[str] = Field(
        description="Its files' formats, such as FLAC, each once, sorted, as for an ExistingAlbum."
    )
    candidates: list[Candidate] = Field(description="Best first. An answer names one by index.")
    own_tags: MatchDetail = Field(
        description="What adding the album with its files' own tags would store: nothing changed."
    )
    own_tags_duplicates: AlbumDuplicates
    lookup_error: str | None = Field(
        description=(
            "Why looking the album up failed, such as ConnectionError, or null. "
            "Its candidates are then empty; trying again later may find some."
        )
    )
    kept: KeptCandidates | None = Field(
        description=(
            "Why the last search, release ID or rescan left the candidates as they were, or null."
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
    replaced: list[AlbumName] = Field(
        description=(
            "Albums already in the library that this album was replacing. Removing "
            "them had begun, so their files in the music area are gone, or partly "
            "gone, for good: the cleanup cannot bring them back."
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
    """An album is being read, looked up or saved."""

    status: Literal["running"]
    looking_up: AlbumQuestion | None = Field(
        description=(
            "The album being looked up again, after a search, release ID or rescan, "
            "with its question as it was. It waits again once it has been looked up. "
            "Null otherwise."
        )
    )


class ImportWaiting(_ImportFields):
    """An album waits for an answer. The import goes on once it has one."""

    status: Literal["waiting"]
    question: AlbumQuestion


class ImportReviewing(_ImportFields):
    """An album has just been saved, and waits in its review to be kept or
    removed. The next album is not looked up until it is answered.
    """

    status: Literal["reviewing"]
    review: AlbumReview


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
    | ImportReviewing
    | ImportFinished
    | ImportStopped
    | ImportFailed
    | ImportInterrupted,
    Field(discriminator="status"),
]
