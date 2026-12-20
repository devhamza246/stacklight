"""Static checks on the deployment files (no Docker needed)."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "ghcr.io/devhamza246/stacklight-app:${STACKLIGHT_IMAGE_TAG:-local}"


def compose() -> dict:
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text())


def test_compose_app_and_worker_share_one_ghcr_sha_tagged_image():
    s = compose()["services"]
    assert s["app"]["image"] == IMAGE
    assert s["worker"]["image"] == IMAGE  # one image, two commands
    for name in ("app", "worker"):
        assert "build" in s[name]  # the local-build fallback keeps working


def test_deploy_script_pulls_ci_image_then_falls_back_to_build():
    text = (ROOT / "deploy.sh").read_text()
    assert "STACKLIGHT_IMAGE_MODE" in text
    assert "git rev-parse HEAD" in text
    assert "git diff --quiet" in text  # a dirty checkout never claims a CI image
    assert "-p stacklight-demo" in text
    assert "--no-build" in text and "up -d --build --wait" in text
    assert text.index("--no-build") < text.index("up -d --build --wait")
    assert (ROOT / "deploy.sh").stat().st_mode & 0o111


def test_ci_pushes_only_scanned_image_from_main():
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert "image:" in ci and "backend/Dockerfile" in ci
    assert 'exit-code: "1"' in ci  # CRITICAL gate stays blocking
    assert "ghcr.io/devhamza246/stacklight-app:${{ github.sha }}" in ci
    assert ci.index("Gate ") < ci.index("Push ")
    assert "refs/heads/main" in ci[ci.index("Push "):]
