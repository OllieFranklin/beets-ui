# Maintenance procedure

Read this before a maintenance run. The owner starts one with
`/maintenance [area]` in the worker's folder. The rules in
[AGENTS.md](../../AGENTS.md) apply as well. Why the worker account runs it,
and when: [agent-workflow.md](../agent-workflow.md#maintenance-runs).

A run reviews one area of the code's health with tools and reading, reports
findings to the owner, and files the ones the owner picks as issues. It
serves constitution §8: find dead code, unnecessary dependencies, duplicated
knowledge and unjustified abstractions that feature PRs, each reviewed only
for its own diff, do not notice.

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
3. **Run the tools** for the area ([tools](#tools)), and read the code
   ([what to review](#what-to-review)).
4. **Verify each finding** ([verifying](#verifying-a-finding)) and drop
   repeats ([avoiding repeats](#avoiding-repeats)).
5. **Report to the owner** in the session ([report](#the-report)), and wait.
6. **File an issue for each finding the owner accepts**
   ([issues](#issues)). Findings that need the same change may share one
   issue.
7. **File the run log** ([run log](#the-run-log)) and close it.
8. **Remove the worktree:** `git worktree remove --force <temp folder>/main`.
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

- The backend has no engineering document for its module layout yet. #54
  adds one, with size limits and the check that enforces them. Until it is
  merged, the backend area skips the module-fit check and the file-length
  check. The frontend's layout is in [frontend.md](../frontend.md).
- The docs area covers `AGENTS.md`, `CONSTITUTION.md`, everything in
  `engineering/`, `docs/` and `.claude/skills/`. Check what each document
  says against the code and config it describes, and against the
  [documentation policy](../agent-instructions.md#living-documentation).
- The dependencies area checks each direct dependency against the
  [dependency policy](../dependency-policy.md): is it still used, is the
  capability available from a built-in or another dependency, and is any
  exception listed there still needed.

Tools find leads. The findings worth most come from reading: knowledge kept
in two places, an adapter that knows about a layer above it, an error mapping
that is not exhaustive, a rule that makes the code worse. No tool finds
those, so read the area's code, not only the tools' output.

## Tools

Run every command from inside the temporary worktree. None of these tools is
a gate: their output is a list of places to read.

| Area         | Command                                                                                                                                                                        |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| backend      | in `backend/`: `uv run --locked ruff check --isolated --preview --select C901,PLR0904,PLR0911,PLR0912,PLR0913,PLR0914,PLR0915,PLR0916,PLR0917,PLR1702,ERA001 --statistics src` |
| backend      | `pnpm dlx jscpd@4.0.5 --min-tokens 20 --reporters console --output <temp folder>/jscpd backend/src`, then again without `--min-tokens`                                         |
| frontend     | `pnpm dlx jscpd@4.0.5 --min-tokens 20 --reporters console --output <temp folder>/jscpd --ignore "**/*.test.ts" frontend/src`, then again without `--min-tokens`                |
| tests        | the Ruff command above on `tests` instead of `src`, and jscpd as above on `backend/tests`, on `e2e/tests`, and on `frontend/src` with `--pattern "**/*.test.ts"`               |
| dependencies | in `backend/`: `uv tree --locked --depth 1` and `uv tree --locked --outdated --depth 1`                                                                                        |
| dependencies | `pnpm install --frozen-lockfile`, then `pnpm outdated -r`, and `pnpm why <package>` for each dependency in question                                                            |

- **Ruff** and **basedpyright** are dev dependencies; run them with
  `uv run --locked`. Select rules beyond the configured set on the command
  line, with `--isolated`, as above. Never edit their config to try a rule.
  basedpyright already runs every rule (`typeCheckingMode = "all"`) in
  `just check`, so it has nothing to add from the command line.
- **jscpd** runs at `--min-tokens 20`, which finds the small duplicates along
  with as much boilerplate, and at its default, which finds the large ones.
  Run it on source and tests separately, so test setup does not hide source
  duplicates.
- **The file-length check from #54** joins the backend row once #54 is merged.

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

| Tool  | Version | Fetched with |
| ----- | ------- | ------------ |
| jscpd | 4.0.5   | `pnpm dlx`   |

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
