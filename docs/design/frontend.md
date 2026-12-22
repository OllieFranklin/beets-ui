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

### The stack

| Library                                              | Use                                                                                    | Runtime | Added by          |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------- | ------- | ----------------- |
| Tailwind CSS v4 (`tailwindcss`, `@tailwindcss/vite`) | Styling, with the tokens defined in one CSS file                                       | build   | the kit story     |
| `eslint-plugin-better-tailwindcss`                   | Rejects unknown classes and arbitrary values                                           | dev     | the kit story     |
| Vue Router 5                                         | Routes, with typed file-based routing                                                  | yes     | the kit story     |
| Reka UI                                              | Accessible headless parts (dialog, tree, listbox, checkbox, toast) used inside the kit | yes     | first kit part    |
| TanStack Query (`@tanstack/vue-query`)               | All server state: loading, errors, polling, refetching after a change                  | yes     | the library story |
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
"red". This also keeps a later dark theme to one file.

The starting set, to be settled in the kit story:

- **Colours:** surface, raised surface, text, muted text, border, accent,
  danger, warning and success. The import's change markers (changed, added,
  blanked, removed) reuse these.
- **Spacing:** five steps, named rather than numbered (`xs` to `xl`).
- **Type:** three sizes and two weights.
- **Radii:** two. **Shadows:** one.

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
const tones = { primary: "…", secondary: "…", danger: "…" } satisfies Record<Tone, string>;
```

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
checks that every component in `components/ui/` appears on the page.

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

| Rule                                                                 | Checked by                                                       | Where              |
| -------------------------------------------------------------------- | ---------------------------------------------------------------- | ------------------ |
| No class that isn't a token or a Tailwind utility                    | better-tailwindcss `no-unregistered-classes`                     | everywhere         |
| No arbitrary values (`p-[13px]`)                                     | better-tailwindcss `no-restricted-classes`                       | everywhere         |
| No `<style>` blocks                                                  | `vue/no-restricted-block`                                        | everywhere         |
| No `style` attribute or binding                                      | `vue/no-restricted-static-attribute`, `vue/no-restricted-v-bind` | everywhere         |
| No `class` attribute or binding                                      | `vue/no-restricted-static-attribute`, `vue/no-restricted-v-bind` | outside the kit    |
| No raw element that a kit component wraps (`button`, `table`, `h1`…) | `vue/no-restricted-html-elements`                                | outside the kit    |
| No import of `reka-ui`                                               | `no-restricted-imports`                                          | outside the kit    |
| No import of the API client, and no `fetch`                          | `no-restricted-imports`, `no-restricted-globals`                 | outside `queries/` |

When a kit component starts wrapping an element, the same PR bans that
element outside the kit.

Limits:

- The rules stop going around the kit. They don't stop a bad kit component,
  or two kit components that do the same job. Review and the kit page cover
  that.
- A page can still be badly composed from good parts. The screenshot test
  covers only the kit page, not every screen.

## Stories

1. **The kit.** Tailwind and the tokens, the enforcement rules, Vue Router
   with the existing health screen as a page, `Page`, `Stack`, `Cluster`,
   `Heading`, `Text` and `Alert`, and the kit page with its screenshot test.
   It updates [architecture.md](../../engineering/architecture.md), which says
   there is no router or CSS framework, and adds a frontend document to
   `engineering/`. It first checks the open questions on tooling below.
2. **The library screen.** Lists the tracks from `GET /api/tracks`, with
   TanStack Query, the kit's `Table`, and a message for each of its error
   codes. It adds TanStack Virtual if the list is long enough to need it.

Both are independent of the import stories and can run alongside them. Every
later screen, starting with the inbox and match detail, builds on them.

## Open questions

1. **Light only, or light and dark from the start?** Role-named tokens make
   dark cheap to add now and expensive to retrofit.
2. **Icons:** a package such as `lucide-vue-next`, or a small set of inline
   SVGs in the kit.
3. **Screen sizes:** desktop only, or narrow screens too? This decides how
   many breakpoints the tokens need.
4. **The kit page in production:** leave it in, or build it only in
   development.
5. **Tooling, checked in the kit story:**
   - Tailwind v4's engine ships native binaries. Check that it installs under
     `strictDepBuilds` without allowing install scripts, or justify the
     `allowBuilds` entry.
   - Check that `no-unregistered-classes` reads a v4 CSS theme and works in
     `.vue` templates.
   - Check how to close the spacing scale in v4, which by default allows any
     multiple of `--spacing`.
