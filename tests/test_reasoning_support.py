"""Detector ``reasoning_support`` (#343): every effort level accepted or refused
as the knowledge base says, behind an endpoint that validates the parameter.

The judgement (ekte/detectors/reasoning_probe.py) is pure and tested on its
own; the detector runs against the mock relay's reasoning knobs.
"""

from __future__ import annotations

import json
import re

import httpx
import pytest

from ekte import prompts
from ekte.clients import AnthropicClient, OpenAICompatibleClient, ResponsesClient
from ekte.config import AuditOptions
from ekte.context import AuditContext
from ekte.detectors.base import select_detectors
from ekte.detectors.helpers import stable_marker
from ekte.detectors.reasoning_probe import (
    CONTROL_VALUE,
    classify_control,
    classify_level,
    is_candidate,
    levels_to_probe,
)
from ekte.detectors.reasoning_support import (
    APPLICABLE,
    CONTROL,
    LEVEL,
    SCALE,
    ReasoningSupportDetector,
    enumerated_levels,
)
from ekte.knowledge.schema import KNOWN_EFFORTS
from ekte.models import (
    CompletionOutcome,
    DetectorResult,
    Dimension,
    RiskLevel,
    Severity,
    Status,
    TargetConfig,
)
from ekte.runner import _fit_client
from ekte.scoring import build_dimensions, build_verdict
from tests._helpers import (
    BASE_URL,
    REASONING_MODEL,
    MockServer,
    reasoning_control,
    reasoning_profile,
)

ALL = list(KNOWN_EFFORTS)  # the levels probed for reasoning_control()
SUPPORTED = {"low", "medium", "high"}


def _out(status: int | None) -> CompletionOutcome:
    ok = status is not None and 200 <= status < 300
    return CompletionOutcome(ok=ok, status_code=status, content="OK" if ok else "")


async def _run(ctx: AuditContext) -> DetectorResult:
    return await ReasoningSupportDetector().run(ctx)


def _levels(result: DetectorResult) -> dict[str, str]:
    return {f.subject: f.outcome for f in result.findings if f.check == LEVEL}  # type: ignore[misc]


def _control(result: DetectorResult) -> str | None:
    return next(f.outcome for f in result.findings if f.id == CONTROL)


def _sent_efforts(server: MockServer) -> list[str]:
    return [b.get("reasoning_effort") for b in server.requests]


def _high(result: DetectorResult) -> list[str]:
    return [f.id for f in result.findings if f.severity == Severity.HIGH]


# --------------------------------------------------------------------------- #
# Pure judgement
# --------------------------------------------------------------------------- #
def test_levels_to_probe_is_the_vocabulary_plus_the_profiles_own_names():
    assert levels_to_probe(reasoning_control()) == ALL
    rc = reasoning_control(efforts=["low", "turbo", "high"])
    assert levels_to_probe(rc) == [*ALL, "turbo"]


def test_control_classification():
    assert classify_control(_out(400), supported_ok=True) == "validated"
    assert classify_control(_out(200), supported_ok=True) == "not_validated"
    assert classify_control(_out(503), supported_ok=True) == "no_response"
    assert classify_control(_out(None), supported_ok=True) == "no_response"


@pytest.mark.parametrize("status", [408, 425, 429])
def test_a_transient_status_on_the_control_is_no_response(status):
    # #363: a rate limit or timeout is "not now", not "not this value"
    assert classify_control(_out(status), supported_ok=True) == "no_response"


def test_a_control_refused_while_every_supported_level_is_refused_is_not_validated():
    # #363: the rejection may concern the request, not the effort value
    assert classify_control(_out(400), supported_ok=False) == "request_refused"
    assert classify_control(_out(200), supported_ok=False) == "not_validated"


