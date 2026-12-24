"""Run one import as a Beets import session, as ``beet import <folder>`` would.

beets-ui reads the files itself (``inbox.py``), so that Beets never writes
into the inbox. Where ``beet`` would ask about an album in the terminal, the
session waits for an answer through the import's :class:`ImportRun`. See
engineering/importing.md.
"""

import logging
import os
from typing import override
lazy from collections.abc import Sequence
lazy from pathlib import Path

from beets import config
from beets.autotag import AlbumMatch
from beets.importer import Action, DuplicateAction, ImportSession, ImportTask
from beets.importer import stages as beets_stages
from beets.util import pipeline

# Defined by Beets for type checking only. Annotations are never evaluated.
lazy from beets.importer.stages import StageCoro, StageMessage

from beets_ui.library.album_task import AlbumTask, ImportTarget
from beets_ui.library.duplicates import DuplicateDecision, duplicates_if_chosen, formats
from beets_ui.library.inbox import read_tasks
from beets_ui.library.match_detail import own_tags_detail, release_candidate
from beets_ui.library.reasons import exception_reason
from beets_ui.library.recovery import clean_up_interrupted
from beets_ui.models.import_requests import ApplyAnswer, AsIsAnswer, SkipAnswer, StopAnswer
lazy from beets_ui.library.import_run import ImportRun
lazy from beets_ui.models.duplicates import ExistingAlbum
lazy from beets_ui.models.import_requests import DuplicateChoice

logger = logging.getLogger(__name__)


def run_import(target: ImportTarget, source: Path, run: ImportRun) -> None:
    """Run the import session to the end, and record how it ended.

    If it fails while an album is saving, that album is cleaned up at once.
    """
    try:
        with target.beets_library.music_dir_context():
            _Session(target, source, run).run()
    except Exception as error:
        # Beets' import code is not beets-ui's, and may raise anything. The
        # message may name a host path, so only a reason without one is
        # reported; the server log has the full error.
        logger.exception("The import of %s failed", source)
        target.beets_library.close()
        areas = target.areas
        interrupted = clean_up_interrupted(
            library=areas.library, music_dir=areas.music_dir, inbox_dir=areas.inbox_dir
        )
        run.end(exception_reason(error), interrupted)
    else:
        run.end(None)
    finally:
        target.beets_library.close()


class _Session(ImportSession):
    """``beet import <folder>``, with beets-ui's reader, answered through the API."""

    def __init__(self, target: ImportTarget, source: Path, run: ImportRun) -> None:
        super().__init__(target.beets_library, None, [os.fsencode(source)])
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
                read_tasks(self, self.import_run, self.target),
                beets_stages.lookup_candidates(self),
                beets_stages.user_query(self),
                beets_stages.manipulate_files(self),
            ]
        )
        pl.run_sequential()

    @override
    def choose_match(self, task: ImportTask) -> AlbumMatch | Action:
        """Wait for the answer about ``task``, and return it as Beets' choice.

        Stopping answers ``SKIP`` for this album and each one after it,
        rather than raising Beets' ``ImportAbortError``, so that each is
        reported as not imported. In Beets' threaded pipeline, the abort would
        also drop albums already added and waiting to be copied.
        """
        if not isinstance(task, AlbumTask):
            msg = f"beets-ui imports only its own album tasks, not {type(task).__name__}"
            raise TypeError(msg)
        matches = [match for match in task.candidates or () if isinstance(match, AlbumMatch)]
        relative = self.import_run.relative
        duplicates = [duplicates_if_chosen(task, self.lib, match) for match in matches]
        own_tags_duplicates = duplicates_if_chosen(task, self.lib, Action.ASIS)
        answer = self.import_run.ask(
            task.folders(),
            task.left_out(),
            formats(task.items),
            [
                release_candidate(match, task.items, relative, albums)
                for match, albums in zip(matches, duplicates, strict=True)
            ],
            own_tags_detail(task.items, relative),
            own_tags_duplicates,
            task.lookup_error,
        )
        match answer:
            case ApplyAnswer(candidate=candidate, duplicate_action=action):
                task.duplicate_decision = _decision(action, duplicates[candidate])
                return matches[candidate]
            case AsIsAnswer(duplicate_action=action):
                task.duplicate_decision = _decision(action, own_tags_duplicates)
                return Action.ASIS
            case SkipAnswer():
                return Action.SKIP
            case StopAnswer() | None:
                task.stopped = True
                return Action.SKIP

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


def _decision(
    action: DuplicateChoice | None, duplicates: list[ExistingAlbum]
) -> DuplicateDecision | None:
    """What the answer decided about the albums its option duplicates. The
    answer has an action if, and only if, there are any (``ImportRun.answer``).
    """
    if action is None:
        return None
    return DuplicateDecision(
        action=action, album_ids=frozenset(album.album_id for album in duplicates)
    )
