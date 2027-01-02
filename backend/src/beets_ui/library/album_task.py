"""An album being imported, as a Beets import task.

It reports its result to the import's :class:`ImportRun`, and keeps a record
of itself while it saves (``saving.py``), so that an album left
half-imported can be cleaned up (``recovery.py``).
"""

import logging
from contextvars import ContextVar
from typing import Unpack, final, override
lazy from collections.abc import Sequence

from beets.autotag import AlbumMatch
from beets.importer import Action, DuplicateAction, ImportSession, ImportTask
from beets.plugins import BeetsPlugin

# Defined by Beets for type checking only. Annotations are never evaluated.
lazy from beets.events import ItemPathEventArgs
lazy from beets.library import Album, Item, Library
lazy from beets.util import MoveOperation

from beets_ui.library.duplicates import album_name, replaced_albums
from beets_ui.library.fields import AlbumId, AlbumNames, ItemPath
from beets_ui.library.reasons import ExplainedError, exception_reason
from beets_ui.library.removal import remove_album
from beets_ui.library.review import SavedAlbum, album_review, review_unavailable
from beets_ui.library.saving import SavingRecorder
from beets_ui.models.duplicates import DuplicateOutcome
from beets_ui.models.import_results import (
    FailedAlbum,
    ImportedAlbum,
    NotImportedAlbum,
    RemovedAlbum,
    SkippedAlbum,
    SkippedByAnswer,
)
from beets_ui.models.left_out import LeftOutFile
lazy from beets_ui.library.duplicates import DuplicateDecision
lazy from beets_ui.library.import_run import ImportRun
lazy from beets_ui.library.import_target import ImportTarget
lazy from beets_ui.models.review import AlbumReview

logger = logging.getLogger(__name__)


_saving: ContextVar[SavingRecorder | None] = ContextVar("beets_ui_saving", default=None)
"""The record of the album being saved on this thread, if one is."""


def _record_copy(**event: Unpack[ItemPathEventArgs]) -> None:
    """Beets' ``item_copied`` event: a copy has finished. Every copy belongs to
    an album being saved, so one that does not is a bug.
    """
    recorder = _saving.get()
    if recorder is None:
        msg = "Beets copied a file with no album being saved"
        raise RuntimeError(msg)
    recorder.copied(event["source"], event["destination"])


# Beets sends events only to the listeners in this registry. Plugins add
# theirs with ``BeetsPlugin.register_listener``, whose overloads Beets 2.15
# annotates so that no function type-checks against them, so beets-ui adds
# its own directly. It is a listener, not a plugin: none is ever loaded.
BeetsPlugin.listeners["item_copied"].append(_record_copy)


