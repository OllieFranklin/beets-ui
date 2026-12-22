// The production image's entry point, observed from outside its containers:
// which user the app runs as, which values of PUID and PGID stop it, how it
// shuts down, and which data-area folders it gives to the chosen user.
// Rationale: engineering/production-image.md#startup.
//
// Run by `just test-image` against this checkout's image (`just build`). Every
// container and volume carries a label unique to the run, and is removed
// afterwards, so runs never touch another instance's resources.
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { randomUUID } from "node:crypto";
import { after, before, describe, test } from "node:test";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

const label = `beets-ui-image-test=${randomUUID()}`;
const imageUser = { uid: 10001, gid: 10001 };
const chosenUser = { uid: 1234, gid: 5678 };
const chosenUserEnvironment = { PUID: "1234", PGID: "5678" };

let image = "";

interface Result {
  code: number;
  stdout: string;
  stderr: string;
}

// Runs docker and returns its result, whatever its exit code.
async function docker(...args: string[]): Promise<Result> {
  try {
    const { stdout, stderr } = await execFileAsync("docker", args, {
      encoding: "utf8",
      // Kills the docker client, not a container: `after` removes those.
      timeout: 60_000,
    });
    return { code: 0, stdout, stderr };
  } catch (error: unknown) {
    if (error instanceof Error && "code" in error && typeof error.code === "number") {
      const output = (name: string): string => {
        const value: unknown = Object.getOwnPropertyDescriptor(error, name)?.value;
        return typeof value === "string" ? value : "";
      };
      return { code: error.code, stdout: output("stdout"), stderr: output("stderr") };
    }
    throw error;
  }
}

// Runs docker and returns its standard output, failing the test if it fails.
async function dockerOk(...args: string[]): Promise<string> {
  const result = await docker(...args);
  assert.equal(result.code, 0, `docker ${args.join(" ")} failed:\n${result.stderr}`);
  return result.stdout.trim();
}

interface Start {
  environment?: Record<string, string>;
  user?: string;
  // `docker run --mount` values.
  mounts?: string[];
  // Capabilities to drop.
  capDrop?: string[];
}

function runOptions({ environment = {}, user, mounts = [], capDrop = [] }: Start): string[] {
  return [
    "--label",
    label,
    ...Object.entries(environment).flatMap(([name, value]) => ["--env", `${name}=${value}`]),
    ...(user === undefined ? [] : ["--user", user]),
    ...mounts.flatMap((mount) => ["--mount", mount]),
    ...capDrop.flatMap((capability) => ["--cap-drop", capability]),
  ];
}

