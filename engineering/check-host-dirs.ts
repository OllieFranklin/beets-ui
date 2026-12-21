// Fails if a host folder that `just prod` would bind-mount does not exist.
// Docker creates a missing bind source (as root), so a mistyped
// CONFIG_HOST_DIR, MUSIC_HOST_DIR or INBOX_HOST_DIR would otherwise be
// mounted as a new empty folder. Rationale: engineering/architecture.md,
// "Data locations".
//
// Reads Compose's own resolved configuration, so values come from the
// environment and this checkout's .env exactly as `docker compose` sees them.
import { execFileSync } from "node:child_process";
import { statSync } from "node:fs";

const service = "app";

const config: unknown = JSON.parse(
  execFileSync("docker", ["compose", "--profile", "prod", "config", "--format", "json"], {
    encoding: "utf8",
  }),
);

const problems = bindSources(config, service).flatMap((source) =>
  isDirectory(source) ? [] : [`${source} does not exist or is not a folder`],
);

if (problems.length > 0) {
  for (const problem of problems) {
    console.error(`Host folder for ${service}: ${problem}.`);
  }
  console.error(
    "Check CONFIG_HOST_DIR, MUSIC_HOST_DIR and INBOX_HOST_DIR in .env or the environment.",
  );
  process.exit(1);
}

function isDirectory(path: string): boolean {
  return statSync(path, { throwIfNoEntry: false })?.isDirectory() ?? false;
}

function bindSources(config: unknown, name: string): string[] {
  const volumes = property(property(property(config, "services"), name), "volumes");
  if (!Array.isArray(volumes)) {
    return [];
  }
  return volumes.flatMap((volume: unknown) => {
    const source = property(volume, "source");
    return property(volume, "type") === "bind" && typeof source === "string" ? [source] : [];
  });
}

// An own property of a parsed JSON value, without trusting its shape.
function property(value: unknown, key: string): unknown {
  if (typeof value !== "object" || value === null) {
    return undefined;
  }
  const found: unknown = Object.getOwnPropertyDescriptor(value, key)?.value;
  return found;
}
