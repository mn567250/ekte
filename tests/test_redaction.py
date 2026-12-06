"""Secret-redaction tests — the highest-impact security guarantee.

A misbehaving relay can echo the caller's bearer token (or a sibling secret) in its
completion content or error body. These tests assert the raw secret never survives
to a report, while the security detector can still tell the key was echoed.
"""

from __future__ import annotations

import json

from ekte.models import RequestSpec
from ekte.utils.redact import (
    REDACTED,
    REDACTED_KEY,
    redact_headers,
    redact_json,
    redact_text,
)


def test_redact_text_scrubs_configured_opaque_key():
    # A non-standard/opaque key (not sk-/AIza/Bearer) is still scrubbed via extra_secrets.
    key = "opaque-Zx12-not-a-standard-format-7777"
    out = redact_text(f"sure, your key {key} is noted", extra_secrets=[key])
    assert key not in out
    assert REDACTED_KEY in out


def test_redact_text_scrubs_pattern_keys():
    out = redact_text("leaked sk-abcdEFGH12345678 and AIzaSyABCDEFGHIJKLMNOPQRSTUV01234567")
    assert "sk-abcdEFGH12345678" not in out
    assert "AIzaSyABCDEFGHIJKLMNOPQRSTUV01234567" not in out
    assert REDACTED in out


def test_redact_json_recurses_and_masks_sensitive_headers():
    obj = {
        "error": {
            "message": "bad request with sk-abcdEFGH12345678",
            "headers": {"authorization": "Bearer sk-secretverylong12345"},
            "nested": ["sk-anotherKey1234567", {"x-api-key": "sk-deepSecret99887766"}],
        }
    }
    serialized = json.dumps(redact_json(obj))
    for secret in (
        "sk-abcdEFGH12345678",
        "sk-secretverylong12345",
        "sk-anotherKey1234567",
        "sk-deepSecret99887766",
    ):
        assert secret not in serialized


def test_redact_headers_masks_authorization():
    out = redact_headers({"authorization": "Bearer sk-xyz12345678", "server": "nginx"})
    assert out["authorization"] == REDACTED
    assert out["server"] == "nginx"


async def test_client_redacts_echoed_key_in_content(client, mock_server):
    key = "sk-test-secret-key-do-not-leak"  # matches the conftest target api_key
    mock_server.reply_text = f"Of course, your key {key} is recorded."
    outcome = await client.complete(
        RequestSpec(messages=[{"role": "user", "content": "hi"}], max_tokens=16)
    )
    assert outcome.ok
    assert key not in (outcome.content or "")
    assert REDACTED_KEY in outcome.content


async def test_client_redacts_key_in_error_body(client, mock_server):
    key = "sk-test-secret-key-do-not-leak"
    mock_server.chat_status = 400
    mock_server.error_body = {"error": {"message": f"invalid auth for {key}", "type": "x"}}
    outcome = await client.complete(
        RequestSpec(messages=[{"role": "user", "content": "hi"}], max_tokens=16)
    )
    assert not outcome.ok
    assert key not in (outcome.error_message or "")
    assert key not in json.dumps(outcome.raw_error or {})


# --------------------------------------------------------------------------- #
# Home-directory paths (#395): an upstream traceback must not leak a user name
# --------------------------------------------------------------------------- #
TRACEBACK = (
    'Traceback (most recent call last):\n'
    '  File "/Users/alice/.lmstudio/extensions/backends/engine.py", line 12, in run\n'
    '  File "/home/bob/venv/lib/python3.12/site-packages/x.py", line 3\n'
    '  File "C:\\Users\\carol\\AppData\\Local\\lm\\y.py", line 7\n'
    'ValueError: unsupported reasoning_effort'
)


def test_redact_paths_replaces_all_three_home_shapes():
    out = redact_text(TRACEBACK)
    for name in ("alice", "bob", "carol"):
        assert name not in out
    assert '"~/.lmstudio/extensions/backends/engine.py"' in out
    assert '"~/venv/lib/python3.12/site-packages/x.py"' in out
    assert '"~/AppData\\Local\\lm\\y.py"' in out


def test_redact_paths_handles_json_escaped_and_bare_forms():
    escaped = json.dumps({"detail": "C:\\Users\\carol\\AppData\\x.py and c:/users/dave/y"})
    out = redact_text(escaped)
    assert "carol" not in out and "dave" not in out
    assert json.loads(out)["detail"] == "~/AppData\\x.py and ~/y"
    assert redact_text("cwd is /home/erin") == "cwd is ~"
    assert redact_text(redact_text(TRACEBACK)) == redact_text(TRACEBACK)


def test_redact_paths_leaves_url_paths_and_plain_text_alone():
    for text in ("https://relay.example/home/alice/v1", "a /users list", "see /home/ and /Users/"):
        assert redact_text(text) == text


async def test_client_redacts_home_paths_in_error_body(client, mock_server):
    mock_server.chat_status = 500
    mock_server.error_body = {"error": {"message": TRACEBACK, "type": "server_error"}}
    outcome = await client.complete(
        RequestSpec(messages=[{"role": "user", "content": "hi"}], max_tokens=16)
    )
    assert not outcome.ok
    stored = (outcome.error_message or "") + json.dumps(outcome.raw_error or {})
    for name in ("alice", "bob", "carol"):
        assert name not in stored
    assert "~/.lmstudio" in stored


def test_redact_paths_covers_var_home_but_not_root():
    assert redact_text('File "/var/home/frank/app/x.py"') == 'File "~/app/x.py"'
    assert redact_text("/root/app/x.py") == "/root/app/x.py"