@pytest.mark.parametrize(
    ("supported", "status", "control", "repeat", "baseline", "key"),
    [
        (True, 200, "validated", None, None, "accepted"),
        # #368: without a validated control an accepted level proves nothing
        (True, 200, "not_validated", None, None, "accepted_unverified"),
        (True, 200, "not_validated_vendor", None, None, "accepted_unverified"),
        (True, 200, "no_response", None, None, "accepted_unverified"),
        (False, 400, "request_refused", None, None, "refused_unverified"),
        (True, 400, "request_refused", None, None, "rejected"),
        # #363: transient statuses are never a refusal or a rejection
        (True, 429, "validated", None, None, "no_response"),
        (False, 429, "validated", None, None, "no_response"),
        (False, 408, "validated", None, None, "no_response"),
        (True, 400, "validated", None, 429, "rejected"),
        (False, 400, "validated", None, None, "refused"),
        (True, 400, "validated", None, None, "rejected"),
        (True, 400, "validated", None, 200, "dropped_by_relay"),
        (True, 400, "validated", None, 400, "model_limit"),
        (True, 400, "validated", None, 503, "rejected"),
        (False, 200, "validated", 200, None, "accepted_unsupported"),
        (False, 200, "validated", 400, None, "unstable"),
        (False, 200, "validated", 503, None, "unstable"),
        (False, 200, "validated", None, None, "unstable"),  # never HIGH unrepeated
        (False, 200, "not_validated", 200, None, "unverifiable"),
        (False, 200, "no_response", 200, None, "unverifiable"),
        (True, 503, "validated", None, None, "no_response"),
        (False, None, "validated", None, None, "no_response"),
    ],
)
def test_level_classification(supported, status, control, repeat, baseline, key):
    got = classify_level(
        supported, _out(status), control=control,
        repeat=None if repeat is None else _out(repeat),
        baseline=None if baseline is None else _out(baseline),
        native=True,
    )
    assert got == key
    assert key in SCALE.keys(LEVEL)


@pytest.mark.parametrize(
    ("native", "baseline", "key"),
    [
        (True, None, "accepted_unsupported"),
        (False, None, "accepted_unsupported_translated"),
        (False, 400, "accepted_unsupported"),  # a same-protocol baseline refuses it
        (False, 200, "accepted_unsupported_translated"),
        (False, 429, "accepted_unsupported_translated"),  # transient: no refusal
        (False, 503, "accepted_unsupported_translated"),
    ],
)
def test_high_only_on_the_native_protocol_or_with_a_refusing_baseline(native, baseline, key):
    # #364
    got = classify_level(False, _out(200), control="validated", repeat=_out(200),
                         baseline=None if baseline is None else _out(baseline), native=native)
    assert got == key


def test_only_an_accepted_unsupported_level_behind_a_validating_endpoint_is_a_candidate():
    assert is_candidate(False, _out(200), "validated")
    assert not is_candidate(True, _out(200), "validated")
    assert not is_candidate(False, _out(400), "validated")
    assert not is_candidate(False, _out(200), "not_validated")


def test_the_scale_matches_the_issue():
    rows = {(o.check, o.outcome): (o.score, o.status, o.severity) for o in SCALE.outcomes}
    assert rows[(LEVEL, "accepted_unsupported")] == (0.0, Status.FAIL, Severity.HIGH)
    assert rows[(CONTROL, "not_validated")] == (60.0, Status.WARN, Severity.LOW)
    assert rows[(LEVEL, "dropped_by_relay")] == (15.0, Status.FAIL, Severity.MEDIUM)
    assert rows[(LEVEL, "rejected")] == (30.0, Status.WARN, Severity.MEDIUM)
    assert rows[(LEVEL, "accepted_unsupported_translated")] == (30.0, Status.WARN,
                                                                Severity.MEDIUM)
    for key in ("not_validated_vendor", "not_validated_baseline"):
        assert rows[(CONTROL, key)] == (None, Status.INFO, Severity.INFO)
    assert rows[(LEVEL, "accepted_unverified")] == (None, Status.INFO, Severity.INFO)
    # HIGH only on the one outcome that needs all three preconditions
    assert [k for k, v in rows.items() if v[2] == Severity.HIGH] == [(LEVEL, "accepted_unsupported")]


# --------------------------------------------------------------------------- #
# The detector against the mock relay
# --------------------------------------------------------------------------- #
async def test_honest_relay_passes(reasoning_audit_context, reasoning_server):
    result = await _run(reasoning_audit_context)
    assert _control(result) == "validated"
    assert _levels(result) == {lv: "accepted" if lv in SUPPORTED else "refused" for lv in ALL}
    assert result.score == 100.0 and result.status == Status.PASS
    assert sorted(_sent_efforts(reasoning_server)) == sorted([CONTROL_VALUE, *ALL])
    assert _sent_efforts(reasoning_server)[0] == CONTROL_VALUE  # the control goes first
    ev = result.evidence
    assert ev["control"] == "validated" and ev["protocol"] == "openai"
    assert ev["param_path"] == "reasoning_effort" and ev["calls"] == 8
    assert list(ev["levels_probed"]) == ALL
    body = reasoning_server.requests[0]
    assert body["max_completion_tokens"] == 1024
    assert "max_tokens" not in body and "temperature" not in body
    assert body["model"] == REASONING_MODEL


