// Fails when a backend Python file is longer than its limit: a tripwire for a
// module that has taken on more than one job. Limits, and what they do not
// catch: engineering/backend.md#file-length.
//
// With `--near <share>`, such as `--near 0.8`, it also lists the files at or
// over that share of their limit, for a maintenance run
// (engineering/agents/maintenance.md). They never fail the check.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");

// Do not raise these to make a change pass: split the module instead.
const limits = [
  { folder: "backend/src/", maxLines: 300 },
  { folder: "backend/tests/", maxLines: 500 },
];

function nearShare(args: string[]): number | undefined {
  const index = args.indexOf("--near");
  if (index === -1) return undefined;
  const share = Number(args[index + 1]);
  if (!(share > 0 && share < 1)) {
    console.error("--near takes a share of the limit between 0 and 1, such as 0.8.");
    process.exit(2);
  }
  return share;
}

const share = nearShare(process.argv.slice(2));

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
const near: string[] = [];
for (const path of files) {
  const limit = limits.find(({ folder }) => path.startsWith(folder));
  if (limit === undefined) continue;
  const lines = lineCount(readFileSync(resolve(root, path), "utf8"));
  if (lines > limit.maxLines) {
    problems.push(`${path}: ${String(lines)} lines, over the limit of ${String(limit.maxLines)}`);
  } else if (share !== undefined && lines >= share * limit.maxLines) {
    const percent = Math.round((100 * lines) / limit.maxLines);
    near.push(
      `${path}: ${String(lines)} lines, ${String(percent)}% of the limit of ${String(limit.maxLines)}`,
    );
  }
}

if (share !== undefined) {
  console.log(`Files at or over ${String(share * 100)}% of their limit: ${String(near.length)}`);
  for (const line of near) console.log(line);
}

if (problems.length > 0) {
  for (const problem of problems) console.error(problem);
  console.error("Split the module: see engineering/backend.md#splitting-a-module.");
  console.error("Do not raise the limit to make a change pass.");
  process.exit(1);
}
console.log(`File length OK: ${String(files.length)} files checked.`);
