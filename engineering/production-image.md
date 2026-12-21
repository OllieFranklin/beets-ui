# Production image

How beets-ui is packaged and distributed. Read this before changing the
`prod` or `prod-runtime` stages of `Dockerfile`, what the image contains, or
how it is distributed.

beets-ui is distributed as a Docker image that users run themselves. The
frontend and API share one origin, so no CORS configuration is needed and no
backend port is exposed separately.

- One image: the `prod` target in `Dockerfile`. FastAPI serves the built Vite
  assets with `StaticFiles` alongside `/api`.
- It runs as the non-root user `beets-ui` (uid 10001) and has a `HEALTHCHECK`
  on `/api/health`. Uvicorn runs as PID 1 in exec form, so SIGTERM triggers a
  graceful shutdown.
- It is configured by environment variables only, and depends on no
  Compose-only services. Its data lives in mounted folders
  ([data-locations.md](data-locations.md)).

Consequences and limitations:

- One artifact and one process, with no reverse-proxy configuration to
  maintain.
- uvicorn serves the static assets. That is adequate for a single-user
  self-hosted app, and an operator can put a reverse proxy in front.
- There is no SPA history fallback, because there is no client-side router.
  Unknown `/api/*` paths return JSON 404s, which a property test verifies.

Deferred until there is a requirement:

- the image release workflow, registry, versioning and multi-arch builds;
- PUID/PGID user mapping.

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
- **numpy.** Beets requires it through `lap`, and the importer will need it.
  beets-ui does not import it today, but excluding it would leave the image
  inconsistent with the lockfile.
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
