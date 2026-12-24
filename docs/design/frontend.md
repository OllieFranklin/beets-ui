# Frontend: what is still to come

Status: **partly built**. The tokens, the kit with its layout primitives, the
enforcement rules, routing, the kit page's screenshot test, server state with
TanStack Query, the virtual `Table`, Reka UI with the kit's `Tree`, and
navigation between pages are built, and how they work is in
[engineering/frontend.md](../../engineering/frontend.md). This note keeps only
the parts still to come: the rest of the stack, the rest of the kit, and
icons. Each comes with the first story in [ROADMAP.md](../../ROADMAP.md#now)
that needs it. As each part is built, how it works moves into
`engineering/`, and this note shrinks.

The screens the frontend will need are described in [import.md](import.md).

## The rest of the stack

**Each library is installed by the first story that needs it,** and that PR
still gives the justification
[dependency-policy.md](../../engineering/dependency-policy.md) requires.

| Library                                | Use                                            | Runtime | Added by   |
| -------------------------------------- | ---------------------------------------------- | ------- | ---------- |
| Lucide (`@lucide/vue`)                 | Icons, through the named set only              | yes     | first icon |
| TanStack Table (`@tanstack/vue-table`) | Tables whose columns can be sorted or filtered | yes     | deferred   |
| TanStack Form (`@tanstack/vue-form`)   | Typed forms with validation                    | yes     | deferred   |

Deferred, each with what triggers it:

- **Table:** when a table needs sorting or filtering by column. The review's
  from → to tables have a fixed shape, which the kit's `Table` can show.
- **Form:** with the first story that edits tags (editing the files' own
  tags, or the review). `v-model` covers simple fields until then.

## The rest of the kit

What the planned screens need, and so roughly what the kit will hold. Each is
added by the first story that needs it, not ahead of time.

| Component             | First needed by                                 |
| --------------------- | ----------------------------------------------- |
| `Grid`                | the first screen with columns                   |
| `Spinner`, `Progress` | loading and saving                              |
| `Badge`               | album states (kept, skipped) and change markers |
| `Checkbox`            | choosing several albums in the inbox            |
| `TextField`           | search and tag editing                          |
| `ConfirmDialog`       | removing an album, stopping an import           |

- **`Grid`** places children in columns from a fixed set of layouts, and
  drops to fewer columns on a narrow screen.
- **`Page` actions.** Today's actions sit in a page's content, beside what
  they act on. `Page` gains a slot for actions that belong to the whole
  page with the first such action, and moves them below the title on a
  narrow screen.
- **The from → to tables** of the review have more columns than a phone can
  show, like the library's. They use the kit's `Table`, short, as the
  import page's match detail does, which decides what it does on a narrow
  screen. Scrolling sideways is allowed only where a table says so.
- **Touch.** Anything that can be clicked has a minimum size that a finger can
  hit, set once in the kit.
- **The import's change markers.** A `Table` cell already marks a changed
  value. Telling added, blanked and removed apart comes with the review,
  reusing the role colours.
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