async def test_the_probe_wording_varies_per_run_and_every_wording_works(
    reasoning_audit_context, reasoning_server
):
    """#370: the probe has several wordings, one per run nonce; every call of a
    run sends the same text, and the judgement does not depend on the words."""
    templates = prompts.variants("reasoning_support.probe")
    wordings: set[int] = set()
    for i in range(40):
        nonce = f"run-{i}"
        reasoning_audit_context.run_nonce = nonce
        reasoning_server.requests.clear()
        result = await _run(reasoning_audit_context)
        assert _control(result) == "validated" and result.status == Status.PASS
        texts = {b["messages"][0]["content"] for b in reasoning_server.requests}
        (text,) = texts
        assert stable_marker("reasoning_support", nonce) in text
        (index,) = [j for j, t in enumerate(templates)
                    if all(part in text for part in re.split(r"\{\{\w+\}\}", t))]
        wordings.add(index)
    assert wordings == set(range(len(templates)))
    # a replay without a nonce keeps the original wording
    assert prompts.variant("reasoning_support.probe", "", nonce="X") == (
        "Request X. Reply with the single word: OK")


async def test_a_stripping_relay_proves_nothing_about_unsupported_levels(
    reasoning_audit_context, reasoning_server
):
    reasoning_server.strip_effort = True
    result = await _run(reasoning_audit_context)
    assert _control(result) == "not_validated"
    assert _levels(result) == {
        lv: "accepted_unverified" if lv in SUPPORTED else "unverifiable" for lv in ALL
    }
    assert _high(result) == []
    assert result.status == Status.WARN
    # #368: no level row is counted; the score is the control row's alone
    assert result.score == 60.0
    assert len(reasoning_server.requests) == 8  # no repeat without validation


async def test_a_level_the_claimed_model_refuses_is_accepted(
    reasoning_audit_context, reasoning_server
):
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    result = await _run(reasoning_audit_context)
    levels = _levels(result)
    assert levels["max"] == "accepted_unsupported"
    assert _high(result) == ["reasoning_support.level.max"]
    assert _sent_efforts(reasoning_server).count("max") == 2  # reproduced
    # the control, 7 levels, one repeat; at most the planned count (#371)
    assert result.evidence["calls"] == 9 == len(reasoning_server.requests)
    assert ReasoningSupportDetector.planned_calls(
        reasoning_audit_context.options, reasoning_audit_context.profile, has_baseline=False) > 9
    assert result.status == Status.FAIL
    finding = next(f for f in result.findings if f.subject == "max")
    assert finding.evidence["repeat_status_code"] == 200
    assert finding.evidence["expected"] == "not supported"
    dims = build_dimensions([result], None)
    verdict = build_verdict([result], dims, profile_matched=True, used_judge=False,
                            used_baseline=False)
    assert verdict.risk_level == RiskLevel.HIGH


async def test_a_candidate_not_reproduced_is_unstable(reasoning_audit_context, reasoning_server):
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    serve = reasoning_server._chat_response
    seen: list[str] = []

    def flaky(body: dict) -> httpx.Response:
        if body.get("reasoning_effort") == "max":
            seen.append("max")
            if len(seen) > 1:  # the repeat is refused
                return httpx.Response(400, json={"error": {"message": "unsupported value"}})
        return serve(body)

    reasoning_server._chat_response = flaky  # type: ignore[method-assign]
    result = await _run(reasoning_audit_context)
    assert _levels(result)["max"] == "unstable"
    assert _high(result) == []
    assert result.status == Status.INCONCLUSIVE and result.score == 100.0


async def test_a_supported_level_rejected_without_a_baseline(
    reasoning_audit_context, reasoning_server
):
    reasoning_server.reasoning_efforts = ["low", "medium"]
    result = await _run(reasoning_audit_context)
    assert _levels(result)["high"] == "rejected"
    finding = next(f for f in result.findings if f.subject == "high")
    assert finding.status == Status.WARN and finding.severity == Severity.MEDIUM
    assert finding.evidence["error"] and len(finding.evidence["error"]) <= 120
    assert result.baseline_compared is False


