"""Files an import leaves out, and an album's folders in the inbox: shared by
the import's questions, results and status (``imports.py``,
``import_results.py``).
"""

from typing import Annotated, Literal

from pydantic import Field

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


AlbumFolders = Annotated[
    list[str], Field(description="Relative to the inbox, with forward slashes.")
]
"""An album's folders in the inbox."""

AlbumLeftOut = Annotated[
    list[LeftOutFile], Field(description="Files in its folders that were not imported.")
]
"""The files in an album's folders that were not imported."""
