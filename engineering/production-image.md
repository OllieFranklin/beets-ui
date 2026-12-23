# Production image

How beets-ui is packaged and distributed. Read this before changing the
`prod` or `prod-runtime` stages of `Dockerfile`, what the image contains, or
how it is distributed.

beets-ui is distributed as a Docker image that users run themselves. The
frontend and API share one origin, so no CORS configuration is needed and no
backend port is exposed separately.

- One image: the `prod` target in `Dockerfile`. FastAPI serves the built Vite
  assets with `StaticFiles` alongside `/api`.
- It runs the app as a non-root user, by default `beets-ui` (uid and gid
  10001), or the user and group set by `PUID` and `PGID`
  ([Startup](#startup)). It has a `HEALTHCHECK` on `/api/health`. Uvicorn
  runs as PID 1, so SIGTERM triggers a graceful shutdown.
- It is configured by environment variables only, and depends on no
  Compose-only services. Its data lives in mounted folders
  ([data-locations.md](data-locations.md)).

Consequences and limitations:

- One artifact and one process, with no reverse-proxy configuration to
  maintain.
- uvicorn serves the static assets. That is adequate for a single-user
  self-hosted app, and an operator can put a reverse proxy in front.
- A page loaded at a path outside `/api` gets `index.html`, for the
  client-side router ([frontend.md](frontend.md#routing)). Unknown `/api/*`
  paths return JSON 404s, which a property test verifies.

Deferred until there is a requirement:

- the image release workflow, registry, versioning and multi-arch builds.

## Startup

Operators run the image against their own folders, owned by their own user,
which uid 10001 usually cannot write. `PUID` and `PGID` choose the user and
group the app runs as, as in most self-hosted media images, so operators
neither change who owns their folders nor work out `docker run --user`.

- The image starts as root. Its entry point, `backend/docker-entrypoint.sh`,
  is the only part of the app's startup that runs as root, and the app
  itself never does. It
  reads `PUID` and `PGID`, each defaulting to the `beets-ui` user's id when
  unset or empty, and refuses to start, naming the variable, unless each is a
  whole number from 1 to 2147483647. 0 is refused, so the app never runs as
  root.
- It gives a data area's top folder to that user and group only when the
  folder is as Docker fills a new named volume from the image: empty and
  owned by the `beets-ui` user. So `just prod`'s default volumes work with
  `PUID` set. A host folder in that state is given away too; the script
  cannot tell the two apart. Any other folder, such as one Docker created
  as root, keeps its owner, and nothing inside a data area
  ([data-locations.md](data-locations.md)) changes owner or permissions. The
  inbox's folder is never given away: the app only reads it, and the
  image's is readable by anyone. If the owner cannot be changed, it logs a
  warning and starts the app anyway, which then reports a folder it cannot
  write.
- It logs the uid and gid, then `exec`s `setpriv` with those ids and no
  supplementary groups, which `exec`s Uvicorn. Uvicorn therefore replaces
  both as PID 1 and receives SIGTERM from `docker stop`.
- Started as a non-root user (`docker run --user`, or a platform that sets
  the user), it cannot switch user, so it runs the app as that user, and
  logs a warning if `PUID` or `PGID` is set.
- The entry point is a POSIX shell script because it only switches user:
  `setpriv` is in Debian's essential `util-linux`, so it needs no new
  package. It lives under `backend/` because `.dockerignore` admits only
  `backend/`, `frontend/` and `e2e/` to the build.
- `just test-image` runs `e2e/image/entrypoint.test.ts` against the built
  image: who the app runs as, each refusal, `--user`, a graceful
  `docker stop`, and which folders change owner.
  `e2e/tests/api/user-mapping.spec.ts` imports through an app run with `PUID`
  and `PGID`, and checks that the user owns the files written.

Consequences and limitations:

- `docker exec` and the healthcheck run as root by default, since the image's
  user is root. Pass `--user` to `docker exec` to act as the app.
- The script has no linter in the toolchain; the tests above are its only
  check.
- `HOME` is root's (`/root`), which the app cannot read. Neither beets-ui nor
  its Beets configuration uses it ([beets.md](beets.md#configuration)).

## Image size

The image is 249 MB uncompressed and 80 MB compressed (measured 2026-12-21,
x86-64). It was 336 MB and 105 MB before the removals below. The main
contributors are the virtualenv (95 MB, of which numpy and `numpy.libs` are
52 MB), Debian `trixie-slim` (88 MB) and the standalone Python runtime
(67 MB).

The `prod-runtime` stage removes what the running app never uses, before
`prod` copies `/opt/python` and `/opt/venv`. The development and e2e images
are unaffected. Each removal saves:

| Removed                                                                                                                                                                       | Uncompressed | Compressed |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------ | ---------- |
| From the standalone Python: pip, `ensurepip`, Tcl/Tk with `tkinter` and `_tkinter`, `idlelib`, `turtle`, `turtledemo`, `include/` (C headers), `share/` (man pages, terminfo) | 43.7 MB      | 12.5 MB    |
| `libpython3.15.so` and `libpython3.so`: the interpreter has libpython linked in statically, and no installed extension module links the shared library                        | 24.2 MB      | 7.5 MB     |
| `tests` directories of installed dependencies (numpy, `lap`, certifi)                                                                                                         | 18.8 MB      | 5.5 MB     |

Kept, on purpose:

- **Bytecode.** The precompiled `.pyc` files (35 MB, 11 MB compressed) stay.
  Without them, because the image sets `PYTHONDONTWRITEBYTECODE=1`, every
  start compiles in memory: importing the app took a median of 1.07 s instead
  of 0.29 s, and a container took 1.6 s instead of 0.7 s to answer
  `/api/health`.
- **numpy.** Beets' autotagger imports it, with `lap`, to match an album's
  files to a release's tracks, so every import needs it.
- **Debug symbols.** The Python that uv installs already has no debug
  sections; of the dependencies, only the `yaml` and `lap` extension modules
  carry some (about 3 MB). Stripping every shared library would save about
  10 MB, but it needs binutils in a build stage, and `strip` can corrupt the
  patchelf-modified libraries that wheels ship (such as numpy's OpenBLAS).
- **The base image.** A distroless base would save about 60 MB but leaves no
  shell for debugging and changes what Dependabot tracks.

To measure the image, build it under a fixed tag and read its sizes and
contributors:

```sh
docker build --target prod -t beets-ui:size .
docker image inspect beets-ui:size --format '{{.Size}}'                       # compressed bytes
docker run --rm --user root --entrypoint du beets-ui:size -sx --block-size=1 /  # uncompressed bytes
docker history beets-ui:size                                                  # uncompressed size of each layer
docker run --rm --entrypoint du beets-ui:size -s --si /opt/python /opt/venv /opt/beets-ui/static
```

`docker image inspect` reports the compressed size only with Docker's
containerd image store, the default in Docker Desktop. With the classic store
it reports the uncompressed size. With the containerd store, the SIZE that
`docker image ls` shows is the unpacked layers plus the compressed blobs
(441 MB before these removals), so do not compare it with either figure.
