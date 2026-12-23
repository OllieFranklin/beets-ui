# Maintenance procedure

Read this before a maintenance run. The owner starts one with
`/maintenance [area]` in the worker's folder. The rules in
[AGENTS.md](../../AGENTS.md) apply as well. Why the worker account runs it:
[agent-workflow.md](../agent-workflow.md#maintenance-runs).

A run reviews one area of the code's health with tools and reading, reports
findings to the owner, and files the ones the owner picks as issues. It
serves constitution §8: find dead code, unnecessary dependencies, duplicated
knowledge and unjustified abstractions that feature PRs, each reviewed only
for its own diff, do not notice.

## When to start one

The owner's call. As a guide: after five or so merged feature PRs, or before
a large feature in an area, and the docs area after each finished roadmap
theme, when design notes and the roadmap have the most to prune. A scheduled run could follow once the procedure
has proved itself. Closed run logs are the record: the next run reads them
to choose an area and to skip findings the owner already declined, so no
file in the repository is needed.

## What a run may change

- **Nothing tracked.** No branch, no commit, no PR, and no change to code,
  config or documents. Fixes go through the normal worker flow, from the
  issues the run files.
- **Issues only.** It creates issues labelled `maintenance` for the findings
  the owner accepts, and one run log, which it closes at once.
- **Temporary files in the session's temporary folder.** The review
  worktree, throwaway scripts and tool output go there, never in the
  worker's folder.

## Steps

1. **Pick the area.** It is one of `backend`, `frontend`, `tests`, `docs` or
   `dependencies`. If the owner gave none, list the run logs
   (`gh issue list --label maintenance --state closed --search "Maintenance run in:title" --limit 200`),
   propose the area whose last run is oldest (an area never run comes
   first), and wait for the owner to confirm.
2. **Check out `origin/main` in a temporary worktree.** Run `git fetch origin`,
   then `git worktree add --detach <temp folder>/main origin/main`. Review
   only there. The worker's own folder, and any branch in progress in it,
   stay untouched.
3. **See what changed since the last run.** Take the commit from the
   area's latest run log, and list what changed in the area since then:
   `git diff --stat <commit> origin/main -- <the area's folders>`. Read
   those files first, then the rest of the area. This sets the order, not
   the scope: problems that build up across PRs are often in code that has
   not changed. With no earlier run log, start anywhere.
4. **Run the tools** for the area ([tools](#tools)), and read the code
   ([what to review](#what-to-review)).
5. **Verify each finding** ([verifying](#verifying-a-finding)) and drop
   repeats ([avoiding repeats](#avoiding-repeats)).
6. **Report to the owner** in the session ([report](#the-report)), and wait.
7. **File an issue for each finding the owner accepts**
   ([issues](#issues)). Findings that need the same change may share one
   issue.
8. **File the run log** ([run log](#the-run-log)) and close it.
9. **Remove the worktree:** `git worktree remove --force <temp folder>/main`.
   `--force` is needed because the tools leave untracked files in it, such as
   `backend/.venv`.

## What to review

Each area covers the items marked for it. "Rule harm" applies to every area.

| Item                                                                               | backend | frontend | tests | docs | dependencies |
| ---------------------------------------------------------------------------------- | :-----: | :------: | :---: | :--: | :----------: |
| Structure and module fit, against the subject's engineering document               |    ✓    |    ✓     |       |      |              |
| Duplicated code, and duplicated knowledge: the same fact in two places             |    ✓    |    ✓     |   ✓   |  ✓   |              |
| Complexity and size, including code close to a limit                               |    ✓    |    ✓     |   ✓   |      |              |
| Dead code and unused exports                                                       |    ✓    |    ✓     |   ✓   |      |              |
| Rule harm: code that a lint rule, protected path or procedure makes worse          |    ✓    |    ✓     |   ✓   |  ✓   |      ✓       |
| Test quality: assertions on implementation details, monkeypatched internals, seams |         |          |   ✓   |      |              |
| Engineering documents that no longer match the code                                |         |          |       |  ✓   |              |
| Outdated or unjustified dependencies                                               |         |          |       |      |      ✓       |
| Imports of packages the manifest does not declare                                  |    ✓    |          |       |      |      ✓       |

- Module fit is checked against the area's layout: the backend's is in
  [backend.md](../backend.md), with its file-length limits, and the
  frontend's in [frontend.md](../frontend.md).
- The docs area covers `AGENTS.md`, `CONSTITUTION.md`, `README.md`,
  `ROADMAP.md`, everything in `engineering/`, `docs/` and
  `.claude/skills/`. Check what each document
  says against the code and config it describes, and against the
  [documentation policy](../agent-instructions.md#living-documentation).
- The dependencies area checks each direct dependency against the
  [dependency policy](../dependency-policy.md): is it still used, is the
  capability available from a built-in or another dependency, and is any
  exception listed there still needed.
- Undeclared imports matter in the backend: the virtual environment also
  holds the dependencies of dependencies, so code can import a package that
  only arrives through another one, and nothing fails until that one drops
  it. List the imported top-level names with
  `grep -rhoE --include="*.py" "^\s*(from|import) [A-Za-z0-9_]+" backend/src | awk '{print $2}' | sort -u`,
  and compare them with `dependencies` in `backend/pyproject.toml`. The list
  includes the standard library, first-party modules and some docstring
  words, and an import name can differ from its package name. pnpm's strict
  `node_modules` already makes most undeclared imports fail in the frontend.

Tools find leads. The findings worth most come from reading: knowledge kept
in two places, an adapter that knows about a layer above it, an error mapping
that is not exhaustive, a rule that makes the code worse. No tool finds
those, so read the area's code, not only the tools' output.

## Tools

Run every command from inside the temporary worktree. None of these tools is
a gate: their output is a list of places to read.

| Area         | Command                                                                                                                                                                                                                                                                                                              |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| backend      | in `backend/`: `uv run --locked ruff check --isolated --preview --select C901,PLR0904,PLR0911,PLR0912,PLR0913,PLR0914,PLR0915,PLR0916,PLR0917,PLR1702,ERA001 --output-format concise src`                                                                                                                            |
| backend      | in `backend/`, code close to a limit: `uv run --locked ruff check --isolated --select C901,PLR0911,PLR0912,PLR0915 --config "lint.mccabe.max-complexity = 8" --config "lint.pylint.max-returns = 5" --config "lint.pylint.max-branches = 10" --config "lint.pylint.max-statements = 40" --output-format concise src` |
| backend      | `node engineering/check-file-length.ts --near 0.8`                                                                                                                                                                                                                                                                   |
| backend      | in `backend/`, unused code: `uvx --exclude-newer "7 days" vulture@2.16 src`                                                                                                                                                                                                                                          |
| backend      | in `backend/`, unused exports: `for name in $(uv run --locked python -c "import beets_ui.library as p; print(*p.__all__)" \| tr -d '\r'); do grep -rqw --include="*.py" --exclude-dir=library "$name" src tests \|\| echo "$name"; done`                                                                             |
| backend      | `pnpm dlx jscpd@4.0.5 --min-tokens 20 --min-lines 2 --reporters console --output <temp folder>/jscpd backend/src`                                                                                                                                                                                                    |
| frontend     | `pnpm dlx jscpd@4.0.5 --min-tokens 20 --reporters console --output <temp folder>/jscpd --min-lines 2 --ignore "**/*.test.ts" frontend/src`, then again without the two minimums                                                                                                                                      |
| tests        | the first Ruff command above on `tests` instead of `src`, and jscpd as above on `backend/tests`, on `e2e/tests`, and on `frontend/src` with `--pattern "**/*.test.ts"`                                                                                                                                               |
| docs         | `node engineering/agents/doc-refs.ts <commit of the last docs run> origin/main`: what was removed or renamed since, and the documents that still mention it                                                                                                                                                          |
| dependencies | in `backend/`: `uv tree --locked --depth 1` and `uv tree --locked --outdated --depth 1`                                                                                                                                                                                                                              |
| dependencies | `pnpm install --frozen-lockfile`, then `pnpm outdated -r`, and `pnpm why <package>` for each dependency in question                                                                                                                                                                                                  |

- **Ruff** and **basedpyright** are dev dependencies; run them with
  `uv run --locked`. Select rules beyond the configured set on the command
  line, with `--isolated`, as above. Never edit their config to try a rule.
  basedpyright already runs every rule (`typeCheckingMode = "all"`) in
  `just check`, so it has nothing to add from the command line.
- **`uv` may warn** that `VIRTUAL_ENV` does not match the project
  environment. That variable points at another checkout's `.venv`, and uv
  ignores it and uses the worktree's own, which is what the run needs. The
  warning is harmless. Do not pass `--active`: that would run the tools in
  the other checkout's environment.
- **jscpd** runs at `--min-tokens 20 --min-lines 2`, which finds the small
  duplicates along with as much boilerplate, and, for the frontend, at its
  defaults, which find the large ones. The backend runs only the first: a
  lower minimum finds every clone the defaults find, and on `backend/src` the
  list is short, so the default run adds nothing. Its default `--min-lines`
  of 5 would drop the short clones that the low token threshold is there to
  find. Run it on source and tests separately, so test setup does not hide
  source duplicates.
- **Code close to a limit** is measured at 80% of each limit that the
  checks enforce, rounded to the nearest whole number: Ruff's complexity of
  8 for 10, 5 returns for 6, 10 branches for 12 and 40 statements for 50,
  and files of 240 lines in `src` and 400 in `tests`. At 80% a function or
  file has room for about one more change before the limit fails it, so the
  run lists what the next feature would push over while splitting it is
  still a choice. A lower share lists most of the code. Ruff's thresholds
  are given on the command line, as above, never in its config.
- **vulture** lists code nothing uses. It runs on `src` only, so code that
  only tests use is listed too. At its default confidence it also lists what
  frameworks call by name: FastAPI routes, overrides of Beets' methods and
  Pydantic fields. Read past those.
- **Unused exports**: vulture counts every name in `__all__` as used, so the
  loop above lists each name a package exports that no file outside the
  package names. Run it for each package that sets `__all__`
  (`grep -rl "^__all__" src`); today that is only `beets_ui.library`. A
  name used outside, even through its own module, counts as used.

### Tool versions

A tool that is not a dev dependency is fetched for the session, at an exact
version pinned in this document, and nothing is added to the manifests. A
pinned version must be older than the 7-day release cooldown in the
[dependency policy](../dependency-policy.md#supply-chain-controls), and so
must its dependencies:

- run `pnpm dlx` from inside the repository, so `minimumReleaseAge` in
  `pnpm-workspace.yaml` applies to everything it fetches;
- run `uvx` with an exact version and `--exclude-newer "7 days"`, for example
  `uvx --exclude-newer "7 days" <tool>@<version>`;
- never run a tool from outside the repository, or with an override, to get
  around the cooldown. If a pinned version is refused, stop and tell the
  owner.

| Tool    | Version | Fetched with |
| ------- | ------- | ------------ |
| jscpd   | 4.0.5   | `pnpm dlx`   |
| vulture | 2.16    | `uvx`        |

Raising a pinned version, or adding a tool, is a change to this document,
made through the normal worker flow.

## Verifying a finding

- Read the code behind every tool hit before reporting it.
- Drop boilerplate: test setup, paired constructors, imports, and repeats
  that would have to be coupled to be merged.
- Drop anything you cannot show with a file and a line.
- Say what makes each finding real: the measurement, the two places that hold
  the same fact, the input that turns into the wrong result.

## Avoiding repeats

Before reporting, list every issue labelled `maintenance`, open and closed,
run logs included:
`gh issue list --label maintenance --state all --limit 500 --json number,title,state,body`.
Leave out a finding that is already filed, or that a run log records as
declined, unless the code has changed in a way that changes the reason. Then
say what changed, and link the earlier issue or run log.

Then check every open issue, whatever its label:
`gh issue list --state open --limit 500 --json number,title,body`. When a
finding overlaps one, name the part of that issue that covers it, such as a
required change or an acceptance criterion, and leave the finding out. If no
part covers it explicitly, report the finding, and say which issue it
touches. A finding that is only roughly covered tends to be lost.

## Rule feedback

When a finding is caused by a rule, such as a lint setting, a protected path
or a procedure, the report says so, names the rule, and proposes the change
to it. Never propose working around a rule: no suppression comment, no
restructuring that only satisfies the rule's letter.

## The report

The report stays in the session. Number the findings and rank them by
impact. For each, give:

- **Evidence:** file and line, and the measurement or the code it rests on.
- **Why it matters:** the part of the constitution, or the rule, it bears on.
- **Proposed fix.**
- **Protected paths:** which, if the fix would touch any.

Then list the tools run, and what you dropped as noise, in one line each.
Ask the owner which findings to file, and which to decline and why.

## Issues

One issue for each finding, or group of findings, the owner accepts, created
with `gh issue create --label maintenance --body-file <file>`, the body
written to the temporary folder. Write it like any other issue:

- **User story**, as the owner, and **Background** with the evidence.
- **Scope**: the required changes, and what is out of scope.
- **Authorisation**, when protected paths are involved: list each path and
  say the issue authorises changing it for this purpose only.
- **Acceptance criteria**, ending with "`just verify` passes".

## The run log

One issue per run, labelled `maintenance`, titled
`Maintenance run <YYYY-MM-DD>: <area>`, with that day's date. Create it, then
close it at once with `gh issue close <n> --reason completed`. Closed run
logs are the durable record: they show which area was reviewed when, and
which findings the owner declined. Its body lists:

- every finding reported, with its outcome: `filed as #<n>`, or
  `declined: <the owner's reason>`;
- the commit of `origin/main` reviewed;
- each tool run, with its version and the exact command.

## Known limitations

- The value depends on the agent's judgement, which no check verifies. The
  owner's choice of which findings to accept is the control.
- One session cannot read the whole repository well. Reviewing by area
  trades coverage for depth.
- Repeat-avoidance relies on the agent searching the run logs. Nothing
  enforces it, and nothing enforces that the run changes no tracked file.
