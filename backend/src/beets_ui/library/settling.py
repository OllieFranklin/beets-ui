"""Settle an album an import has just saved: show its review, do what the
review's answer says, and report what became of the album.

See engineering/import-review.md.
"""

from beets_ui.library.duplicates import replaced_albums
from beets_ui.library.fields import AlbumId
from beets_ui.library.reasons import ExplainedError
from beets_ui.library.removal import remove_album
from beets_ui.library.review import album_review, review_unavailable
from beets_ui.library.review_edits import save_edits
from beets_ui.models.import_requests import KeepAnswer, RemoveAnswer
from beets_ui.models.import_results import FailedAlbum, ImportedAlbum, RemovedAlbum
lazy from beets_ui.library.import_run import ImportRun
lazy from beets_ui.library.import_target import ImportTarget
lazy from beets_ui.library.review import SavedAlbum


def settle(saved: SavedAlbum, run: ImportRun, target: ImportTarget) -> bool:
    """Wait for the answer to ``saved``'s review, on the import's thread, so
    the next album is not looked up until it is answered. Then keep or remove
    the album, and report its result. Returns whether it was kept. If edits it
    was to be kept with could not be saved, it waits in its review again.

    The album is saved, and its record deleted: whatever happens, a result
    says what became of it. Raises :class:`ExplainedError` if its review
    could not be shown, or it could not be removed.
    """
    lib = target.beets_library
    album_id = AlbumId.model_validate(saved.album).id
    replaced = replaced_albums(saved.duplicates)
    failed = FailedAlbum(
        result="failed",
        folders=saved.folders,
        left_out=saved.left_out,
        failure="review_unavailable",
        in_library=True,
        album_id=album_id,
        files_left=[],
        replaced=replaced,
    )
    save_error: str | None = None
    while True:
        try:
            review = album_review(saved, run.relative, lib.directory, save_error)
        except Exception as error:
            run.add_album(failed)
            raise review_unavailable(saved.album, error) from error
        answer = run.review(review)
        edited = isinstance(answer, KeepAnswer) and answer.has_edits()
        if not isinstance(answer, KeepAnswer) or not edited:
            break
        save_error = save_edits(answer, album_id, lib, target.areas)
        if save_error is None:
            break
    if isinstance(answer, RemoveAnswer):
        removal = remove_album(saved.album, lib, target.areas)
        if removal.failure is not None:
            run.add_album(removal.failed(failed))
            raise ExplainedError(removal.failure)
        run.add_album(
            RemovedAlbum(
                result="removed",
                folders=saved.folders,
                left_out=saved.left_out,
                replaced=replaced,
            )
        )
        return False
    run.add_album(
        ImportedAlbum(
            result="imported",
            folders=saved.folders,
            tags=saved.tags,
            edited=edited,
            album_id=album_id,
            track_count=len(saved.copies),
            left_out=saved.left_out,
            duplicates=saved.duplicates,
        )
    )
    if edited:
        # Plugins' handlers see the album as edited. After its result, so
        # that it is reported as kept even if the library cannot be read.
        saved.album.load()
        for _, item in saved.copies:
            item.load()
    return True
