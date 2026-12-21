// Keeps the agent entry point and the engineering documents short, the
// engineering documentation indexed, and the links in both working.
// Rationale: engineering/agent-instructions.md.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";

const MAX_ENTRY_LINES = 120;
const MAX_DOC_LINES = 300;

const root = resolve(import.meta.dirname, "..", "..");
const entry = join(root, "AGENTS.md");
const docsDir = join(root, "engineering");
const docsIndex = join(docsDir, "README.md");

const display = (path: string): string => relative(root, path).replaceAll("\\", "/");

function lineCount(text: string): number {
  const lines = text.split(/\r?\n/);
  return lines.at(-1) === "" ? lines.length - 1 : lines.length;
}

// Resolved paths of the files that the relative links in `file` point to.
function linkTargets(file: string, text: string): Map<string, string> {
  const targets = new Map<string, string>();
  for (const match of text.matchAll(/\]\(([^)\s]+)\)/g)) {
    const target = match[1];
    if (target === undefined || /^([a-z]+:|#)/i.test(target)) continue;
    const path = target.split("#", 1)[0] ?? target;
    targets.set(target, resolve(dirname(file), decodeURIComponent(path)));
  }
  return targets;
}

const docs = readdirSync(docsDir, { recursive: true, encoding: "utf8" })
  .filter((name) => name.endsWith(".md"))
  .map((name) => join(docsDir, name));
const files = [entry, join(root, "README.md"), ...docs];

const problems: string[] = [];
for (const file of files) {
  const text = readFileSync(file, "utf8");
  for (const [target, path] of linkTargets(file, text)) {
    if (!existsSync(path)) {
      problems.push(`${display(file)}: link to ${target} points to a file that does not exist`);
    }
  }
  const lines = lineCount(text);
  if (file === entry && lines > MAX_ENTRY_LINES) {
    problems.push(
      `${display(file)}: ${String(lines)} lines, over the limit of ${String(MAX_ENTRY_LINES)}. ` +
        "Move detail into a linked file; see engineering/agent-instructions.md.",
    );
  }
  if (docs.includes(file) && lines > MAX_DOC_LINES) {
    problems.push(
      `${display(file)}: ${String(lines)} lines, over the limit of ${String(MAX_DOC_LINES)}. ` +
        "Split it by subject; see the splitting rule in engineering/agent-instructions.md.",
    );
  }
}

const indexed = new Set(linkTargets(docsIndex, readFileSync(docsIndex, "utf8")).values());
for (const doc of docs) {
  if (doc !== docsIndex && !indexed.has(doc)) {
    problems.push(`${display(doc)}: not listed in ${display(docsIndex)}`);
  }
}

for (const problem of problems) console.error(problem);
if (problems.length > 0) process.exit(1);
console.log(`Agent docs OK: ${String(files.length)} files checked.`);
