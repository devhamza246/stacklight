#!/usr/bin/env bash
# Deploy/update the demo as its own compose project: ./deploy.sh [extra `up` args]
#
# Reads secrets from .env. Two optional, git-ignored files layer on top when present:
#   deploy.env                   non-secret production overrides (port, spend cap, rate limit, TRUST_PROXY_HEADERS)
#   docker-compose.override.yml  extra networks, e.g. attaching the app to a reverse proxy / tunnel network
# See docs/deploy.md. Without them this is just `docker compose up` under the project name stacklight-demo.
set -euo pipefail
cd "$(dirname "$0")"

args=(-p stacklight-demo)
[[ -f .env ]] && args+=(--env-file .env)
[[ -f deploy.env ]] && args+=(--env-file deploy.env)
args+=(-f docker-compose.yml)
[[ -f docker-compose.override.yml ]] && args+=(-f docker-compose.override.yml)

# Prefer the image CI built, scanned and pushed for this exact commit (ghcr.io/devhamza246/stacklight-app:<sha>;
# needs `docker login ghcr.io` on this host). Anything that stops that (not logged in, CI has not published the
# commit yet, a dirty checkout, STACKLIGHT_IMAGE_MODE=build) falls back to building from the checkout.
pull_ci_image() {
  [[ "${STACKLIGHT_IMAGE_MODE:-pull}" != build ]] || return 1
  git diff --quiet HEAD 2>/dev/null || return 1   # local edits: the SHA tag would not match this code
  sha=$(git rev-parse HEAD 2>/dev/null) || return 1
  STACKLIGHT_IMAGE_TAG="$sha" docker compose "${args[@]}" pull --quiet app || return 1
  docker image inspect "ghcr.io/devhamza246/stacklight-app:$sha" >/dev/null 2>&1 || return 1
}

if pull_ci_image; then
  echo "deploy.sh: deploying CI-built image for ${sha:0:12}"
  STACKLIGHT_IMAGE_TAG="$sha" exec docker compose "${args[@]}" up -d --no-build --wait "$@"
fi
echo "deploy.sh: CI image unavailable or disabled; building locally" >&2
STACKLIGHT_IMAGE_TAG=local exec docker compose "${args[@]}" up -d --build --wait "$@"
