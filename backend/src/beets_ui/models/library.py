"""``POST /api/library``'s request and response bodies."""

from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class CreateLibraryRequest(BaseModel):
    """Create a library: no options."""

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")


class LibraryCreated(BaseModel):
    """A new, empty library, current for the Beets version that built it."""

    beets_version: str
