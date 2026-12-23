"""ASGI application entry point."""

import asyncio
import logging
import os
import tempfile
from contextlib import asynccontextmanager
from importlib.metadata import version
from typing import ClassVar, Literal, override
lazy from collections.abc import AsyncGenerator
lazy from pathlib import Path

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException
from starlette.requests import Request
lazy from starlette.responses import Response
lazy from starlette.types import Scope

from beets_ui.library import (
    BEETS_VERSION,
    AlbumNotCurrentError,
    CandidateNotFoundError,
    ImportAnswerRefusedError,
    ImportCleanupPendingError,
    Importer,
    ImportFolderNotFoundError,
    ImportRefusedError,
    ImportRunningError,
    InvalidImportFolderError,
    InvalidTrackError,
    LibraryBackupError,
    LibraryCreationError,
    LibraryError,
    LibraryExistsError,
    LibraryMigrationError,
    LibraryMigrationUnsupportedError,
    LibraryNewerThanBeetsError,
    LibraryNotFoundError,
    LibrarySchemaMismatchError,
    LibraryUnreadableError,
    NotWaitingError,
    Track,
    clean_up_interrupted,
    create_library,
    migrate_library,
    open_library,
)
from beets_ui.locations import (
    CONFIG_DIR_VARIABLE,
    IMPORT_RECORD,
    INBOX_DIR_VARIABLE,
    LIBRARY_DATABASE,
    MUSIC_DIR_VARIABLE,
    Locations,
    path_from_environment,
)
from beets_ui.models.imports import Answer, ImportRunning, ImportStatus, InterruptedAlbum

APP_VERSION = version("beets-ui")

logger = logging.getLogger(__name__)

UnavailableReason = Literal[
    "config_dir_not_configured",
    "config_dir_not_found",
    "library_not_found",
    "library_schema_mismatch",
    "library_newer_than_beets",
    "library_migration_unsupported",
    "library_backup_failed",
    "library_migration_failed",
    "library_unreadable",
]

AreaUnavailableReason = Literal[
    "music_dir_not_configured",
    "music_dir_not_found",
    "music_dir_not_writable",
    "inbox_dir_not_configured",
    "inbox_dir_not_found",
    "library_not_writable",
]

ImportRefusal = Literal["invalid_folder", "folder_not_found", "import_running", "cleanup_pending"]

CreationUnavailableReason = Literal[
    "config_dir_not_configured",
    "config_dir_not_found",
    "config_dir_not_writable",
    "music_dir_not_configured",
    "music_dir_not_found",
    "music_dir_not_writable",
]

CreationRefusal = Literal["library_exists", "music_dir_not_empty"]

AnswerRefusal = Literal["not_waiting", "album_not_current", "candidate_not_found"]

SHUTDOWN_TIMEOUT = 10.0
"""Seconds the app waits, when it shuts down, for an import it has stopped
to end. Less than the 15 s Compose gives the container to stop.
"""

type StartupFailure = LibraryMigrationUnsupportedError | LibraryBackupError | LibraryMigrationError


class Health(BaseModel):
    status: Literal["ok"]
    version: str


class LibraryUnavailable(BaseModel):
    """The library cannot be opened. Nothing about its contents is known.

    Messages never include a host path; it is logged on the server.
    """

    error: UnavailableReason
    message: str


class InvalidLibraryData(BaseModel):
    """An item is not a valid track. No tracks are returned.

    ``item_id`` is null when the id itself is invalid, and ``field`` is null
    when the error is not about one field.
    """

    error: Literal["invalid_library_data"]
    message: str
    item_id: int | None
    field: str | None


class ImportUnavailable(BaseModel):
    """An import cannot start: a data area or the library is unavailable.
    Nothing was written.

    Messages never include a host path; it is logged on the server.
    """

    error: UnavailableReason | AreaUnavailableReason
    message: str


