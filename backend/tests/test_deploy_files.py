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


def test_dependencies_are_locked_with_hashes():
    import re
    import tomllib

    backend = ROOT / "backend"
    lock = (backend / "requirements.lock").read_text()
    pinned = set(re.findall(r"^([a-z0-9._-]+)(?:\[[^\]]*\])?==", lock, re.M))
    for dep in tomllib.loads((backend / "pyproject.toml").read_text())["project"]["dependencies"]:
        assert re.match(r"[A-Za-z0-9._-]+", dep)[0].lower() in pinned, f"{dep}: run `make lock`"
    assert "--require-hashes -r requirements.lock" in (backend / "Dockerfile").read_text()


def test_ci_actions_are_pinned_by_commit_and_image_waits_for_tests():
    import re

    text = (ROOT / ".github/workflows/ci.yml").read_text()
    uses = re.findall(r"uses: \S+@(\S+)", text)
    assert uses and all(re.fullmatch(r"[0-9a-f]{40}", ref) for ref in uses)
    assert yaml.safe_load(text)["jobs"]["image"]["needs"] == ["backend", "frontend", "e2e"]


def test_idle_batch_services_are_opt_in_and_logs_are_bounded():
    s = compose()["services"]
    assert s["worker"]["profiles"] == s["redis"]["profiles"] == ["batch"]
    assert "redis" not in s["app"]["depends_on"]
    assert all(svc["logging"]["options"]["max-size"] == "10m" for svc in s.values())
