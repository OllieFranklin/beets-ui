# Roadmap

Where beets-ui is going: the current plan, grouped into themes. Like the
engineering documents, it describes the plan as it is now, and git history
holds how it changed.

## How this works

- **This file holds the direction.** Themes are listed under Now, Next and
  Later. Each has a goal, its key decisions (or a link to a design note in
  [docs/design/](docs/design/)), a rough size and its open questions.
- **GitHub issues hold the work.** Only stories that are ready to implement
  become issues, about three to five at a time, written to the standard of
  #18–#22 and endorsed by the owner. When the ready ones run low, the next
  stories are written from this file. Bugs and small chores go straight into
  issues.
- **Ideas go under [Ideas](#ideas)**, one line each, not as placeholder
  issues.
- **A planning decision changes this file in a PR**, together with any design
  note it affects. When a theme is finished, it is removed from here, and how
  the feature works is described in [engineering/](engineering/README.md).

Sizes are rough counts of stories (one story is one PR). They will change as
each story teaches us more.

## Now

### Frontend foundation

The building blocks every screen uses: a closed set of design tokens, a kit
of components that pages are built from, and lint rules that reject anything
outside them, so that screens written by different agents stay consistent.
The kit, its tokens and lint rules, routing and the kit page's screenshot
tests (#38) are done and described in
[engineering/frontend.md](engineering/frontend.md). The rest of the stack and
of the kit is in [docs/design/frontend.md](docs/design/frontend.md).

One story left, independent of the import stories:

- #39: the library screen: the tracks from `GET /api/tracks`, with TanStack
  Query

### Import

The core of beets-ui: importing new music from the inbox, with tagging. It
follows `beet import`. You choose albums from the inbox on purpose, and they
come one at a time in Beets' order. For each album you first choose which
release it is, then add it to the library, and then review every tag, fix
anything, and keep or remove it. The flow, what happens underneath and the
decisions are in [docs/design/import.md](docs/design/import.md).

Roughly 20 stories, in this order. The first three were API only. From here
on, each story is a vertical slice, its API and its screen together, so it can
be tried in the browser. Stories that bring the screens up to what the API
already does come first. Every screen builds on the
[frontend foundation](#frontend-foundation), so these wait for #39.

1. **Core import (3, done):**
   - #30 (done): import a folder with its own tags, through the API. The
     write path, one import at a time. It also brought the fixed Beets config
     and generated audio files for tests.
   - #31 (done): clean up an album left half-imported, at startup after a
     restart, or at once when an import fails. It also made the import run
     one album at a time through Beets' pipeline.
   - #32 (done): autotagging with decisions (add to library, skip, own tags,
     stop), with a fake metadata source for tests. It proved the pause
     mechanism.
2. **The first screens (2),** one after the other:
   - #48: the inbox as albums, using Beets' own grouping, at `/inbox`, and
     importing a folder from it. Comes after #39.
   - #49: the import page at `/import`: follow an import and answer each
     album with what the API already offers. Frontend only. Comes after #48,
     so an import can be started from the browser.
3. **Choosing the release (4).** The first three each add to the import page,
   so they come after #49, and can run alongside each other:
   - #50: match detail: what the release sets, the file-to-track mapping and
     the score explanation.
   - #51: search by artist and album, or by MusicBrainz link or ID, and
     rescan.
   - #52: duplicates, decided before adding: replace or keep both.
   - editing the files' own tags before adding them
4. **Running it on a real library (2).** Neither blocks the stories above,
   which test against built and seeded libraries, but both block importing
   into the owner's own folders:
   - #40 (done): running as the operator's user, chosen with `PUID` and
     `PGID`, so the app can write to host folders it doesn't own.
   - #41: creating a library on a new install, from the library screen. When
     there is no library, the screen offers to create one. It is refused if
     the music folder already holds music, so a mistyped config mount still
     can't look like an empty library ("Nothing is created" in
     [data-locations.md](engineering/data-locations.md)). It comes after #39,
     which builds the library screen.
5. **Choosing several albums (1):**
   - importing several albums in one import, chosen one by one in the inbox,
     including dropping albums you didn't choose
6. **Review and progress (5):**
   - review after saving, with keep and remove
   - editing any tag in the review, and looking up lyrics and art again
   - holding the next album until the review is finished
   - live progress while saving, and the position in a several-album import
   - the end of an import, with importing again
7. **Plugins (5):**
   - running plugins safely, plus `fromfilename`, `zero`, `scrub` and
     `titlecase`
   - `fetchart` and `embedart`
   - `lyrics`
   - `chroma`
   - `autobpm`, if it can be installed on Python 3.15

Open questions are listed in the design note. The pause mechanism works (#32);
running lookups ahead while you decide is still open (question 1).

## Next

Nothing yet. Both themes above are under way, and the stories of each
are written from here as the ready ones run low.

## Later

### Import refinements

- Reordering files within an album by hand, rescored as you go.
- Singletons (importing loose tracks), low priority.

### File history

A git-like history of each file's tags. After every write, and whenever an
external change is noticed (from the file's modification time), store a
snapshot of the tags actually in the file. History is then the differences
between snapshots, labelled with the operation that caused each one.
Embedded art is stored as a fingerprint, and long values such as lyrics are
stored once and shared between snapshots. The import review would become "the
last two snapshots", and restoring old tags would follow.

Built inside beets-ui first, written as a Beets plugin with its own storage so
it can be split out later. Check whether a Beets plugin like this already
exists before starting. Roughly 5–6 stories.

## Ideas

Not committed and not sized.

- Editing the tags of tracks already in the library.
- Switching from `beet`: pointing beets-ui at an existing library and its
  config.
- Releasing the image: workflow, registry, versioning and multi-arch builds
  (deferred in [production-image.md](engineering/production-image.md)).

## Not doing

Ruled out on purpose. Each could be revisited, but only as a new decision
here.

- **Automatic imports from a watched inbox.** Importing is something you do on
  purpose.
- **A separate staging library.** Review after saving, with undo, gives nearly
  the same result with far less code around Beets' internals.
- **Surviving a restart in the middle of an import.** As with `beet`, albums
  already kept stay in the library and an album not yet added is lost. An
  album left half-imported by a restart while it was saving is removed at
  the next startup (#31), as is one a failed import leaves, at once, and you
  import it again.
- **A Picard-style workspace**: working on albums in any order, dragging
  files between albums, grouping albums automatically.
- **Move, link or hardlink imports.** Copy only, so the inbox originals stay
  untouched for review and undo.
- **A settings page.** Beets settings come from a fixed config file.
- **Using `beet` and beets-ui on the same library at once.** beets-ui replaces
  `beet`.