class ImportRefused(BaseModel):
    """An import was not started. Nothing was written."""

    error: ImportRefusal
    message: str


class AnswerRefused(BaseModel):
    """An answer was refused. The import is unchanged: whatever waited still waits."""

    error: AnswerRefusal
    message: str


class CreateLibraryRequest(BaseModel):
    """Create a library: no options."""

    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")


class LibraryCreated(BaseModel):
    """A new, empty library, current for the Beets version that built it."""

    beets_version: str


class LibraryCreationUnavailable(BaseModel):
    """A library cannot be created: a data area is unavailable. Nothing was
    written.

    Messages never include a host path; it is logged on the server.
    """

    error: CreationUnavailableReason
    message: str


class LibraryCreationRefused(BaseModel):
    """A library was not created, to avoid one in the wrong place: one exists
    already, or the music area already holds music. Nothing was written.
    """

    error: CreationRefusal
    message: str


class LibraryCreationFailed(BaseModel):
    """Building the library failed. Nothing was left behind."""

    error: Literal["library_creation_failed"]
    message: str


class ImportRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(strict=True, extra="forbid")

    folder: str = Field(
        description="The folder to import, relative to the inbox. Every album Beets finds "
        + "in it, and in the folders below it, is imported."
    )


def _unavailable(error: UnavailableReason, message: str) -> JSONResponse:
    body = LibraryUnavailable(error=error, message=message)
    return JSONResponse(body.model_dump(), status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


def _area_unavailable(error: AreaUnavailableReason, message: str) -> JSONResponse:
    body = ImportUnavailable(error=error, message=message)
    return JSONResponse(body.model_dump(), status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


def _refused(error: ImportRefusal, message: str, status_code: int) -> JSONResponse:
    body = ImportRefused(error=error, message=message)
    return JSONResponse(body.model_dump(), status_code=status_code)


class FrontendFiles(StaticFiles):
    """The built frontend, served at "/".

    A page load (a request that accepts HTML) for a path that is not a file
    gets ``index.html``, so that the frontend's router shows the page for it,
    also when the page is loaded or reloaded there. Anything else that is
    missing stays a 404: a script or stylesheet from an older build gets a
    404, not HTML the browser would refuse as a module. A path under ``/api``
    never falls back: an unknown API path stays a JSON 404.
    """

    @override
    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            request = Request(scope)
            if (
                error.status_code != status.HTTP_404_NOT_FOUND
                or _is_api_path(request.url.path)
                or "text/html" not in request.headers.get("accept", "")
            ):
                raise
            return await super().get_response("index.html", scope)


def _is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def create_app(static_dir: Path | None, locations: Locations) -> FastAPI:
    """Build the application.

    When ``static_dir`` is given (production), the built frontend is served
    from the same origin as the API. ``locations`` are the data areas; library
    endpoints report an area that is not configured or does not exist.

    Starting the app (its lifespan) migrates the library first, if it needs
    it: see :func:`migrate_on_startup`. A backup or migration failure is then
    reported by library endpoints until the app is restarted. Then it cleans
    up an album an import left half-imported, if there is one, and
    ``GET /api/import`` reports it: see :func:`clean_up_on_startup`.
    """
    startup_failure: StartupFailure | None = None
    importer = Importer()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        nonlocal startup_failure
        startup_failure = migrate_on_startup(locations)
        interrupted = clean_up_on_startup(locations)
        if interrupted is not None:
            importer.interrupted(interrupted)
        yield
        # An import waiting for an answer would wait forever. Stopping it lets
        # an album being saved finish, rather than be cut off at exit.
        await asyncio.to_thread(importer.shutdown, SHUTDOWN_TIMEOUT)

    app = FastAPI(title="beets-ui", version=APP_VERSION, lifespan=lifespan)

    @app.get("/api/health")
    def health() -> Health:
        return Health(status="ok", version=APP_VERSION)

    @app.get(
        "/api/tracks",
        response_model=list[Track],
        responses={
            status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": InvalidLibraryData},
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": LibraryUnavailable},
        },
    )
    def tracks() -> list[Track] | JSONResponse:
        database = _library_database("GET /api/tracks")
        if isinstance(database, JSONResponse):
            return database
        try:
            with open_library(database) as library:
                return library.tracks()
        except LibraryError as error:
            # The full message, including the path, stays in the server log.
            logger.warning("GET /api/tracks: %s", error)
            return _library_error_response(error)

    @app.post(
        "/api/import",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ImportRunning,
        responses={
            status.HTTP_400_BAD_REQUEST: {"model": ImportRefused},
            status.HTTP_404_NOT_FOUND: {"model": ImportRefused},
            status.HTTP_409_CONFLICT: {"model": ImportRefused},
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ImportUnavailable},
        },
    )
    def start_import(request: ImportRequest) -> ImportRunning | JSONResponse:
        """Start importing a folder of the inbox, as ``beet import`` would.
        Returns at once; ``GET /api/import`` follows it. Each album is looked
        up, and then waits for an answer: ``POST /api/import/answer``.
        """
        database = _library_database("POST /api/import")
        if isinstance(database, JSONResponse):
            return database
        music_dir = locations.music_dir
        if music_dir is None:
            return _area_unavailable(
                "music_dir_not_configured",
                f"No music directory is configured: set {MUSIC_DIR_VARIABLE}.",
            )
        if not _is_accessible_dir(music_dir):
            logger.warning("POST /api/import: no music directory at %s", music_dir)
            return _area_unavailable(
                "music_dir_not_found",
                "The music directory does not exist or is not an accessible directory.",
            )
        inbox_dir = locations.inbox_dir
        if inbox_dir is None:
            return _area_unavailable(
                "inbox_dir_not_configured",
                f"No inbox directory is configured: set {INBOX_DIR_VARIABLE}.",
            )
        if not _is_accessible_dir(inbox_dir):
            logger.warning("POST /api/import: no inbox directory at %s", inbox_dir)
            return _area_unavailable(
                "inbox_dir_not_found",
                "The inbox directory does not exist or is not an accessible directory.",
            )
        # Checked before starting: Beets adds each album to the library before
        # copying its files, so a failed copy would leave it half-imported.
        if not _is_writable_dir(music_dir):
            logger.warning("POST /api/import: cannot write to the music directory %s", music_dir)
            return _area_unavailable(
                "music_dir_not_writable",
                "The music directory cannot be written to: imports copy files into it.",
            )
        if not _is_writable_dir(database.parent) or not _is_writable_file(database):
            logger.warning("POST /api/import: cannot write to the library %s", database)
            return _area_unavailable(
                "library_not_writable",
                "The library database, or the config directory that holds it, cannot be "
                + "written to.",
            )
        try:
            return importer.start(
                library=database,
                record=database.parent / IMPORT_RECORD,
                music_dir=music_dir,
                inbox_dir=inbox_dir,
                folder=request.folder,
            )
        except ImportRefusedError as error:
            return _import_refused_response(error)
        except LibraryError as error:
            logger.warning("POST /api/import: %s", error)
            return _library_error_response(error)

    @app.post(
        "/api/library",
        status_code=status.HTTP_201_CREATED,
        response_model=LibraryCreated,
        responses={
            status.HTTP_409_CONFLICT: {"model": LibraryCreationRefused},
            status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": LibraryCreationFailed},
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": LibraryCreationUnavailable},
        },
    )
    def new_library(_request: CreateLibraryRequest) -> LibraryCreated | JSONResponse:
        """Create an empty library in the config area, for a new install.

        Refused if a library exists, or if the music area holds any file other
        than hidden ones: then the config area is more likely mounted in the
        wrong place than new, and an empty library there would hide the real
        one. See engineering/data-locations.md.
        """
        target = _creation_target(locations, "POST /api/library")
        if isinstance(target, JSONResponse):
            return target
        try:
            create_library(target)
        except LibraryExistsError:
            return _creation_refused(
                "library_exists", "The config directory already has a library database."
            )
        except LibraryCreationError as error:
            logger.warning("POST /api/library: %s", error)
            body = LibraryCreationFailed(
                error="library_creation_failed",
                message=f"The library could not be created: {error.reason}",
            )
            return JSONResponse(
                body.model_dump(), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        logger.warning("POST /api/library: created a library at %s", target)
        return LibraryCreated(beets_version=BEETS_VERSION)

    @app.get("/api/import")
    def import_status() -> ImportStatus | None:
        """The current or last import, or null if there has been none since the
        app started. After a restart that interrupted an import, the album it
        was saving, cleaned up at startup, until the next import starts.
        """
        return importer.status()

    @app.post(
        "/api/import/answer",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ImportRunning,
        responses={
            status.HTTP_404_NOT_FOUND: {"model": AnswerRefused},
            status.HTTP_409_CONFLICT: {"model": AnswerRefused},
        },
    )
    def answer_import(answer: Answer) -> ImportRunning | JSONResponse:
        """Answer the album the import waits on. Returns at once, as the import
        goes on; the next album, if any, then waits in turn.
        """
        try:
            return importer.answer(answer)
        except ImportAnswerRefusedError as error:
            return _answer_refused_response(error)

    def _library_database(endpoint: str) -> Path | JSONResponse:
        """The library database's path, or the response for why it is unavailable."""
        if startup_failure is not None:
            return _library_error_response(startup_failure)
        config_dir = locations.config_dir
        if config_dir is None:
            return _unavailable(
                "config_dir_not_configured",
                f"No config directory is configured: set {CONFIG_DIR_VARIABLE}.",
            )
        # Checked here so that a mistyped path is reported as such, and never
        # mistaken for an empty library. Nothing is created.
        if not _is_accessible_dir(config_dir):
            logger.warning("%s: no config directory at %s", endpoint, config_dir)
            return _unavailable(
                "config_dir_not_found",
                "The config directory does not exist or is not an accessible directory.",
            )
        return config_dir / LIBRARY_DATABASE

    if static_dir is not None:
        app.mount("/", FrontendFiles(directory=static_dir, html=True), name="frontend")

    return app


def _creation_target(locations: Locations, endpoint: str) -> Path | JSONResponse:
    """Where to create the library, or the response for why it is not created."""
    config_dir = locations.config_dir
    if config_dir is None:
        return _creation_unavailable(
            "config_dir_not_configured",
            f"No config directory is configured: set {CONFIG_DIR_VARIABLE}.",
        )
    if not _is_accessible_dir(config_dir):
        logger.warning("%s: no config directory at %s", endpoint, config_dir)
        return _creation_unavailable(
            "config_dir_not_found",
            "The config directory does not exist or is not an accessible directory.",
        )
    if not _is_writable_dir(config_dir):
        logger.warning("%s: cannot write to the config directory %s", endpoint, config_dir)
        return _creation_unavailable(
            "config_dir_not_writable",
            "The config directory cannot be written to: the library is created in it.",
        )
    database = config_dir / LIBRARY_DATABASE
    if database.exists():
        return _creation_refused(
            "library_exists", "The config directory already has a library database."
        )
    music_dir = locations.music_dir
    if music_dir is None:
        return _creation_unavailable(
            "music_dir_not_configured",
            f"No music directory is configured: set {MUSIC_DIR_VARIABLE}.",
        )
    if not _is_accessible_dir(music_dir):
        logger.warning("%s: no music directory at %s", endpoint, music_dir)
        return _creation_unavailable(
            "music_dir_not_found",
            "The music directory does not exist or is not an accessible directory.",
        )
    if not _is_writable_dir(music_dir):
        logger.warning("%s: cannot write to the music directory %s", endpoint, music_dir)
        return _creation_unavailable(
            "music_dir_not_writable",
            "The music directory cannot be written to: imports copy files into it.",
        )
    if _holds_files(music_dir):
        logger.warning("%s: the music directory %s already holds files", endpoint, music_dir)
        return _creation_refused(
            "music_dir_not_empty",
            "The music directory already holds files, so this isn't a new install: the "
            + "config directory may be mounted in the wrong place.",
        )
    return database


def _creation_unavailable(error: CreationUnavailableReason, message: str) -> JSONResponse:
    body = LibraryCreationUnavailable(error=error, message=message)
    return JSONResponse(body.model_dump(), status_code=status.HTTP_503_SERVICE_UNAVAILABLE)


def _creation_refused(error: CreationRefusal, message: str) -> JSONResponse:
    body = LibraryCreationRefused(error=error, message=message)
    return JSONResponse(body.model_dump(), status_code=status.HTTP_409_CONFLICT)


_DISK_ROOT_FOLDERS = frozenset({"lost+found", "$RECYCLE.BIN", "System Volume Information"})
"""Folders a file system keeps at the root of a disk, which never hold music.
A new disk mounted as the music folder has one, often one the app's user
cannot list (``lost+found`` is root's, mode 0700).
"""


def _holds_files(directory: Path, *, top: bool = True) -> bool:
    """Whether ``directory`` holds a file at any depth, other than hidden files
    and folders (names starting with ``.``), such as ``.DS_Store`` or a NAS's
    ``.snapshot``, and, at the top level only, the folders of
    :data:`_DISK_ROOT_FOLDERS`. Those are skipped by name, without listing
    them. Empty folders don't count.

    Anything that is not a folder counts as a file, a link to a folder too. A
    folder that cannot be listed counts as holding files: what is in it is
    unknown.
    """
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name.startswith(".") or (top and entry.name in _DISK_ROOT_FOLDERS):
                    continue
                if not entry.is_dir(follow_symlinks=False) or _holds_files(
                    Path(entry.path), top=False
                ):
                    return True
    except OSError:
        return True
    return False


def migrate_on_startup(locations: Locations) -> StartupFailure | None:
    """Migrate the library in the config area if the pinned Beets would change it.

    The only place an existing library is migrated. Returns a backup or
    migration failure, for library endpoints to report. Every other problem
    (no config area or library, a library a newer Beets wrote, an unreadable
    one) is left for library endpoints to find when they read it.
    """
    config_dir = locations.config_dir
    if config_dir is None or not _is_accessible_dir(config_dir):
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
    if config_dir is None or not _is_accessible_dir(config_dir):
        return None
    music_dir = locations.music_dir
    inbox_dir = locations.inbox_dir
    return clean_up_interrupted(
        record=config_dir / IMPORT_RECORD,
        library=config_dir / LIBRARY_DATABASE,
        music_dir=music_dir if music_dir is not None and _is_accessible_dir(music_dir) else None,
        inbox_dir=inbox_dir,
    )


def _is_accessible_dir(path: Path) -> bool:
    """Whether ``path`` is a directory this process can open and list.

    Opening it, rather than ``Path.is_dir()``, also catches a directory that
    exists but cannot be read, such as a host folder mounted without
    permissions for the container's user. Otherwise the database inside it
    would look missing.
    """
    try:
        with os.scandir(path):
            return True
    except OSError:
        return False


def _import_refused_response(error: ImportRefusedError) -> JSONResponse:
    """The response for an import that was not started, without host paths."""
    match error:
        case ImportCleanupPendingError():
            return _refused(
                "cleanup_pending",
                "An album an earlier import left half-imported could not be cleaned up, "
                + "so it would be found as a duplicate. GET /api/import says why. Restart "
                + "beets-ui to try again.",
                status.HTTP_409_CONFLICT,
            )
        case ImportRunningError():
            return _refused(
                "import_running",
                "Another import is running. Wait until it has finished.",
                status.HTTP_409_CONFLICT,
            )
        case InvalidImportFolderError():
            return _refused(
                "invalid_folder",
                f"The folder must be inside the inbox, given relative to it: {error.reason}.",
                status.HTTP_400_BAD_REQUEST,
            )
        case ImportFolderNotFoundError():
            return _refused(
                "folder_not_found",
                f"The inbox has no folder {error.folder!r}.",
                status.HTTP_404_NOT_FOUND,
            )
        case _:
            raise error


def _answer_refused_response(error: ImportAnswerRefusedError) -> JSONResponse:
    match error:
        case NotWaitingError():
            body = AnswerRefused(error="not_waiting", message="No import is waiting for an answer.")
            status_code = status.HTTP_409_CONFLICT
        case AlbumNotCurrentError():
            body = AnswerRefused(
                error="album_not_current",
                message=f"Album {error.album} is not waiting for an answer; "
                + f"album {error.current} is.",
            )
            status_code = status.HTTP_409_CONFLICT
        case CandidateNotFoundError():
            body = AnswerRefused(
                error="candidate_not_found",
                message=f"The album has no candidate {error.candidate}; "
                + f"it has {error.count}.",
            )
            status_code = status.HTTP_404_NOT_FOUND
        case _:
            raise error
    return JSONResponse(body.model_dump(), status_code=status_code)


def _is_writable_dir(path: Path) -> bool:
    """Whether this process can create a file in the directory ``path``.

    Tried rather than checked with ``os.access``, which misses Windows ACLs.
    The temporary file is removed at once.
    """
    try:
        with tempfile.TemporaryFile(dir=path):
            return True
    except OSError:
        return False


def _is_writable_file(path: Path) -> bool:
    """Whether this process can open the file ``path`` for writing, without
    writing to it. A missing file is reported elsewhere, so it counts as writable.
    """
    try:
        with path.open("r+b"):
            return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def _library_error_response(error: LibraryError) -> JSONResponse:
    """The response for an adapter error, without the library's path."""
    match error:
        case LibraryNotFoundError():
            return _unavailable(
                "library_not_found",
                f"The config directory has no library database ({LIBRARY_DATABASE}).",
            )
        case LibraryNewerThanBeetsError():
            return _unavailable(
                "library_newer_than_beets",
                "A newer Beets version wrote the library, so it is neither read nor migrated: "
                + "; ".join(error.differences),
            )
        case LibrarySchemaMismatchError():
            return _unavailable(
                "library_schema_mismatch",
                "The library cannot be opened without Beets changing it: "
                + "; ".join(error.differences),
            )
        case LibraryMigrationUnsupportedError():
            return _unavailable(
                "library_migration_unsupported",
                "The library needs a migration that beets-ui cannot run yet, so it was not "
                + "changed: "
                + "; ".join(error.reasons),
            )
        case LibraryBackupError():
            return _unavailable(
                "library_backup_failed",
                "The library needs migrating but could not be backed up, so it was not "
                + f"changed: {error.reason}",
            )
        case LibraryMigrationError():
            return _unavailable(
                "library_migration_failed",
                f"Migrating the library failed: {error.reason}. The backup taken before "
                + f"migrating is in the config directory: {error.backup.name}",
            )
        case LibraryUnreadableError():
            return _unavailable(
                "library_unreadable", f"The library could not be read: {error.reason}"
            )
        case InvalidTrackError():
            body = InvalidLibraryData(
                error="invalid_library_data",
                message=str(error),
                item_id=error.item_id,
                field=error.field,
            )
            return JSONResponse(
                body.model_dump(), status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
        case _:
            raise error


app = create_app(
    static_dir=path_from_environment(os.environ, "BEETS_UI_STATIC_DIR"),
    locations=Locations.from_environment(os.environ),
)
