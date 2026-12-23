// Lists what a branch removes or renames, and the Markdown lines that still
// mention each, so the worker can fix the documents in the same PR. It is not
// a gate: every line it prints is a lead to read, and it always exits 0 once
// it has run. Rationale: engineering/agent-instructions.md#leads-not-a-check.
//
//   node engineering/agents/doc-refs.ts <base> [<head>]
//
// <base> is the branch the PR goes into, such as origin/main; <head> defaults
// to HEAD. Only committed changes count, and the documents are read as they
// are at <head>, so a reviewer can run it from its own folder on a PR's head.
import { spawnSync } from "node:child_process";
import { basename, extname, posix } from "node:path";

interface Removed {
  // What is gone, as the output names it: a path, or a name and its kind.
  readonly label: string;
  // The fixed strings to search the documents for.
  readonly terms: readonly string[];
  // Whether a term must match as a whole word.
  readonly word: boolean;
}

const [base, head = "HEAD"] = process.argv.slice(2);
if (base === undefined) {
  console.error("Usage: node engineering/agents/doc-refs.ts <base> [<head>]");
  process.exit(2);
}

// Runs git, and gives its output, or undefined when it exits 1 (no match).
function git(...args: string[]): string | undefined {
  const result = spawnSync("git", args, { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  if (result.status === 1) return undefined;
  if (result.status !== 0) {
    console.error(`git ${args.join(" ")} failed:\n${result.stderr}`);
    process.exit(2);
  }
  return result.stdout;
}

const mergeBase = (git("merge-base", base, head) ?? "").trim();
const headFiles = new Set((git("ls-tree", "-r", "--name-only", head) ?? "").split("\n"));

// Files deleted or renamed, and folders left with no file in them.
function removedPaths(): string[] {
  const fields = (git("diff", "--name-status", "-z", "-M", mergeBase, head) ?? "").split("\0");
  const paths: string[] = [];
  for (let index = 0; index < fields.length; index += 1) {
    const status = fields[index] ?? "";
    if (status.startsWith("D")) paths.push(fields[index + 1] ?? "");
    if (status.startsWith("R")) paths.push(fields[index + 1] ?? "");
    if (status.startsWith("R") || status.startsWith("C")) index += 2;
    else if (status !== "") index += 1;
  }
  const folders = new Set<string>();
  for (const path of paths) {
    for (let folder = posix.dirname(path); folder !== "."; folder = posix.dirname(folder)) {
      const prefix = `${folder}/`;
      if (![...headFiles].some((file) => file.startsWith(prefix))) folders.add(prefix);
    }
  }
  return [...paths.filter((path) => path !== ""), ...folders];
}

// Names a removed line defines: functions, classes, module-level names and
// exports, and environment variables or constants in capitals.
const scriptPatterns = [
  /^\s*export\s+(?:default\s+)?(?:declare\s+)?(?:async\s+)?(?:function\*?|class|const|let|var|type|interface|enum)\s+(\w+)/,
  /^\s*(?:async\s+)?function\*?\s+(\w+)/,
];
const definitionPatterns: Readonly<Record<string, readonly RegExp[]>> = {
  ".py": [
    /^\s*(?:async\s+)?def\s+(\w+)/,
    /^\s*class\s+(\w+)/,
    /^([A-Za-z_]\w*)\s*(?::[^=]*)?=(?!=)/,
    // A class attribute or model field.
    /^\s+([a-z_]\w*)\s*:\s*[A-Za-z"]/,
  ],
  ".ts": scriptPatterns,
  ".vue": scriptPatterns,
};
const capitalsPattern = /\b([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\b/g;
const recipePattern = /^@?([a-z][\w-]*)(?:\s[^:=]*)?:(?!=)/;

function definedNames(): Map<string, string> {
  const names = new Map<string, string>();
  let file = "";
  for (const line of (git("diff", "-U0", "--no-color", mergeBase, head) ?? "").split("\n")) {
    if (line.startsWith("--- ")) {
      file = line.slice(4).replace(/^a\//, "");
      continue;
    }
    // A document's own wording is not a definition.
    if (!line.startsWith("-") || line.startsWith("---") || file.endsWith(".md")) continue;
    const text = line.slice(1);
    for (const pattern of definitionPatterns[extname(file)] ?? []) {
      const name = pattern.exec(text)?.[1];
      if (name !== undefined && name.length > 1) names.set(name, `defined in ${file}`);
    }
    for (const match of text.matchAll(capitalsPattern)) {
      const name = match[1];
      if (name !== undefined && !names.has(name)) names.set(name, `named in ${file}`);
    }
    if (file === "justfile") {
      const recipe = recipePattern.exec(text)?.[1];
      if (recipe !== undefined) names.set(`just ${recipe}`, "a recipe in justfile");
    }
  }
  return names;
}

// A name is gone when no file other than a Markdown one mentions it at head.
function stillUsed(name: string): boolean {
  if (name.startsWith("just ")) {
    const recipes = (git("show", `${head}:justfile`) ?? "").split("\n");
    return recipes.some((line) => recipePattern.exec(line)?.[1] === name.slice(5));
  }
  return git("grep", "-q", "-w", "-F", "-e", name, head, "--", ".", ":(exclude)*.md") !== undefined;
}

// The Markdown lines at head that mention any of the terms.
function mentions(item: Removed): string[] {
  const args = ["grep", "-n", "-I", "-F", ...(item.word ? ["-w"] : [])];
  for (const term of item.terms) args.push("-e", term);
  const output = git(...args, head, "--", "*.md") ?? "";
  return output
    .split("\n")
    .filter((line) => line !== "")
    .map((line) => line.slice(head.length + 1));
}

const removed: Removed[] = [];
for (const path of removedPaths()) {
  // A folder's own name is too common a word to search for, and a path in a
  // folder goes on after it, so neither can be matched as a whole word.
  if (path.endsWith("/")) removed.push({ label: `folder ${path}`, terms: [path], word: false });
  else removed.push({ label: `path ${path}`, terms: [path, basename(path)], word: true });
}
for (const [name, where] of definedNames()) {
  if (!stillUsed(name))
    removed.push({ label: `name ${name} (${where})`, terms: [name], word: true });
}

console.log(
  `Removed or renamed between ${mergeBase.slice(0, 7)} (merge base with ${base}) and ${head}:`,
);
if (removed.length === 0) console.log("  nothing");
const unmentioned: string[] = [];
for (const item of removed) {
  const lines = mentions(item);
  if (lines.length === 0) {
    unmentioned.push(item.label);
    continue;
  }
  console.log(`\n${item.label}`);
  console.log(lines.map((line) => `  ${line}`).join("\n"));
}
if (unmentioned.length > 0) {
  console.log(`\nNo Markdown mentions these: ${unmentioned.join("; ")}`);
}
console.log(
  "\nThese are leads, not failures. A behaviour the branch changes without renaming anything is not listed:",
);
console.log('search the documents for its terms: git grep -n -i "<term>" -- "*.md"');
