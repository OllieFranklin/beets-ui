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
  it instead of repeating it. A short summary in `AGENTS.md` that links to the
  full rule is allowed, because the entry point must stay self-sufficient for
  safety rules.
- **Prefer executable configuration and code over prose** that duplicates
  them. If a comment next to a setting explains it, link to the file rather
  than restating the setting.
- **Add a document only when it clearly helps** discoverability or separation
  of concerns. Otherwise extend the existing document for that subject.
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
| A command longer than one line, or one that must run the same always | a script in `engineering/agents/`, called by a one-line command          |
| Anything an agent can find by reading the code or config             | nowhere: leave it out                                                    |

Test each line with: would an agent make a mistake without it? If not, delete
it. If yes, but only in some tasks, move it to a linked file.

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
time. Write scripts in TypeScript, run by Node directly
(`node engineering/agents/<script>.ts`), with no dependency beyond Node's
built-in modules. `engineering/tsconfig.json` type-checks them. Running them
relies on Node's type stripping, which needs Node 23.6 or later.

## The check

`just check` runs `node engineering/agents/check-agent-docs.ts`. It fails when

- `AGENTS.md` is longer than 120 lines;
- a relative link in `AGENTS.md`, `README.md` or any Markdown file under
  `engineering/` points to a file that does not exist; or
- a Markdown file under `engineering/` is not linked from
  [README.md](README.md).

If `AGENTS.md` hits the limit, move detail out as described above. Do not
raise the limit to make a change pass: the limit is protected policy, and
changing it needs the owner's explicit request.

Limitations, which review has to cover:

- The line limit is a proxy. An agent could still put the wrong things in a
  short file, or write very long lines.
- The check does not follow anchors or external URLs, and does not see paths
  written as plain text, for example in comments in configuration files.
- It cannot tell whether a document is duplicated, contradicts the
  implementation or is obsolete.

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
