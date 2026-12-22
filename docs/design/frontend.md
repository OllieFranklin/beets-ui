# Frontend: proposed design

Status: **proposal**, not built yet. It sets out how the frontend is built:
which libraries it uses, how pages are put together, and the rules that keep
every screen consistent. The stories that build it are in
[ROADMAP.md](../../ROADMAP.md#frontend-foundation). As each part is built,
how it works moves into [engineering/](../../engineering/README.md), and this
note keeps only what is still to come.

Today the frontend is one component that shows the server's health. The
screens it will need are described in [import.md](import.md).

## The problem

The frontend will be written mostly by agents, one story at a time. Left to
choose, each one picks its own spacing, colours, markup and way of loading
data. The result drifts: three kinds of button, five grey tones, and state
bugs where one screen refetches and another doesn't.

So the frontend gives agents a small, fixed set of choices, and the checks
reject anything outside it (constitution §1 and §4). The checks enforce the
set; they don't just describe it.

## What we decided

- **A closed vocabulary.** There is a fixed set of design tokens (colours,
  spacing, type sizes, radii) and a fixed set of components, the **kit**.
  Pages are built only from the kit. Anything else fails `just check`.
- **The stack is decided now. Each library is installed by the first story
  that needs it,** and that PR still gives the justification
  [dependency-policy.md](../../engineering/dependency-policy.md) requires.
  This note names the requirement; it doesn't skip the policy.
- **The kit is not a protected path.** Agents may add to it in an ordinary
  story. The lint rules that stop code outside the kit going around it are
  protected, because they are in `eslint.config.ts`. If the kit starts to
  grow without control, reconsider.
- **Every screen works on a phone and on a desktop from the start.** This is
  much harder to add later than a dark theme. See
  [Screen sizes](#screen-sizes).
- **Light only for now.** A dark theme can be added later, because every
  colour is a role token (see [Tokens](#tokens)).
- **Icons come from a named set,** not from the whole icon package. See
  [Icons](#icons).

### The stack

| Library                                              | Use                                                                                    | Runtime | Added by          |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------- | ------- | ----------------- |
| Tailwind CSS v4 (`tailwindcss`, `@tailwindcss/vite`) | Styling, with the tokens defined in one CSS file                                       | build   | the kit story     |
| `eslint-plugin-better-tailwindcss`                   | Rejects unknown classes and arbitrary values                                           | dev     | the kit story     |
| Vue Router 5                                         | Routes, with typed file-based routing                                                  | yes     | the kit story     |
| Reka UI                                              | Accessible headless parts (dialog, tree, listbox, checkbox, toast) used inside the kit | yes     | first kit part    |
| TanStack Query (`@tanstack/vue-query`)               | All server state: loading, errors, polling, refetching after a change                  | yes     | the library story |
| Lucide (`@lucide/vue`)                               | Icons, through the named set only                                                      | yes     | first icon        |
| TanStack Virtual (`@tanstack/vue-virtual`)           | Long lists                                                                             | yes     | deferred          |
| TanStack Table (`@tanstack/vue-table`)               | Tables whose columns can be sorted or filtered                                         | yes     | deferred          |
| TanStack Form (`@tanstack/vue-form`)                 | Typed forms with validation                                                            | yes     | deferred          |

Why each one:

- **Tailwind** makes the tokens the only values that can be used. Tokens
  defined in `@theme` become the only classes. The default palette and
  scales are reset, so `bg-red-500` or `p-7` doesn't exist. Without
  Tailwind, the same rule would need a custom check over CSS.
- **Reka UI** gives dialogs with focus traps, a tree, listboxes and toasts
  that work with a keyboard and a screen reader. Writing those by hand means
  writing their accessibility bugs by hand (constitution §8). It is headless,
  so the tokens decide how everything looks.
- **Vue Router 5** is Vue's own router. Since version 5 it includes typed,
  file-based routes: a page's params are typed from its file name, and a link
  to a route that doesn't exist fails the type check.
- **TanStack Query** owns everything that comes from the API. The import is
  mostly "poll `GET /api/import`, post an answer, refetch". Written by hand
  with `ref`s, that is where stale data and races come from.

Deferred, each with what triggers it:

- **Virtual:** when a list can be long enough to be slow, for example the
  library screen if `GET /api/tracks` returns the whole library.
- **Table:** when a table needs sorting or filtering by column. The review's
  from → to tables have a fixed shape and use the kit's plain table.
- **Form:** with the first story that edits tags (editing the files' own
  tags, or the review). `v-model` covers simple fields until then.

### Not used, and why

- **TanStack Router.** It has a Vue adapter, but Vue is a minor platform for
  it. Vue Router 5 gives typed routes as Vue's own router.
- **Pinia, or any store.** Server state lives in TanStack Query, and the rest
  is local to a component or in the URL. A store would be a third place for
  state.
- **`tailwind-merge`, `class-variance-authority` and `clsx`.** `tailwind-merge`
  exists so that a caller can override a component's classes, which is
  exactly what the kit forbids. Variants are typed props instead (see
  [The kit](#the-kit)).
- **shadcn-vue, installed.** Its components are built on Reka UI and
  Tailwind and are useful to read, but they bring the three packages above.
  Use it as reference code only.
- **Storybook or Histoire.** A kit page in the app itself, with Playwright
  screenshots, does the same job without another tool.
- **Component CSS** (`<style>` blocks, `style` attributes). Tokens through
  Tailwind are the only styling.

## How the code is laid out

```
frontend/src/
  theme.css          the tokens: the only place values are defined
  components/ui/     the kit, including the layout primitives
  queries/           one composable per endpoint: the only code that calls the API
  pages/             one file per route
  components/        screen parts, such as the candidate list (same rules as pages)
```

"Outside the kit" below means everything except `components/ui/`.

## Tokens

Tokens are named by role, not by hue, so a component asks for "danger", not
"red".

**A dark theme later** is a second set of values for the same colour tokens,
in `theme.css`. Nothing else changes, because the checks make sure no
component names a colour directly. What would make it expensive is colours
chosen outside the tokens, and those are rejected from the first story. The
kit page's screenshots would then be taken in both themes.

The starting set, to be settled in the kit story:

- **Colours:** surface, raised surface, text, muted text, border, accent,
  danger, warning and success. The import's change markers (changed, added,
  blanked, removed) reuse these.
- **Spacing:** five steps, named rather than numbered (`xs` to `xl`).
- **Type:** three sizes and two weights.
- **Radii:** two. **Shadows:** one.
- **Breakpoints:** two at most, and the default ones are reset, so no other
  breakpoint exists (see [Screen sizes](#screen-sizes)).

Adding a token is a change to `theme.css` that review sees. Each one needs a
screen that can't be built without it.

## The kit

The kit is the only code that may use Tailwind classes, raw form and table
elements, or Reka UI. Everything else is built from it.

### Layout primitives

Pages place things only through these:

| Primitive | Does                                                                  |
| --------- | --------------------------------------------------------------------- |
| `Page`    | One per route: the title, the page's actions and the content width    |
| `Stack`   | Children in a column, with a gap from the spacing tokens              |
| `Cluster` | Children in a row that wraps, with a gap, alignment and justification |
| `Grid`    | Children in columns, from a fixed set of column layouts               |

Every layout prop is a union of token names (`gap: "sm" | "md" | "lg"`), so
a value outside the set fails the type check. A new primitive, such as a
sidebar and main split for choosing a release, is added when a screen needs
it.

### Components

Variants are typed props, mapped to classes in the component:

```ts
const toneClasses = { primary: "…", secondary: "…", danger: "…" } satisfies Record<Tone, string>;
```

The map's name ends in `Classes`. The lint rules check class strings only in
templates and in variables with such a name, so a map named `tones` would
escape them. This is a convention that review checks: lint can't tell a class
string from any other string.

Callers can't pass classes, because `class` is banned outside the kit (see
[Enforcement](#enforcement)). Without that ban, Vue would merge a caller's
`class` into the component's root element.

What the planned screens need, and so roughly what the kit will hold:

| Component             | First needed by                                 |
| --------------------- | ----------------------------------------------- |
| `Heading`, `Text`     | every page                                      |
| `Table`               | the library screen, then the from → to tables   |
| `Alert`               | error messages, then import warnings            |
| `Button`, `Link`      | the first action                                |
| `Spinner`, `Progress` | loading and saving                              |
| `Badge`               | album states (kept, skipped) and change markers |
| `Tree`, `Checkbox`    | the inbox                                       |
| `Listbox`             | the candidate list                              |
| `TextField`           | search and tag editing                          |
| `ConfirmDialog`       | removing an album, stopping an import           |

Each is added by the first story that needs it, not ahead of time.

### The kit page

A route, `/kit`, shows every kit component in every variant, and every token.
A Playwright test takes a screenshot of it, so any visual change to the kit
shows up as a failing screenshot that review has to accept. A test also
checks that every component in `components/ui/` and every icon name appears
on the page.

The kit page is left out of production if its screenshot test can still run,
for example against a development build. End-to-end tests run against the
production image, so if that isn't possible, the page stays in production at
an unlinked route. The kit story decides which; it matters little either way.

### Screen sizes

Every screen works from a phone held upright (about 360 pixels wide) to a
desktop. Styles are written for the narrow screen first, and breakpoints add
to them.

- **Only the kit responds to screen size.** Pages can't use classes, so they
  can't use breakpoint prefixes either. The layout primitives do it for
  them: `Cluster` wraps, `Grid` drops to fewer columns, and `Page` moves its
  actions below its title. A page that is built from the kit works at every
  width without doing anything itself.
- **Tables are the hard part.** The library list and the from → to tables
  have more columns than a phone can show. Each table in the kit decides
  what it does on a narrow screen, such as showing each row as a stacked
  block, and the kit page shows it at both widths. Scrolling sideways is
  allowed only where a table says so.
- **Touch.** Anything that can be clicked has a minimum size that a finger can
  hit, set once in the kit.
- **Checked by screenshots.** The kit page's screenshot test runs at a narrow
  width and a wide one. The end-to-end tests of each screen run at both
  widths, so a screen that breaks on a phone fails a test.

### Icons

Icon packages offer several icons for the same idea: half a dozen crosses and
many arrows. Left to choose, each screen picks a different one.

So the kit has an `Icon` component that takes a `name` from a fixed list, and
one file maps each name to one Lucide icon:

```ts
const icons = { close: X, remove: Trash2, next: ChevronRight } satisfies Record<
  IconName,
  Component
>;
```

- **Names say what the icon means,** not what it looks like: `close` and
  `remove`, not `x` and `trash`. Choosing which cross means "close" happens
  once, in that file.
- **Only that file imports the icon package** (`no-restricted-imports`), so a
  page can't reach past the list.
- **Anyone may add a name.** The file isn't protected, but each new name is a
  visible line in review that has to make sense next to the others, instead
  of an import buried in a page.

## Server state

- Components never call the API. Each endpoint has one composable in
  `queries/`, which owns its query key, its polling and what it refetches
  after a change.
- API error codes become messages in one place, so every screen shows the
  same error the same way.
- State that should survive a reload, such as a filter, goes in the URL
  through the router's typed params, not in a component.

## Enforcement

Every rule is in `eslint.config.ts`, which is protected, so loosening one
needs the owner's review. All but the first two rows use eslint-plugin-vue
or ESLint itself, which are already installed.

| Rule                                                                 | Checked by                                                       | Where                 |
| -------------------------------------------------------------------- | ---------------------------------------------------------------- | --------------------- |
| No class that isn't a token or a Tailwind utility                    | better-tailwindcss `no-unknown-classes`                          | everywhere            |
| No arbitrary values (`p-[13px]`)                                     | better-tailwindcss `no-restricted-classes`                       | everywhere            |
| No `<style>` blocks                                                  | `vue/no-restricted-block`                                        | everywhere            |
| No `style` attribute or binding                                      | `vue/no-restricted-static-attribute`, `vue/no-restricted-v-bind` | everywhere            |
| No `class` attribute or binding                                      | `vue/no-restricted-static-attribute`, `vue/no-restricted-v-bind` | outside the kit       |
| No raw element that a kit component wraps (`button`, `table`, `h1`…) | `vue/no-restricted-html-elements`                                | outside the kit       |
| No import of `reka-ui`                                               | `no-restricted-imports`                                          | outside the kit       |
| No import of the icon package                                        | `no-restricted-imports`                                          | outside the icon list |
| No import of the API client, and no `fetch`                          | `no-restricted-imports`, `no-restricted-globals`                 | outside `queries/`    |

When a kit component starts wrapping an element, the same PR bans that
element outside the kit.

Limits:

- Class strings in `<script>` are checked only in variables whose name ends
  in `Classes` (see [Components](#components)).
- The rules stop going around the kit. They don't stop a bad kit component,
  or two kit components that do the same job. Review and the kit page cover
  that.
- A page can still be badly composed from good parts. The screenshot test
  covers only the kit page, not every screen.

## Stories

1. **The kit.** Tailwind and the tokens, the enforcement rules, Vue Router
   with the existing health screen as a page, `Page`, `Stack`, `Cluster`,
   `Heading`, `Text` and `Alert`, and the kit page with its screenshot test
   at both widths.
   It updates [architecture.md](../../engineering/architecture.md), which says
   there is no router or CSS framework, and adds a frontend document to
   `engineering/`. The tooling it relies on was checked; see
   [Tooling checks](#tooling-checks).
2. **The library screen.** Lists the tracks from `GET /api/tracks`, with
   TanStack Query, the kit's `Table`, and a message for each of its error
   codes. It adds TanStack Virtual if the list is long enough to need it.

Both are independent of the import stories and can run alongside them. Every
later screen, starting with the inbox and match detail, builds on them.

## Tooling checks

Checked on 2026-12-22 in a throwaway project, with the repository's pnpm
supply-chain settings and its versions of Vite, Vue, ESLint,
eslint-plugin-vue and typescript-eslint. The kit story uses these results
and doesn't need to repeat the checks.

- **Tailwind installs without install scripts.** `tailwindcss` 4.3 and
  `@tailwindcss/vite` install under `strictDepBuilds` with an empty
  `allowBuilds`. The native engine (`@tailwindcss/oxide`, `lightningcss`)
  comes as prebuilt packages for each platform, and the lockfile records the
  Linux ones the image needs. Only `@tailwindcss/cli` has an install script
  (through `@parcel/watcher`), and it isn't needed: the Vite plugin does the
  build.
- **The theme can be closed.** `--*: initial;` at the top of `@theme`
  removes every default value: colours, spacing, type sizes, radii, shadows
  and breakpoints. In a build, only the token classes were generated
  (`p-md`, `md:p-sm`, `bg-surface`). `p-4`, `p-7`, `bg-red-500`,
  `rounded-lg` and `lg:` didn't exist. Arbitrary values such as `p-[13px]`
  were still generated, which is why they are banned by lint. Fonts are reset
  too, so the theme has to define them.
- **The lint rules work in `.vue` files against that theme.** In
  `eslint-plugin-better-tailwindcss` 4.12 the rule is called
  `no-unknown-classes`. With the theme as its `entryPoint`, it reported every
  default class and unknown breakpoint, in `class` attributes, in `:class`
  bindings (arrays, objects, conditionals) and in `className` variables.
  `no-restricted-classes` with the pattern `\[` reported every arbitrary
  value. Token classes raised nothing.
- **Variant maps are checked if they are named for it.** With the setting
  `selectors: { extends: [{ kind: "variable", name: "^.*Classes$", match:
[{ type: "strings" }, { type: "objectValues" }] }] }`, the values of any
  variable ending in `Classes` are checked, including maps written with
  `satisfies` or `as const`. The pattern must match the whole name: `Classes$`
  alone matches nothing.
- **Icons.** Lucide's Vue package is now `@lucide/vue`; `lucide-vue-next` is
  deprecated. It has no dependencies. A build that imported three of its
  roughly 4,000 icons contained those three and no others.
