# Command interface for humans, agents and CI. Recipes coordinate existing
# tools; they do not wrap them. Only `format`, `gen-api` and
# `update-screenshots` modify files.
#
#   just check    fast feedback while implementing
#   just verify   everything CI runs, before submitting changes
#
# `[parallel]` runs a recipe's dependencies at the same time. A failed one
# exits non-zero and is named ("recipe `lint` failed"), once every other one
# has finished, so each still cleans up after itself. Their output
# interleaves. See engineering/toolchain.md#the-gate.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# No `set dotenv-load`: just would also search parent directories, so a Claude
# Code worktree (under .claude/worktrees/) would load the main checkout's .env
# and its fixed ports. Docker Compose reads this checkout's own .env instead.
dotenv := justfile_directory() / ".env"
dotenv_text := if path_exists(dotenv) == "true" { read(dotenv) } else { "" }

# Instances are isolated by Compose project name, always derived from this
# checkout's path, so two checkouts or worktrees never share containers or
# networks. Setting it is refused rather than silently ignored.
# See engineering/architecture.md#instance-isolation.
export COMPOSE_PROJECT_NAME := if env("COMPOSE_PROJECT_NAME", "") != "" { error("COMPOSE_PROJECT_NAME is derived from the checkout path: remove it from the environment") } else if dotenv_text =~ '(?m)^\s*(export\s+)?COMPOSE_PROJECT_NAME\s*=' { error("COMPOSE_PROJECT_NAME is derived from the checkout path: remove it from .env") } else { "beets-ui-" + replace_regex(sha256(justfile_directory()), '^(.{8}).*$', '$1') }

# List recipes.
default:
    @just --list --unsorted

# Install all dependencies from the committed lockfiles.
setup:
    pnpm install --frozen-lockfile
    uv sync --directory backend --locked

# Starts detached so the published URL can be printed (unless DEV_PORT is
# set, Docker picks a free port), then watches for changes. Ctrl+C exits
# non-zero (indistinguishable from a real failure on Windows), so the exit code
# is kept but just's redundant failure message is suppressed.
[doc("Run the development stack, print its address and hot reload (Ctrl+C stops watching; just stop stops the stack).")]
[no-exit-message]
dev:
    docker compose --profile dev up --build --detach --wait
    @docker compose --profile dev ps frontend --format 'http://{{{{(index .Publishers 0).URL}}:{{{{(index .Publishers 0).PublishedPort}}'
    docker compose --profile dev watch --no-up

# Replace this instance's development library with a fresh demo library, and
# empty its music folder of earlier imports' copies. A running `just dev`
# stack reads the new library on its next request. The demo inbox is never
# written, so it is kept.
reseed:
    docker compose --profile dev run --build --rm seed --replace /config
    docker compose --profile dev run --rm --no-deps --entrypoint find backend /music -mindepth 1 -delete

# Run the production image in the background, wait until it is healthy and
# print its URL. Refuses a host folder from .env that does not exist, which
# Docker would otherwise create (engineering/data-locations.md).
prod:
    node engineering/check-host-dirs.ts
    docker compose --profile prod up --build --detach --wait
    @docker compose --profile prod ps app --format 'http://{{{{(index .Publishers 0).URL}}:{{{{(index .Publishers 0).PublishedPort}}'

# List this instance's containers and their published addresses.
ps:
    docker compose --profile dev --profile prod ps

# Stop and remove this instance's containers and network. Volumes, and so the
# development library and `just prod`'s data, are kept.
stop:
    docker compose --profile dev --profile prod down --remove-orphans

# Rewrite source files to the project's formatting. In the frontend, ESLint
# applies only its "layout" fixes, which never change behaviour: class lists
# (engineering/kit-rules.md), the order of Vue's macros and the first
# attribute's line break. It exits non-zero while any other lint problem
# remains, which `just lint` reports, so that doesn't stop formatting.
format:
    uv run --directory backend --locked ruff format
    uv run --directory backend --locked ruff check --select I --fix
    -pnpm exec eslint --flag unstable_native_nodejs_ts_config --fix --fix-type layout --quiet frontend/src
    pnpm exec prettier --write .

# Check formatting without modifying files.
format-check:
    uv run --directory backend --locked ruff format --check
    pnpm exec prettier --check .

lint:
    uv run --directory backend --locked ruff check --no-fix --ignore-noqa
    pnpm exec eslint --flag unstable_native_nodejs_ts_config --max-warnings 0 .

# Every type checker, at the same time.
[parallel]
typecheck: typecheck-backend typecheck-frontend typecheck-e2e typecheck-tooling typecheck-engineering

typecheck-backend:
    uv run --directory backend --locked basedpyright

typecheck-frontend:
    pnpm --dir frontend exec vue-tsc --build

typecheck-e2e:
    pnpm --dir e2e exec tsc --project .

# The root project: eslint.config.ts.
typecheck-tooling:
    pnpm exec tsc --project .

