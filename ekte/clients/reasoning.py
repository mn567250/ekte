"""Reasoning effort on the wire, and the reasoning output that comes back.

Shared by the three clients: writing a requested effort level to its dotted
body path (``RequestSpec.reasoning_effort``), and tallying the reasoning text a
response carried (``CompletionOutcome.reasoning_chars`` / ``reasoning_kinds``).
Only lengths and channel names are kept; the text itself is not.
"""

from __future__ import annotations

import copy
from typing import Any

# The channels reasoning output can arrive on, in a fixed vocabulary.
REASONING_KINDS = (
    "reasoning_content",  # Chat: message.reasoning_content / delta.reasoning_content
    "reasoning",  # Chat: message.reasoning / delta.reasoning
    "thinking",  # Anthropic: thinking blocks / thinking_delta
    "redacted_thinking",  # Anthropic: present, 0 characters
    "reasoning_text",  # Responses: reasoning item content / reasoning_text events
    "reasoning_summary",  # Responses: reasoning item summary / summary_text events
)


def set_path(body: dict[str, Any], path: str, value: Any) -> None:
    """Write ``value`` at the dotted ``path`` of ``body``, creating nested
    objects and keeping whatever else an existing object at a step holds
    (``reasoning.effort`` next to ``reasoning.summary``). A non-object in the
    way is replaced."""
    keys = path.split(".")
    node = body
    for key in keys[:-1]:
        child = node.get(key)
        # a copy: never mutate an object the caller shares (its extra_body)
        child = dict(child) if isinstance(child, dict) else {}
        node[key] = child
        node = child
    node[keys[-1]] = value


def merge_missing(body: dict[str, Any], extra: dict[str, Any]) -> None:
    """Merge ``extra`` into ``body`` recursively; a value the body already has
    (the request's own ``extra_body``) wins over ``extra``."""
    for key, value in extra.items():
        have = body.get(key)
        if key not in body:
            body[key] = copy.deepcopy(value)
        elif isinstance(have, dict) and isinstance(value, dict):
            merged = dict(have)
            merge_missing(merged, value)
            body[key] = merged


def apply_effort(
    body: dict[str, Any], effort: str | None, path: str, extra: dict[str, Any]
) -> dict[str, Any]:
    """``body`` with the effort level written at ``path`` and ``extra`` merged
    in; unchanged when ``effort`` is None."""
    if effort is None:
        return body
    merge_missing(body, extra)
    set_path(body, path, effort)
    return body


class ReasoningTally:
    """Characters and channels of reasoning output, summed over one response."""

    def __init__(self) -> None:
        self.chars = 0
        self.kinds: list[str] = []

    def mark(self, kind: str) -> None:
        if kind not in self.kinds:
            self.kinds.append(kind)

    def add(self, kind: str, text: Any) -> None:
        """Count ``text`` on ``kind`` when it is a non-empty string."""
        if isinstance(text, str) and text:
            self.chars += len(text)
            self.mark(kind)

    # -- whole (non-stream) bodies ------------------------------------------ #
    def chat_message(self, message: Any) -> ReasoningTally:
        """A Chat Completions ``message`` (or stream ``delta``). Relays that fill
        both ``reasoning_content`` and ``reasoning`` repeat one text, so both
        channels are listed but only the first is counted (as
        ``extract_reasoning_delta`` reads it)."""
        if not isinstance(message, dict):
            return self
        counted = False
        for key in ("reasoning_content", "reasoning"):
            text = message.get(key)
            if isinstance(text, str) and text:
                if not counted:
                    self.chars += len(text)
                    counted = True
                self.mark(key)
        return self

    def anthropic_block(self, block: Any) -> ReasoningTally:
        """One Messages ``content`` block: a ``thinking`` block counts as
        present even with its text left out, ``redacted_thinking`` with 0
        characters."""
        if not isinstance(block, dict):
            return self
        btype = block.get("type")
        if btype == "thinking":
            self.mark("thinking")
            self.add("thinking", block.get("thinking"))
        elif btype == "redacted_thinking":
            self.mark("redacted_thinking")
        return self

    def responses_output(self, output: Any) -> ReasoningTally:
        """The ``output`` list of a Responses payload: its ``reasoning`` items'
        ``summary[].text`` and ``content[].text``."""
        if not isinstance(output, list):
            return self
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "reasoning":
                continue
            for part in item.get("summary") or []:
                if isinstance(part, dict):
                    self.add("reasoning_summary", part.get("text"))
            for part in item.get("content") or []:
                if isinstance(part, dict):
                    self.add("reasoning_text", part.get("text"))
        return self


def reasoning_text(body: Any) -> str:
    """The reasoning text of a whole (non-stream) response body, captured with
    ``RequestSpec.capture_raw``: a Chat ``choices[0].message``'s
    ``reasoning_content`` (else ``reasoning``), Anthropic ``thinking`` blocks or
    Responses ``reasoning`` items, joined; "" when the body carries none. Only
    for detectors that quote reasoning as evidence; the clients never keep it."""
    if not isinstance(body, dict):
        return ""
    parts: list[str] = []
    choices = body.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        message = choices[0].get("message")
        if isinstance(message, dict):
            for key in ("reasoning_content", "reasoning"):
                text = message.get(key)
                if isinstance(text, str) and text:
                    parts.append(text)
                    break
    content = body.get("content")
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "thinking":
                text = block.get("thinking")
                if isinstance(text, str) and text:
                    parts.append(text)
    output = body.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict) or item.get("type") != "reasoning":
                continue
            for part in [*(item.get("summary") or []), *(item.get("content") or [])]:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    parts.append(part["text"])
    return "\n".join(parts)
