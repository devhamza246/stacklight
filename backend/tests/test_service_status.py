import json

import pytest

from app.service_status import report, state_of


@pytest.mark.parametrize("status, message, state", [
    (401, "invalid x-api-key", "key"),
    (403, "Your API key does not have permission", "key"),
    (402, "", "credit"),
    (400, "Your credit balance is too low to access the Anthropic API", "credit"),
    (400, "You have reached your specified API usage limits", "credit"),
    (404, "model: claude-x", "model"),
    (400, "max_tokens: too large", None),
    (429, "This request would exceed your rate limit", None),
    (529, "Overloaded", None),
    (None, "timed out", None),
])
def test_state_of_names_only_problems_hamza_can_fix(status, message, state):
    assert state_of(status, message) == state


def test_report_writes_one_line_that_starts_with_the_marker(capfd):
    report("claude", "key")
    err = capfd.readouterr().err
    assert err.startswith("HOMELAB_ALERT ") and err.count("\n") == 1
    assert json.loads(err.removeprefix("HOMELAB_ALERT ")) == {"service": "claude", "state": "key"}


def test_report_is_silent_without_a_state(capfd):
    report("claude", None)
    assert capfd.readouterr().err == ""
