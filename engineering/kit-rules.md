# Kit rules

The lint rules that keep the frontend's pages to the kit and the kit to the
design tokens, the defect each prevents, and what they can't catch. Read
this when one of them blocks you, or before changing them in
`eslint.config.ts`. Why the kit exists, and how a kit component is written,
are in [frontend.md](frontend.md#the-kit).

## The rules

In `eslint.config.ts`, and tested in
[frontend/src/kit-rules.test.ts](../frontend/src/kit-rules.test.ts), which
lints sample source text through ESLint's API.

Which classes exist, everywhere in `frontend/src/`:

| Rule                                                                                                                                                                           | Defect it prevents                                                                                                       |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| better-tailwindcss `no-unknown-classes`, with `theme.css` as entry point                                                                                                       | a value outside the tokens (`p-4`, `bg-red-500`), an unknown breakpoint (`lg:`), a misspelt class                        |
| better-tailwindcss `no-restricted-classes`: `[` and `(`                                                                                                                        | arbitrary values (`p-[13px]`, `p-(--x)`), which Tailwind generates whatever the theme says                               |
| better-tailwindcss `no-restricted-classes`: `!`                                                                                                                                | important (`p-md!`), which overrides other classes instead of changing the kit                                           |
| better-tailwindcss `no-concatenated-classes`                                                                                                                                   | a class built from pieces (`` `w-${size}` ``), which is never checked, and never generated                               |
| better-tailwindcss `no-conflicting-classes`                                                                                                                                    | two classes setting one property (`p-md p-lg`): CSS order decides, not the order written                                 |
| better-tailwindcss `no-duplicate-classes`, `no-deprecated-classes`                                                                                                             | dead classes, and classes a Tailwind upgrade removes                                                                     |
| better-tailwindcss `enforce-consistent-class-order`, `enforce-consistent-variant-order`, `no-unnecessary-whitespace`, `enforce-shorthand-classes`, `enforce-canonical-classes` | the same class list written in different ways by different agents, and diffs that only reorder. `just format` fixes them |

Where a class can come from, everywhere in `frontend/src/`:

| Rule                                                                                                                                                          | Defect it prevents                                                                                                                |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| better-tailwindcss `selectors`: `…Classes` variables, including returns                                                                                       | class strings in script that would otherwise go unchecked                                                                         |
| `vue/no-restricted-syntax`: in a `:class` value, a name not ending in `Classes`, except an index, call argument, condition, `&&` left side or object value    | a bound class whose strings lint never sees (`:class="pick(size)"`, `on ? sizes[size] : …`, `{ [picked]: on }`, `picked \|\| …`)  |
| `no-restricted-syntax`: a `…Classes` variable that isn't a string, object or arrow function (looking through `satisfies` and `as`), and `function xClasses()` | classes in a `computed(…)`, an alias of an unchecked map, or a function declaration, none of which the `selectors` setting checks |
| `no-restricted-imports`: `h`, `createVNode`, `render` from `vue`                                                                                              | elements, classes and styles created in a render function, which no template rule sees                                            |
| `vue/no-restricted-block`: `<style>`                                                                                                                          | CSS that bypasses the tokens                                                                                                      |
| `vue/no-restricted-static-attribute`, `vue/no-restricted-v-bind`: `style`                                                                                     | inline styles that bypass the tokens                                                                                              |
| `vue/no-restricted-v-bind`: `v-bind="{ … }"`                                                                                                                  | a class or style passed in an object, which no attribute rule sees                                                                |
| `vue/no-restricted-syntax`: `:[name]="…"`                                                                                                                     | a `class` or `style` bound under a dynamic name, which no attribute rule sees                                                     |

Outside the kit:

| Rule                                                                                            | Defect it prevents                                                                       |
| ----------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `vue/no-restricted-static-attribute`, `vue/no-restricted-v-bind`: `class`                       | a page styling itself, or overriding a kit component's classes through its root element  |
| `vue/no-restricted-html-elements`: `h1`–`h6`, `p`, `main`, `header`, `button`, `input`, `label` | a raw element styled differently from the kit component that wraps it                    |
| `vue/no-restricted-html-elements`: `a`, `details`, `summary`                                    | a link or disclosure styled, or marking the current page, differently from the kit's     |
| `vue/no-restricted-html-elements`: `table` and its parts                                        | a table that is neither virtual nor shaped for a narrow screen, unlike the kit's `Table` |
| `no-restricted-imports`: `reka-ui`, and `RouterLink` from `vue-router`                          | a page using a part the kit wraps, without the kit's styling and checks                  |
| `vue/no-restricted-html-elements`: `component`                                                  | a dynamic component rendering a raw element (`<component :is="'h1'">`)                   |

Also on for the frontend: `vue/no-deprecated-html-elements`, the kit
conventions ([frontend.md](frontend.md#the-kit): `vue/define-props-declaration`,
`vue/require-explicit-slots`), and the accessibility rules
([accessibility.md](accessibility.md)), in the kit and outside it.

The plugin disables itself, with only a console warning, if it can't find
Tailwind. Its `cwd` setting points at `frontend/`, where Tailwind is installed,
and `kit-rules.test.ts` fails if the rules stop reporting.

The plugin reads every string literal in a `:class` value as a class, so an
index must be a prop or variable (`sizeClasses[size]`), not a literal
(`sizeClasses['sm']`, reported as the unknown class `sm`).

Considered and left off:

| Rule                                                                                             | Reason                                                                                                   |
| ------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------- |
| better-tailwindcss `enforce-consistent-line-wrapping`                                            | Prettier already wraps long attributes. Reconsider if Prettier leaves long class lists hard to read.     |
| better-tailwindcss `enforce-consistent-important-position`, `enforce-consistent-variable-syntax` | important and `(--x)` values are banned outright                                                         |
| better-tailwindcss `enforce-logical-properties`                                                  | matters for right-to-left languages, which aren't planned                                                |
| better-tailwindcss `enforce-baseline`                                                            | needs a declared set of supported browsers, which the project doesn't have yet. Reconsider when it does. |
| `vue/no-duplicate-class-names`, `vue/no-static-inline-styles`, `vue/no-restricted-class`         | covered by `no-duplicate-classes`, the `style` ban and `no-unknown-classes`                              |
| `vue/prefer-separate-static-class`, `vue/no-multiple-objects-in-class`                           | style                                                                                                    |

## Limits

- Lint checks class strings only where they're written as literals. A
  `…Classes` object or arrow function whose values aren't string literals
  (`{ sm: picked }`, `() => sizes[size]`), or a call that builds a class list
  (`[].concat(picked)`, `"p-md".concat(…)`), isn't checked. Don't write
  either in the kit; review rejects them. The rules above close the common
  ways round this but can't close them all.
- Utilities that take a bare number regardless of the theme, such as
  `border-l-4`, `z-10` or an opacity modifier `bg-danger/10`, are accepted.
  Only the kit can use them, and review covers it.
- The rules stop code going around the kit. They don't stop a bad kit
  component, or two that do the same job. Review and the kit page cover that.
- A page can still be badly composed from good parts. The screenshot test
  covers only the kit page.
- **One exception:** the kit's `Table.vue` may bind `style` (`:style`). It is
  a virtual list, and places its rows at pixel offsets the virtualizer
  computes as the page scrolls, which no token can express. A static `style`
  attribute is still banned there, and `:style` everywhere else. Review
  checks that `Table.vue` binds only the virtualizer's numbers, never a
  colour, a space or a size of type.
