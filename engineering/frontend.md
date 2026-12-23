# Frontend

How the frontend is built: the design tokens, the kit that pages are built
from, the rules that keep pages to the kit, long lists, routing, and the
screenshot tests. Loading data from the API is in
[server-state.md](server-state.md).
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
  pages/             one file per route
  queries/           one composable per API endpoint, and the error messages
  api/               the generated API client (see server-state.md)
  format.ts          how values such as a track's length are written
  testing.ts         helpers for component tests: data, and a router for links
  typed-router.d.ts  generated route types (see Routing)
```

`App.vue` puts the kit's `SiteHeader` above every page, with a `Link` to
each page you navigate between (the library and the inbox) and the server's
version (`components/ServerVersion.vue`). The links are a `nav` named
"Pages"; the one to the page shown is in bold, with `aria-current="page"`.
A page is added to the links when it is one you go to, rather than one an
action leads to. If the version can't be loaded, the header says why and
the page below carries on.

"Outside the kit" means everything except `components/ui/`.

## Tokens

The tokens are the `@theme` block in
[frontend/src/theme.css](../frontend/src/theme.css). It starts with
`--*: initial;`, which removes every Tailwind default, so only the classes the
tokens generate exist: `p-md` and `bg-accent` exist, `p-4` and `bg-red-500`
don't. The groups:

- **Colours, named by role:** surface, surface-raised, text, text-muted,
  border, accent, danger, warning and success. A component asks for
  `danger`, never for a hue, so a dark theme later is a second set of values
  for the same names.
- **Spacing:** `xs` to `xl`, for gaps, padding, margins and small sizes.
- **Type:** sizes `sm`, `md` and `lg`; weights `regular` and `bold`; one font
  stack of system fonts, with no web font. The stack leaves out `system-ui`,
  which on Linux can resolve to a CJK font that has no bold.
- **Page width:** `page`, the widest a page's content grows.
- **Radii** `sm` and `md`, and one **shadow**, `raised`.
- **One breakpoint,** `wide` (48rem). Styles are for the narrow screen;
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

| Component     | Does                                                                         |
| ------------- | ---------------------------------------------------------------------------- |
| `Page`        | One per route: the `<main>`, the title as the `h1`, and the content width    |
| `Stack`       | Children in a column, with a `gap`                                           |
| `Cluster`     | Children in a row that wraps onto more lines, with a `gap`                   |
| `Heading`     | `h1` to `h3`; the size follows from the `level`                              |
| `Text`        | A paragraph with a `size`, `weight` and `tone`; `status` for loading text    |
| `Alert`       | A message with a `tone`; `danger` has role `alert`, the others role `status` |
| `Button`      | A button that acts on the page, never submits; `disabled` while it can't     |
| `SiteHeader`  | The bar above every page: the app's name, its `links`, and a slot beside it  |
| `Link`        | A link to a page of the app; the one to the page shown is marked current     |
| `Disclosure`  | Content hidden under a `summary` until opened (`<details>`)                  |
| `Tree`        | Items in a tree, one of which can be chosen (see Trees)                      |
| `Table`       | Rows of text in columns, for any number of rows (see Long lists)             |
| `TokenSample` | Shows one token, for the kit page only                                       |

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

### Rules

The lint rules that keep pages to the kit and the kit to the tokens, what
each one prevents, and their limits are in [kit-rules.md](kit-rules.md).

### The kit page

`/kit` shows every kit component in every variant and every token. It is built
into production at a route nothing links to: the end-to-end tests run against
the production image, and leaving it out would need a second build just for
them. It costs a few kilobytes.

[frontend/src/pages/kit.test.ts](../frontend/src/pages/kit.test.ts) fails if a
component in `components/ui/` isn't on the page.

## Server state

Pages load data from the API through one composable per endpoint in
`src/queries/`, and show its errors through one module. How, and the rule
that keeps API calls there: [server-state.md](server-state.md).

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

## Trees

The kit's `Tree` is Reka UI's tree (`TreeRoot`, `TreeItem`), the WAI-ARIA
tree pattern: `role="tree"` with a name, and `treeitem`s that carry their
level, whether they are open and whether they are chosen. Up and Down move,
Right and Left open and close, Enter or Space chooses, and a click chooses
and opens or closes. Reka UI is a runtime dependency for this, and only the
kit imports it: writing a tree, or the dialogs, listboxes and toasts still
to come, by hand would mean writing their keyboard and screen-reader bugs by
hand (constitution §8), and it is headless, so the tokens decide how it
looks.

- **Choosing is the kit's.** The page passes `choosable`, and the tree
  cancels Reka UI's own selection and sets `v-model:chosen` itself, so an
  item that can't be chosen never is. Such an item still takes focus and
  opens, so the items below it can be reached; Reka UI's `disabled` would
  stop both.
- **Every item starts open.** Indentation is one `w-md` step per level, so
  it needs no class per depth.
- **Not virtual.** Every item is in the DOM. An inbox of a few thousand
  folders is fine; Reka UI's `TreeVirtualizer` is the way on if a tree
  grows past that.
- The page decides what an item shows, through the default slot, which gets
  the item and whether it is chosen and choosable.

## Routing

Vue Router with typed, file-based routes: each file in `src/pages/` is a route
(`index.vue` is `/`, `kit.vue` is `/kit`, `[...path].vue` is every other
path). The kit's `Link` takes a route from the generated types without
parameters (`/`, `/inbox`, `/kit`), so a link to a page that doesn't exist
fails the type check. Vue Router's own `RouterLink` accepts any string as a
path, which is why pages can't use it. Component tests that render a link
mount with `routerAt` from `testing.ts`.

The router's Vite plugin writes the route types to `src/typed-router.d.ts`
whenever Vite runs (`just dev`, or `pnpm --dir frontend exec vite build`), but
not under Vitest. The file is committed, because `vue-tsc` needs it and
doesn't run Vite.
[frontend/src/typed-router.test.ts](../frontend/src/typed-router.test.ts)
regenerates it and fails if the committed copy is stale. It is generated code
with its own suppression comments, so it is excluded from ESLint and Prettier
by exact path ([lint-rules.md](lint-rules.md#generated-code)).

In production the backend serves `index.html` when a page is loaded or
reloaded (a `GET` that accepts `text/html`) at a path outside `/api` that isn't
a file, so that loading `/kit` works. Any other missing file is a 404: after a
redeploy, a tab still running the old build asks for scripts that no longer
exist, and a 404 makes that failure obvious, where HTML in their place would
fail as a wrong MIME type. An unknown `/api` path is always a JSON 404
(`FrontendFiles` in `backend/src/beets_ui/api/frontend.py`).

## Screen widths

Every screen works from a phone held upright to a desktop. Playwright runs
every browser test at two widths, as two projects in
`e2e/playwright.config.ts`: `narrow` (360 pixels) and `wide` (1280 pixels).

Tests that use only the API go in `e2e/tests/api/` and run once, in the `api`
project. Width means nothing to them, and some change the server's state (an
import), which a second run against the same server would conflict with.

Every project shares one server, `e2e-app`, which runs one import at a time,
and album numbers count across all its imports. A test that imports there
waits until the server stops refusing, reads its album's number from its
own question, and, if it is a browser test, stops its import once the album
waits, so the library stays as seeded and each width imports an album of
its own. The helpers and timeouts are in `e2e/tests/shared-imports.ts`.

## Screenshots

`e2e/tests/kit.spec.ts` compares a full-page screenshot of `/kit` at both
widths with the baselines in `e2e/tests/kit.spec.ts-snapshots/`. Any visual
change to the kit or the tokens fails it until new baselines are committed.

To accept a change:

1. Run `just update-screenshots`. It builds the same images as
   `just test-e2e`, rewrites the baselines that no longer match inside the
   same Linux container, and copies them into `e2e/tests/`.
2. Look at the changed images, and commit them with the change.
3. The PR shows the images, so review sees the visual change.

Baselines are taken only in that container. Fonts and rendering differ between
systems, so a baseline taken anywhere else would fail there.
