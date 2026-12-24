"""Only the library adapter may import Beets.

Beets' Python API is not a stable interface, so all of its use is confined
to one package (and the test helpers that build libraries and audio files
with it, load the fake metadata source, are that source, and shorten the
lock timeout). Its tagging
library, mutagen, counts as part of Beets. See engineering/beets.md.
"""

import ast
from pathlib import Path

BACKEND = Path(__file__).parent.parent

BEETS_MODULES = frozenset({"beets", "mediafile", "confuse", "mutagen"})

ALLOWED = (
    BACKEND / "src" / "beets_ui" / "library",
    BACKEND / "tests" / "library_builder.py",
    BACKEND / "tests" / "inbox_builder.py",
    BACKEND / "tests" / "fake_source.py",
    BACKEND / "tests" / "lock_timeout.py",
    BACKEND / "tests" / "beets_plugins",
)


def _imported_modules(tree: ast.Module) -> list[tuple[int, str]]:
    """(line, module) for every absolute import in ``tree``."""
    modules: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module is not None:
            modules.append((node.lineno, node.module))
    return modules


def _is_allowed(path: Path) -> bool:
    return any(path == allowed or path.is_relative_to(allowed) for allowed in ALLOWED)


def test_beets_is_imported_only_by_the_library_adapter() -> None:
    violations = [
        f"{path.relative_to(BACKEND).as_posix()}:{line} imports {module}"
        for root in (BACKEND / "src", BACKEND / "tests")
        for path in sorted(root.rglob("*.py"))
        if not _is_allowed(path)
        for line, module in _imported_modules(ast.parse(path.read_bytes(), filename=str(path)))
        if module.split(".")[0] in BEETS_MODULES
    ]

    assert violations == [], (
        "Only beets_ui.library (and the test builders) may import Beets:\n" + "\n".join(violations)
    )


def test_the_allowed_locations_exist() -> None:
    """Keeps the allowlist from going stale when a file is moved or renamed."""
    assert all(allowed.exists() for allowed in ALLOWED)
