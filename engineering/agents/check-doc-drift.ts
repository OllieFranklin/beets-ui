// Fails when a document has drifted from a file it names or mirrors: a
// repository path in backticks that does not exist, the protected paths and
// CODEOWNERS disagreeing, the Node and pnpm versions in package.json and
// mise.toml disagreeing, or backend.md's module table and backend/src
// disagreeing. Rationale: engineering/agent-instructions.md#the-checks.
import { execFileSync, spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join, posix, resolve } from "node:path";

const root = resolve(import.meta.dirname, "..", "..");
const read = (path: string): string => readFileSync(join(root, path), "utf8");

// Tracked files, and new files not yet added, as git lists them: what CI
// will have. Ignored files, such as .env, are local by design.
function listFiles(...args: string[]): string[] {
  const output = execFileSync("git", ["ls-files", "-z", ...args], { cwd: root, encoding: "utf8" });
  return output.split("\0").filter((path) => path !== "");
}

const files = listFiles("--cached", "--others", "--exclude-standard");
const fileSet = new Set(files);
const folderSet = new Set(files.flatMap((file) => ancestors(file)));
const topLevel = new Set(files.map((file) => file.split("/", 1)[0] ?? file));

function ancestors(file: string): string[] {
  const folders: string[] = [];
  for (let folder = posix.dirname(file); folder !== "."; folder = posix.dirname(folder)) {
    folders.push(`${folder}/`);
  }
  return folders;
}

const problems: string[] = [];

// 1. A backticked repository path must exist. A path is a code span with no
// space or pattern character whose first segment is a top-level file or
// folder of the repository, so a path elsewhere, such as Beets'
// `autotag/match.py` or the backend's `tests/conftest.py`, is not one.
const documents = files.filter(
  (file) =>
    ["AGENTS.md", "README.md", "ROADMAP.md"].includes(file) ||
    (file.endsWith(".md") && (file.startsWith("engineering/") || file.startsWith("docs/"))),
);

// Each line of a document, with the lines of fenced code blocks blanked so
// that line numbers still match.
function proseLines(text: string): string[] {
  let fenced = false;
  return text.split("\n").map((line) => {
    const fence = line.trimStart().startsWith("```");
    if (fence) fenced = !fenced;
    return fence || fenced ? "" : line;
  });
}

