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

### Library lifecycle

Give every development and end-to-end instance its own seeded library, and
bring a library up to date with the pinned Beets version at startup, taking a
backup first. The config, music and inbox folders these build on are in
[data-locations.md](engineering/data-locations.md).

- #20: a seeded library for each instance
- #22: migrate the library on startup, after a backup

## Next

### Import

The core of beets-ui: importing new music from the inbox, with tagging. It
follows `beet import`. You choose albums from the inbox on purpose, and they
come one at a time in Beets' order. For each album you first choose which
release it is, then add it to the library, and then review every tag, fix
anything, and keep or remove it. The flow, what happens underneath and the
decisions are in [docs/design/import.md](docs/design/import.md).

Roughly 20 stories, in this order:

1. **Foundations (2):**
   - a fixed Beets config owned by beets-ui, with paths from the mounted
     folders
   - generated audio files for tests, and a fake metadata source
2. **Core import (6):**
   - import one album with its own tags: the write path, one import at a time
   - autotagging with decisions (add to library, skip or cancel, own tags,
     stop). This first story also proves the pause mechanism, so it is the
     spike.
   - match detail: what the release sets, the file-to-track mapping and the
     score explanation
   - search or release ID, and rescan
   - duplicates, decided before adding if the spike shows it can be done
   - editing the files' own tags before adding them
3. **Choosing albums (2):**
   - the inbox as albums, using Beets' own grouping
   - importing several albums in one import, including dropping albums you
     didn't choose
4. **Review and progress (5):**
   - review after saving, with keep and remove
   - editing any tag in the review, and looking up lyrics and art again
   - holding the next album until the review is finished
   - live progress while saving, and the position in a several-album import
   - the end of an import, with importing again
5. **Plugins (5):**
   - running plugins safely, plus `fromfilename`, `zero`, `scrub` and
     `titlecase`
   - `fetchart` and `embedart`
   - `lyrics`
   - `chroma`
   - `autobpm`, if it can be installed on Python 3.15

Open questions are listed in the design note. The pause mechanism is the main
technical risk.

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
  already kept stay in the library and an album not yet added is lost. A
  restart while an album is saving leaves it half-imported; finding and
  cleaning that up is an open question in the design note.
- **A Picard-style workspace**: working on albums in any order, dragging
  files between albums, grouping albums automatically.
- **Move, link or hardlink imports.** Copy only, so the inbox originals stay
  untouched for review and undo.
- **A settings page.** Beets settings come from a fixed config file.
- **Using `beet` and beets-ui on the same library at once.** beets-ui replaces
  `beet`.
