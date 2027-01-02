# Frontend

How the frontend is built: the design tokens, the kit that pages are built
from, long lists, trees, routing, and the screenshot tests. The lint rules
that keep pages to the kit are in [kit-rules.md](kit-rules.md), and loading
data from the API is in [server-state.md](server-state.md).
Read this before adding or changing a page, a kit component or a token. The
stack is in [architecture.md](architecture.md#technology-stack); parts still to
come are in [docs/design/frontend.md](../docs/design/frontend.md).

## Why a closed vocabulary

The frontend is written mostly by agents, one story at a time. Left to choose,
each picks its own spacing, colours and markup, and screens drift apart. So
there is a fixed set of tokens and a fixed set of components, the **kit**, and
the lint rules reject anything outside them (constitution §1, §4).

## Layout of the code

```
frontend/src/
  theme.css          the tokens: the only place a value is defined
  components/ui/     the kit, including the layout primitives
  components/        parts of the app built from the kit, such as the version
                     and the import page's question and results
  pages/             one file per route
  queries/           one composable per API endpoint, and the error messages
  api/               the generated API client (see server-state.md)
  format.ts          how values such as a track's length are written
  testing.ts         helpers for component tests: data, and a router for links
  typed-router.d.ts  generated route types (see Routing)
```

`App.vue` puts the kit's `SiteHeader` above every page, with a link to each
page you navigate between. A page is added to those links when it is one you
go to, rather than one an action leads to.

"Outside the kit" means everything except `components/ui/`.

## Tokens

The tokens are the `@theme` block in
[frontend/src/theme.css](../frontend/src/theme.css), whose comments say what
each group is for. It removes every Tailwind default, so only the classes the
tokens generate exist: `p-md` and `bg-accent` exist, `p-4` and `bg-red-500`
don't. Colours are named by role, never by hue, so a component asks for
`danger`, and a dark theme later is a second set of values for the same
names. There is one breakpoint: styles are for the narrow screen, and
`wide:` adds to them.

Tailwind scans only `components/ui/` for classes (`@source` in `theme.css`),
because only the kit may use them. A class string anywhere else is never
generated, even if a rule were missed.

Add a token only when a screen can't be built without it. The change is a line
in `theme.css` that review sees, and the kit page and its screenshots change
with it. The token lists that props accept are in
[components/ui/tokens.ts](../frontend/src/components/ui/tokens.ts).

## The kit

The kit in `components/ui/` is the only code that may use classes or the raw
elements it wraps. Pages are built only from kit components. The kit isn't a
protected path: a story may add a component. The rules that stop code outside
the kit going around it are protected, because they are in `eslint.config.ts`.

Each component says what it is for in its opening comment, and the kit page
shows it in every variant.

How a kit component is written. Lint enforces the first three; review checks
the rest.

- **Every prop is a TypeScript type** (`vue/define-props-declaration`), and
  a prop that picks a style is a union of names, such as `gap?: Space`, so a
  value outside the set fails the type check.
- **Classes come from literals or `…Classes` variables.** A `…Classes`
  variable is a string, an object such as a variant map (written with
  `satisfies Record<Variant, string>`), or an arrow function returning them.
  Lint checks the string literals in templates and in these variables, and
  rejects a `…Classes` variable of any other kind (such as `computed(…)`,
  whose function it can't see into) and a `:class` value that names anything
  else. What it can't check is listed under the rules' limits (see
  [kit-rules.md](kit-rules.md#limits)).
- **Slots are declared** with `defineSlots` (`vue/require-explicit-slots`),
  so a caller's use of them is type-checked.
- **Narrow screen first.** Only the kit responds to screen size, because
  pages can't use classes. `Cluster` wraps and `Page` sets the width and
  padding, so a page built from the kit works at every width without doing
  anything itself.
- **Add only what a page uses.** A new component, prop or variant comes with
  the first screen that needs it.

When a kit component starts wrapping a raw element, the same PR bans that
element outside the kit in `eslint.config.ts`.

### The kit page

`/kit` shows every kit component in every variant and every token. It is built
into production at a route nothing links to: the end-to-end tests run against
the production image, and leaving it out would need a second build just for
them. It costs a few kilobytes.

[frontend/src/pages/kit.test.ts](../frontend/src/pages/kit.test.ts) fails if a
component in `components/ui/` isn't on the page.

## Long lists

The library has thousands of tracks, and `GET /api/tracks` returns them all
at once. The kit's `Table` is a virtual list (`@tanstack/vue-virtual`): only
the rows near the visible ones are in the DOM, a few dozen at a time, however
long the list.

- **The page scrolls,** not a box inside it (`useWindowVirtualizer`). The
  table measures how far it is from the top of the page, and again whenever
  the page above it changes height.
- **Rows are measured once drawn,** so a row that wraps onto more lines, or a
  narrow screen's taller block, takes the height it needs.
- **It is built from ARIA roles,** not `<table>`, because a virtual list
  places rows absolutely. `role="table"` has the full row count
  (`aria-rowcount`), and each row its place in it (`aria-rowindex`), so
  assistive technology knows where it is. The column headers are
  `columnheader`s, and stay in the accessibility tree on a narrow screen,
  where they are hidden from view.
- **On a narrow screen each row is a block,** one cell per line, each
  labelled with its column. The labels are hidden from assistive technology,
  which has the headers.
- **A missing value** (`null`) is shown the same way in every cell: a muted
  dash, read as "none".
- A test renders 20,000 rows in jsdom, which has no layout. It gives each
  element a height and sets the window's scroll position itself. The
  end-to-end tests check the real layout at both widths.
- **A short table** (`short`), of a few dozen rows at most, draws every row
  in the page's flow instead, with the same columns and narrow-screen
  blocks. Several virtual tables on one page would each place rows by the
  window's scroll, so the import page's match detail, with a table for each
  part, uses short ones.
- **A change** is a cell value of its own, `{ before, after }`, which the
  table shows as before → after, each side like any other value (a missing
  one is the dash), the after value bold, followed by the word "changed",
  so colour is never the only sign. The import page shows what an option
  would change with it.
- **Cells to type into.** A short table's column can be `edit` in place of
  `value`: each cell is a text input, named by its column and row (such as
  "Title of 01 Intro.flac") so it can be told apart without its header, and
  disabled with the table's `disabled`. The table holds no text of its own:
  the page gives each cell's text and takes what is typed, as `v-model`
  would. Only short tables have them, because a virtual table drops the
  rows scrolled away, focus and all. The import page edits the files' own
  tags of each track with it, beside `TextField`s for the album's.

## Trees

The kit's `Tree` is Reka UI's tree (`TreeRoot`, `TreeItem`), the WAI-ARIA
tree pattern: `role="tree"` with a name, and `treeitem`s that carry their
level, whether they are open and whether they are ticked (`aria-checked`).
Up and Down move, Right and Left open and close, Enter or Space ticks, and a
click ticks; a click on an item's arrow opens or closes it. Reka UI is a runtime dependency for this, and only the
kit imports it: writing a tree or a dialog, or the listboxes and toasts
still to come, by hand would mean writing their keyboard and screen-reader bugs by
hand (constitution §8), and it is headless, so the tokens decide how it
looks.

- **Ticking is the kit's.** The page passes `tickable`, and the tree cancels
  Reka UI's own selection and sets `v-model:ticked` itself: the keys of the
  ticked items that can be ticked themselves. Ticking an item ticks every
  such item at or below it, or unticks them if all were, and an item with
  only some ticked is partly ticked (`mixed`). Reka UI's `propagateSelect`
  and `bubbleSelect` would count items that can't be ticked, such as a folder
  of scans. An item with nothing to tick still takes focus and opens, so the
  items below it can be reached; Reka UI's `disabled` would stop both.
- **Every item starts open.** Indentation is one `w-md` step per level, so
  it needs no class per depth.
- **Not virtual.** Every item is in the DOM. An inbox of a few thousand
  folders is fine; Reka UI's `TreeVirtualizer` is the way on if a tree
  grows past that.
- The page decides what an item shows, through the default slot, which gets
  the item and whether there is anything to tick at or below it.

## Choices

The kit's `ChoiceList` is Reka UI's radio group (`RadioGroupRoot`,
`RadioGroupItem`), the WAI-ARIA radio group pattern: `role="radiogroup"`
with a name, and `radio`s that carry whether they are chosen. Tab reaches the
chosen option, the arrow keys move and choose, and a click chooses. Each
option is a card whose content the page gives through the default slot, and
`v-model:chosen` holds the chosen option's key. Choosing does nothing else:
a separate button acts on the choice, so looking through the options is
safe. The import page uses it for the waiting album's releases and its
files' own tags, with what the chosen option would store below them, and
Add to library in an `ActionBar` below that.

## Routing

Vue Router with typed, file-based routes: each file in `src/pages/` is a route
(`[...path].vue` is every path no other file matches). The kit's `Link`
takes a route from the generated types without parameters, so a link to a
page that doesn't exist fails the type check. Vue Router's own `RouterLink` accepts any string as a
path, which is why pages can't use it. Component tests that render a link
mount with `routerAt` from `testing.ts`.

The router's Vite plugin writes the route types to `src/typed-router.d.ts`
whenever Vite runs (`just dev`, or `pnpm --dir frontend exec vite build`), but
not under Vitest. The file is committed, because `vue-tsc` needs it and
doesn't run Vite.
[frontend/src/typed-router.test.ts](../frontend/src/typed-router.test.ts)
regenerates it and fails if the committed copy is stale. How the linters
treat it: [lint-rules.md](lint-rules.md#generated-code).

In production the backend serves `index.html` when a page is loaded or
reloaded (a `GET` that accepts `text/html`) at a path outside `/api` that isn't
a file, so that loading `/kit` works. Any other missing file is a 404: after a
redeploy, a tab still running the old build asks for scripts that no longer
exist, and a 404 makes that failure obvious, where HTML in their place would
fail as a wrong MIME type. An unknown `/api` path is always a JSON 404
(`FrontendFiles` in `backend/src/beets_ui/api/frontend.py`).

## Screen widths

Every screen works from a phone held upright to a desktop, so Playwright runs
every browser test at a phone's width and a desktop's, and tests that use
only the API once ([e2e/playwright.config.ts](../e2e/playwright.config.ts)).

Every project shares one server, `e2e-app`, which runs one import at a time,
and album numbers count across all its imports. Each test that imports
there imports an album of the demo inbox no other test imports, and holds a
lock from starting its import until it has seen it end, because
`GET /api/import` reports only the latest import. A browser test reads its
album from the page; an API test reads its album's number from its own
question. Imports add albums to the library, so tests
that read it look for the seeded tracks among others. The helpers and
timeouts are in `e2e/tests/shared-imports.ts`.

## Screenshots

`e2e/tests/kit.spec.ts` compares a full-page screenshot of `/kit` at both
widths, and one with its confirm dialog open, which a full page can't show,
with the baselines in `e2e/tests/kit.spec.ts-snapshots/`. Any visual
change to the kit or the tokens fails it until new baselines are committed.

To accept a change:

1. Run `just update-screenshots`. It builds the same images as
   `just test-e2e`, rewrites the baselines that no longer match inside the
   same Linux container, and copies them into `e2e/tests/`.
2. Look at the changed images, and commit them with the change.
3. The PR shows the images, so review sees the visual change.

Baselines are taken only in that container. Fonts and rendering differ between
systems, so a baseline taken anywhere else would fail there.
