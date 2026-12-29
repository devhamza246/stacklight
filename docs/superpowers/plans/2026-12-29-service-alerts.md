# Service alerts plan

**Goal:** Hamza gets a Slack message in #homelab-alerts when Claude stops accepting Stacklight's key, credit or model.

**Design:** made for all apps in one place. The app writes `HOMELAB_ALERT {"service": "claude", "state": "..."}` to its log after a real call.
Homelab reads the line, writes the text and posts it. The app has no webhook, secret or setting for this.

**Rules:** only Anthropic models. Nothing for rate limits, overload, timeouts or the app's own spend cap. Never free text, keys or visitor data in
the line. Visitors see the same as before.

- [x] Failing tests: `tests/test_service_status.py` (helper) and `tests/test_llm_client.py` (a local fake Claude server, so LiteLLM's own error mapping is tested)
- [x] `app/service_status.py`: the shared helper, unchanged. `app/llm/client.py`: report in `complete` and `stream`
- [x] Full backend suite, then the line in a real container's log
