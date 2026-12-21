"""Export the OpenAPI contract, or check that a committed copy is current.

Usage:
    beets-ui-openapi write <path>
    beets-ui-openapi check <path>
"""

import json
import sys
from pathlib import Path

from beets_ui.locations import Locations
from beets_ui.main import create_app

_NO_LOCATIONS = Locations(config_dir=None, music_dir=None, inbox_dir=None)


def render() -> str:
    schema = create_app(static_dir=None, locations=_NO_LOCATIONS).openapi()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> int:
    match sys.argv[1:]:
        case ["write", path]:
            _ = Path(path).write_text(render(), encoding="utf-8", newline="\n")
            return 0
        case ["check", path]:
            target = Path(path)
            current = target.read_text(encoding="utf-8") if target.exists() else ""
            if current != render():
                sys.stderr.write(
                    f"{path} is out of date with the backend API. Run `just gen-api`.\n"
                )
                return 1
            return 0
        case _:
            sys.stderr.write(__doc__ or "")
            return 2


if __name__ == "__main__":
    sys.exit(main())
