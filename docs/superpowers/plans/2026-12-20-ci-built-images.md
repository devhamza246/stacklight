# Stacklight CI-built images Implementation Plan

> **For agentic workers:** use superpowers:executing-plans.

**Goal:** Server deploys pull the scanned image CI built for the commit instead of building (CPU torch) on the NUC.

**Architecture:** CI `image` job builds `backend/Dockerfile` (React build + API, buildx GHA cache), Trivy CRITICAL gate (blocking), pushes `ghcr.io/devhamza246/stacklight-app:<sha>` on main only. Compose names that image with `${STACKLIGHT_IMAGE_TAG:-local}` (app and worker share it). `deploy.sh` pulls the checkout's HEAD sha and runs `up --no-build`; pull failure, dirty tree, or `STACKLIGHT_IMAGE_MODE=build` falls back to the old `--build`.

**Same pattern as:** docsift PR 13, shortlist PR 23, dossier PR 13.

## Global Constraints
- No new dependencies, no migrations, no registry credentials touched, tests not disabled.
- `deploy.sh` keeps project name `stacklight-demo`, `.env`/`deploy.env`/override layering and `--wait`.

## Review Focus
- Image missing for HEAD (CI not finished): falls back to build.
- Uncommitted changes in the server checkout: falls back.
- App and worker must run the same image.

### Task 1: Tests first (`backend/tests/test_deploy_files.py`)
- [ ] compose images, deploy.sh pull path before build fallback, CI gate before push, push only on main.

### Task 2: Implement compose, deploy.sh, ci.yml, docs/deploy.md
- [ ] `pytest tests/test_deploy_files.py`, `docker compose config -q`, `bash -n deploy.sh`.

### Task 3: PR, CI green, merge, rollback tag, deploy, smoke check, timings.
