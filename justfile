# Command interface for humans, agents and CI. Recipes coordinate existing
# tools; they do not wrap them. Only `format` and `gen-api` modify files.
#
#   just check    fast feedback while implementing
#   just verify   everything CI runs, before submitting changes

set dotenv-load := true
set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# Instances are isolated by Compose project name. Default: derived from this
# checkout's path, so two checkouts never share containers or networks.
export COMPOSE_PROJECT_NAME := env("COMPOSE_PROJECT_NAME", "beets-ui-" + replace_regex(sha256(justfile_directory()), '^(.{8}).*$', '$1'))

# List recipes.
default:
    @just --list --unsorted

# Install all dependencies from the committed lockfiles.
setup:
    pnpm install --frozen-lockfile
    uv sync --directory backend --locked

# Ctrl+C exits non-zero (indistinguishable from a real failure on Windows), so
# the exit code is kept but just's redundant failure message is suppressed.
[doc("Run the development stack with hot reload (Ctrl+C to stop watching).")]
[no-exit-message]
dev:
    docker compose --profile dev up --build --watch

# Run the production image in the background and wait until it is healthy.
prod:
    docker compose --profile prod up --build --detach --wait

# Stop and remove this instance's containers and network.
stop:
    docker compose --profile dev --profile prod down --remove-orphans

# Rewrite source files to the project's formatting.
format:
    uv run --directory backend --locked ruff format
    uv run --directory backend --locked ruff check --select I --fix
    pnpm exec prettier --write .

# Check formatting without modifying files.
format-check:
    uv run --directory backend --locked ruff format --check
    pnpm exec prettier --check .

lint:
    uv run --directory backend --locked ruff check --no-fix --ignore-noqa
    pnpm exec eslint --flag unstable_native_nodejs_ts_config --max-warnings 0 .

typecheck:
    uv run --directory backend --locked basedpyright
    pnpm --dir frontend exec vue-tsc --build
    pnpm --dir e2e exec tsc --project .
    pnpm exec tsc --project .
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

# Browser acceptance tests against the production image, in a throwaway
# Compose project with no published ports. Safe alongside running instances.
[unix]
[script("bash")]
test-e2e:
    set -euo pipefail
    project="beets-ui-e2e-{{ uuid() }}"
    trap 'docker compose --project-name "$project" --profile e2e down --remove-orphans --rmi local' EXIT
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
        docker compose --project-name $project --profile e2e down --remove-orphans --rmi local
    }
    exit $code

# Fail if AGENTS.md is over its size limit, a document in engineering/ is not
# in its index, or AGENTS.md, README.md or engineering/ has a broken link.
# See engineering/agent-instructions.md.
check-agent-docs:
    node engineering/agents/check-agent-docs.ts

# Fail on suppressions and config overrides the tools cannot be set to refuse.
# See engineering/lint-rules.md.
check-suppressions:
    node engineering/check-suppressions.ts

# Fast checks for frequent use while implementing.
check: lint check-suppressions typecheck test check-api check-agent-docs

# Everything CI runs. Run before submitting changes.
verify: format-check check audit build test-e2e
