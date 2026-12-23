---
name: maintenance
description: Run an owner-started maintenance review of one area of the code (backend, frontend, tests, docs or dependencies), report findings, and file the ones the owner picks as issues. Use when the owner runs /maintenance or asks for a maintenance run.
argument-hint: "[backend|frontend|tests|docs|dependencies]"
---

Run a maintenance review of the area `$ARGUMENTS` by the procedure in
`engineering/agents/maintenance.md`. If no area is given, the procedure says
how to propose one. Read that file now and follow it; this command adds
nothing to it.

This session runs `maintenance.md`, not `worker.md`: create no branch, open
no PR, and change no tracked file.

If the session-start note says you are not the worker, do not start. Tell
the owner which role this session has.