// Starts a container from the image and waits until Uvicorn has started.
async function startApp(options: Start = {}): Promise<string> {
  const container = await dockerOk("run", "--detach", ...runOptions(options), image);
  const deadline = Date.now() + 30_000;
  for (;;) {
    const output = await logs(container);
    if (output.includes("Application startup complete")) {
      return container;
    }
    const running = await dockerOk("inspect", "--format", "{{.State.Running}}", container);
    if (running !== "true" || Date.now() > deadline) {
      throw new Error(`The app did not start:\n${output}`);
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
}

// Starts a container from the image and waits for it to exit.
async function runToExit(options: Start): Promise<{ code: number; logs: string }> {
  const container = await dockerOk("run", "--detach", ...runOptions(options), image);
  const code = Number(await dockerOk("wait", container));
  return { code, logs: await logs(container) };
}

async function logs(container: string): Promise<string> {
  const result = await docker("logs", container);
  return result.stdout + result.stderr;
}

interface Process {
  uid: number[];
  gid: number[];
  groups: number[];
  command: string[];
}

// PID 1 of the container: its user, groups and command line.
async function processOne(container: string): Promise<Process> {
  const status = await dockerOk("exec", container, "cat", "/proc/1/status");
  const ids = (field: string): number[] => {
    const line = status.split("\n").find((candidate) => candidate.startsWith(`${field}:`));
    assert.ok(line !== undefined, `No ${field} in /proc/1/status:\n${status}`);
    return line
      .slice(field.length + 1)
      .trim()
      .split(/\s+/)
      .filter((id) => id !== "")
      .map(Number);
  };
  const commandLine = await dockerOk("exec", container, "cat", "/proc/1/cmdline");
  return {
    uid: ids("Uid"),
    gid: ids("Gid"),
    groups: ids("Groups"),
    command: commandLine.split("\0").filter((part) => part !== ""),
  };
}

// The real, effective, saved and filesystem ids, which all match.
function allFour({ uid, gid }: { uid: number; gid: number }): Pick<Process, "uid" | "gid"> {
  return { uid: [uid, uid, uid, uid], gid: [gid, gid, gid, gid] };
}

async function owner(container: string, path: string): Promise<string> {
  return dockerOk("exec", container, "stat", "--format", "%u:%g", path);
}

// A new named volume, as the image's /music folder fills it when first
// mounted, then changed by `script`, run as root. Docker fills an empty volume
// again, owner included, each time it is mounted, so `script` must leave
// something in it.
async function musicVolume(script: string): Promise<string> {
  const volume = await dockerOk("volume", "create", "--label", label);
  await dockerOk(
    "run",
    "--rm",
    "--label",
    label,
    "--user",
    "root",
    "--entrypoint",
    "sh",
    "--mount",
    `type=volume,source=${volume},target=/music`,
    image,
    "-c",
    script,
  );
  return volume;
}

before(async () => {
  // This checkout's image, as `just build` tags it.
  image = await dockerOk("compose", "--profile", "prod", "config", "--images", "app");
});

after(async () => {
  const containers = await dockerOk("ps", "--all", "--quiet", "--filter", `label=${label}`);
  if (containers !== "") {
    await dockerOk("rm", "--force", "--volumes", ...containers.split(/\s+/));
  }
  const volumes = await dockerOk("volume", "ls", "--quiet", "--filter", `label=${label}`);
  if (volumes !== "") {
    await dockerOk("volume", "rm", ...volumes.split(/\s+/));
  }
});

// describe() and test() return promises that the runner itself waits for.
void describe("the production image's entry point", { concurrency: true, timeout: 60_000 }, () => {
  void test("runs the app as the image's user, with no supplementary groups, without PUID and PGID", async () => {
    const container = await startApp();

    const app = await processOne(container);
    assert.deepEqual({ uid: app.uid, gid: app.gid }, allFour(imageUser));
    assert.deepEqual(app.groups, []);
    assert.match(await logs(container), /running as uid 10001 and gid 10001/);
  });

  void test("runs the app as PUID and PGID, with no supplementary groups", async () => {
    const container = await startApp({ environment: chosenUserEnvironment });

    const app = await processOne(container);
    assert.deepEqual({ uid: app.uid, gid: app.gid }, allFour(chosenUser));
    assert.deepEqual(app.groups, []);
    assert.match(await logs(container), /running as uid 1234 and gid 5678/);
  });

  void test("treats empty PUID and PGID as unset", async () => {
    const container = await startApp({ environment: { PUID: "", PGID: "" } });

    const app = await processOne(container);
    assert.deepEqual({ uid: app.uid, gid: app.gid }, allFour(imageUser));
  });

  void test("runs Uvicorn as PID 1, which shuts down gracefully when the container is stopped", async () => {
    const container = await startApp({ environment: chosenUserEnvironment });

    const app = await processOne(container);
    assert.match(app.command[1] ?? "", /\/uvicorn$/);

    const started = Date.now();
    await dockerOk("stop", "--timeout", "15", container);
    const seconds = (Date.now() - started) / 1000;

    // Docker sends SIGKILL after the timeout, which exits 137.
    assert.equal(await dockerOk("inspect", "--format", "{{.State.ExitCode}}", container), "0");
    assert.ok(seconds < 10, `docker stop took ${String(seconds)} s`);
    assert.match(await logs(container), /Finished server process \[1\]/);
  });

  for (const [name, value] of [
    ["PUID", "0"],
    ["PGID", "0"],
    ["PUID", "-1"],
    ["PGID", "-1000"],
    ["PUID", "abc"],
    ["PGID", "1.5"],
    ["PUID", "2147483648"],
  ] as const) {
    void test(`refuses to start with ${name}=${value}, naming the variable`, async () => {
      const { code, logs: output } = await runToExit({ environment: { [name]: value } });

      assert.equal(code, 1);
      assert.ok(
        output.includes(`${name} must be a whole number from 1 to 2147483647, not '${value}'`),
        output,
      );
      assert.doesNotMatch(output, /Started server process/);
    });
  }

  void test("accepts the largest PUID and PGID", async () => {
    const container = await startApp({ environment: { PUID: "2147483647", PGID: "2147483647" } });

    const app = await processOne(container);
    assert.deepEqual({ uid: app.uid, gid: app.gid }, allFour({ uid: 2147483647, gid: 2147483647 }));
  });

  void test("started as another user, runs the app as that user and warns that PUID and PGID are ignored", async () => {
    const container = await startApp({ user: "4321:4321", environment: chosenUserEnvironment });

    const app = await processOne(container);
    assert.deepEqual({ uid: app.uid, gid: app.gid }, allFour({ uid: 4321, gid: 4321 }));
    assert.match(await logs(container), /warning: PUID and PGID are ignored/);
  });

  void test("started as another user without PUID and PGID, gives no warning", async () => {
    const container = await startApp({ user: "4321:4321" });

    const app = await processOne(container);
    assert.deepEqual({ uid: app.uid, gid: app.gid }, allFour({ uid: 4321, gid: 4321 }));
    assert.doesNotMatch(await logs(container), /warning/);
  });

  void test("gives a new named volume's folder to PUID and PGID", async () => {
    const config = await dockerOk("volume", "create", "--label", label);
    const music = await dockerOk("volume", "create", "--label", label);

    const container = await startApp({
      environment: chosenUserEnvironment,
      mounts: [
        `type=volume,source=${config},target=/config`,
        `type=volume,source=${music},target=/music`,
      ],
    });

    assert.equal(await owner(container, "/config"), "1234:5678");
    assert.equal(await owner(container, "/music"), "1234:5678");
  });

  void test("starts the app, with a warning, when a folder's owner cannot be changed", async () => {
    // Without CAP_CHOWN, root can still write the folder but not give it
    // away, as on some network mounts.
    const music = await dockerOk("volume", "create", "--label", label);

    const container = await startApp({
      environment: chosenUserEnvironment,
      mounts: [`type=volume,source=${music},target=/music`],
      capDrop: ["CHOWN"],
    });

    assert.equal(await owner(container, "/music"), "10001:10001");
    assert.match(
      await logs(container),
      /warning: could not give the empty folder \/music to uid 1234 and gid 5678/,
    );
    const app = await processOne(container);
    assert.deepEqual({ uid: app.uid, gid: app.gid }, allFour(chosenUser));
  });

  void test("leaves a folder with something in it, and what is in it, with their owner", async () => {
    const music = await musicVolume("touch /music/existing && chown 10001:10001 /music/existing");

    const container = await startApp({
      environment: chosenUserEnvironment,
      mounts: [`type=volume,source=${music},target=/music`],
    });

    assert.equal(await owner(container, "/music"), "10001:10001");
    assert.equal(await owner(container, "/music/existing"), "10001:10001");
  });

  void test("leaves an empty folder that another user owns with its owner", async () => {
    // Empty and owned by root, like a host folder that Docker created. Unlike
    // a named volume, Docker does not fill it from the image.
    const container = await startApp({
      environment: chosenUserEnvironment,
      mounts: ["type=tmpfs,target=/music"],
    });

    assert.equal(await owner(container, "/music"), "0:0");
  });
});
