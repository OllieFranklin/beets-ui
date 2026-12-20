// Rejects the suppression and override mechanisms that the tools themselves
// cannot be configured to refuse. Rationale: engineering/lint-rules.md and
// docs/decisions/0011-central-lint-exceptions-only.md.
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { basename, resolve } from "node:path";

const root = resolve(import.meta.dirname, "..");

// Tool configuration is honoured only at these paths, all of them protected.
// A config file anywhere else could override them for its subtree: Ruff and
// ESLint use the nearest config, a pyrightconfig.json or pytest.ini takes
// precedence over pyproject.toml, and vitest.config.* over vite.config.ts.
const allowedConfigFiles = new Set([
  "eslint.config.ts",
  "backend/pyproject.toml",
  "tsconfig.json",
  "tsconfig.base.json",
  "frontend/tsconfig.json",
  "frontend/tsconfig.app.json",
  "frontend/tsconfig.node.json",
  "frontend/vite.config.ts",
  "e2e/tsconfig.json",
  "e2e/playwright.config.ts",
  "engineering/tsconfig.json",
]);

const configFileNames = [
  /^eslint\.config\.[cm]?[jt]s$/,
  /^\.eslintrc/,
  /^\.?ruff\.toml$/,
  /^pyproject\.toml$/,
  /^pyrightconfig\.json$/,
  /^(\.?pytest|tox)\.ini$/,
  /^setup\.cfg$/,
  /^[jt]sconfig.*\.json$/,
  /^vite\.config\.[cm]?[jt]s$/,
  /^vitest\.(config|workspace)\.[cm]?[jt]s$/,
  /^playwright\.config\.[cm]?[jt]s$/,
];

// Files that suppress findings in bulk: ESLint's bulk suppressions and
// basedpyright's baseline.
const suppressionFiles = [/(^|\/)eslint-suppressions\.json$/, /(^|\/)\.basedpyright\//];

// basedpyright has no setting that disables `# pyright: ignore[...]` or
// file-level `# pyright: basic` / `# pyright: <rule>=false` comments.
const pyrightComment = /#\s*pyright\s*:/;

// Template comments that no linter sees: vue-tsc's own suppressions,
// eslint-plugin-vue's directives (turned off in eslint.config.ts), and
// unfinished-work markers (no-warning-comments only reads script comments).
const htmlComment = /<!--([\s\S]*?)-->/g;
const forbiddenInTemplateComment = [
  { pattern: /@vue-(ignore|expect-error|skip)\b/, what: "vue-tsc suppression comment" },
  { pattern: /^\s*eslint\b/, what: "ESLint directive comment" },
  { pattern: /\b(todo|fixme|xxx|hack)\b/i, what: "unfinished-work comment" },
];

function listFiles(): string[] {
  const output = execFileSync(
    "git",
    ["ls-files", "--cached", "--others", "--exclude-standard", "-z"],
    { cwd: root, encoding: "utf8" },
  );
  return output.split("\0").filter((path) => path !== "" && existsSync(resolve(root, path)));
}

function lineOf(text: string, index: number): number {
  return text.slice(0, index).split("\n").length;
}

const problems: string[] = [];
const files = listFiles();

for (const path of files) {
  if (suppressionFiles.some((pattern) => pattern.test(path))) {
    problems.push(`${path}: bulk suppression file; fix the findings instead`);
  }
  const name = basename(path);
  if (configFileNames.some((pattern) => pattern.test(name)) && !allowedConfigFiles.has(path)) {
    problems.push(
      `${path}: tool configuration outside the protected config files; ` +
        "change the existing configuration instead",
    );
  }

  if (path.endsWith(".py")) {
    const lines = readFileSync(resolve(root, path), "utf8").split("\n");
    lines.forEach((line, index) => {
      if (pyrightComment.test(line)) {
        problems.push(
          `${path}:${String(index + 1)}: pyright comment; ` +
            "exceptions belong in [tool.basedpyright] in backend/pyproject.toml",
        );
      }
    });
  }

  if (path.endsWith(".vue")) {
    const text = readFileSync(resolve(root, path), "utf8");
    for (const match of text.matchAll(htmlComment)) {
      const body = match[1] ?? "";
      for (const { pattern, what } of forbiddenInTemplateComment) {
        if (pattern.test(body)) {
          problems.push(`${path}:${String(lineOf(text, match.index))}: ${what}`);
        }
      }
    }
  }
}

for (const problem of problems) console.error(problem);
if (problems.length > 0) {
  console.error("See engineering/lint-rules.md for where exceptions belong.");
  process.exit(1);
}
console.log(`Suppressions OK: ${String(files.length)} files checked.`);