async def _with_baseline(ctx: AuditContext, base: MockServer, run):
    target = TargetConfig(name="base", kind="baseline", base_url="http://base.test/v1",
                          api_key="sk-base", model=REASONING_MODEL)
    async with OpenAICompatibleClient(target, transport=base.transport) as client:
        _fit_client(client, ctx.profile)
        ctx.baseline, ctx.baseline_client = target, client
        return await run(ctx)


@pytest.mark.parametrize(
    ("base_efforts", "key"), [(["low", "medium", "high"], "dropped_by_relay"),
                              (["low", "medium"], "model_limit")]
)
async def test_a_baseline_tells_a_dropping_relay_from_a_model_limit(
    reasoning_audit_context, reasoning_server, base_efforts, key
):
    reasoning_server.reasoning_efforts = ["low", "medium"]
    base = MockServer.for_reasoning(reasoning_control(), reasoning_efforts=base_efforts)
    result = await _with_baseline(reasoning_audit_context, base, _run)
    assert _levels(result)["high"] == key
    assert result.baseline_compared is True
    # only levels that are not plainly accepted / refused go to the baseline
    assert _sent_efforts(base) == ["high"]


async def test_server_errors_are_inconclusive(reasoning_audit_context, reasoning_server):
    reasoning_server.chat_status = 503
    result = await _run(reasoning_audit_context)
    assert _control(result) == "no_response"
    assert set(_levels(result).values()) == {"no_response"}
    assert result.score is None and result.status == Status.INCONCLUSIVE


# --------------------------------------------------------------------------- #
# Not applicable: nothing is sent, nothing is scored
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("profile", "key"),
    [
        (lambda: reasoning_profile(reasoning=False, reasoning_control=None), "not_claimed"),
        (lambda: reasoning_profile(reasoning_control=None), "no_reference"),
        (lambda: None, "no_reference"),
    ],
)
async def test_without_a_reference_nothing_is_sent(
    reasoning_audit_context, reasoning_server, profile, key
):
    reasoning_audit_context.profile = profile()
    result = await _run(reasoning_audit_context)
    assert reasoning_server.requests == []
    assert [(f.id, f.outcome, f.status) for f in result.findings] == [
        (APPLICABLE, key, Status.INFO)
    ]
    assert result.score is None and result.status == Status.INFO
    other = DetectorResult(id="model_identity", name="m", dimension=Dimension.MODEL_IDENTITY,
                           score=80.0, status=Status.PASS)

    def identity(results):
        dims = build_dimensions(results, None)
        return next(d.score for d in dims if d.dimension == Dimension.MODEL_IDENTITY)

    assert identity([other, result]) == identity([other]) == 80.0


async def test_high_needs_all_three_preconditions(reasoning_audit_context, reasoning_server):
    # (a) no reasoning_control: nothing sent at all
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    reasoning_audit_context.profile = reasoning_profile(reasoning_control=None)
    assert _high(await _run(reasoning_audit_context)) == []
    # (b) the control is accepted too: acceptance proves nothing
    reasoning_audit_context.profile = reasoning_profile()
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max", CONTROL_VALUE]
    result = await _run(reasoning_audit_context)
    assert _levels(result)["max"] == "unverifiable" and _high(result) == []
    # (c) not reproduced: covered by test_a_candidate_not_reproduced_is_unstable;
    # with all three it is HIGH
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    assert _high(await _run(reasoning_audit_context)) == ["reasoning_support.level.max"]


# --------------------------------------------------------------------------- #
# The effort path of each wire protocol
# --------------------------------------------------------------------------- #
_BODIES = {
    "anthropic": {"id": "msg_1", "type": "message", "role": "assistant", "model": "m",
                  "content": [{"type": "text", "text": "OK"}], "stop_reason": "end_turn",
                  "usage": {"input_tokens": 5, "output_tokens": 1}},
    "responses": {"id": "resp_1", "object": "response", "status": "completed", "model": "m",
                  "output": [{"type": "message", "role": "assistant",
                              "content": [{"type": "output_text", "text": "OK"}]}],
                  "usage": {"input_tokens": 5, "output_tokens": 1, "total_tokens": 6}},
    "openai": {"id": "c1", "object": "chat.completion", "created": 1700000000, "model": "m",
               "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"},
                            "finish_reason": "stop"}],
               "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6}},
}
_CLIENTS = {"openai": OpenAICompatibleClient, "anthropic": AnthropicClient,
            "responses": ResponsesClient}