function codeSpans(line: string): string[] {
  return [...line.matchAll(/(?<!`)`([^`\n]+)`(?!`)/g)].map((match) => match[1] ?? "");
}

function repositoryPath(span: string): string | undefined {
  const path = span.replace(/:\d+(-\d+)?$/, "").replace(/#.*$/, "");
  if (path === "" || /[\s*?[\]{}<>$|"'=,;()]/.test(path) || path.includes("://")) return undefined;
  return topLevel.has(path.split("/", 1)[0] ?? "") ? path : undefined;
}

const ignored = new Set<string>();
const missing = new Map<string, string[]>();
for (const document of documents) {
  for (const [index, line] of proseLines(read(document)).entries()) {
    for (const span of codeSpans(line)) {
      const path = repositoryPath(span);
      if (
        path === undefined ||
        fileSet.has(path) ||
        folderSet.has(path.endsWith("/") ? path : `${path}/`)
      ) {
        continue;
      }
      const places = missing.get(path) ?? [];
      places.push(`${document}:${String(index + 1)}`);
      missing.set(path, places);
    }
  }
}
if (missing.size > 0) {
  // git check-ignore lists the ignored ones, and exits 1 when there are none.
  // A folder-only pattern, such as backend/.venv/, matches a folder that does
  // not exist only when it is asked with the trailing slash, so each path is
  // asked both ways.
  const asked = [...missing.keys()].flatMap((path) =>
    path.endsWith("/") ? [path] : [path, `${path}/`],
  );
  const result = spawnSync("git", ["check-ignore", "--no-index", "--", ...asked], {
    cwd: root,
    encoding: "utf8",
  });
  if (result.status !== 0 && result.status !== 1) {
    console.error(`git check-ignore failed: ${result.stderr}`);
    process.exit(1);
  }
  for (const path of result.stdout.split(/\r?\n/)) ignored.add(path.replace(/\/$/, ""));
}
for (const [path, places] of missing) {
  if (ignored.has(path.replace(/\/$/, ""))) continue;
  for (const place of places)
    problems.push(`${place}: \`${path}\` does not exist in the repository`);
}

// 2. CODEOWNERS lists the protected paths, and only them.
const ownedPaths = new Set(
  read(".github/CODEOWNERS")
    .split(/\r?\n/)
    .map((line) => line.trim().split(/\s+/, 1)[0] ?? "")
    .filter((path) => path !== "" && !path.startsWith("#") && path !== "*")
    .map((path) => path.replace(/^\//, "")),
);
const protectedTable = read("engineering/protected-paths.md")
  .split(/\r?\n/)
  .filter(
    (line) => line.startsWith("| ") && !line.startsWith("| Area") && !line.startsWith("| ---"),
  );
const protectedPaths = new Set(
  protectedTable.flatMap((row) =>
    // A path here may be a pattern, as in CODEOWNERS (`frontend/tsconfig*.json`).
    codeSpans(row.split("|")[2] ?? "").filter(
      (span) => repositoryPath(span.replaceAll("*", "")) !== undefined,
    ),
  ),
);
for (const path of protectedPaths) {
  if (!ownedPaths.has(path)) {
    problems.push(
      `.github/CODEOWNERS: does not list \`${path}\`, which engineering/protected-paths.md protects`,
    );
  }
}
for (const path of ownedPaths) {
  if (!protectedPaths.has(path)) {
    problems.push(
      `engineering/protected-paths.md: does not list \`${path}\`, which .github/CODEOWNERS owns`,
    );
  }
}

// 3. pnpm enforces the versions in package.json's `engines`; mise installs
// those in mise.toml. Both must name the same versions.
// Each key of a JSON object, or none if it is not one.
function entries(value: unknown): Map<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return new Map();
  const pairs: [string, unknown][] = Object.entries(value);
  return new Map(pairs);
}
const parsed: unknown = JSON.parse(read("package.json"));
const engines = entries(entries(parsed).get("engines"));
const tools = new Map<string, string>();
let inTools = false;
for (const line of read("mise.toml").split(/\r?\n/)) {
  if (line.startsWith("[")) inTools = line.trim() === "[tools]";
  const match = /^(\w+)\s*=\s*"([^"]*)"/.exec(line);
  if (inTools && match?.[1] !== undefined && match[2] !== undefined) tools.set(match[1], match[2]);
}
for (const tool of ["node", "pnpm"]) {
  const pinned = tools.get(tool);
  const engine = engines.get(tool);
  if (pinned === undefined || engine !== pinned) {
    problems.push(
      `package.json: engines.${tool} is ${String(engine)}, but mise.toml pins ${String(pinned)}. ` +
        "Change both (engineering/toolchain.md#version-pinning).",
    );
  }
}

// 4. backend.md's module table names every module in backend/src/beets_ui,
// and only modules that exist. In a cell, a name without a folder is in the
// folder of the path before it.
const packageRoot = "backend/src/beets_ui/";
const layout = read("engineering/backend.md");
const tableStart = layout.indexOf("## Module layout");
const tableRows = layout
  .slice(tableStart, layout.indexOf("\n## ", tableStart + 1))
  .split(/\r?\n/)
  .filter(
    (line) => line.startsWith("| ") && !line.startsWith("| Code") && !line.startsWith("| ---"),
  );
const named = new Set<string>();
for (const row of tableRows) {
  let folder = "";
  for (const span of codeSpans(row.split("|")[2] ?? "")) {
    if (span.includes("/")) folder = span.endsWith("/") ? span : posix.dirname(span) + "/";
    if (span.endsWith(".py")) named.add(span.includes("/") ? span : folder + span);
  }
}
const modules = files
  .filter((file) => file.startsWith(packageRoot) && file.endsWith(".py"))
  .map((file) => file.slice(packageRoot.length));
for (const module of modules) {
  if (!named.has(module) && posix.basename(module) !== "__init__.py") {
    problems.push(`engineering/backend.md: the module table does not name ${packageRoot}${module}`);
  }
}
for (const module of named) {
  if (!modules.includes(module)) {
    problems.push(
      `engineering/backend.md: the module table names ${packageRoot}${module}, which does not exist`,
    );
  }
}

for (const problem of problems) console.error(problem);
if (problems.length > 0) process.exit(1);
console.log(`Docs in step with the code: ${String(documents.length)} documents checked.`);
