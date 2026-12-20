// Keeps the agent entry point short and its links working.
// Rationale: engineering/agent-instructions.md.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";

const MAX_ENTRY_LINES = 120;

const root = resolve(import.meta.dirname, "..", "..");
const entry = join(root, "AGENTS.md");
const linkedDir = join(root, "engineering", "agents");

const display = (path: string): string => relative(root, path).replaceAll("\\", "/");

function lineCount(text: string): number {
  const lines = text.split(/\r?\n/);
  return lines.at(-1) === "" ? lines.length - 1 : lines.length;
}

function brokenLinks(file: string, text: string): string[] {
  const problems: string[] = [];
  for (const match of text.matchAll(/\]\(([^)\s]+)\)/g)) {
    const target = match[1];
    if (target === undefined || /^([a-z]+:|#)/i.test(target)) continue;
    const path = target.split("#", 1)[0] ?? target;
    if (!existsSync(resolve(dirname(file), decodeURIComponent(path)))) {
      problems.push(`${display(file)}: link to ${target} points to a file that does not exist`);
    }
  }
  return problems;
}

const files = [
  entry,
  ...readdirSync(linkedDir)
    .filter((name) => name.endsWith(".md"))
    .map((name) => join(linkedDir, name)),
];

const problems: string[] = [];
for (const file of files) {
  const text = readFileSync(file, "utf8");
  problems.push(...brokenLinks(file, text));
  if (file === entry) {
    const lines = lineCount(text);
    if (lines > MAX_ENTRY_LINES) {
      problems.push(
        `${display(file)}: ${String(lines)} lines, over the limit of ${String(MAX_ENTRY_LINES)}. ` +
          "Move detail into a linked file; see engineering/agent-instructions.md.",
      );
    }
  }
}

for (const problem of problems) console.error(problem);
if (problems.length > 0) process.exit(1);
console.log(`Agent docs OK: ${String(files.length)} files checked.`);
