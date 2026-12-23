"""What the app does when it starts, before it serves a request.

It migrates the library, if the pinned Beets would change it, and then
cleans up an album an import left half-imported. See engineering/beets.md
and engineering/importing.md#interrupted-imports.
"""

import logging

from beets_ui.areas import is_accessible_dir
from beets_ui.library import (
    LibraryBackupError,
    LibraryError,
    LibraryMigrationError,
    LibraryMigrationUnsupportedError,
    clean_up_interrupted,
    migrate_library,
)
from beets_ui.locations import IMPORT_RECORD, LIBRARY_DATABASE
lazy from beets_ui.locations import Locations
lazy from beets_ui.models.imports import InterruptedAlbum

logger = logging.getLogger(__name__)

type StartupFailure = LibraryMigrationUnsupportedError | LibraryBackupError | LibraryMigrationError
"""A failure library endpoints report until the app is restarted."""


def migrate_on_startup(locations: Locations) -> StartupFailure | None:
    """Migrate the library in the config area if the pinned Beets would change it.

    The only place an existing library is migrated. Returns a backup or
    migration failure, for library endpoints to report. Every other problem
    (no config area or library, a library a newer Beets wrote, an unreadable
    one) is left for library endpoints to find when they read it.
    """
    config_dir = locations.config_dir
    if config_dir is None or not is_accessible_dir(config_dir):
        return None
    try:
        migrated = migrate_library(config_dir / LIBRARY_DATABASE)
    except (
        LibraryMigrationUnsupportedError,
        LibraryBackupError,
        LibraryMigrationError,
    ) as error:
        logger.exception("Startup: the library was not migrated")
        return error
    except LibraryError as error:
        logger.warning("Startup: the library was not migrated: %s", error)
        return None
    except Exception:
        # A safety net: an unexpected error must not stop the app from
        # starting (and so from serving /api/health). Nothing was changed:
        # migrate_library reports every failure after its backup itself.
        # Reading the library then reports whatever is wrong with it.
        logger.exception("Startup: checking the library failed unexpectedly")
        return None
    if migrated is not None:
        logger.warning(
            "Startup: migrated the library (%s). It was backed up first to %s",
            "; ".join(migrated.changes),
            migrated.backup,
        )
        for warning in migrated.warnings:
            logger.warning("Startup: %s", warning)
    return None


def clean_up_on_startup(locations: Locations) -> InterruptedAlbum | None:
    """Clean up the album an import was saving when beets-ui stopped, if any.

    Runs after the migration. Returns the album, cleaned up or not, for
    ``GET /api/import`` to report, or None if no album was being saved (or
    there is no accessible config area to keep the record in).
    """
    config_dir = locations.config_dir
    if config_dir is None or not is_accessible_dir(config_dir):
        return None
    music_dir = locations.music_dir
    inbox_dir = locations.inbox_dir
    return clean_up_interrupted(
        record=config_dir / IMPORT_RECORD,
        library=config_dir / LIBRARY_DATABASE,
        music_dir=music_dir if music_dir is not None and is_accessible_dir(music_dir) else None,
        inbox_dir=inbox_dir,
    )
