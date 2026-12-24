# Engineering documentation

Each document here describes the current system for one subject: what is
true now, the rules that apply and why. Git history and pull requests hold
the history. How to write and change these documents:
[agent-instructions.md](agent-instructions.md).

The [constitution](../CONSTITUTION.md) is the authoritative policy, and
[AGENTS.md](../AGENTS.md) is the entry point for agents.

"Home of" names the facts that more than one document needs, and the one
document that states each. Every other document links to that one rather
than repeating it.

| Document                                       | Read when                                                                                                                                             | Home of                                                                                        |
| ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| [agents/worker.md](agents/worker.md)           | you are the worker, before starting work                                                                                                              | what a PR description must say                                                                 |
| [agents/reviewer.md](agents/reviewer.md)       | you are the reviewer, before reviewing a PR                                                                                                           | the verdict rule                                                                               |
| [agents/maintenance.md](agents/maintenance.md) | you are running a maintenance review, before starting it                                                                                              | the maintenance procedure, and when to start a run                                             |
| [agent-workflow.md](agent-workflow.md)         | changing the PR workflow, roles, tokens, local agent setup or the ruleset                                                                             | why there are three roles, the agents' local setup                                             |
| [architecture.md](architecture.md)             | changing the stack, the API contract, the development environment, `compose.yaml`, instance isolation or the seeded libraries                         | the stack and what it leaves out, the API contract, the seeded libraries, instance isolation   |
| [data-locations.md](data-locations.md)         | changing where data lives: the data areas and their variables, their mounts, or host-folder checks                                                    | the data areas, the files beets-ui writes in them, the mounts, which request checks which area |
| [backend.md](backend.md)                       | adding code to a backend module or test file, or splitting one, or a backend file is over its length limit                                            | where each kind of backend code lives, the layer rules, the file-length limits                 |
| [beets.md](beets.md)                           | changing the library adapter, the Beets version or Beets configuration                                                                                | what beets-ui trusts Beets with, the library's error codes, migration on startup               |
| [importing.md](importing.md)                   | changing imports: the importer, its answers, the cleanup of half-imported albums, their backups, `/api/import`, or the fake metadata source tests use | how an import runs and cleans up, the import's error codes, the fake metadata source           |
| [import-duplicates.md](import-duplicates.md)   | changing how an import finds albums already in the library, and replaces them or keeps both                                                           | how duplicates are found without writing, the two actions, the record of a replaced album      |
| [match-detail.md](match-detail.md)             | changing what an album's question shows about each option: the album's tags and files before and after, and the penalties                             | how the detail is worked out without writing anything                                          |
| [inbox-listing.md](inbox-listing.md)           | changing how the inbox is listed, which folders can be imported, or `/api/inbox`                                                                      | which folders can be imported                                                                  |
| [frontend.md](frontend.md)                     | adding or changing a page, a kit component, a design token, a route or the kit page's screenshots                                                     | the kit, routing, the screenshot tests                                                         |
| [kit-rules.md](kit-rules.md)                   | a frontend lint rule about classes, styles, raw elements or kit-only imports blocks you, or before changing those rules                               | what the kit's lint rules prevent, and their limits                                            |
| [accessibility.md](accessibility.md)           | changing a kit component's markup, or the accessibility lint rules                                                                                    | what the accessibility checks cover                                                            |
| [server-state.md](server-state.md)             | loading data from the API in the frontend, adding a query or mutation, or changing how API errors become messages                                     | where the frontend calls the API, how an error becomes a message                               |
| [production-image.md](production-image.md)     | changing the `prod` or `prod-runtime` stages of `Dockerfile`, or how the image is distributed                                                         | the image, `PUID` and `PGID`, who owns the data areas' folders                                 |
| [toolchain.md](toolchain.md)                   | changing a tool version, a `just` recipe or CI                                                                                                        | how tool versions are pinned, what each gate is for, CI                                        |
| [dependency-policy.md](dependency-policy.md)   | adding or upgrading a dependency                                                                                                                      | the release cooldown, the dependency exceptions                                                |
| [lint-exceptions.md](lint-exceptions.md)       | adding an exception to a lint or type rule, or changing `check-suppressions`                                                                          | where an exception to a rule may live                                                          |
| [lint-rules.md](lint-rules.md)                 | a lint or type rule blocks you, or before changing lint or compiler settings                                                                          | why each lint and compiler rule is chosen                                                      |
| [protected-paths.md](protected-paths.md)       | before touching config, CI, policy or dependency files                                                                                                | the protected paths, the `main` ruleset and the other GitHub settings                          |
| [agent-instructions.md](agent-instructions.md) | before changing `AGENTS.md`, any document here, or adding a document                                                                                  | the documentation policy, and the checks on documents                                          |

Every document here is listed in this table; `just check` fails otherwise.
