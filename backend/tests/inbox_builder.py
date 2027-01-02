"""Build inbox folders of tagged audio files, for tests and the demo inbox.

The one way to make audio files: tests and ``tests/seed.py`` both use it. No
audio file is committed. Each file is generated in code: the smallest stream
its format's parser accepts (silence, or not even that), with tags written by
Beets' own API, so Beets and mediafile read them as they would real files.
The audio is not decodable; it needs to be once a plugin analyses it.

Allowed to import Beets, like ``library_builder.py`` (see
test_beets_boundary.py).
"""

import os
import struct
from dataclasses import dataclass, field
from typing import ClassVar, Literal
lazy from collections.abc import Mapping, Sequence
lazy from pathlib import Path

from beets.library import Item
from pydantic import BaseModel, ConfigDict, TypeAdapter

type FileFormat = Literal["flac", "mp3", "mp3_in_wav", "not_audio"]
"""What a file holds, whatever its name.

``mp3_in_wav`` is a WAV file whose audio is MP3 (format tag 0x55), which
Beets would remux into a new file. ``not_audio`` is a few bytes that are no
audio format, such as cover art would be to Beets.
"""


@dataclass(frozen=True)
class InboxFile:
    """A file to put in the inbox, with its tags. An empty string or 0 is how
    Beets stores a missing tag.
    """

    path: str
    """Relative to the inbox, with forward slashes. Used as given, so it can
    lack an extension or have one that does not match the format."""
    format: FileFormat
    title: str = ""
    artist: str = ""
    album: str = ""
    track: int = 0
    disc: int = 0
    year: int = 0
    month: int = 0
    day: int = 0
    other: Mapping[str, str | list[str] | bool] = field(
        default_factory=dict[str, str | list[str] | bool]
    )
    """Any other tags, by Beets' names, such as ``artist_sort``."""


# MPEG-1 Layer III, 128 kbit/s, 44.1 kHz, no padding: 417 bytes a frame.
_MP3_FRAME = b"\xff\xfb\x90\x64" + bytes(413)
_MP3_FRAMES = 10

_WAVE_FORMAT_MPEGLAYER3 = 0x55


def _mp3() -> bytes:
    return _MP3_FRAME * _MP3_FRAMES


def _flac() -> bytes:
    """A FLAC stream with one second of 16-bit mono at 44.1 kHz, and no frames."""
    sample_rate, channels, bits, samples = 44100, 1, 16, 44100
    packed = (sample_rate << 44) | ((channels - 1) << 41) | ((bits - 1) << 36) | samples
    streaminfo = (
        struct.pack(">HH", 4096, 4096)  # minimum and maximum block size
        + bytes(6)  # minimum and maximum frame size: unknown
        + packed.to_bytes(8, "big")
        + bytes(16)  # MD5 of the audio: unknown
    )
    last_block_streaminfo = 0x80
    return (
        b"fLaC" + bytes([last_block_streaminfo]) + len(streaminfo).to_bytes(3, "big") + streaminfo
    )


def _mp3_in_wav() -> bytes:
    """A WAV file whose data chunk is an MP3 stream."""
    # MPEGLAYER3WAVEFORMAT: WAVEFORMATEX with 12 bytes of extra MP3 fields.
    fmt = struct.pack("<HHIIHHH", _WAVE_FORMAT_MPEGLAYER3, 1, 44100, 16000, 1, 0, 12) + bytes(12)
    data = _mp3()
    body = (
        (b"WAVEfmt ")
        + struct.pack("<I", len(fmt))
        + fmt
        + b"data"
        + struct.pack("<I", len(data))
        + data
    )
    return b"RIFF" + struct.pack("<I", len(body)) + body


_CONTENTS = {"flac": _flac, "mp3": _mp3, "mp3_in_wav": _mp3_in_wav}

_TAGGED_SUFFIX = {"flac": ".flac", "mp3": ".mp3", "mp3_in_wav": ".wav"}


def build_inbox(inbox: Path, files: Sequence[InboxFile]) -> None:
    """Write ``files`` into the existing folder ``inbox``, creating subfolders."""
    for file in files:
        target = inbox / file.path
        target.parent.mkdir(parents=True, exist_ok=True)
        if file.format == "not_audio":
            target.write_bytes(b"Not audio: " + file.path.encode())
            continue
        # Tagged under its format's own extension, which mediafile needs to
        # recognise some formats, then renamed to the name asked for.
        tagged = target.with_name(f".tagging{_TAGGED_SUFFIX[file.format]}")
        tagged.write_bytes(_CONTENTS[file.format]())
        item = Item(
            title=file.title,
            artist=file.artist,
            album=file.album,
            track=file.track,
            disc=file.disc,
            year=file.year,
            month=file.month,
            day=file.day,
        )
        item.update(file.other)
        item.write(path=os.fsencode(tagged))
        tagged.replace(target)


class FileTags(BaseModel):
    """Tags of an audio file, as Beets reads them. Beets reads a missing tag
    as an empty string or 0.
    """

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, from_attributes=True)

    title: str
    artist: str
    album: str
    albumartist: str
    track: int
    disc: int
    year: int
    month: int
    day: int
    albumartists: list[str]
    albumartist_sort: str
    mb_albumartistid: str
    mb_albumartistids: list[str]
    artists: list[str]
    artist_sort: str
    mb_artistid: str
    comp: bool
    label: str
    mb_albumid: str


def read_tags(path: Path) -> FileTags:
    """The tags of the audio file at ``path``. Only reads it."""
    return FileTags.model_validate(Item.from_path(os.fsencode(path)))


def write_tags(path: Path, tags: Mapping[str, str | list[str]]) -> None:
    """Set ``tags``, by Beets' names, in the audio file at ``path``."""
    item = Item.from_path(os.fsencode(path))
    item.update(tags)
    item.write()


type AnyTag = str | int | float | bool | list[str] | None
_AnyTag = TypeAdapter[AnyTag](AnyTag, config={"strict": True})


def read_tag(path: Path, tag: str) -> AnyTag:
    """One tag of the audio file at ``path``, by Beets' name. Only reads it."""
    return _AnyTag.validate_python(Item.from_path(os.fsencode(path)).get(tag))
