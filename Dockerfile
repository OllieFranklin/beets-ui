# syntax=docker/dockerfile:1
#
# Targets:
#   backend-dev, frontend-dev  development servers (see compose.yaml)
#   e2e                        Playwright runner
#   prod                       the self-contained, distributable application image
#
# Tool versions come from mise.toml and backend/.python-version; base images are
# pinned by digest. See engineering/toolchain.md.

FROM jdxcode/mise:2026.12.14@sha256:68ceb7211167d149314203a33d18f004085412d61b0187b2923b564b43586ea7 AS mise

FROM debian:trixie-slim@sha256:353279db7fe205451ab3aaf24621c31ce51c344b72fc8a1e9e8003dc03833747 AS debian

# --- Toolchains ---------------------------------------------------------------

FROM debian AS tools
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY --from=mise /usr/local/bin/mise /usr/local/bin/mise
ENV MISE_DATA_DIR=/opt/mise \
    MISE_CACHE_DIR=/tmp/mise-cache \
    MISE_TRUSTED_CONFIG_PATHS=/workspace \
    MISE_YES=1 \
    PATH=/opt/mise/shims:$PATH
WORKDIR /workspace
COPY mise.toml ./

FROM tools AS node-tools
RUN apt-get update \
 && apt-get install -y --no-install-recommends libatomic1 \
 && rm -rf /var/lib/apt/lists/*
RUN mise install node pnpm && mise reshim

FROM tools AS python-tools
ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1
RUN mise install uv && mise reshim
COPY backend/.python-version backend/
RUN cd backend && uv python install

# --- Frontend -----------------------------------------------------------------

FROM node-tools AS frontend-deps
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
COPY frontend/package.json frontend/
COPY e2e/package.json e2e/
RUN pnpm install --frozen-lockfile --filter ./frontend

FROM frontend-deps AS frontend-dev
COPY frontend/ frontend/
WORKDIR /workspace/frontend
EXPOSE 5173
CMD ["pnpm", "exec", "vite"]

FROM frontend-deps AS frontend-build
COPY frontend/ frontend/
RUN pnpm --dir frontend exec vite build

# --- Backend ------------------------------------------------------------------

FROM python-tools AS backend-deps
COPY backend/pyproject.toml backend/uv.lock backend/
RUN cd backend && uv sync --locked --no-dev --no-install-project

FROM backend-deps AS backend-dev
COPY backend/ backend/
# Editable install: source synced by `docker compose watch` is picked up by --reload.
RUN cd backend && uv sync --locked --no-dev
WORKDIR /workspace/backend
EXPOSE 8000
CMD ["/opt/venv/bin/uvicorn", "beets_ui.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload", "--reload-dir", "src"]

FROM backend-deps AS backend-build
COPY backend/src backend/src
RUN cd backend && uv sync --locked --no-dev --no-editable

# --- End-to-end tests ---------------------------------------------------------

# The image tag must match the @playwright/test version in pnpm-lock.yaml;
# a mismatch fails loudly because the bundled browser revision is missing.
FROM mcr.microsoft.com/playwright:v1.66.0-noble@sha256:34fd38488e4367bb217f88795119f8f07eb2822ee8684d7f24d3430945319bbe AS e2e
COPY --from=mise /usr/local/bin/mise /usr/local/bin/mise
ENV MISE_DATA_DIR=/opt/mise \
    MISE_CACHE_DIR=/tmp/mise-cache \
    MISE_TRUSTED_CONFIG_PATHS=/workspace \
    MISE_YES=1 \
    PATH=/opt/mise/shims:$PATH
WORKDIR /workspace
COPY mise.toml ./
RUN mise install node pnpm && mise reshim
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
COPY frontend/package.json frontend/
COPY e2e/package.json e2e/
RUN pnpm install --frozen-lockfile --filter ./e2e
# Owned by pwuser, so that `just update-screenshots` can write new baselines
# next to the tests.
COPY --chown=pwuser e2e/ e2e/
RUN chown pwuser /workspace/e2e
USER pwuser
WORKDIR /workspace/e2e
CMD ["pnpm", "exec", "playwright", "test"]

# --- Production ---------------------------------------------------------------

# Removes what the running app never uses from the Python runtime and the
# virtualenv. Only `prod` copies from this stage. See
# engineering/production-image.md#image-size.
FROM backend-build AS prod-runtime
RUN py="$(dirname "$(dirname "$(readlink -f /opt/venv/bin/python)")")" \
 && stdlib="$(/opt/venv/bin/python -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')" \
 && rm -rf "$py"/include "$py"/share "$py"/bin/pip* "$py"/bin/idle3* \
           "$py"/lib/libpython3*.so* \
           "$py"/lib/libtcl* "$py"/lib/libtk* "$py"/lib/tcl* "$py"/lib/tk* "$py"/lib/itcl* "$py"/lib/thread* \
           "$stdlib"/site-packages/pip "$stdlib"/site-packages/pip-* \
           "$stdlib"/ensurepip "$stdlib"/idlelib "$stdlib"/tkinter "$stdlib"/turtledemo \
           "$stdlib"/turtle.py "$stdlib"/__pycache__/turtle.* "$stdlib"/lib-dynload/_tkinter.* \
 && find /opt/venv -type d -name tests -prune -exec rm -rf {} +

FROM debian AS prod
# /config, /music and /inbox are the data areas, mount points for the
# operator's folders (see engineering/data-locations.md). They are
# not declared with VOLUME, which would leave an anonymous volume behind for
# every container run without mounts.
RUN groupadd --system --gid 10001 beets-ui \
 && useradd --system --uid 10001 --gid beets-ui --no-create-home --shell /usr/sbin/nologin beets-ui \
 && install --directory --owner=beets-ui --group=beets-ui /config /music /inbox
COPY --from=prod-runtime /opt/python /opt/python
COPY --from=prod-runtime /opt/venv /opt/venv
COPY --from=frontend-build /workspace/frontend/dist /opt/beets-ui/static
COPY --chmod=755 backend/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BEETS_UI_STATIC_DIR=/opt/beets-ui/static \
    BEETS_UI_CONFIG_DIR=/config \
    BEETS_UI_MUSIC_DIR=/music \
    BEETS_UI_INBOX_DIR=/inbox
# Starts as root, only so that the entry point can run the app as the user and
# group chosen with PUID and PGID (default: beets-ui). The app never runs as
# root. See engineering/production-image.md#startup.
USER root
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
# Exec form, and the entry point execs the command: uvicorn is PID 1 and
# receives SIGTERM directly for graceful shutdown.
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "beets_ui.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "10"]
