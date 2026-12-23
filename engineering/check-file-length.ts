// Fails when a backend Python file is longer than its limit: a tripwire for a
// module that has taken on more than one job. Limits, and what they do not
// catch: engineering/backend.md#file-length.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");

// Do not raise these to make a change pass: split the module instead.
const limits = [
  { folder: "backend/src/", maxLines: 300 },
  { folder: "backend/tests/", maxLines: 500 },
];

function listFiles(): string[] {
  const output = execFileSync(
    "git",
    ["ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", "backend"],
    { cwd: root, encoding: "utf8" },
  );
  return output.split("\0").filter((path) => path !== "" && existsSync(resolve(root, path)));
}

function lineCount(text: string): number {
  if (text === "") return 0;
  const lines = text.split("\n").length;
  return text.endsWith("\n") ? lines - 1 : lines;
}

const files = listFiles().filter((path) => path.endsWith(".py"));
const problems: string[] = [];
for (const path of files) {
  const limit = limits.find(({ folder }) => path.startsWith(folder));
  if (limit === undefined) continue;
  const lines = lineCount(readFileSync(resolve(root, path), "utf8"));
  if (lines > limit.maxLines) {
    problems.push(`${path}: ${String(lines)} lines, over the limit of ${String(limit.maxLines)}`);
  }
}

if (problems.length > 0) {
  for (const problem of problems) console.error(problem);
  console.error("Split the module: see engineering/backend.md#splitting-a-module.");
  console.error("Do not raise the limit to make a change pass.");
  process.exit(1);
}
console.log(`File length OK: ${String(files.length)} files checked.`);
