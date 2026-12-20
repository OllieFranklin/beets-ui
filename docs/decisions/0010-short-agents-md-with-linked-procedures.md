# 0010: Short `AGENTS.md` with linked procedures

- Status: accepted
- Date: 2026-12-20

## Context

`AGENTS.md` is loaded into every agent session. It held the commands, the
shared rules, and the full worker and reviewer procedures, which each matter to
one role only. Current guidance from Anthropic, Augment Code and Red Hat (cited
in `engineering/agent-instructions.md`) agrees that the file should be short,
about 100 to 150 lines at most, and should link to detail rather than contain
it.

The first draft for #8 added a 30-line command inline and took the file from
105 to 164 lines. A written guideline would not have stopped it: agents extend
whatever structure they find, and the owner would have to correct each one.

## Decision

- `AGENTS.md` is the entry point. It keeps the constitution pointer, the
  commands, the workflow and how to find your role, the rules for every agent,
  and an index of linked files saying when to read each.
- Role and task procedures live in `engineering/agents/`, a protected path.
  Commands longer than a line become TypeScript scripts there, run by Node
  directly.
- `engineering/agent-instructions.md` says what goes where.
- `just check` runs `engineering/agents/check-agent-docs.ts`, which fails if
  `AGENTS.md` exceeds 120 lines or a relative link in the agent docs is broken.
- At the owner's request, made while this change was in progress, reviewing
  is semi-automated (amends 0009). The reviewer shows the owner its draft and
  posts nothing to GitHub until the owner agrees: no review, reply, thread
  resolution or approval.
- The split is done now, before the file causes a measured problem. This
  departs from constitution §7 on purpose: the structure agents find is the one
  they extend, so it must exist before they need it.

## Consequences

- Each session loads less, and each role reads only its own procedure.
- An agent that overfills `AGENTS.md` gets a failing gate rather than relying
  on review to notice.
- The line limit is a proxy. An agent could still put the wrong things in a
  short file, or write very long lines. Review has to catch that.
- Agents must follow a link to read their procedure. Each link says when to
  read it, which makes that reliable.
- The link check covers relative links in `AGENTS.md` and
  `engineering/agents/` only. It does not check anchors or external URLs.
- The scripts depend on Node's type stripping, which needs Node 23.6 or later.
  The pinned version is well past that.
