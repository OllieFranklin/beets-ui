"""Paths as the API reports them."""

import os
lazy from pathlib import Path


def relative_report(path: bytes, root: Path) -> str:
    """``path``, a file or folder in ``root``, as the API reports it: relative
    to ``root``, with forward slashes.

    A name that is not valid UTF-8 (possible on Linux) has its invalid bytes
    escaped, such as ``caf\\xe9.jpg``, so it can always be sent as JSON. Beets
    keeps the real bytes. Raises :class:`ValueError` if ``path`` does not
    start with ``root``.
    """
    # On bytes, not text: decoding a name that is not valid UTF-8 fails on
    # Windows. Beets' paths start with the folder as given to it.
    base = os.fsencode(root)
    if path == base:
        return "."
    relative = path.removeprefix(base + os.fsencode(os.sep))
    if relative == path:
        msg = f"{path!r} is not in {root}"
        raise ValueError(msg)
    # Separators first, so an escape's backslash is not taken for one.
    return relative.replace(os.fsencode(os.sep), b"/").decode("utf-8", "backslashreplace")


def is_found_by_report(path: bytes, root: Path) -> bool:
    """Whether ``path`` can be found in ``root`` by its :func:`relative_report`:
    not if its name had bytes escaped.
    """
    return os.fsencode(root / relative_report(path, root)) == path