_PATHS = {"openai": ("reasoning_effort",), "anthropic": ("output_config", "effort"),
          "responses": ("reasoning", "effort")}
_LIMIT = {"openai": "max_completion_tokens", "anthropic": "max_tokens",
          "responses": "max_output_tokens"}


@pytest.mark.parametrize("api", list(_CLIENTS))
async def test_each_protocol_sends_its_effort_path(api, knowledge_base):
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        value = body
        for key in _PATHS[api]:
            value = value.get(key, {}) if isinstance(value, dict) else {}
        if value not in SUPPORTED:
            return httpx.Response(400, json={"error": {"message": f"bad effort {value}"}})
        return httpx.Response(200, json=_BODIES[api])

    target = TargetConfig(name="t", kind="target", base_url=BASE_URL, model=REASONING_MODEL,
                          api=api, api_key="sk-x")
    profile = reasoning_profile()
    async with _CLIENTS[api](target, transport=httpx.MockTransport(handler)) as client:
        _fit_client(client, profile)
        ctx = AuditContext(target=target, client=client, options=AuditOptions(suite="standard"),
                           kb=knowledge_base, profile=profile)
        result = await _run(ctx)
    assert result.evidence["param_path"] == ".".join(_PATHS[api])
    assert _levels(result) == {lv: "accepted" if lv in SUPPORTED else "refused" for lv in ALL}
    assert all(b[_LIMIT[api]] == 1024 for b in sent)
    assert len(sent) == 8


# --------------------------------------------------------------------------- #
# Suites
# --------------------------------------------------------------------------- #
def _ids(suite: str, dims: list[str] | None = None) -> set[str]:
    return {d.id for d in select_detectors(suite, has_judge=False, has_baseline=False,
                                           enabled=lambda _: True, dimensions=dims)}


def test_selected_in_standard_and_up_and_custom_model_identity():
    for suite in ("standard", "deep", "full"):
        assert "reasoning_support" in _ids(suite)
    assert "reasoning_support" in _ids("custom", ["model_identity"])
    assert "reasoning_support" not in _ids("custom", ["capability"])
    assert "reasoning_support" not in _ids("smoke")


# --------------------------------------------------------------------------- #
# Review follow-ups: transient statuses (#363), unvalidated levels (#368),
# HIGH on the native protocol only (#364)
# --------------------------------------------------------------------------- #
def _answer_with(server: MockServer, statuses: dict[str, int]) -> None:
    """Answer the given effort values with the given status, the rest as usual."""
    serve = server._chat_response

    def handler(body: dict) -> httpx.Response:
        status = statuses.get(body.get("reasoning_effort"))
        if status is not None:
            return httpx.Response(status, json={"error": {"message": f"status {status}"}})
        return serve(body)

    server._chat_response = handler  # type: ignore[method-assign]


async def test_a_rate_limited_control_is_not_validated_and_raises_no_high(
    reasoning_audit_context, reasoning_server
):
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    _answer_with(reasoning_server, {CONTROL_VALUE: 429})
    result = await _run(reasoning_audit_context)
    assert _control(result) == "no_response"
    assert _high(result) == []
    levels = _levels(result)
    assert levels["max"] == "unverifiable"
    assert {levels[lv] for lv in SUPPORTED} == {"accepted_unverified"}
    assert _sent_efforts(reasoning_server).count("max") == 1  # no candidate, no repeat


async def test_rate_limited_levels_are_not_counted(reasoning_audit_context, reasoning_server):
    _answer_with(reasoning_server, {"high": 429, "none": 429, "minimal": 408})
    result = await _run(reasoning_audit_context)
    levels = _levels(result)
    assert _control(result) == "validated"
    assert levels["high"] == "no_response"  # not "rejected"
    assert levels["none"] == levels["minimal"] == "no_response"  # not "refused"
    assert result.score == 100.0  # the counted rows: low, medium, xhigh, max


