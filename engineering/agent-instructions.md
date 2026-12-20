# Writing agent instructions

Read this before changing `AGENTS.md` or any file it links to. The structure
is recorded in decision
[0010](../docs/decisions/0010-short-agents-md-with-linked-procedures.md).

## Why `AGENTS.md` stays short

Agents load `AGENTS.md` into every session, so every line costs context on
every task. Longer files are followed less reliably. Linked files cost
nothing until an agent reads them, and agents do read them when the entry
point says when to.

## What goes where

| Content                                                              | Where                                                           |
| -------------------------------------------------------------------- | --------------------------------------------------------------- |
| Rules every agent needs in every session, especially safety rules    | `AGENTS.md`                                                     |
| Commands an agent runs often, one line each                          | `AGENTS.md` (commands table)                                    |
| A procedure only one role or one kind of task needs                  | a file in `engineering/agents/`, listed in `AGENTS.md`'s index  |
| Background, rationale and trade-offs                                 | a decision record in `docs/decisions/`                          |
| Policy that people also read (protected paths, dependencies, lint)   | the existing file in `engineering/`                             |
| A command longer than one line, or one that must run the same always | a script in `engineering/agents/`, called by a one-line command |
| Anything an agent can find by reading the code or config             | nowhere: leave it out                                           |

Test each line with: would an agent make a mistake without it? If not, delete
it. If yes, but only in some tasks, move it to a linked file.

A rule that must hold every time should be enforced by a check, not only
written down. Add it to `just check` where possible.

## Linked files

- Put agent procedures in `engineering/agents/`, one file per role or task.
  `engineering/` is a protected path, so changes need the owner's review.
- Add every new file to the "Where to read more" table in `AGENTS.md`, with
  a "when" that names the situation in which an agent must read it.
- Keep each rule in exactly one place. Link to it instead of repeating it.
- Name roles (owner, worker, reviewer), not GitHub accounts. The roles table
  in `AGENTS.md` is the only place that maps roles to accounts.
- Do not move a safety rule that applies to every agent out of `AGENTS.md`.

## Commands and scripts

Give a command in Markdown only if it fits on one line. Anything longer goes
in a script, so it can be linted, type-checked and run the same way every
time. Write scripts in TypeScript, run by Node directly
(`node engineering/agents/<script>.ts`), with no dependency beyond Node's
built-in modules. `engineering/tsconfig.json` type-checks them.

## The check

`just check` runs `node engineering/agents/check-agent-docs.ts`. It fails when

- `AGENTS.md` is longer than 120 lines, or
- a relative link in `AGENTS.md` or `engineering/agents/*.md` points to a file
  that does not exist.

If `AGENTS.md` hits the limit, move detail out as described above. Do not
raise the limit to make a change pass: the limit is protected policy, and
changing it needs the owner's explicit request.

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
