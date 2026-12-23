# Engineering documentation

Each document here describes the current system for one subject: what is
true now, the rules that apply and why. Git history and pull requests hold
the history. How to write and change these documents:
[agent-instructions.md](agent-instructions.md).

The [constitution](../CONSTITUTION.md) is the authoritative policy, and
[AGENTS.md](../AGENTS.md) is the entry point for agents.

| Document                                       | Read when                                                                                                                                             |
| ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| [agents/worker.md](agents/worker.md)           | you are the worker, before starting work                                                                                                              |
| [agents/reviewer.md](agents/reviewer.md)       | you are the reviewer, before reviewing a PR                                                                                                           |
| [agents/maintenance.md](agents/maintenance.md) | you are running a maintenance review, before starting it                                                                                              |
| [agent-workflow.md](agent-workflow.md)         | changing the PR workflow, roles, tokens, local agent setup or the ruleset                                                                             |
| [architecture.md](architecture.md)             | changing the stack, the API contract, the development environment, `compose.yaml`, instance isolation or the seeded libraries                         |
| [data-locations.md](data-locations.md)         | changing where data lives: the data areas and their variables, their mounts, or host-folder checks                                                    |
| [backend.md](backend.md)                       | adding code to a backend module or test file, or splitting one, or a backend file is over its length limit                                            |
| [beets.md](beets.md)                           | changing the library adapter, the Beets version or Beets configuration                                                                                |
| [importing.md](importing.md)                   | changing imports: the importer, its answers, the cleanup of half-imported albums, their backups, `/api/import`, or the fake metadata source tests use |
| [inbox-listing.md](inbox-listing.md)           | changing how the inbox is listed, which folders can be imported, or `/api/inbox`                                                                      |
| [frontend.md](frontend.md)                     | adding or changing a page, a kit component, a design token, a route or the kit page's screenshots                                                     |
| [kit-rules.md](kit-rules.md)                   | a frontend lint rule about classes, styles, raw elements or kit-only imports blocks you, or before changing those rules                               |
| [accessibility.md](accessibility.md)           | changing a kit component's markup, or the accessibility lint rules                                                                                    |
| [server-state.md](server-state.md)             | loading data from the API in the frontend, adding a query or mutation, or changing how API errors become messages                                     |
| [production-image.md](production-image.md)     | changing the `prod` or `prod-runtime` stages of `Dockerfile`, or how the image is distributed                                                         |
| [toolchain.md](toolchain.md)                   | changing a tool version, a `just` recipe or CI                                                                                                        |
| [dependency-policy.md](dependency-policy.md)   | adding or upgrading a dependency                                                                                                                      |
| [lint-exceptions.md](lint-exceptions.md)       | adding an exception to a lint or type rule, or changing `check-suppressions`                                                                          |
| [lint-rules.md](lint-rules.md)                 | a lint or type rule blocks you, or before changing lint or compiler settings                                                                          |
| [protected-paths.md](protected-paths.md)       | before touching config, CI, policy or dependency files                                                                                                |
| [agent-instructions.md](agent-instructions.md) | before changing `AGENTS.md`, any document here, or adding a document                                                                                  |

Every document here is listed in this table; `just check` fails otherwise.