typecheck-engineering:
    pnpm exec tsc --project engineering

# Backend and frontend unit/component/property tests.
test:
    uv run --directory backend --locked pytest
    pnpm --dir frontend exec vitest run

# Regenerate openapi.json and the frontend API types from the backend.
gen-api:
    uv run --directory backend --locked beets-ui-openapi write ../openapi.json
    pnpm --dir frontend exec openapi-typescript ../openapi.json --output src/api/schema.d.ts

# Fail if the committed API contract or generated types are stale.
check-api:
    uv run --directory backend --locked beets-ui-openapi check ../openapi.json
    pnpm --dir frontend exec openapi-typescript ../openapi.json --output src/api/schema.d.ts --check

# Known-vulnerability scan of all locked dependencies (needs network).
audit:
    uv audit --directory backend --locked --preview-features audit-command
    pnpm audit

# Build the production image for this instance.
build:
    docker compose --profile prod build app

# Tests of the production image's containers: the user the app runs as
# (PUID, PGID), startup refusals, graceful shutdown and the data areas' owners.
# Runs containers from this instance's image with no published ports, and
# removes them and their volumes afterwards.
test-image: build
    node --test "e2e/image/*.test.ts"

# Browser acceptance tests against the production image, on a freshly seeded
# library, in a throwaway Compose project with no published ports. Safe
# alongside running instances. Its containers, network, images and volumes
# are removed afterwards, also on failure.
[unix]
[script("bash")]
test-e2e:
    set -euo pipefail
    project="beets-ui-e2e-{{ uuid() }}"
    trap 'docker compose --project-name "$project" --profile e2e down --remove-orphans --rmi local --volumes' EXIT
    docker compose --project-name "$project" --profile e2e run --build --rm e2e

[windows]
[extension(".ps1")]
[script("powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File")]
test-e2e:
    $project = "beets-ui-e2e-{{ uuid() }}"
    try {
        docker compose --project-name $project --profile e2e run --build --rm e2e
        $code = $LASTEXITCODE
    } finally {
        docker compose --project-name $project --profile e2e down --remove-orphans --rmi local --volumes
    }
    exit $code

# Rewrite the kit page's screenshot baselines that no longer match, in the
# same container and against the same image as `just test-e2e`, then copy
# them into e2e/tests/. Review the changed images before committing them.
# See engineering/frontend.md#screenshots.
[unix]
[script("bash")]
update-screenshots:
    set -euo pipefail
    project="beets-ui-e2e-{{ uuid() }}"
    trap 'docker rm --force "$project-update" >/dev/null 2>&1 || true; docker compose --project-name "$project" --profile e2e down --remove-orphans --rmi local --volumes' EXIT
    docker compose --project-name "$project" --profile e2e run --build --name "$project-update" e2e pnpm exec playwright test --update-snapshots=changed tests/kit.spec.ts
    mkdir -p e2e/tests/kit.spec.ts-snapshots
    docker cp "$project-update:/workspace/e2e/tests/kit.spec.ts-snapshots/." e2e/tests/kit.spec.ts-snapshots

[windows]
[extension(".ps1")]
[script("powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File")]
update-screenshots:
    $project = "beets-ui-e2e-{{ uuid() }}"
    try {
        docker compose --project-name $project --profile e2e run --build --name "$project-update" e2e pnpm exec playwright test --update-snapshots=changed tests/kit.spec.ts
        $code = $LASTEXITCODE
        if ($code -eq 0) {
            New-Item -ItemType Directory -Force e2e/tests/kit.spec.ts-snapshots | Out-Null
            docker cp "${project}-update:/workspace/e2e/tests/kit.spec.ts-snapshots/." e2e/tests/kit.spec.ts-snapshots
            $code = $LASTEXITCODE
        }
    } finally {
        docker rm --force "$project-update" 2>$null | Out-Null
        docker compose --project-name $project --profile e2e down --remove-orphans --rmi local --volumes
    }
    exit $code

# Fail when the agent documents break a rule of their own. What it checks:
# engineering/agent-instructions.md#the-checks.
check-agent-docs:
    node engineering/agents/check-agent-docs.ts

# Fail when a document names a repository path that does not exist, or no
# longer matches a file it mirrors: CODEOWNERS, package.json's engines, or
# backend/src's modules. See engineering/agent-instructions.md#the-checks.
check-doc-drift:
    node engineering/agents/check-doc-drift.ts

# Fail on suppressions and config overrides the tools cannot be set to refuse.
# See engineering/lint-exceptions.md.
check-suppressions:
    node engineering/check-suppressions.ts

# Fail when a backend Python file is over its length limit.
# See engineering/backend.md#file-length.
check-file-length:
    node engineering/check-file-length.ts

# Fast checks for frequent use while implementing.
[parallel]
check: lint check-suppressions check-file-length typecheck test check-api check-agent-docs check-doc-drift

# Everything CI runs. Run before submitting changes.
[parallel]
verify: format-check check audit build test-image test-e2e
