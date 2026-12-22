"""Deny this process access to a folder for a test, as when a host folder is
mounted without permissions for the container's user.

Used by the API tests. The only test helper allowed to run a program
(icacls, on Windows): see the S603 exception in pyproject.toml.
"""

import os
import platform
import subprocess
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
lazy from collections.abc import Generator

_ICACLS = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "icacls.exe")


@contextmanager
def _denied(directory: Path, *, windows_rights: str, posix_mode: int) -> Generator[None]:
    """Deny this process some access to ``directory``, then restore it.

    As when a host folder is mounted without permissions for the container's
    user. Windows ignores POSIX modes, so there it adds a deny entry instead.
    """
    if platform.system() == "Windows":
        user = f"{os.environ['USERDOMAIN']}\\{os.environ['USERNAME']}"
        _ = subprocess.run(
            [_ICACLS, directory, "/deny", f"{user}:{windows_rights}"],
            check=True,
            capture_output=True,
        )
        try:
            yield
        finally:
            _ = subprocess.run(
                [_ICACLS, directory, "/remove:d", user], check=True, capture_output=True
            )
    else:
        directory.chmod(posix_mode)
        try:
            yield
        finally:
            directory.chmod(0o700)


def unreadable(directory: Path) -> AbstractContextManager[None]:
    """Deny this process permission to list ``directory``."""
    return _denied(directory, windows_rights="(RD)", posix_mode=0)


def read_only(directory: Path) -> AbstractContextManager[None]:
    """Deny this process permission to create files in ``directory``."""
    return _denied(directory, windows_rights="(WD,AD)", posix_mode=0o500)
