# Import: proposed design

Status: **proposal**, not built yet. It describes what you see at each stage
of an import and what Beets and beets-ui do underneath. It says what each
screen must show and let you do, not how it should look. The stories that
build it are in [ROADMAP.md](../../ROADMAP.md#import). As each part is built,
how it works moves into [engineering/](../../engineering/README.md), and this
note keeps only what is still to come.

Beets details were checked against the Beets 2.15.0 source, the version
beets-ui pins. How beets-ui reads the library today is in
[beets.md](../../engineering/beets.md), and where it keeps its config, music
and inbox is in [data-locations.md](../../engineering/data-locations.md).

## What we decided

- **You start an import on purpose.** You choose albums from the inbox and
  click Import. There is no watched inbox and nothing imports by itself. One
  import runs at a time.
- **You choose albums, not just folders.** The inbox shows which folders Beets
  will treat as albums, using Beets' own grouping. You can import one album
  or several.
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
- **Copy only.** Files are copied from the inbox into the music folder. The
  inbox originals are never changed, which is what makes the review and
  removal possible. (Beets' own reader breaks this for two kinds of file:
  files without an extension, and WAV files that contain MP3 audio.
  beets-ui reads the files itself and leaves those out; see question 16.)
- **Restarts work like `beet`.** If beets-ui restarts or the import is stopped,
  albums you already kept stay in the library. An album that hasn't been
  added yet is lost, and you import it again from the inbox. A restart while
  an album is saving leaves it half-imported, as with `beet`, but beets-ui
  removes it at the next startup. An import that fails while an album is
  saving removes it at once (see [Saving](#5-saving)).
- **Settings come from a fixed YAML file**, a Beets config committed in the
  repo and built into the image. beets-ui loads Beets' defaults, then this
  file, then the values it forces: the library and music folder from the
  mounted areas, and copy only. It is not read from the config area, and
  there is no settings page. How it works is in
  [beets.md](../../engineering/beets.md#configuration). The Beets config file that
  [data-locations.md](../../engineering/data-locations.md) reserves in the
  config area stays reserved, for switching from `beet` (an idea in
  [ROADMAP.md](../../ROADMAP.md#ideas)).
- **Plugins** are those in the owner's own Beets config: `musicbrainz`
  (genres on), `chroma`, `fromfilename`, `fetchart`, `embedart`, `lyrics`
  (LRCLib and Genius, synced), `autobpm`, `titlecase`, `zero` and `scrub`.
  Their settings are in [Plugin settings](#plugin-settings). Each story that
  adds a plugin adds it and its settings to the fixed file.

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

## How it runs underneath

beets-ui runs an ordinary Beets import session inside the web server, on its
own thread. It is a subclass of Beets' `ImportSession`, set up the way
`beet import` would be. Beets runs an import as a **pipeline**: several
steps in a row, each passing albums ("tasks") along. Beets can run each step
on its own thread, so that while you are deciding about album 1 it is
already looking up album 2. beets-ui runs them all on one thread for now, so
that only one album is ever saving and the record kept while it saves names
it (see [Saving](#5-saving)). Whether the steps before saving can run ahead
again is part of question 1.

Wherever `beet` would ask a question in the terminal, Beets calls a method on
the session instead: `choose_match` for the match, `resolve_duplicate` for
duplicates. In beets-ui, these methods publish "waiting for you" to the API and
block until the browser sends an answer. The browser checks the import's state
through the API. While it waits, the import is just a paused thread.

Your choices map onto Beets' answers:

| You choose                                    | Beets' answer to `choose_match`     |
| --------------------------------------------- | ----------------------------------- |
| a release, then Add to library                | `APPLY` with that match             |
| the files' own tags                           | `ASIS`                              |
| the files' own tags, edited                   | `RETAG`                             |
| skip this album, or cancel a one-album import | `SKIP`                              |
| stop the whole import                         | `SKIP` for it and every later album |

## Stage by stage

### 0. Before any import (setup and startup)

- **You see:** nothing.
- **Underneath:** at startup beets-ui loads its fixed Beets config. Paths come
  from the mounted folders (config, music, inbox), not from the YAML file. It
  loads the allowed plugins. Plugins are loaded once, for the whole process, so
  changing them means restarting. It upgrades the library database if needed,
  taking a backup first (#22). It also blocks reading from the terminal,
  so a plugin that tries to ask a question fails loudly instead of hanging
  the server.

### 1. Choose what to import

- **You see:** the inbox as a tree of folders, with the albums in it marked
  as albums. Each album shows its track count and format. Beets' grouping is
  made visible:
  - A multi-disc album is one album, whether its discs are subfolders
    (`CD1`, `CD2`) or sibling folders (`Album Disc 1`, `Album Disc 2`). It
    says how many discs it has.
  - A folder with its own tracks and subfolders gives separate albums: one
    for its own tracks and one for each subfolder.
  - A folder of unrelated loose tracks is one album to Beets. It is shown
    with a warning (see the open questions).
  - A folder with no audio in it, such as `Scans` with the artwork, is not
    an album and is not offered.

  You choose a folder to take every album under it, or choose albums one by
  one. You see how many albums and tracks you have chosen, and they are
  listed in the order the import will ask about them. The Import button says
  whether it imports one album or several. If an import is already running,
  you are told so and can go to it.

- **Underneath:** beets-ui finds the albums in the same two steps as
  `beet import`'s read stage:
  1. `albums_in_dir` groups the files into candidate albums by folder. It
     looks only at folder and file names, and it does not filter by file
     type, so on its own it would also list folders such as `Scans`.
  2. Each file is then opened as Beets would open it (`Item.from_path`).
     Files Beets can't read as audio are left out, and so is any folder left
     with none, as Beets' own task factory does.

  The track counts and formats shown come from the second step, not from
  names. Because both steps are Beets' own, the albums listed are the albums
  the import will find. The second step opens every file in the inbox, so
  for a large inbox it is slower than a folder listing (see the open
  questions).

  The chosen albums become **one** Beets import session, like
  `beet import a b c`, so the pipeline can look ahead across all of them.
  beets-ui works out the folders to hand to Beets:
  - the highest folders whose albums are all chosen;
  - the parent folder, when a chosen album needs it. Sibling disc folders
    must be passed through their parent, or Beets would make two
    half-albums. A folder with its own tracks always brings its subfolders
    with it.

  Albums found under those folders that you did not choose are dropped
  before Beets asks about them (see the open questions). The API refuses the
  import if another one is running.

### 2. During the import: where you are, and the ways out

- **You see**, at all times:
  - Whether the current album is in your library yet. The two halves of each
    album must look clearly different, so it is obvious which side of Add to
    library you are on.
  - With several albums: your position ("album 3 of 8") and each album's
    state (kept, skipped or removed, current, being looked up in the
    background, ready). You can open the full list with every album's
    result so far.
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

- **You see:** progress for the current album, such as "Reading 12 files…"
  and then "Looking for matches…". With several albums, later albums are
  usually loaded already, so this is often skipped.
- **Underneath:** Beets reads the album's files and their tags. Plugins get
  their first look at each task here: `fromfilename` fills in missing track
  numbers and titles from file names, and `chroma` fingerprints the audio.
  Its fingerprints stay in memory for the later steps, which works because
  everything runs in one process.

  Beets' autotagger then asks the metadata sources for releases that match
  the album. Here that is MusicBrainz, plus `chroma` suggesting releases from
  the fingerprints. It scores each candidate as a "distance": lower is
  better, with a list of penalties explaining why. It also matches each file
  to a track on the release. The result is a list of candidate matches. Each
  one is a release plus a mapping from file to track, with any unmatched
  files and missing tracks listed separately.

### 4. Choose the release ⏸

This stage answers one question: which release are these files? It is not
for perfecting tags; that comes in the review.

- **You see:**
  - The candidates, best first. For each: how good the match is, the
    penalties behind the score, where it came from when that isn't a plain
    MusicBrainz search (an audio fingerprint, your search, a release ID), and
    enough to tell releases apart: artist, title, year, label, country,
    media and track count.
  - As the last option, **the files' own tags**: import without a match.
  - "Not the right release?": one field that takes either search terms or a
    MusicBrainz release link or ID.
  - For the selected option, what it would set:
    - the album's tags, from → to
    - which file goes to which track, with title and number changes
    - tracks on the release with no file, and files not on the release

  You can:
  - **Add to library**, the one forward action. It says you can undo
    afterwards.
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
  adding depends on the spike; if not, the same question comes straight
  after Add to library.

- **Underneath:** Beets calls `choose_match`, and the thread waits for your
  answer. The candidates and the tag comparison are turned into beets-ui's
  own typed models (no Beets objects reach the API).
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
- **Underneath:** Beets applies the chosen metadata to the tracks and adds the
  album to the library database. Then it runs each plugin's import step in
  turn:
  - `fetchart` finds cover art and downloads it to a temporary file
  - `lyrics` looks up lyrics
  - `autobpm` analyses the audio for BPM
  - `titlecase` fixes the genres' capitalisation

  These steps only update the database. Then Beets copies each file into the
  music folder, at the path its path formats give (the default is
  artist/album/track title), and writes all the tags into the copy. Plugins
  act on the copied files here:
  - `zero` blanks the tags you never want, whenever tags are written
  - `scrub` removes tags Beets doesn't manage
  - `fetchart` saves `cover.jpg` in the album folder
  - `embedart` embeds a resized copy of the art in each file

  Only the copies are changed. To show each plugin step separately, beets-ui
  builds the list of steps itself rather than letting Beets do it, so it can
  report before and after each one. That is a small copy of Beets code
  (beets-flask does the same). Plugin messages are captured and shown
  against the album.

  **An album stopped while it saves is cleaned up**, at the next startup
  after a restart, or at once if the import fails, from a record beets-ui
  keeps while each album saves. How that works now is in
  [importing.md](../../engineering/importing.md#interrupted-imports). Still
  to come, with the stages above:
  - The record is written before Beets adds the album and deleted only
    after the last `import_task_files` handler, so the plugin steps here are
    covered once plugins are loaded: those between adding and copying
    (`lyrics`, `autobpm`, `titlecase`) only change the album's rows, which
    the cleanup removes, and those on the copies (`fetchart` saving
    `cover.jpg`, `embedart`, `scrub`) change only files the cleanup deletes.
  - When the duplicate decision replaces or merges an older album, the
    record lists the album removed (it has room for it), and the cleanup's
    report says it is gone: the backup holds its library rows but not its
    files. Question 11 decides whether beets-ui should do better.
  - Importing again needs the inbox unchanged. #30 makes sure Beets never
    writes to it (question 16).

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

- **Underneath:** when the album is saved, Beets notifies the plugins
  (`album_imported`) on the import's own thread. beets-ui listens for that and
  waits there, so the import doesn't continue until you answer. The
  comparison reads the tags straight from both files on disk, so it shows
  every change, including those made only in the files (`scrub`,
  `embedart`).
  - Edits are written to the library copy together, as `beet modify` would.
    Because tags are written again, `zero` and `scrub` run again, which keeps
    the result consistent. If an edit changes the path, the files are moved.
  - Looking up lyrics and art again runs what `beet lyrics` and
    `beet fetchart` do, for this album only.
  - **Remove** works like `beet remove -d` for this album.
  - Because the pipeline runs ahead, Beets may already be ready to ask about
    the next album. beets-ui holds that question back until you've finished
    reviewing.

### 7. Between albums

- **You see:** what happened to the album you just finished, then the next
  album. Its candidates are usually ready already.

### 8. The end

- **You see:**
  - **one album:** that it is in your library, with a link to it and a way
    to import another.
  - **several albums:** each album's result: kept, kept with your edits,
    kept with its own tags, skipped, removed or not imported (if you
    stopped). Each one that isn't in the library can be imported again, one
    at a time or all together. Beets' import log is available. The inbox is
    unchanged; clearing it is up to you.
- **Underneath:** the session ends and the thread exits. Importing again
  starts a new import of just those albums.

## What happens when…

| Situation                                        | Result                                                                                                                                      |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| You close the browser tab                        | The import keeps waiting at its current stage. Reopen the page to carry on, or stop it.                                                     |
| beets-ui restarts                                | Same as killing `beet import`. Albums already kept stay in the library. An album not yet added is lost; you import it again from the inbox. |
| beets-ui restarts while an album is saving       | The album is left half-imported. The next startup removes it, after a backup, and tells you to import it again. See [Saving](#5-saving).    |
| The import fails while an album is saving        | The album is removed at once, after a backup, and the failed import tells you to import it again. See [Saving](#5-saving).                  |
| You cancel or skip before Add to library         | Nothing was written for that album.                                                                                                         |
| You stop during the review                       | Not decided yet (see the open questions).                                                                                                   |
| A plugin fails, e.g. the lyrics site is down     | The album still imports. The failure is shown while saving and in the review.                                                               |
| A plugin tries to ask a question in the terminal | It fails with a clear error instead of hanging the server.                                                                                  |
| You start a second import                        | Refused until the first one ends.                                                                                                           |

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
  would wait for its own lookup and lose the pipeline's look-ahead. Skipping
  and importing again covers "deal with it later".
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
Each plugin story copies its plugin's part into the fixed config. The
owner's `directory` and `import: log` are host paths, so they are not used.
Their command-line plugins (`info`, `edit`, `mbsync`, `duplicates`,
`missing`, `unimported`) are not part of the import. Their `lastgenre`
settings are not used either, because the plugin isn't enabled.

```yaml
import:
  copy: yes # leave the inbox originals alone
  write: yes

musicbrainz:
  genres: yes # genres from MusicBrainz, like Picard's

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

There is no `paths:` section, so Beets' default path formats apply.

## Open questions and things the spike must prove

1. **Partly answered (#32):** the pause mechanism works. The import's thread
   waits in `choose_match` until an answer arrives over HTTP, and the
   candidates are converted to strict models with no Beets object or `Any`
   reaching the API
   ([importing.md](../../engineering/importing.md#waiting-for-an-answer)).
   What was learned:
   - The pipeline runs on one thread (#31), so the import's own thread waits,
     the album before has finished saving, and the next album is not looked
     up until this one is answered and saved.
   - Beets' way to stop, raising `ImportAbortError`, ends the import without
     reporting the albums after it. In Beets' threaded pipeline it also drops
     albums already added and queued for copying, which stay half-imported.
     beets-ui stops by answering `SKIP` for the waiting album and every later
     one. Shutting down does the same.
   - Beets logs and swallows a failed lookup by default, which looks like an
     album with no matches. With `raise_on_error` on, beets-ui reports it on
     the question.
   - The "album saved" notification, for the review, is not built yet: no
     review exists. On one thread it can be a wait at the end of saving
     (`ImportTask.finalize`), before the next album is read.

   Still open: whether reading and looking up can run ahead on threads of
   their own, while adding, copying and the plugin steps after them stay one
   album at a time, as the record of the album being saved needs (#31). In
   Beets' threaded pipeline, `user_query` adds the album and
   `manipulate_files` copies it, on two threads, so two albums can be saving
   at once, and the record's context variable does not cross threads. Doing
   it means a stage of beets-ui's own that answers, adds and copies on one
   thread, after parallel read and lookup stages. Until then, albums are
   looked up one at a time, after the album before them is saved.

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
5. **Answered (#30):** the import thread writing while the API reads. The
   library keeps SQLite's rollback journal; the import writes in short
   transactions, and a read waits out a commit (up to SQLite's 5 s timeout).
   Reads keep working during an import, and tests show it
   ([importing.md](../../engineering/importing.md)). The number is kept
   so that references from issues stay valid.
6. `chroma` working inside the web server.
7. `autobpm` needs `librosa`, which needs `numba`. These may have no build for
   Python 3.15 yet. If so, drop `autobpm` for now.
8. **Decided:** the fixed Beets config is committed in the repo and built into
   the image (see [What we decided](#what-we-decided)). The number is kept so
   that references from issues stay valid.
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
14. **Answered (#31):** beets-ui keeps a record of the album while it saves,
    and removes the album a leftover record names, after a backup: at
    startup, or at once when an import fails. Tracks whose files are missing
    for other reasons are not touched. How it works is in
    [importing.md](../../engineering/importing.md#interrupted-imports). The
    number is kept so that references from issues stay valid.
15. Listing the inbox opens every file in it (stage 1). Measure how long that
    takes for a large inbox, and decide whether the list needs caching, for
    example refreshed when the inbox's folders change.
16. **Answered (#30):** Beets' own read step writes into the inbox for files
    without an extension (an `ffprobe` probe and a renamed copy) and WAV
    files holding MP3 audio (a new `.mp3`, and the WAV deleted). beets-ui
    replaces that step with its own, which groups files with Beets'
    `albums_in_dir` and reads each with `Item.from_path`, as listing the
    inbox in stage 1 will. Those two kinds of file are left out and reported
    against their album with the reason, as is every other file that isn't
    imported (cover art, logs, unreadable audio). How it works is in
    [importing.md](../../engineering/importing.md). The number is kept so
    that references from issues stay valid.

17. Beets 2.15 has a fourth duplicate action, **upgrade**, as well as replace,
    keep both and merge. It keeps whichever tracks are better and removes the
    ones they supersede. Decide, in the duplicates story, whether to offer it,
    and how it fits with removal in the review (question 11).
