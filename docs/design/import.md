# Import: proposed design

Status: **proposal**, not built yet. It describes what you see at each step of
an import and what Beets and beets-ui do underneath. The stories that build it
are in [ROADMAP.md](../../ROADMAP.md#import). As each part is built, how it
works moves into [engineering/](../../engineering/README.md), and this note
keeps only what is still to come.

Beets details were checked against the Beets 2.15.0 source, the version
beets-ui pins. How beets-ui reads the library today is in
[beets.md](../../engineering/beets.md), and where it keeps its config, music
and inbox is in [data-locations.md](../../engineering/data-locations.md).

## What we decided

- **You start an import on purpose.** You pick a folder from the inbox and
  click Import. There is no watched inbox and nothing imports by itself. One
  import runs at a time.
- **It follows `beet import`.** Albums come one at a time, in Beets' order.
  Each album goes into the library as soon as you apply it.
- **Copy only.** Files are copied from the inbox into the music folder. The
  inbox originals are never changed, which is what makes the review and undo
  steps possible.
- **You can edit tags on a file** before applying a match, and again when you
  review the result.
- **You review every album after it is saved.** You see each file's tags before
  and after, including what the plugins added, then keep, edit or undo it.
  This is instead of a separate staging library.
- **Restarts work like `beet`.** If beets-ui restarts or the import is
  cancelled, albums you already kept stay in the library and the current one
  is lost. You import it again from the inbox.
- **Settings come from a fixed YAML file**, a Beets config committed in the
  repo. There is no settings page.
- **Plugins** are those in the owner's own Beets config: `musicbrainz`
  (genres on), `chroma`, `fromfilename`, `fetchart`, `embedart`, `lyrics`
  (LRCLib and Genius, synced), `autobpm`, `titlecase`, `zero` and `scrub`.

## The flow at a glance

```
 1 Pick folder ─▶ 2 Read files ─▶ 3 Find candidates ─▶ 4 Choose match ⏸
                                                          │  (edit tags)
                                                          ▼
 9 Next album ◀── 8 Review ⏸ ◀── 7 Copy & write ◀── 6 Plugins ◀── 5 Duplicates ⏸
     │            (keep / edit / undo)                               (if any)
     └─▶ back to 4 for the next album, or 10 Done
```

⏸ marks a step where the import stops and waits for you.

## How it runs underneath

beets-ui runs an ordinary Beets import session inside the web server, on its
own thread. It is a subclass of Beets' `ImportSession`, set up the way
`beet import` would be. Beets runs an import as a **pipeline**: several
threads in a row, each doing one step and passing albums ("tasks") along. So
while you are deciding about album 1, Beets is already looking up album 2.

Wherever `beet` would ask a question in the terminal, Beets calls a method on
the session instead: `choose_match` for the match, `resolve_duplicate` for
duplicates. In beets-ui, these methods publish "waiting for you" to the API and
block until the browser sends an answer. The browser checks the import's state
through the API. While it waits, the import is just a paused thread.

## Step by step

### 0. Before any import (setup and startup)

- **You see:** nothing.
- **Underneath:** at startup beets-ui loads its fixed Beets config. Paths come
  from the mounted folders (config, music, inbox), not from the YAML file. It
  loads the allowed plugins. Plugins are loaded once, for the whole process, so
  changing them means restarting. It upgrades the library database if needed,
  taking a backup first (#22). It also blocks reading from the terminal,
  so a plugin that tries to ask a question fails loudly instead of hanging
  the server.

### 1. Pick a folder and start

- **You see:** the inbox's folders. You choose one and click Import.
- **Underneath:** the API refuses if another import is already running.
  Otherwise it creates the import session for that folder and starts its
  thread. The page switches to the running import.

### 2. Read the files

- **You see:** progress, such as "Reading 12 files…".
- **Underneath:** Beets walks the folder and turns each folder of audio files
  into one album task, reading the tags of every file. Plugins get their first
  look at each task here: `fromfilename` fills in missing track numbers and
  titles from file names, and `chroma` fingerprints the audio. Its
  fingerprints stay in memory for the later steps, which works because
  everything runs in one process.

### 3. Find candidates

- **You see:** "Looking up…".
- **Underneath:** Beets' autotagger asks the metadata sources for releases that
  match the album. Here that is MusicBrainz, plus `chroma` suggesting releases
  from the fingerprints. It scores each candidate as a "distance": lower is
  better, with a list of penalties explaining why. It also matches each file
  to a track on the release. The result is a list of candidate matches. Each
  one is a release plus a mapping from file to track, with any unmatched
  files and missing tracks listed separately.

### 4. Choose the match ⏸

- **You see:** the candidates, best first, with their scores. For the selected
  one:
  - which file goes to which track
  - missing and extra tracks
  - every tag that would change, from → to

  You can:
  - **apply** it, **skip** the album, or **use as-is** (keep the files' own
    tags)
  - **search** by artist and album, or **enter a release ID**
  - **rescan** the folder
  - **abort** the import
  - **edit tags** on any file: the files' current tags or a candidate's
    result

- **Underneath:** Beets calls `choose_match`, and the thread waits for your
  answer. The candidates and the tag diff are turned into beets-ui's own typed
  models (no Beets objects reach the API).
  - The diff is calculated by applying the candidate to in-memory copies of
    the files' data. Nothing is written yet.
  - Search and enter ID call the autotagger again with your terms, then update
    the candidate list.
  - **Editing tags** applies the candidate, changes the fields you edited and
    answers with Beets' `RETAG` choice: "import these tags exactly as they are
    now". This is how Beets' own `edit` plugin works.
  - **Later:** reordering files by hand, so a file can go to a different
    track. beets-ui would build the file-to-track mapping from your order,
    rescore it with Beets' own scoring function so the colours update, and
    return it as the match.

### 5. Resolve duplicates ⏸ (only if needed)

- **You see:** "This album may already be in your library", with the existing
  album. Choose **skip**, **keep both**, **remove old** or **merge**.
- **Underneath:** Beets searches the library for the same album and calls
  `resolve_duplicate`. The thread waits as in step 4.

### 6. Run the plugins

- **You see:** live progress, one line per step, for example "Fetching art… ✓
  (iTunes, 1200×1200)", "Lyrics… ✓ synced, LRCLib", "Lyrics for track 4: not
  found", "BPM… ✓", "Title-casing genres… ✓".
- **Underneath:** Beets applies the chosen metadata to the tracks and adds the
  album to the library database. Then it runs each plugin's import step in
  turn:
  - `fetchart` finds cover art and downloads it to a temporary file
  - `lyrics` looks up lyrics
  - `autobpm` analyses the audio for BPM
  - `titlecase` fixes the genres' capitalisation

  During an import these steps only update the database. They don't write to
  any file, so the inbox originals stay untouched.

  To show each plugin step separately, beets-ui builds the list of steps
  itself rather than letting Beets do it, so it can report before and after
  each one. That is a small copy of Beets code (beets-flask does the same).
  Plugin messages are captured and shown against the album.

### 7. Copy and write the files

- **You see:** "Copying and writing tags…".
- **Underneath:** Beets copies each file into the music folder, at the path its
  path formats give (the default is artist/album/track title), then writes
  all the tags into the copy. Plugins act on the copied files here:
  - `zero` blanks the tags you never want, whenever tags are written
  - `scrub` removes tags Beets doesn't manage
  - `fetchart` saves `cover.jpg` in the album folder
  - `embedart` embeds a resized copy of the art in each file

  Again, only the copies are changed.

### 8. Review ⏸

- **You see:** each file's tags, the inbox original next to the library copy,
  with the changes marked: lyrics (text expandable), art, BPM, genres, and
  tags blanked or removed. Choose:
  - **Keep:** move on to the next album
  - **Edit:** change tags on the library copy, then keep
  - **Undo:** remove the album from the library and delete its folder in the
    music area. The originals are still in the inbox for another try.
- **Underneath:** when the album is saved, Beets notifies the plugins
  (`album_imported`) on the import's own thread. beets-ui listens for that and
  waits there, so the import doesn't continue until you answer. The diff
  reads the tags straight from both files on disk, so it shows every change,
  including those made only in the files (`scrub`, `embedart`).
  - Editing writes to the library copy, as `beet modify` would. Because tags
    are written again, `zero` and `scrub` run again, which keeps the result
    consistent.
  - **Undo** works like `beet remove -d` for this album.
  - Because the pipeline runs ahead, Beets may already be ready to ask about
    the next album. beets-ui holds that question back until you've finished
    reviewing.

### 9. Next album

- Back to step 4 for the next album. Its candidates are usually ready already.

### 10. Done

- **You see:** a summary of albums kept, skipped and undone, with links to them
  in the library.
- **Underneath:** the session ends and the thread exits. Beets' import log
  (skipped albums, as-is imports) is shown with the summary. The inbox is
  unchanged; clearing it is up to you.

## What happens when…

| Situation                                        | Result                                                                                                                                     |
| ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| You close the browser tab                        | The import keeps waiting at its current step. Reopen the page to carry on, or cancel it.                                                   |
| beets-ui restarts                                | Same as killing `beet import`. Albums already kept stay in the library. The album in progress is lost, and you start again from the inbox. |
| A plugin fails, e.g. the lyrics site is down     | The album still imports. The failure is shown in steps 6 and 8.                                                                            |
| A plugin tries to ask a question in the terminal | It fails with a clear error instead of hanging the server.                                                                                 |
| You start a second import                        | Refused until the first one ends.                                                                                                          |

## Considered and set aside

- **A separate staging library**, promoted into the real one when you
  confirm. Beets has no way to move an album between libraries, duplicate
  detection would check the wrong library, and we'd need a lot of our own
  code around Beets' internals. Review after saving, with undo, gives nearly
  the same experience.
- **Stopping after every plugin.** It would mean four or five stops per album,
  and `zero`, `scrub` and `embedart` all act during one step (copy and write),
  so they can't be separated. We show live progress and stop once, at the
  review.
- **beets-flask's design**, which looks albums up first, stores the candidates
  in its own database and imports them later. It survives restarts and lets
  you work on albums in any order. But it breaks `chroma`, and it needs its
  own database plus a partial rebuild of Beets' import session.
- **Picard-style workspace**: any album in any order, dragging files between
  albums. Not needed. Reordering files _within_ an album is planned for later.
- **Watched inbox and automatic import**, **settings page**, **automatic album
  grouping**.

## Later

Reordering files within an album (step 4) and singletons are planned for later.
The file history idea would turn the review in step 8 into a comparison of the
last two snapshots. Both are in [ROADMAP.md](../../ROADMAP.md#later).

## Open questions and things the spike must prove

1. The pause mechanism: a Beets import thread waiting in `choose_match` and in
   the "album saved" notification, answered over HTTP, with Beets' types
   converted to strict models under beets-ui's type checking.
2. Holding the next album's question until the current review is finished.
3. SQLite: the import thread writing while the API reads.
4. `chroma` working inside the web server.
5. `autobpm` needs `librosa`, which needs `numba`. These may have no build for
   Python 3.15 yet. If so, drop `autobpm` for now.
6. Where the fixed Beets config lives: committed in the repo and built into the
   image, or the Beets config file that
   [data-locations.md](../../engineering/data-locations.md) reserves in the
   config folder, where the operator could edit it. The owner wants no
   settings page for now, but has not decided between these two.
7. Synced lyrics: during an import, `lyrics` saves the LRC text to the database
   but doesn't write the separate synced-lyrics tag (SYLT). Only its own
   command does that. Check what ends up in the files compared with what
   `beet import` produces today.
