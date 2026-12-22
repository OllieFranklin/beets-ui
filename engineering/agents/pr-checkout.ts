// Checks out a PR's head in a worktree of its own, so the reviewer never
// checks a PR out in its own folder. Sessions start in that folder, and load
// the hook, settings, skills and AGENTS.md from it, so it must stay on main.
// Rationale: engineering/agent-workflow.md.
//
//   node engineering/agents/pr-checkout.ts <pr>
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join, resolve } from "node:path";

const pr = process.argv[2];
if (pr === undefined || !/^\d+$/.test(pr)) {
  console.error("Usage: node engineering/agents/pr-checkout.ts <pr>");
  process.exit(2);
}

const root = resolve(import.meta.dirname, "..", "..");
const path = join(root, ".claude", "worktrees", `review-pr-${pr}`);

const git = (cwd: string, ...args: string[]): string =>
  execFileSync("git", ["-C", cwd, ...args], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "inherit"],
  }).trim();

git(root, "fetch", "--quiet", "origin", `pull/${pr}/head`);
const head = git(root, "rev-parse", "FETCH_HEAD");

if (existsSync(path)) {
  // Fails, and says why, if files were left behind in the worktree.
  git(path, "checkout", "--quiet", "--detach", head);
} else {
  git(root, "worktree", "add", "--quiet", "--detach", path, head);
}

console.log(`PR #${pr} at ${head.slice(0, 7)} is checked out in ${path}`);
console.log("Read and run its files there. Run this repository's scripts from your own folder.");
