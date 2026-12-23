# Accessibility

How the frontend's templates are checked for accessibility mistakes, and what
the checks don't cover. Read this before changing a kit component's markup,
or the accessibility lint rules in `eslint.config.ts`.

Every screen is built from the kit ([frontend.md](frontend.md#the-kit)), and
the kit is the only code with raw elements, so a mistake in a kit component
repeats on every screen. Checking templates as they are written catches the
common mistakes before review (constitution §4, §8).

- **The rules.** `eslint-plugin-vuejs-accessibility` checks every `.vue` file
  in `frontend/src/`: its recommended rules, all as errors, and none left
  off. They report a control a screen reader can't name, something clickable
  that a keyboard can't reach, misspelt or incomplete ARIA, a positive
  `tabindex`, an image without alt text, and the like. Most findings will be
  in the kit; pages are checked too, as they have little for the rules to
  find.
- **Only its rules are taken.** The plugin's flat config would also set the
  parser, replacing the TypeScript parser settings the other rules need, so
  `eslint.config.ts` takes its `recommended` rules and the plugin alone.
- **Tested.** `kit-rules.test.ts` checks that the rules report, in the kit
  and outside it, and that the kit's `Button` passes.
- **Parts with keyboard behaviour come from Reka UI,** inside the kit, such
  as the tree ([frontend.md](frontend.md#trees)), rather than being written
  by hand.
- **Tests find elements as a user does,** so a role or name that changes
  fails a test. The end-to-end tests use roles and accessible names, which
  `playwright/no-raw-locators` enforces. Component tests do too
  (`[role=alert]`, `button`), by convention; `data-testid` marks only a
  value with no role or name of its own, such as the version number.

Limitations:

- The rules read templates only. They don't check colour contrast, focus
  order, or what a screen reader announces as the page changes. Review, and
  the tests' role queries, cover those.