@final
class AlbumTask(ImportTask):
    """An album, as Beets' own reader would create it, that reports its result
    and keeps a record of itself while it saves.
    """

    def __init__(
        self,
        toppath: bytes,
        paths: Sequence[bytes],
        items: Sequence[Item],
        left_out: Sequence[LeftOutFile],
        run: ImportRun,
        target: ImportTarget,
    ) -> None:
        super().__init__(toppath, paths, items)
        self._left_out: tuple[LeftOutFile, ...] = tuple(left_out)
        self._import_run: ImportRun = run
        self._target: ImportTarget = target
        self.lookup_error: str | None = None
        """Why looking the album up failed, if it did."""
        self.stopped: bool = False
        """Whether the album was skipped because the import was stopping."""
        self.duplicate_decision: DuplicateDecision | None = None
        """What the answer decided about the albums its option duplicates."""
        self._duplicates: DuplicateOutcome | None = None
        self.number: int | None = None
        """The album's number, once it is asked about."""
        self._originals: list[bytes] = []
        """The inbox original of each imported item, in order, once copied."""

    @override
    def lookup_candidates(self, search_ids: list[str]) -> None:
        """Beets' lookup, on the lookup stage's thread, unless the import is
        stopping. A failure is kept for the question rather than failing the
        import: ``raise_on_error`` (config.py) makes a source raise it.
        """
        if self._import_run.is_stopping():
            self._no_candidates()
            return
        try:
            super().lookup_candidates(search_ids)
        except Exception as error:
            # A metadata source is a plugin, and may raise anything. The
            # message may name a host path; the server log has it.
            logger.exception("Looking up %s failed", self.paths)
            self._no_candidates()
            self.lookup_error = exception_reason(error)

    def reread(self, items: Sequence[Item], left_out: Sequence[LeftOutFile]) -> None:
        """The album's files, read again from its folders (a rescan), in place
        of those first read. Look it up again next.
        """
        self.items = list(items)
        self._left_out = tuple(left_out)
        self.lookup_error = None
        self.forget_source()

    @override
    def align_album_level_fields(self) -> None:
        """Beets' alignment, except for ``RETAG``: only edits to the files'
        own tags answer with it, and they set every tag it would fill from
        the first track, such as the album artist's MusicBrainz ID, as the
        question showed them (``own_tag_edits.py``).
        """
        if self.choice_flag is not Action.RETAG:
            super().align_album_level_fields()

    def forget_source(self) -> None:
        """Forget the files' tags as Beets last worked them out, after they
        changed. Beets works them out once, in the cached property ``source``,
        which looking up and finding duplicates both use.
        """
        if "source" in vars(self):
            del self.source

    def _no_candidates(self) -> None:
        self.candidates = []
        self.rec = None

    def folders(self) -> list[str]:
        return [self._import_run.relative(path) for path in self.paths]

    def left_out(self) -> list[LeftOutFile]:
        """The files in its folders the reader left out. A candidate's answer
        may leave out more: files its release has no track for.
        """
        return list(self._left_out)

    def resolve_duplicates(self, found: Sequence[object]) -> DuplicateAction:
        """Beets' action for the albums it found as duplicates once the album
        was answered: the answer's, if it decided about each of them. Skipped
        as a duplicate otherwise, as when one was added to the library after
        the question was asked.
        """
        albums = [album_name(album) for album in found]
        decision = self.duplicate_decision
        action = DuplicateAction.SKIP if decision is None else decision.resolve(albums)
        if action is DuplicateAction.KEEP:
            self._duplicates = DuplicateOutcome(action="keep_both", albums=albums)
        return action

    @override
    def remove_duplicates(self, lib: Library) -> None:
        """Beets removes the albums this one replaces, after adding it and
        before copying its files. Each is added to the record first: its
        files are deleted for good, which a cleanup cannot undo.
        """
        albums = [album_name(album) for album in self.find_duplicates(lib)]
        recorder = _saving.get()
        if recorder is None:
            msg = "No record of the album being saved"
            raise RuntimeError(msg)
        recorder.replacing(albums)
        self._duplicates = DuplicateOutcome(action="replace", albums=albums)
        super().remove_duplicates(lib)

    @override
    def add(self, lib: Library) -> None:
        """Beets adds the album to the library: saving starts. The record is
        written first, and names the album before Beets commits it.
        """
        recorder = SavingRecorder(self._target.areas.record, self.folders())
        _ = _saving.set(recorder)
        with lib.transaction():
            try:
                super().add(lib)
                album = AlbumNames.model_validate(self.album)
                recorder.added(album.id, album.albumartist, album.album)
            except BaseException:
                # Beets commits a transaction even when an exception leaves
                # it, and its add goes on after inserting the album's row. The
                # whole add is undone, so the library never holds an album, or
                # part of one, that the record does not name.
                self._target.beets_library.sqlite_connection().rollback()
                raise

    @override
    def manipulate_files(
        self,
        session: ImportSession,
        operation: MoveOperation | None = None,
        write: bool = False,
    ) -> None:
        """Beets copies the files, stores their paths and runs the
        ``import_task_files`` handlers. Then the album has saved.
        """
        self._originals = [ItemPath.model_validate(item).path for item in self.imported_items()]
        super().manipulate_files(session, operation, write)
        recorder = _saving.get()
        if recorder is None:
            msg = "No record of the album being saved"
            raise RuntimeError(msg)
        recorder.finished()
        _ = _saving.set(None)

    @override
    def finalize(self, session: ImportSession) -> None:
        """Beets' last step for the album: an album saved waits in its review
        first, then is kept or removed. Then report its result.
        """
        folders = self.folders()
        left_out = list(self._left_out)
        if self.duplicate_action is DuplicateAction.SKIP:
            super().finalize(session)
            self._import_run.add_album(
                SkippedAlbum(result="skipped_duplicate", folders=folders, left_out=left_out)
            )
            return
        if self.skip:
            super().finalize(session)
            self._import_run.add_album(
                NotImportedAlbum(result="not_imported", folders=folders, left_out=left_out)
                if self.stopped
                else SkippedByAnswer(result="skipped", folders=folders, left_out=left_out)
            )
            return
        album: Album = self.album
        # Saved, and its record deleted: whatever happens, a result says what became of it.
        replaced = replaced_albums(self._duplicates)
        failed = FailedAlbum(
            result="failed",
            folders=folders,
            left_out=left_out,
            failure="review_unavailable",
            in_library=True,
            album_id=AlbumId.model_validate(album).id,
            files_left=[],
            replaced=replaced,
        )
        try:
            review = self._album_review(session, album)
        except Exception as error:
            self._import_run.add_album(failed)
            raise review_unavailable(album, error) from error
        if self._import_run.review(review) == "remove":
            removal = remove_album(album, self._target.beets_library, self._target.areas)
            if removal.failure is not None:
                self._import_run.add_album(removal.failed(failed))
                raise ExplainedError(removal.failure)
            self._import_run.add_album(
                RemovedAlbum(
                    result="removed", folders=folders, left_out=left_out, replaced=replaced
                )
            )
            # Not finalized: Beets would report it to plugins as imported.
            return
        if isinstance(self.match, AlbumMatch):
            # Beets imports only the files the release has a track for.
            left_out.extend(
                LeftOutFile(
                    path=self._import_run.relative(ItemPath.model_validate(item).path),
                    reason="no_track_in_release",
                )
                for item in self.match.extra_items
            )
        self._import_run.add_album(
            ImportedAlbum(
                result="imported",
                folders=folders,
                tags=(
                    "candidate"
                    if self.apply
                    else "own_edited"
                    if self.choice_flag is Action.RETAG
                    else "own"
                ),
                album_id=AlbumId.model_validate(album).id,
                track_count=len(self.imported_items()),
                left_out=left_out,
                duplicates=self._duplicates,
            )
        )
        # After its result: if a plugin's handler fails, the import fails,
        # and the album is still reported, as kept.
        super().finalize(session)

    def _album_review(self, session: ImportSession, album: Album) -> AlbumReview:
        """The review of ``album``, just saved. The import waits for its
        answer on the import's thread, so the next album is not looked up
        until it is answered.
        """
        if self.number is None:
            msg = "An album was saved without being asked about"
            raise RuntimeError(msg)
        saved = SavedAlbum(
            number=self.number,
            album=album,
            copies=list(zip(self._originals, self.imported_items(), strict=True)),
            folders=self.folders(),
            duplicates=self._duplicates,
            applied=self.apply,
        )
        return album_review(saved, self._import_run.relative, session.lib.directory)
