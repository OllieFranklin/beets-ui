# Frontend: what is still to come

Status: **partly built**. The tokens, the kit with its layout primitives, the
enforcement rules, routing and the kit page's screenshot test are built, and
how they work is in [engineering/frontend.md](../../engineering/frontend.md).
This note keeps only the parts still to come: the rest of the stack, the rest
of the kit, icons and server state. The stories that build them are in
[ROADMAP.md](../../ROADMAP.md#frontend-foundation). As each part is built, how
it works moves into `engineering/`, and this note shrinks.

The screens the frontend will need are described in [import.md](import.md).

## The rest of the stack

**Each library is installed by the first story that needs it,** and that PR
still gives the justification
[dependency-policy.md](../../engineering/dependency-policy.md) requires.

| Library                                    | Use                                                                                    | Runtime | Added by                   |
| ------------------------------------------ | -------------------------------------------------------------------------------------- | ------- | -------------------------- |
| Reka UI                                    | Accessible headless parts (dialog, tree, listbox, checkbox, toast) used inside the kit | yes     | first kit part             |
| TanStack Query (`@tanstack/vue-query`)     | All server state: loading, errors, polling, refetching after a change                  | yes     | the library story          |
| Lucide (`@lucide/vue`)                     | Icons, through the named set only                                                      | yes     | first icon                 |
| TanStack Virtual (`@tanstack/vue-virtual`) | Long lists                                                                             | yes     | deferred                   |
| TanStack Table (`@tanstack/vue-table`)     | Tables whose columns can be sorted or filtered                                         | yes     | deferred                   |
| TanStack Form (`@tanstack/vue-form`)       | Typed forms with validation                                                            | yes     | deferred                   |
| `eslint-plugin-vuejs-accessibility`        | Accessibility checks on templates (labels, keyboard access, ARIA, focus)               | dev     | first interactive kit part |

Why each one:

- **Reka UI** gives dialogs with focus traps, a tree, listboxes and toasts
  that work with a keyboard and a screen reader. Writing those by hand means
  writing their accessibility bugs by hand (constitution §8). It is headless,
  so the tokens decide how everything looks.
- **TanStack Query** owns everything that comes from the API. The import is
  mostly "poll `GET /api/import`, post an answer, refetch". Written by hand
  with `ref`s, that is where stale data and races come from.

- **eslint-plugin-vuejs-accessibility** checks templates for the common
  accessibility mistakes: a control a screen reader can't name, something
  clickable that a keyboard can't reach, misspelt or incomplete ARIA, a
  positive `tabindex`. A mistake in a kit component repeats on every screen,
  and the kit is the only code with raw elements, so the rules run on
  `components/ui/` (and everywhere, as pages have nothing for them to
  find). It comes with the first interactive kit component, such as
  `Button`, because today's layout and text components give it little to
  check. That story turns on its recommended rules as errors and records any
  left off, as for the other plugins
  ([engineering/frontend.md](../../engineering/frontend.md#rules)). Checked
  on 2026-12-22: version 2.6.3, supports ESLint 10, depends only on
  `aria-query` and `vue-eslint-parser`, about 940k downloads a week.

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
  exactly what the kit forbids. Variants are typed props instead.
- **shadcn-vue, installed.** Its components are built on Reka UI and
  Tailwind and are useful to read, but they bring the three packages above.
  Use it as reference code only.
- **Storybook or Histoire.** The kit page with its Playwright screenshots
  does the same job without another tool.

## The rest of the kit

What the planned screens need, and so roughly what the kit will hold. Each is
added by the first story that needs it, not ahead of time.

| Component             | First needed by                                 |
| --------------------- | ----------------------------------------------- |
| `Grid`                | the first screen with columns                   |
| `Table`               | the library screen, then the from → to tables   |
| `Button`, `Link`      | the first action                                |
| `Spinner`, `Progress` | loading and saving                              |
| `Badge`               | album states (kept, skipped) and change markers |
| `Tree`, `Checkbox`    | the inbox                                       |
| `Listbox`             | the candidate list                              |
| `TextField`           | search and tag editing                          |
| `ConfirmDialog`       | removing an album, stopping an import           |

- **`Grid`** places children in columns from a fixed set of layouts, and
  drops to fewer columns on a narrow screen.
- **`Page` actions.** `Page` gains a slot for the page's actions with the
  first action, and moves them below the title on a narrow screen.
- **Tables are the hard part.** The library list and the from → to tables
  have more columns than a phone can show. Each table in the kit decides what
  it does on a narrow screen, such as showing each row as a stacked block, and
  the kit page shows it at both widths. Scrolling sideways is allowed only
  where a table says so.
- **Touch.** Anything that can be clicked has a minimum size that a finger can
  hit, set once in the kit.
- **The import's change markers** (changed, added, blanked, removed) reuse the
  role colours.
- **A dark theme** is a second set of values for the same colour tokens in
  `theme.css`. The kit page's screenshots would then be taken in both themes.

## Icons

Icon packages offer several icons for the same idea: half a dozen crosses and
many arrows. Left to choose, each screen picks a different one.

So the kit will have an `Icon` component that takes a `name` from a fixed
list, and one file maps each name to one Lucide icon:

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
  visible line in review that has to make sense next to the others.
- The kit page test also checks that every icon name appears on the page.

Checked on 2026-12-22: Lucide's Vue package is now `@lucide/vue`;
`lucide-vue-next` is deprecated. It has no dependencies. A build that imported
three of its roughly 4,000 icons contained those three and no others.

## Server state

- Components never call the API. Each endpoint has one composable in
  `queries/`, which owns its query key, its polling and what it refetches
  after a change.
- API error codes become messages in one place, so every screen shows the
  same error the same way.
- State that should survive a reload, such as a filter, goes in the URL
  through the router's typed params, not in a component.

## Enforcement still to come

Each comes with the story that first uses what it guards, in
`eslint.config.ts`:

| Rule                                        | Checked by                                       | Where                 |
| ------------------------------------------- | ------------------------------------------------ | --------------------- |
| No import of `reka-ui`                      | `no-restricted-imports`                          | outside the kit       |
| No import of the icon package               | `no-restricted-imports`                          | outside the icon list |
| No import of the API client, and no `fetch` | `no-restricted-imports`, `no-restricted-globals` | outside `queries/`    |
| Accessibility of templates                  | `eslint-plugin-vuejs-accessibility`              | everywhere            |

## Stories

1. **The library screen.** Lists the tracks from `GET /api/tracks`, with
   TanStack Query, the kit's `Table`, and a message for each of its error
   codes. It adds TanStack Virtual if the list is long enough to need it.

It is independent of the import stories and can run alongside them. Every
later screen, starting with the inbox and match detail, builds on it.
