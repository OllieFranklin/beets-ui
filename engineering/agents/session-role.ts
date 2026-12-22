// Tells a new agent session which role it has, so it never has to work that
// out. A SessionStart hook in .claude/settings.json runs it, and Claude Code
// adds what it prints to the session's context. It maps the session's GitHub
// account to a role through the roles table in AGENTS.md, the only place
// that holds that mapping. Rationale: engineering/agent-workflow.md.
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";

const root = resolve(import.meta.dirname, "..", "..");

const procedures: Record<string, string> = {
  worker: "engineering/agents/worker.md",
  reviewer: "engineering/agents/reviewer.md",
};

console.log(message(login(), roles(readFileSync(join(root, "AGENTS.md"), "utf8"))));

function message(account: string | undefined, roleOf: Map<string, string>): string {
  if (account === undefined) {
    return (
      "Your GitHub account could not be determined (`gh api user` failed). " +
      "Do not push, open PRs or post to GitHub. Tell the owner, and wait."
    );
  }
  const role = roleOf.get(account);
  if (role === undefined) {
    return (
      `This session acts as GitHub account ${account}, which has no role in AGENTS.md. ` +
      "Do not push, open PRs or post to GitHub. Tell the owner, and wait."
    );
  }
  const procedure = procedures[role];
  if (procedure === undefined) {
    return (
      `This session acts as ${account}, the ${role}. Agents never use the ${role}'s ` +
      "credentials (AGENTS.md). Do not push, open PRs or post to GitHub. Tell the owner."
    );
  }
  return (
    `You are the ${role} (GitHub account ${account}). ` +
    `Before you start any task, read ${procedure} and follow it. ` +
    `The rules in AGENTS.md for every role apply as well.`
  );
}

function login(): string | undefined {
  try {
    const name = execFileSync("gh", ["api", "user", "--jq", ".login"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
    return name === "" ? undefined : name;
  } catch {
    return undefined;
  }
}

// Account → role, from the rows of the roles table in AGENTS.md, which look
// like "| reviewer | `SomeAccount` | ... |".
function roles(agents: string): Map<string, string> {
  const found = new Map<string, string>();
  for (const match of agents.matchAll(/^\|\s*(owner|worker|reviewer)\s*\|\s*`([^`]+)`/gm)) {
    const [, role, account] = match;
    if (role !== undefined && account !== undefined) found.set(account, role);
  }
  return found;
}
