"""Run one import as a Beets import session, as ``beet import <folders>`` would.

beets-ui reads the files itself (``inbox.py``), so that Beets never writes
into the inbox. Where ``beet`` would ask about an album in the terminal, the
session waits for an answer through the import's :class:`ImportRun`. See
engineering/importing.md.
"""

import logging
from typing import override
lazy from collections.abc import Sequence

from beets import config
from beets.importer import Action, DuplicateAction, ImportSession, ImportTask
from beets.importer import stages as beets_stages
from beets.util import pipeline
lazy from beets.autotag import AlbumMatch

# Defined by Beets for type checking only. Annotations are never evaluated.
lazy from beets.importer.stages import StageCoro, StageMessage

from beets_ui.library.album_task import AlbumTask
from beets_ui.library.inbox import read_tasks
from beets_ui.library.reasons import ExplainedError, exception_reason
from beets_ui.library.recovery import clean_up_interrupted
from beets_ui.library.relookup import AlbumQuestionLoop
lazy from beets_ui.library.chosen_albums import ChosenAlbums
lazy from beets_ui.library.import_run import ImportRun
lazy from beets_ui.library.import_target import ImportTarget

logger = logging.getLogger(__name__)


def run_import(target: ImportTarget, chosen: ChosenAlbums, run: ImportRun) -> None:
    """Run the import session to the end, and record how it ended.

    If it fails while an album is saving, that album is cleaned up at once.
    A failure that explains itself (``ExplainedError``), such as a removal
    that names the files it left behind, is reported as it is.
    """
    try:
        with target.beets_library.music_dir_context():
            _Session(target, chosen, run).run()
    except Exception as error:
        # Beets' import code is not beets-ui's, and may raise anything. The
        # message may name a host path, so only a reason without one is
        # reported; the server log has the full error.
        logger.exception("The import of %s failed", chosen.names)
        target.beets_library.close()
        areas = target.areas
        interrupted = clean_up_interrupted(
            library=areas.library, music_dir=areas.music_dir, inbox_dir=areas.inbox_dir
        )
        reason = error.message if isinstance(error, ExplainedError) else exception_reason(error)
        run.end(reason, interrupted)
    else:
        run.end(None)
    finally:
        target.beets_library.close()


class _Session(ImportSession):
    """``beet import <folders>``, with beets-ui's reader, which drops the albums
    not chosen, answered through the API.
    """

    def __init__(self, target: ImportTarget, chosen: ChosenAlbums, run: ImportRun) -> None:
        super().__init__(target.beets_library, None, chosen.folders)
        self.chosen: frozenset[bytes] = chosen.starts
        self.import_run: ImportRun = run
        self.target: ImportTarget = target

    @override
    def run(self) -> None:
        """Beets' pipeline for an autotagged import without plugin stages, as
        ``ImportSession.run`` builds it, with beets-ui's reader first.

        Run on one thread, as Beets runs it with ``threaded: no``: each album
        goes through every stage before the next is read. So only one album
        is ever saving, between being added and its files' last handler, and
        the record names it. ``choose_match`` waits on this thread, after
        the album is looked up and before it is added.
        """
        self.set_config(config["import"])
        pl: pipeline.Pipeline[StageMessage, StageCoro] = pipeline.Pipeline(
            [
                read_tasks(self, self.chosen, self.import_run, self.target),
                beets_stages.lookup_candidates(self),
                beets_stages.user_query(self),
                beets_stages.manipulate_files(self),
            ]
        )
        pl.run_sequential()

    @override
    def choose_match(self, task: ImportTask) -> AlbumMatch | Action:
        """Wait for the answer about ``task``, and return it as Beets' choice.
        A search, release ID or rescan looks it up again first, and it waits
        again (``relookup.py``).

        Stopping answers ``SKIP`` for this album and each one after it,
        rather than raising Beets' ``ImportAbortError``, so that each is
        reported as not imported. In Beets' threaded pipeline, the abort would
        also drop albums already added and waiting to be copied.
        """
        if not isinstance(task, AlbumTask):
            msg = f"beets-ui imports only its own album tasks, not {type(task).__name__}"
            raise TypeError(msg)
        return AlbumQuestionLoop(task, self.import_run, self.lib).choose()

    @override
    def get_duplicate_action(
        self, task: ImportTask, found_duplicates: Sequence[object]
    ) -> DuplicateAction:
        """The action the answer decided for the albums Beets found as
        duplicates, on this thread straight after ``choose_match``. Albums
        the answer did not decide about are skipped as duplicates.
        """
        if not isinstance(task, AlbumTask):
            msg = f"beets-ui imports only its own album tasks, not {type(task).__name__}"
            raise TypeError(msg)
        return task.resolve_duplicates(found_duplicates)
