"""What a client sends to ``/api/import`` (``api/imports.py``): the folder to
import, and the answers to an album's question.
"""

from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from beets_ui.models.base import StrictModel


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
