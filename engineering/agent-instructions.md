# Writing agent instructions and engineering documentation

Read this before changing `AGENTS.md` or any document in `engineering/`, and
before adding a document. It is the one policy for engineering documentation.

## Living documentation

- **Documents describe the current system,** not a history of changes. Write
  what is true now, the rules that apply, and why: rationale, constraints,
  trade-offs, known limitations and, where useful, what would make us
  reconsider.
- **A decision changes in the same PR as its document.** When a decision
  changes, update or remove its authoritative document in the PR that makes
  the change. There are no append-only records and no superseded
  instructions.
- **Git history and pull requests are the historical record.** Leave out how
  we got here unless it explains why the current rule exists.
- **One authoritative source per piece of knowledge.** Other documents link to
  it instead of repeating it. The [index](README.md) names the home of each
  fact that more than one document needs. A short summary in `AGENTS.md`
  that links to the full rule is allowed, because the entry point must stay
  self-sufficient for safety rules.
- **Never list in a document what a file already lists:** its members, its
  values or its steps. Name the file, and say only what the code cannot:
  purpose, rationale, constraints and the options rejected. A copy is right
  the day it is written and drifts at the next change, and nothing tells
  the writer who changes the file that the copy exists. Two lists this rule
  removed: `beets.md` copied the adapter's `__all__` and had missed five
  names, and `README.md` listed the steps of `just verify` and left out
  `test-image`. Where a comment next to a setting explains it, link to the
  file and keep the comment. The exceptions are lists a check keeps in step
  with the code ([the drift check](#the-checks)), such as the module table
  in [backend.md](backend.md). Review applies this rule; nothing else does.
- **Add a document only when it clearly helps** discoverability or separation
  of concerns. Otherwise extend the existing document for that subject. A
  section with a read trigger of its own clearly helps; see
  [when to split a document](#when-to-split-a-document).
- **Say whether a rule is enforced, and by what, or is a convention.** Prefer
  making it enforced (constitution §4).

## Why `AGENTS.md` stays short

Agents load `AGENTS.md` into every session, so every line costs context on
every task. Longer files are followed less reliably. Linked files cost
nothing until an agent reads them, and agents do read them when the entry
point says when to.

A written guideline alone does not keep the file short: agents extend
whatever structure they find. The first draft for issue #8 added a 30-line
command inline and took the file from 105 to 164 lines. That is why the limit is checked, and why the structure was split
before the file caused a measured problem, a deliberate exception to
constitution §7: the structure agents find is the one they extend.

## What goes where

| Content                                                              | Where                                                                    |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Rules every agent needs in every session, especially safety rules    | `AGENTS.md`                                                              |
| Commands an agent runs often, one line each                          | `AGENTS.md` (commands table)                                             |
| A procedure only one role or one kind of task needs                  | a file in `engineering/agents/`                                          |
| How a subject works now, its rules and their rationale               | the document for that subject in `engineering/`, next to the rule itself |
| A command longer than one line, or one that must run the same always | a script, called by a one-line command ([where](#commands-and-scripts))  |
| Anything an agent can find by reading the code or config             | nowhere: leave it out                                                    |

Test each line with: would an agent make a mistake without it? If not, delete
it. If yes, but only in some tasks, move it to a linked file.

## When to split a document

One document per read trigger. Each document in `engineering/` has one "Read
when" entry in [README.md](README.md), and an agent reads the whole document
when it meets that trigger. Split a document when

- its "Read when" entry has to list situations that are unrelated, so that an
  agent in one of them reads sections it does not need; or
- one of its sections has a read trigger of its own, or a change adds such a
  section.

Move the section into its own document, give that document its own "Read
when" row, and link to it from the original. Update every link and every
plain-text reference to the moved section in the same PR.

Length alone is not a reason to split. A long document that covers one
subject with one trigger stays whole.
This is the test for "clearly helps" above: a section with its own trigger
gets its own document, and anything else extends the document for its
subject.

Agents extend whatever document they find, so check this when you add to a
document, not only when you create one. The line limit in
[the check](#the-checks) catches a document that grew without anyone asking
the question.

## Linked files

- [README.md](README.md) indexes every document in `engineering/`, with a
  "when" that names the situation in which an agent must read it. Add each new
  document there.
- Add a row to the "Where to read more" table in `AGENTS.md` only for a role
  procedure, or for a document whose trigger any agent may meet in any task
  (touching protected files, adding a dependency). Everything else is reached
  through the index, so `AGENTS.md` does not grow with each new document.
- Put agent procedures in `engineering/agents/`, one file per role or task.
- `engineering/` is a protected path, so changes need the owner's review.
- Name roles (owner, worker, reviewer), not GitHub accounts. The roles table
  in `AGENTS.md` is the only place that maps roles to accounts.
  `.github/CODEOWNERS` names the owner's account because GitHub requires it.
- Do not move a safety rule that applies to every agent out of `AGENTS.md`.

## Commands and scripts

Give a command in Markdown only if it fits on one line. Anything longer goes
in a script, so it can be linted, type-checked and run the same way every
time. A script that a procedure or a check of the documents runs goes in
`engineering/agents/`; a check that `just` runs on the code, such as
`check-suppressions.ts`, goes in `engineering/`. Write scripts in
TypeScript, run by Node directly (`node engineering/agents/<script>.ts`),
with no dependency beyond Node's built-in modules. `engineering/tsconfig.json` type-checks them. Running them
relies on Node's type stripping, which needs Node 23.6 or later.

## The checks

`just check` runs `node engineering/agents/check-agent-docs.ts`. It fails when

- `AGENTS.md` is longer than 120 lines;
- a Markdown file under `engineering/` is longer than 300 lines;
- a relative link in `AGENTS.md`, `README.md` or any Markdown file under
  `engineering/` points to a file that does not exist; or
- a Markdown file under `engineering/` is not linked from
  [README.md](README.md).

If `AGENTS.md` hits the limit, move detail out as described above. If a
document in `engineering/` hits its limit, apply
[when to split a document](#when-to-split-a-document) in the same PR, or stop
and ask the owner. Do not raise either limit to make a change pass: the
limits are protected policy, and changing them needs the owner's explicit
request.

The document limit is a tripwire, not the splitting rule. Agents extend the
document they find without asking whether it still has one subject, and
nothing else makes them stop to ask. 300 lines is above any single-subject
document today, so reaching it
means a document has grown unnoticed. A lower limit would force splits that
the rule does not call for.

Limitations, which review has to cover:

- The line limits are proxies. An agent could still put the wrong things in a
  short file, write very long lines, or cut prose to get under a limit instead
  of splitting.
- A document under the limit can still cover several subjects. The check
  cannot tell whether a split follows subjects.
- The check does not follow anchors or external URLs, and does not see paths
  written as plain text, for example in comments in configuration files.
- It cannot tell whether a document is duplicated, contradicts the
  implementation or is obsolete.

### The drift check

`just check` also runs `node engineering/agents/check-doc-drift.ts`, for
drift a machine can see. It fails when

- a path in backticks in `AGENTS.md`, `README.md`, `ROADMAP.md` or any
  Markdown file under `engineering/` or `docs/` does not exist. A code span
  counts as a path when it has no spaces or pattern characters and its first
  segment is a top-level file or folder of the repository. So
  `backend/src/beets_ui/` and `justfile` are checked, and a path elsewhere,
  such as Beets' `autotag/match.py` or the backend's `tests/conftest.py`,
  is not. A line number (`justfile:12`) or anchor is ignored, and so is a
  path git ignores, such as `.env`, which exists only on a developer's
  machine;
- `.github/CODEOWNERS` and the table in
  [protected-paths.md](protected-paths.md) do not list the same paths;
- the Node and pnpm versions in `package.json`'s `engines` differ from
  those in `mise.toml` ([toolchain.md](toolchain.md#version-pinning)); or
- the module table in [backend.md](backend.md#module-layout) does not name
  every module in `backend/src/beets_ui/` other than an `__init__.py`, or
  names one that does not exist.

It does not see a path written outside backticks, a path relative to a
subfolder, a path with a pattern in it, a path under a top-level file or
folder that no longer exists (`doc-refs.ts` lists those as leads), or
whether a path that exists is still the right one.

### Leads, not a check

A document goes stale when a change removes or renames what it mentions,
and the writer of that change has no reason to open it.
`node engineering/agents/doc-refs.ts <base> [<head>]` lists what the commits
from `<base>` to `<head>` remove or rename, and prints the Markdown lines
that still mention each. The worker runs it before opening a PR, and the
reviewer checks its leads ([worker.md](agents/worker.md)). It lists:

- deleted or renamed files, and folders left empty;
- Python functions, classes, module-level names and model fields, and
  TypeScript functions and exports, that no file other than Markdown
  mentions any more;
- names in capitals, such as environment variables and constants, that no
  file other than Markdown mentions any more;
- `just` recipes that are gone.

It is not a gate, because most of what it prints is right: a document may
mention a name in its history, or a word that happens to match. Each line is
read and fixed or left by the writer, and review checks the choice.

It does not see a behaviour that changes without a name changing, such as a
step that now runs one album at a time. The worker searches the documents
for the terms of such a change by hand, which is a convention.

## Sources

- Anthropic, Claude Code memory and best practices: keep the file under 200
  lines, hold only what is needed in every session, move multi-step
  procedures to on-demand files, give commands as single lines.
  <https://code.claude.com/docs/en/memory>,
  <https://code.claude.com/docs/en/best-practices>
- Augment Code: 100–150 line files with linked reference docs did best, with
  gains reversing above that; keep code examples to 3–10 lines; linked docs
  are read in over 90% of sessions that need them.
  <https://www.augmentcode.com/blog/how-to-write-good-agents-dot-md-files>
- Red Hat: under 150 lines; delete any line whose removal would not cause a
  mistake; use a table of topics and documents.
  <https://developers.redhat.com/articles/2026/07/27/standardize-project-context-agentsmd-and-agent-skills>
