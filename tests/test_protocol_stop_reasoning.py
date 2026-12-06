"""protocol.stop when the runtime applies the stop sequence to the reasoning (#396).

A local runtime cut ``reasoning_content`` at the stop word the model quoted
while planning ("The user asks to print exactly \\"alpha "), returned no
content and ``finish_reason: stop``. That is reported as its own outcome with
the reasoning tail as evidence, not as an inconclusive "no content".
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import httpx

from ekte.clients import make_client
from ekte.clients.reasoning import reasoning_text
from ekte.detectors.protocol import SCALE, ProtocolDetector
from ekte.models import CompletionOutcome, DetectorResult, Severity, Status, TargetConfig

_REASONING = 'The user asks to print exactly "alpha '
_BLUE = {"content": "Your favorite color is blue.", "finish_reason": "stop"}


def _handler(stop_message: dict, finish: str = "stop"):
    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if not body.get("messages"):
            return httpx.Response(400, json={"error": {"message": "messages is empty"}})
        if body.get("stop") == "STOP":
            message, finish_reason = stop_message, finish
        else:
            message, finish_reason = {"content": _BLUE["content"]}, "stop"
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "model": "m",
            "choices": [{"index": 0, "finish_reason": finish_reason,
                         "message": {"role": "assistant", **message}}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 8, "total_tokens": 17},
        })
    return handle


async def _run(stop_message: dict, finish: str = "stop") -> DetectorResult:
    target = TargetConfig(base_url="http://127.0.0.1:1234/v1", model="m", api="openai",
                          api_key="sk-x")
    client = make_client(target, transport=httpx.MockTransport(_handler(stop_message, finish)))
    async with client:
        ctx = SimpleNamespace(client=client, target=target)
        return await ProtocolDetector().run(ctx)  # type: ignore[arg-type]


def _stop(result: DetectorResult):
    return next(f for f in result.findings if f.scale_check == "protocol.stop")


def test_scale_row():
    o = SCALE.get("protocol.stop", "stopped_in_reasoning")
    assert (o.score, o.status, o.severity) == (70.0, Status.WARN, Severity.LOW)


async def test_stop_applied_to_reasoning_is_reported_with_its_tail():
    result = await _run({"content": "", "reasoning_content": _REASONING})
    f = _stop(result)
    assert f.outcome == "stopped_in_reasoning"
    assert f.id == "protocol.stop_in_reasoning"
    assert (f.status, f.severity, f.score) == (Status.WARN, Severity.LOW, 70.0)
    assert f.evidence["reasoning_tail"] == _REASONING
    assert f.evidence["ends_before_stop"] is True
    assert f.evidence["reasoning_chars"] == len(_REASONING)
    assert f.evidence["reasoning_kinds"] == ["reasoning_content"]
    assert f.recommendation and "reasoning" in f.recommendation


async def test_reasoning_tail_is_redacted_and_bounded():
    long = "x" * 500 + " see /home/alice/notes and print alpha "
    result = await _run({"content": None, "reasoning": long})
    tail = _stop(result).evidence["reasoning_tail"]
    assert "alice" not in tail and len(tail) <= 160 and tail.endswith("alpha ")


async def test_no_reasoning_stays_no_content():
    result = await _run({"content": ""})
    assert _stop(result).outcome == "no_content"


async def test_reasoning_cut_by_length_is_not_blamed_on_stop():
    result = await _run({"content": "", "reasoning_content": _REASONING}, finish="length")
    assert _stop(result).outcome != "stopped_in_reasoning"


async def test_answer_after_reasoning_is_judged_as_before():
    result = await _run({"content": "alpha ", "reasoning_content": "Print alpha then"})
    assert _stop(result).outcome == "truncated"


def test_stub_outcome_without_body_still_reported():
    # A client that kept no raw body (streamed): the outcome stands, tail empty.
    async def go():
        queue = [CompletionOutcome(ok=True, status_code=200, content="blue", finish_reason="stop"),
                 CompletionOutcome(ok=True, status_code=200, content="", finish_reason="stop",
                                   reasoning_chars=40, reasoning_kinds=["reasoning_content"]),
                 CompletionOutcome(ok=False, status_code=400, raw_error={"error": {}})]

        async def complete(spec):
            return queue.pop(0)

        ctx = SimpleNamespace(client=SimpleNamespace(complete=complete),
                              target=TargetConfig(base_url="http://r.test/v1", model="m"))
        return await ProtocolDetector().run(ctx)  # type: ignore[arg-type]

    import asyncio
    f = _stop(asyncio.run(go()))
    assert f.outcome == "stopped_in_reasoning"
    assert f.evidence["reasoning_tail"] == "" and f.evidence["ends_before_stop"] is False


def test_reasoning_text_shapes():
    assert reasoning_text({"choices": [{"message": {"reasoning_content": "a", "reasoning": "a"}}]}) == "a"
    assert reasoning_text({"content": [{"type": "thinking", "thinking": "t"},
                                       {"type": "text", "text": "x"}]}) == "t"
    assert reasoning_text({"output": [{"type": "reasoning", "summary": [{"text": "s"}],
                                       "content": [{"text": "r"}]}]}) == "s\nr"
    assert reasoning_text(None) == ""
