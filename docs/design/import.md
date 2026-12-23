# Import: what is still to come

Status: **partly built**. The API imports a folder of the inbox, album by
album, waits for an answer about each (a release, the files' own tags, or
skip), and cleans up an album an interrupted import left half-imported. The
inbox page lists the inbox as albums and starts an import of one folder.
How those work is in [importing.md](../../engineering/importing.md) and
[inbox-listing.md](../../engineering/inbox-listing.md). This note keeps only
what is still to come: what you see at each stage of an import, and what
Beets and beets-ui will do underneath. It says what each screen must show
and let you do, not how it should look. The stories that build it are in
[ROADMAP.md](../../ROADMAP.md#import). As each part is built, how it works
moves into `engineering/`, and this note shrinks.

Beets details were checked against the Beets 2.15.0 source, the version
beets-ui pins.

## What we decided

- **You start an import on purpose,** from the inbox. There is no watched
  inbox and nothing imports by itself. One import runs at a time.
- **You choose albums, not just folders.** The inbox shows which folders
  Beets will treat as albums, using Beets' own grouping. You will be able to
  import several albums in one import, chosen one by one.
- **It follows `beet import`.** Albums come one at a time, in Beets' order. To
  deal with an album later, you skip it and import it again afterwards.
- **Each album has two halves: identify, then perfect.** First you choose
  which release the files are. Then, after the album is saved and the plugins
  have run, you check every tag and fix anything you want. This matches
  Beets' own model: the match decides the release, and the library is
  corrected afterwards, as with `beet modify`.
- **There is one point of no return per album: Add to library.** Before it,
  nothing has been written and you can change your mind freely. After it, the
  album is in the library, and the only way back is to remove it.
- **Copy only.** The inbox originals are never changed, which is what makes
  the review and removal possible.
- **Restarts work like `beet`,** apart from the cleanup of a half-imported
  album ([importing.md](../../engineering/importing.md#interrupted-imports)).
- **Settings come from a fixed YAML file** committed in the repo
  ([beets.md](../../engineering/beets.md#configuration)). The Beets config
  file that [data-locations.md](../../engineering/data-locations.md) reserves
  in the config area stays reserved, for switching from `beet` (an idea in
  [ROADMAP.md](../../ROADMAP.md#ideas)).
- **Plugins** are those in the owner's own Beets config: `musicbrainz`
  (loaded), and still to come `chroma`, `fromfilename`, `fetchart`,
  `embedart`, `lyrics` (LRCLib and Genius, synced), `autobpm`, `titlecase`,
  `zero` and `scrub`. Their settings are in
  [Plugin settings](#plugin-settings). Each story that adds a plugin adds it
  and its settings to the fixed file.

## The flow at a glance

```
Inbox: choose albums ─▶ Import
                          │
   for each album, in Beets' order:
                          ▼
   ┌─ not in the library ──────────┐                ┌─ in the library ─────┐
   Loading ─▶ Choose the release ⏸ ─[Add to library]─▶ Saving ─▶ Review ⏸ ─┐
                    │                                              │       │
                    └ skip / cancel                 remove from library    │
                                                                           ▼
                                        next album, or the end of the import
```

⏸ marks a stage where the import stops and waits for you. Loading and saving
need no input, so they are shown as progress, not as steps.

## Answers still to come

How an import waits for an answer, and the answers built so far (a release,
the files' own tags, skip, and stop), are in
[importing.md](../../engineering/importing.md#waiting-for-an-answer). Still
to come:

| You choose                         | Beets' answer                                   |
| ---------------------------------- | ----------------------------------------------- |
| the files' own tags, edited        | `RETAG` to `choose_match`                       |
| replace or keep both, as duplicate | the action, to `resolve_duplicate` (question 3) |

## Stage by stage

### 0. Before any import

- **Underneath:** beets-ui will block reading from the terminal, so a plugin
  that tries to ask a question fails loudly instead of hanging the server.

### 1. Choose what to import

The inbox page lists the inbox as a tree of folders with the albums Beets
will find, and imports one folder at a time
([inbox-listing.md](../../engineering/inbox-listing.md)). Still to come:

- **You see:** a folder of unrelated loose tracks, which is one album to
  Beets, with a warning (question 12). You can choose albums one by one, as
  well as folders, and see how many albums and tracks you have chosen. The
  Import button says whether it imports one album or several.
- **Underneath:** the chosen albums become **one** Beets import session,
  like `beet import a b c`. beets-ui works out the folders to hand to Beets:
  - the highest folders whose albums are all chosen;
  - the parent folder, when a chosen album needs it. Sibling disc folders
    must be passed through their parent, or Beets would make two
    half-albums. A folder with its own tracks always brings its subfolders
    with it.

  Albums found under those folders that you did not choose are dropped
  before Beets asks about them (question 4).

### 2. During the import: where you are, and the ways out

The import page at `/import` follows the current or last import, says
whether it is working (looking up or saving, without saying which) or
waits, lists the albums finished so far, and offers Skip this album and
Stop the import for every waiting album. How it loads and answers is in
[server-state.md](../../engineering/server-state.md). Still to come:

- **You see**, at all times:
  - Whether the current album is in your library yet. The two halves of each
    album must look clearly different, so it is obvious which side of Add to
    library you are on.
  - With several albums: your position ("album 3 of 8") and each album's
    state (kept, skipped or removed, current, waiting to be looked up). You
    can open the full list with every album's result so far.
  - The ways out, together in one place:
    - **one album:** Cancel, until it is added to the library. Nothing is
      changed.
    - **several albums:** Skip this album, until it is added to the library,
      and Stop, which ends the whole import.

    Once an album is in the library, its way out is removing it, in the
    review.
- **Underneath:** skipping while an album is still loading is remembered, and
  answered as `SKIP` when Beets asks about it.

### 3. Loading

The import page says only that the import is looking up or saving. Still
to come:

- **You see:** progress for the current album, such as "Reading 12 files…"
  and then "Looking for matches…".
- **Underneath:** Beets reads the album's files and looks them up
  ([importing.md](../../engineering/importing.md#running-an-import)). Plugins
  to come get their first look at each album here: `fromfilename` fills in
  missing track numbers and titles from file names, and `chroma`
  fingerprints the audio and suggests releases from the fingerprints. Its
  fingerprints stay in memory for the later steps, which works because
  everything runs in one process.

### 4. Choose the release ⏸

This stage answers one question: which release are these files? It is not
for perfecting tags; that comes in the review.

The import page shows the waiting album's folders and the files it leaves
out, says nothing has been written yet, and offers its candidates best
first as options, each with the match as a percentage, artist, album, year,
track count and data source, and the files' own tags as the last option.
The best is chosen to begin with. Add to library, the one forward action,
adds the chosen option; Skip and Stop sit apart from it. A failed lookup is
explained. Still to come:

- **You see:**
  - For each candidate: the penalties behind the score, where it came from
    when that isn't a plain MusicBrainz search (an audio fingerprint, your
    search, a release ID), and its label, country and media.
  - "Not the right release?": one field that takes either search terms or a
    MusicBrainz release link or ID.
  - For the selected option, what it would set:
    - the album's tags, from → to
    - which file goes to which track, with title and number changes
    - tracks on the release with no file, and files not on the release

  You can:
  - **Add to library**, the one forward action. Once the review can remove
    an album, it says you can undo afterwards.
  - **Edit tags**, only for the files' own tags. With no release to take tags
    from, the files' tags are the album's identity, and lyrics and art are
    looked up with them, so they need fixing before the album is added.
    Your edits show in the from → to comparison.
  - **Rescan** the folder after changing files on disk. This is rarely
    needed, so it is a secondary action.
  - Leave through the ways out in stage 2.

  **If the album may already be in your library**, this is shown here, with
  the existing album's details (format, track count, when it was added) next
  to what you are importing. You decide before adding: **replace** it,
  **keep both** or **merge** them. Add to library waits until you have
  chosen. Skipping is the fourth answer. Whether this can happen before
  adding is question 3; if not, the same question comes straight after Add
  to library. Today a duplicate is skipped.

- **Underneath:** the import waits in `choose_match`
  ([importing.md](../../engineering/importing.md#waiting-for-an-answer)).
  Still to come:
  - The comparison is calculated by applying the candidate to in-memory
    copies of the files' data. Nothing is written yet.
  - Search and release ID call the autotagger again with your terms, then
    update the candidate list.
  - Editing the files' own tags changes the fields you edited and answers
    `RETAG`: "import these tags exactly as they are now". This is how Beets'
    own `edit` plugin works.
  - Duplicates: Beets looks for the album in the library only after
    `choose_match` returns, then calls `resolve_duplicate`. To ask on this
    screen instead, beets-ui would run the same check for the selected
    option itself, and later answer `resolve_duplicate` with the choice you
    already made.
  - **Later:** reordering files by hand, so a file can go to a different
    track. beets-ui would build the file-to-track mapping from your order,
    rescore it with Beets' own scoring function, and return it as the match.

### 5. Saving

- **You see:** live progress, one line per step, for example "Added to the
  library", "Cover art ✓ (iTunes, 1200×1200)", "Lyrics ✓ 5 of 6 found,
  synced", "Lyrics for track 4: not found", "BPM ✓", "Genres title-cased ✓",
  "Copied 6 files", "Tags written: comments blanked, 2 tags removed". A
  failure is shown as a warning and the album carries on. There is nothing
  to decide here.
- **Underneath:** after adding the album, Beets runs each plugin's import
  step in turn:
  - `fetchart` finds cover art and downloads it to a temporary file
  - `lyrics` looks up lyrics
  - `autobpm` analyses the audio for BPM
  - `titlecase` fixes the genres' capitalisation

  These steps only update the database. Then Beets copies each file into the
  music folder and writes the tags into the copy. Plugins act on the copied
  files here:
  - `zero` blanks the tags you never want, whenever tags are written
  - `scrub` removes tags Beets doesn't manage
  - `fetchart` saves `cover.jpg` in the album folder
  - `embedart` embeds a resized copy of the art in each file

  Only the copies are changed. To show each plugin step separately, beets-ui
  will report before and after each one, in the list of steps it already
  builds itself ([importing.md](../../engineering/importing.md)). Plugin messages are captured and shown
  against the album.

  The cleanup of an album stopped while it saves
  ([importing.md](../../engineering/importing.md#interrupted-imports))
  covers these plugin steps once they are loaded: those between adding and
  copying only change the album's rows, which the cleanup removes, and those
  on the copies change only files the cleanup deletes. When the duplicate
  decision replaces or merges an older album, the record will list the
  album removed, and the cleanup's report says it is gone: the backup holds
  its library rows but not its files. Question 11 decides whether beets-ui
  should do better.

  Stop, pressed while an album is saving, takes effect when saving has
  finished, at the review, so beets-ui itself never leaves an album
  half-imported.

### 6. Review ⏸

This is where you make the tags perfect, with the plugins' results in front
of you.

- **You see:**
  - The album: its cover, where it now is in the music folder, and any
    warnings (no lyrics for some tracks, no cover art found, what happened to
    a duplicate).
  - The album's tags, and then each track's tags, as three columns: before
    (the inbox original), now (the library copy) and what changed it (the
    match, a plugin by name, or you). Changes are marked: changed, added,
    blanked (`zero`) or removed (`scrub`). Each track shows its new file
    path, its lyrics (text expandable) and its embedded art. Unchanged tags
    are hidden unless you ask for them.
  - The release ID, which identifies the release and can't be edited here.

  You can:
  - **Edit any value in the "now" column, in place.** Edits wait until you
    continue: you see how many there are and can discard them. File paths
    update as you type. If you change a title, artist or album, you are
    offered to look up lyrics and cover art again with the new values,
    because they were looked up with the old ones.
  - **Keep** it: this saves any edits and moves on to the next album, or
    finishes.
  - **Remove from library**, after confirming. The album leaves the library
    and its folder is deleted. The originals are still in the inbox, and you
    can import it again when this import ends.

- **Underneath:** the review waits at the end of saving
  (`ImportTask.finalize`), on the import's one thread, so the import doesn't
  continue until you answer (question 2). The comparison reads the tags
  straight from both files on disk, so it shows every change, including
  those made only in the files (`scrub`, `embedart`).
  - Edits are written to the library copy together, as `beet modify` would.
    Because tags are written again, `zero` and `scrub` run again, which keeps
    the result consistent. If an edit changes the path, the files are moved.
  - Looking up lyrics and art again runs what `beet lyrics` and
    `beet fetchart` do, for this album only.
  - **Remove** works like `beet remove -d` for this album.

### 7. Between albums

- **You see:** what happened to the album you just finished, then the next
  album, as soon as it has been looked up.

### 8. The end

The import page lists each album's result once an import has finished,
stopped or failed: imported with the release's tags or its own, with its
track count; skipped; skipped as already in the library; or not imported.
It also lists the files the import left out, and, for a failed import, the
cleanup of the album it was saving. Still to come:

- **You see:**
  - **one album:** that it is in your library, with a link to it and a way
    to import another.
  - **several albums:** each album's result: kept, kept with your edits,
    kept with its own tags, skipped, removed or not imported (if you
    stopped). Each one that isn't in the library can be imported again, one
    at a time or all together. Beets' import log is available. The inbox is
    unchanged; clearing it is up to you.
- **Underneath:** importing again starts a new import of just those albums.

## What happens when…

What happens on a restart, a failure while saving, a second import, or an
answer for an album that no longer waits is in
[importing.md](../../engineering/importing.md). Still to decide or build:

| Situation                                        | Result                                                                        |
| ------------------------------------------------ | ----------------------------------------------------------------------------- |
| You close the browser tab                        | The import keeps waiting. Reopen the import page to carry on, or stop it.     |
| You stop during the review                       | Not decided yet (question 10).                                                |
| A plugin fails, e.g. the lyrics site is down     | The album still imports. The failure is shown while saving and in the review. |
| A plugin tries to ask a question in the terminal | It fails with a clear error instead of hanging the server.                    |

## Considered and set aside

- **A separate staging library**, promoted into the real one when you
  confirm. Beets has no way to move an album between libraries, duplicate
  detection would check the wrong library, and we'd need a lot of our own
  code around Beets' internals. Review after saving, with removal, gives
  nearly the same experience.
- **Stopping after every plugin.** It would mean four or five stops per album,
  and `zero`, `scrub` and `embedart` all act during one step (copy and write),
  so they can't be separated. We show live progress and stop once, at the
  review.
- **Editing a match's tags before adding it.** The match's job is to identify
  the release. Editing then would happen before the plugins have run, so you
  would be fixing tags you haven't seen in their final form (`titlecase`,
  for example, changes genres afterwards). Matched albums are edited in the
  review instead, where the final tags are visible, with the option to look
  up lyrics and art again.
- **Answering albums in any order.** Beets asks about albums strictly in
  order. Separate sessions per album would allow any order, but each album
  would wait for its own lookup, and could never be looked up ahead
  (question 1). Skipping and importing again covers "deal with it later".
- **beets-flask's design**, which looks albums up first, stores the candidates
  in its own database and imports them later. It survives restarts and lets
  you work on albums in any order. But it breaks `chroma`, and it needs its
  own database plus a partial rebuild of Beets' import session.
- **Picard-style workspace**: any album in any order, dragging files between
  albums. Not needed. Reordering files _within_ an album is planned for later.
- **Watched inbox and automatic import**, **settings page**, **automatic album
  grouping** beyond what Beets does.

## Later

Reordering files within an album (stage 4) and singletons are planned for
later. The file history idea would turn the review in stage 6 into a
comparison of the last two snapshots. Both are in
[ROADMAP.md](../../ROADMAP.md#later).

## Plugin settings

The owner's own settings, from the Beets config they use with `beet` today.
Each plugin story copies its plugin's part into the fixed config
(`backend/src/beets_ui/library/beets.yaml`, which already holds `import` and
`musicbrainz`). The owner's `directory` and `import: log` are host paths, so
they are not used. Their command-line plugins (`info`, `edit`, `mbsync`,
`duplicates`, `missing`, `unimported`) are not part of the import. Their
`lastgenre` settings are not used either, because the plugin isn't enabled.

```yaml
fetchart:
  minwidth: 500 # skip small art
  sources: [filesystem, coverart, itunes, amazon, albumart] # iTunes often has larger art than the Cover Art Archive

embedart:
  remove_art_file: no # keep cover.jpg next to the files too; Navidrome uses it
  maxwidth: 1000 # shrink the copy embedded in each track; cover.jpg stays full size

lyrics:
  sources: [lrclib, genius]
  synced: yes # prefer time-synced lyrics when LRCLib has them

autobpm:
  auto: yes
  force: no # don't replace if already set

titlecase:
  fields: [genres]

zero:
  update_database: yes # clear them in the library too, so it matches the files
  fields:
    - albumdisambig # "MusicBrainz Album Comment", e.g. "HD Tracks"
    - grouping # Grouping / Content Group (ID3 TIT1)
```

## Open questions

Answered questions keep their numbers, so references from issues stay
valid.

1. **Whether lookups can run ahead while you decide.** Today the pipeline
   runs on one thread, so the next album is looked up only after this one
   is answered and saved
   ([importing.md](../../engineering/importing.md#consequences-and-limitations)).
   Reading and looking up could run on threads of their own, while adding,
   copying and the plugin steps after them stay one album at a time, as the
   record of the album being saved needs. In Beets' threaded pipeline,
   `user_query` adds the album and `manipulate_files` copies it, on two
   threads, so two albums can be saving at once, and the record's context
   variable does not cross threads. Doing it means a stage of beets-ui's own
   that answers, adds and copies on one thread, after parallel read and
   lookup stages.
2. Holding the next album's question until the current review is finished.
   From the spike (#32): on one thread this needs nothing more. A review
   that waits at the end of saving holds the next album's lookup and
   question until it ends. If lookups later run ahead (question 1), only the
   question is held.
3. Asking about duplicates before Add to library: running Beets' duplicate
   check for the selected option while `choose_match` waits, then answering
   `resolve_duplicate` automatically. If this can't be done cleanly, the
   duplicate question comes straight after Add to library. From the spike
   (#32): Beets checks for duplicates right after `choose_match` returns, on
   the same thread, with `task.find_duplicates`. It uses the chosen option's
   tags (for a candidate, the release's album artist and album), so the
   result depends on the option selected, not only on the files. Running it
   while waiting needs the task's choice set to that option first, because
   `find_duplicates` reads `chosen_info()`.
4. Dropping albums you didn't choose that sit under a folder handed to Beets.
   Beets' `import_task_created` event lets a plugin replace a task, so
   probably with nothing; check that this works and that nothing else sees
   the dropped album.
5. **Answered (#30):** reads keep working while an import writes
   ([importing.md](../../engineering/importing.md#running-an-import)).
6. `chroma` working inside the web server.
7. `autobpm` needs `librosa`, which needs `numba`. These may have no build for
   Python 3.15 yet. If so, drop `autobpm` for now.
8. **Decided:** the fixed Beets config is committed in the repo and built into
   the image ([beets.md](../../engineering/beets.md#configuration)).
9. Synced lyrics: during an import, `lyrics` saves the LRC text to the database
   but doesn't write the separate synced-lyrics tag (SYLT). Only its own
   command does that. Check what ends up in the files compared with what
   `beet import` produces today.
10. Stopping, or a restart, while an album is in the review. It is already in
    the library. Removing it matches "the current album is lost"; leaving it
    matches what killing `beet import` would do. Decide which.
11. Removing an album after choosing **replace** or **merge** for a duplicate:
    the old album is already gone, and removing can't bring it back. Options:
    warn, or only carry out the replace or merge when you keep the album.
    Also decide whether **merge** is worth offering at all, since it is the
    hardest to explain and to undo. The same applies to a restart while the
    new album is saving: the startup cleanup removes the new album, and the
    old one is already gone.
12. Folders of unrelated loose tracks, which Beets treats as one album: warn
    and allow them, or refuse them until singletons are supported.
13. `beet mbsync` (refreshing albums from MusicBrainz) would overwrite tags
    you edited in the review. Decide whether beets-ui needs to remember which
    fields you changed, or just warn.
14. **Answered (#31):** an album left half-imported is cleaned up
    ([importing.md](../../engineering/importing.md#interrupted-imports)).
15. Whether listing the inbox needs a cache, for example refreshed when the
    inbox's folders change. Listing opens every file
    ([inbox-listing.md](../../engineering/inbox-listing.md#how-long-it-takes)).
    Decide once a real inbox is listed.
16. **Answered (#30):** Beets never writes to the inbox: beets-ui reads it
    with its own reader
    ([importing.md](../../engineering/importing.md#running-an-import)).
17. Beets 2.15 has a fourth duplicate action, **upgrade**, as well as replace,
    keep both and merge. It keeps whichever tracks are better and removes the
    ones they supersede. Decide, in the duplicates story, whether to offer it,
    and how it fits with removal in the review (question 11).