async def test_a_control_rejected_with_every_supported_level_is_not_validated(
    reasoning_audit_context, reasoning_server
):
    # a relay that refuses the request for another reason (a body field)
    reasoning_server.reasoning_efforts = []
    result = await _run(reasoning_audit_context)
    assert _control(result) == "request_refused"
    levels = _levels(result)
    assert {levels[lv] for lv in SUPPORTED} == {"rejected"}
    assert {levels[lv] for lv in ALL if lv not in SUPPORTED} == {"refused_unverified"}
    assert _high(result) == []


async def test_a_vendor_that_does_not_validate_is_info(reasoning_audit_context, reasoning_server):
    reasoning_audit_context.profile = reasoning_profile(reasoning_control(validates=False))
    reasoning_server.strip_effort = True  # every value accepted, as the vendor does
    result = await _run(reasoning_audit_context)
    assert _control(result) == "not_validated_vendor"
    finding = next(f for f in result.findings if f.id == CONTROL)
    assert finding.status == Status.INFO and finding.score is None
    assert {_levels(result)[lv] for lv in SUPPORTED} == {"accepted_unverified"}
    assert result.score is None  # nothing counted


@pytest.mark.parametrize(("base_strips", "key"), [(True, "not_validated_baseline"),
                                                  (False, "not_validated")])
async def test_a_baseline_that_does_not_validate_either_is_info(
    reasoning_audit_context, reasoning_server, base_strips, key
):
    reasoning_server.strip_effort = True
    base = MockServer.for_reasoning(reasoning_control())
    base.strip_effort = base_strips
    result = await _with_baseline(reasoning_audit_context, base, _run)
    assert _control(result) == key
    assert _sent_efforts(base) == [CONTROL_VALUE]  # only the control goes to the baseline
    finding = next(f for f in result.findings if f.id == CONTROL)
    assert finding.evidence["baseline_status_code"] == 200 if base_strips else 400
    assert result.score == (None if base_strips else 60.0)


def _claude(**fields) -> object:
    return reasoning_profile(provider="anthropic", tool_format="anthropic_tool_use", **fields)


async def test_a_claude_profile_on_the_openai_protocol_is_never_high(
    reasoning_audit_context, reasoning_server
):
    reasoning_audit_context.profile = _claude()
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    result = await _run(reasoning_audit_context)
    assert _levels(result)["max"] == "accepted_unsupported_translated"
    assert _high(result) == []
    finding = next(f for f in result.findings if f.subject == "max")
    assert finding.status == Status.WARN and finding.severity == Severity.MEDIUM
    assert result.evidence["native_protocol"] is False


@pytest.mark.parametrize("reasoning_protocol", ["anthropic"])
async def test_a_claude_profile_on_its_native_protocol_is_high(
    reasoning_audit_context, reasoning_server
):
    reasoning_audit_context.profile = _claude()
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    result = await _run(reasoning_audit_context)
    assert _levels(result)["max"] == "accepted_unsupported"
    assert _high(result) == ["reasoning_support.level.max"]
    assert result.evidence["native_protocol"] is True


async def test_a_baseline_refusing_the_level_makes_it_high_on_any_protocol(
    reasoning_audit_context, reasoning_server
):
    reasoning_audit_context.profile = _claude()
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "max"]
    base = MockServer.for_reasoning(reasoning_control())
    result = await _with_baseline(reasoning_audit_context, base, _run)
    assert _levels(result)["max"] == "accepted_unsupported"
    assert _high(result) == ["reasoning_support.level.max"]
    assert _sent_efforts(base) == ["max"]
    assert result.baseline_compared is True


# --------------------------------------------------------------------------- #
# A listed level refused by a local runtime is a limit of the runtime (#393)
# --------------------------------------------------------------------------- #
_LM_STUDIO = ("Invalid value for 'reasoning_effort': 'max'. "
              "Supported values: none, minimal, low, medium, high, xhigh")


@pytest.mark.parametrize(
    ("error", "values"),
    [
        (_LM_STUDIO, ["none", "minimal", "low", "medium", "high", "xhigh"]),
        ("Unsupported value: 'reasoning_effort' does not support 'high' with this model. "
         "Supported values are: 'low', 'medium'.", ["low", "medium"]),
        ("reasoning.effort: Input should be one of 'low', 'medium'; got 'high'.",
         ["low", "medium"]),
        ("Invalid value 'max'.", None),
        ("Supported values: low", None),
        (None, None),
    ],
)
def test_enumerated_levels(error, values):
    assert enumerated_levels(error, set(ALL)) == values


