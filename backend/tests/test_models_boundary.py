"""The API's models import nothing else from beets-ui.

Both the routes and the library adapter use ``beets_ui.models``, so a model
in ``openapi.json`` has one home whichever side produces it. That holds only
while ``models/`` depends on neither side. See engineering/backend.md.
"""

import ast
from pathlib import Path

PACKAGE = Path(__file__).parent.parent / "src" / "beets_ui"
MODELS = PACKAGE / "models"


def _violations(source: bytes, module: str) -> list[str]:
    """Each import in ``source``, the code of ``module``, that leaves
    ``beets_ui.models`` for the rest of ``beets_ui``, with its line.

    Relative imports are resolved, and ``from package import name`` counts
    as importing ``package.name``, since the name may be a module.
    """
    package = module.rpartition(".")[0]
    imported: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package.rsplit(".", node.level - 1)[0] if node.level > 0 else ""
            parent = ".".join(part for part in (base, node.module) if part)
            imported.extend((node.lineno, f"{parent}.{alias.name}") for alias in node.names)
    return [
        f"{line} imports {name}"
        for line, name in imported
        if (name == "beets_ui" or name.startswith("beets_ui."))
        and not (name == "beets_ui.models" or name.startswith("beets_ui.models."))
    ]


def _module(path: Path) -> str:
    """The module name of ``path``; a package's ``__init__`` counts as a
    module inside it, so its relative imports resolve from the package."""
    return ".".join(path.relative_to(PACKAGE.parent).with_suffix("").parts)


def test_models_import_nothing_else_from_beets_ui() -> None:
    violations = [
        f"{path.relative_to(PACKAGE).as_posix()}:{violation}"
        for path in sorted(MODELS.rglob("*.py"))
        for violation in _violations(path.read_bytes(), _module(path))
    ]

    assert violations == [], "beets_ui.models may import only from itself:\n" + "\n".join(
        violations
    )


def test_the_check_sees_every_way_out_of_models() -> None:
    source = b"""\
from beets_ui.models.base import StrictModel
from . import errors
from ..library import errors as library_errors
from beets_ui import library
import beets_ui.api.errors
"""

    assert _violations(source, "beets_ui.models.sample") == [
        "3 imports beets_ui.library.errors",
        "4 imports beets_ui.library",
        "5 imports beets_ui.api.errors",
    ]
