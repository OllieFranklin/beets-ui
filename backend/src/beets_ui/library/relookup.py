"""The question about one album, asked until it is answered.

Beets calls ``choose_match`` once per album, on the import's thread. An
answer that searches, gives a release ID or rescans looks the album up again
on that thread, as ``beet``'s prompt loop does, and an answer that edits the
files' own tags changes them (``own_tag_edits.py``). The album then waits
again with a new revision of its question. See engineering/question-revisions.md.
"""

import logging
from typing import Literal
lazy from collections.abc import Callable

from beets import metadata_plugins
from beets.autotag import AlbumMatch, Proposal, tag_album
from beets.importer import Action, ImportTask
from beets.util.id_extractors import extract_release_id
lazy from beets.library import Library

from beets_ui.library.duplicates import DuplicateDecision, duplicates_if_chosen, formats
from beets_ui.library.inbox import NoAudio, reread_album
from beets_ui.library.match_detail import own_tags_detail, release_candidate
from beets_ui.library.own_tag_edits import OwnTagEdits
from beets_ui.library.reasons import exception_reason
from beets_ui.models.import_requests import (
    ApplyAnswer,
    AsIsAnswer,
    EditOwnTagsAnswer,
    KeepAnswer,
    ReleaseIdAnswer,
    RemoveAnswer,
    RescanAnswer,
    SearchAnswer,
    SkipAnswer,
    StopAnswer,
)
from beets_ui.models.imports import AlbumQuestion, KeptCandidates, RescanKept, SearchKept
lazy from beets_ui.library.album_task import AlbumTask
lazy from beets_ui.library.import_run import ImportRun
lazy from beets_ui.models.candidates import CandidateOrigin
lazy from beets_ui.models.duplicates import ExistingAlbum
lazy from beets_ui.models.import_requests import DuplicateChoice

logger = logging.getLogger(__name__)


def is_release_id(text: str) -> bool:
    """Whether a loaded metadata source can read ``text`` as a release ID or a
    link to a release, as its own lookup by ID would read it.
    """
    return any(
        extract_release_id(plugin.data_source, text) is not None
        for plugin in metadata_plugins.find_metadata_source_plugins()
    )