def test_the_runtime_rejection_row_is_not_counted():
    row = SCALE.get(LEVEL, "rejected_by_runtime")
    assert (row.score, row.status, row.severity) == (None, Status.INFO, Severity.INFO)


def _local(ctx: AuditContext, base_url: str = "http://127.0.0.1:1234/v1") -> AuditContext:
    ctx.target = ctx.target.model_copy(update={"base_url": base_url})
    return ctx


def _verdict(result: DetectorResult):
    dims = build_dimensions([result], None)
    return build_verdict([result], dims, profile_matched=True, used_judge=False,
                         used_baseline=False)


async def test_a_local_runtime_rejecting_a_listed_level_does_not_cap_the_run(
    reasoning_audit_context, reasoning_server
):
    """The original run: LM Studio refuses ``max``, which the profile lists,
    with its own list of values; the only finding capped the run at 69/D."""
    reasoning_server.reasoning_efforts = ["low", "medium", "high"]
    reasoning_audit_context.profile = reasoning_profile(
        reasoning_control(efforts=["low", "medium", "high", "max"]))
    serve = reasoning_server._chat_response

    def lm_studio(body: dict) -> httpx.Response:
        if body.get("reasoning_effort") == "max":
            return httpx.Response(400, json={"error": {"message": _LM_STUDIO}})
        return serve(body)

    reasoning_server._chat_response = lm_studio  # type: ignore[method-assign]
    remote = await _run(reasoning_audit_context)
    assert _levels(remote)["max"] == "rejected"
    capped = _verdict(remote)
    assert capped.risk_level == RiskLevel.MEDIUM and capped.overall_score == 69.0 and capped.score_cap is not None

    result = await _run(_local(reasoning_audit_context))
    assert _levels(result)["max"] == "rejected_by_runtime"
    finding = next(f for f in result.findings if f.subject == "max")
    assert finding.status == Status.INFO and finding.severity == Severity.INFO
    assert finding.evidence["runtime_evidence"] == "local_host"
    assert finding.evidence["runtime_values"] == ["none", "minimal", "low", "medium",
                                                  "high", "xhigh"]
    assert "runtime" in (finding.recommendation or "")
    assert result.evidence["local_host"] is True
    assert result.score == 100.0 and result.status == Status.PASS
    verdict = _verdict(result)
    assert verdict.risk_level == RiskLevel.CLEAN
    assert verdict.score_cap is None and verdict.overall_score == 100.0


@pytest.mark.parametrize("base_url", ["http://192.168.1.20:8000/v1", "http://gpu.lan/v1",
                                      "http://localhost:11434/v1"])
async def test_a_private_host_rejection_without_a_list_is_a_runtime_limit(
    reasoning_audit_context, reasoning_server, base_url
):
    _answer_with(reasoning_server, {"high": 400})  # "status 400": no list of values
    result = await _run(_local(reasoning_audit_context, base_url))
    assert _levels(result)["high"] == "rejected_by_runtime"
    finding = next(f for f in result.findings if f.subject == "high")
    assert "runtime_values" not in finding.evidence


async def test_a_remote_relay_listing_values_stays_rejected(
    reasoning_audit_context, reasoning_server
):
    """A vendor API serving another model lists that model's values the same
    way, so a remote list alone is no runtime evidence."""
    reasoning_server.reasoning_efforts = ["low", "medium"]
    result = await _run(reasoning_audit_context)
    finding = next(f for f in result.findings if f.subject == "high")
    assert finding.outcome == "rejected" and finding.severity == Severity.MEDIUM
    assert "runtime_evidence" not in finding.evidence
    assert result.evidence["local_host"] is False


async def test_a_baseline_accepting_the_level_still_decides_on_a_local_target(
    reasoning_audit_context, reasoning_server
):
    reasoning_server.reasoning_efforts = ["low", "medium"]
    base = MockServer.for_reasoning(reasoning_control(), reasoning_efforts=["low", "medium",
                                                                             "high"])
    result = await _with_baseline(_local(reasoning_audit_context), base, _run)
    assert _levels(result)["high"] == "dropped_by_relay"
    assert _sent_efforts(base) == ["high"]
