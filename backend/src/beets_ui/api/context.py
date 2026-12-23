"""What the routes share: the data areas, the importer, and how startup went."""

from dataclasses import dataclass, field
lazy from pathlib import Path

from beets_ui.areas import import_areas, library_database
from beets_ui.library import Importer
lazy from beets_ui.library import ImportAreas
lazy from beets_ui.locations import Locations
lazy from beets_ui.startup import StartupFailure


@dataclass
class AppContext:
    """One app's state. Each app built by ``create_app`` has its own."""

    locations: Locations
    importer: Importer = field(default_factory=Importer)
    startup_failure: StartupFailure | None = None
    """Set at startup: library endpoints report it until the app is restarted."""

    def library_database(self) -> Path:
        """The library database's path. Raises the startup failure, if there
        is one, or :class:`~beets_ui.areas.AreaUnavailableError`.
        """
        self._raise_startup_failure()
        return library_database(self.locations)

    def import_areas(self) -> ImportAreas:
        """The areas an import uses. Raises as :meth:`library_database` does."""
        self._raise_startup_failure()
        return import_areas(self.locations)

    def _raise_startup_failure(self) -> None:
        if self.startup_failure is not None:
            # Without its traceback: raised again on every request, it would grow.
            raise self.startup_failure.with_traceback(None)