class AlbumQuestionLoop:
    """The question about ``task``, asked until it has an answer for Beets."""

    def __init__(self, task: AlbumTask, run: ImportRun, lib: Library) -> None:
        self._task: AlbumTask = task
        self._run: ImportRun = run
        self._lib: Library = lib
        self._album: int = run.new_album()
        task.number = self._album
        self._revision: int = 1
        self._matches: list[tuple[AlbumMatch, CandidateOrigin]] = self._looked_up()
        self._kept: KeptCandidates | None = None
        self._edits: OwnTagEdits = OwnTagEdits()

    def choose(self) -> AlbumMatch | Action:
        """Ask until the answer decides about the album, and return it as Beets'
        choice. Stopping answers ``SKIP``, and marks the album as stopped.
        """
        while True:
            question = self._question()
            answer = self._run.ask(question)
            match answer:
                case ApplyAnswer(candidate=candidate, duplicate_action=action):
                    duplicates = question.candidates[candidate].duplicates
                    self._task.duplicate_decision = _decision(action, duplicates)
                    return self._matches[candidate][0]
                case AsIsAnswer(duplicate_action=action):
                    duplicates = question.own_tags_duplicates
                    self._task.duplicate_decision = _decision(action, duplicates)
                    return self._as_is()
                case SkipAnswer():
                    return Action.SKIP
                case StopAnswer() | None:
                    self._task.stopped = True
                    return Action.SKIP
                case KeepAnswer() | RemoveAnswer():
                    # Refused while a question waits (ImportRun.answer).
                    msg = "A review's answer reached an album's question"
                    raise RuntimeError(msg)
                case _:
                    self._revise(answer)

    def _revise(
        self, answer: EditOwnTagsAnswer | SearchAnswer | ReleaseIdAnswer | RescanAnswer
    ) -> None:
        """Act on an answer that keeps the album waiting, with a new revision."""
        match answer:
            case EditOwnTagsAnswer():
                self._edits.add(answer)
                self._revision += 1
                self._kept = None
            case SearchAnswer(search_artist=artist, search_album=album):
                self._search(
                    "search",
                    lambda: tag_album(
                        self._task.source,
                        search_artist=artist.strip(),
                        search_name=album.strip(),
                    ),
                )
            case ReleaseIdAnswer(release_id=release_id):
                self._search(
                    "release_id",
                    lambda: tag_album(self._task.source, search_ids=[release_id.strip()]),
                )
            case RescanAnswer():
                self._rescan()

    def _question(self) -> AlbumQuestion:
        """The question as the album now stands. The albums each option
        duplicates are worked out again each time: a search, a rescan or an
        edit changes the options.
        """
        task, relative = self._task, self._run.relative
        edited = self._edits.edited(task.items, relative)
        own = task if edited is None else ImportTask(None, None, edited)
        return AlbumQuestion(
            album=self._album,
            revision=self._revision,
            folders=task.folders(),
            left_out=task.left_out(),
            formats=formats(task.items),
            candidates=[
                release_candidate(
                    match,
                    task.items,
                    relative,
                    origin,
                    duplicates_if_chosen(task, self._lib, match),
                )
                for match, origin in self._matches
            ],
            own_tags=own_tags_detail(task.items, relative, edited),
            own_tags_edited=edited is not None,
            own_tags_duplicates=duplicates_if_chosen(own, self._lib, Action.ASIS),
            lookup_error=task.lookup_error,
            kept=self._kept,
        )

    def _as_is(self) -> Action:
        """Beets' choice for adding the album with its files' own tags: as
        they are (``ASIS``), or with the edits set on its files (``RETAG``),
        which Beets then writes into the copies.
        """
        relative = self._run.relative
        if self._edits.edited(self._task.items, relative) is None:
            return Action.ASIS
        self._edits.apply(self._task.items, relative)
        self._task.forget_source()
        return Action.RETAG

    def _looked_up(self) -> list[tuple[AlbumMatch, CandidateOrigin]]:
        """The candidates of the task's own lookup."""
        candidates = self._task.candidates or ()
        return [(match, "lookup") for match in candidates if isinstance(match, AlbumMatch)]

    def _show(self, matches: list[tuple[AlbumMatch, CandidateOrigin]]) -> None:
        self._matches = matches
        self._revision += 1
        self._kept = None

    def _search(
        self, origin: Literal["search", "release_id"], look_up: Callable[[], Proposal]
    ) -> None:
        """Replace the candidates with what ``look_up`` finds. If it finds
        nothing or fails, the candidates shown are kept, and the question says
        why.
        """
        if self._run.is_stopping():
            return
        try:
            proposal = look_up()
        except Exception as error:
            # A metadata source is a plugin, and may raise anything. The
            # message may name a host path; the server log has it.
            logger.exception("Looking up %s again failed", self._task.paths)
            self._kept = SearchKept(
                answer=origin, reason="lookup_failed", lookup_error=exception_reason(error)
            )
            return
        matches = [match for match in proposal.candidates if isinstance(match, AlbumMatch)]
        if not matches:
            self._kept = SearchKept(answer=origin, reason="nothing_found", lookup_error=None)
            return
        self._task.candidates, self._task.rec = matches, proposal.recommendation
        self._task.lookup_error = None
        self._show([(match, origin) for match in matches])

    def _rescan(self) -> None:
        """Read the album's folders again, and look it up again with the files'
        tags. With no file that can be imported, the album stays as it was.
        """
        found = reread_album(self._task.paths, self._run.inbox)
        if isinstance(found, NoAudio):
            self._kept = RescanKept(answer="rescan", reason="no_audio", left_out=found.left_out)
            return
        self._task.reread(found.items, found.left_out)
        # The edits were to the tags read before.
        self._edits = OwnTagEdits()
        self._task.lookup_candidates([])
        self._show(self._looked_up())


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
