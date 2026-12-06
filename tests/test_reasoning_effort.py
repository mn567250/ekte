"""Detector ``reasoning_effort`` (#345): higher effort must add reasoning, and
the reported reasoning tokens must come with the time to produce them.

The rules (``judge_effect`` / ``judge_billing`` and helpers in
ekte/detectors/reasoning_probe.py) are pure and tested table-driven at each
threshold edge; the detector runs against the mock relay's reasoning knobs on
the virtual clock (latency = simulated thinking time), with a second
MockServer as the baseline.
"""

from __future__ import annotations

import httpx
import pytest

from ekte.clients import OpenAICompatibleClient
from ekte.context import AuditContext
from ekte.detectors.base import select_detectors
from ekte.detectors.reasoning_effort import (
    APPLICABLE,
    BILLING,
    EFFECT,
    NONE,
    SCALE,
    ReasoningEffortDetector,
    _deltas,
    _judge,
)
from ekte.detectors.reasoning_probe import (
    BILLING_CEILING_TPS,
    BILLING_MIN_DELTA,
    BILLING_NOISE_FLOOR_MS,
    EFFECT_FLAT_MIN_TOP_TOKENS,
    EFFECT_MIN_TOP_TOKENS,
    EFFECT_RATIO,
    EFFECT_WEAK_RATIO,
    NONE_MAX_REASONING_TOKENS,
    TIMING_MIN_TOKENS,
    billing_ceiling,
    judge_billing,
    judge_effect,
    judge_none,
    ladder,
    make_puzzle,
    median,
    none_reasoning,
    reasoning_amount,
    spearman,
)
from ekte.knowledge.schema import PerformanceReference
from ekte.models import CompletionOutcome, DetectorResult, Severity, Status, TargetConfig
from ekte.runner import _fit_client
from ekte.scoring import build_dimensions
from tests._helpers import REASONING_MODEL, MockServer, reasoning_control, reasoning_profile


async def _run(ctx: AuditContext) -> DetectorResult:
    return await ReasoningEffortDetector().run(ctx)


def _keys(result: DetectorResult) -> tuple[str | None, str | None]:
    by = {f.check or f.id: f.outcome for f in result.findings}
    return by.get(EFFECT), by.get(BILLING)


def _finding(result: DetectorResult, check: str):
    return next(f for f in result.findings if (f.check or f.id) == check)


def _use(ctx: AuditContext, server: MockServer, *, profile_fields: dict | None = None,
         **control) -> None:
    rc = reasoning_control(**control)
    ctx.profile = reasoning_profile(rc, **(profile_fields or {}))
    _fit_client(ctx.client, ctx.profile)
    server.reasoning_efforts = list(rc.efforts)


def _sent(server: MockServer) -> list[str | None]:
    return [e["effort_sent"] for e in server.reasoning_log]


# --------------------------------------------------------------------------- #
# Pure rules
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("efforts", "suite", "levels"),
    [
        (["low", "medium", "high"], "deep", ["low", "high"]),
        (["low", "medium", "high"], "custom", ["low", "high"]),
        (["low", "medium", "high"], "full", ["low", "medium", "high"]),
        (["minimal", "low", "high"], "deep", ["minimal", "high"]),
        (["minimal", "low", "medium", "high", "xhigh"], "deep", ["minimal", "high"]),
        (["minimal", "low", "medium", "high", "xhigh"], "full",
         ["minimal", "low", "medium", "high", "xhigh"]),
        (["low", "medium"], "deep", ["low", "medium"]),  # top below high
        (["high"], "deep", ["high"]),  # no contrast
        (["high"], "full", ["high"]),
        (["xhigh", "max"], "deep", ["xhigh"]),  # probe_level = the lowest
        (["low", "turbo"], "full", ["low", "turbo"]),
        # #371: a vendor-specific name sits where the profile ranks it
        (["low", "turbo", "high", "max"], "full", ["low", "turbo", "high", "max"]),
        (["low", "turbo", "high", "max"], "deep", ["low", "high"]),
    ],
)
def test_ladder(efforts, suite, levels):
    assert ladder(reasoning_control(efforts=efforts, default=None), suite) == levels


def _o(*, usage: dict | None = None, content: str = "ANSWER: 1", chars: int = 0,
       status: int = 200) -> CompletionOutcome:
    return CompletionOutcome(ok=200 <= status < 300, status_code=status, content=content,
                             usage=usage, reasoning_chars=chars)


def test_reasoning_amount_sources():
    reported = {"completion_tokens": 900, "completion_tokens_details": {"reasoning_tokens": 800}}
    assert reasoning_amount(_o(usage=reported)) == (800.0, "reported")
    # unitemized: output tokens minus the visible text (3 words ≈ a few tokens)
    amount, source = reasoning_amount(_o(usage={"completion_tokens": 500}))
    assert source == "estimated" and 490 <= amount < 500
    assert reasoning_amount(_o(usage={"completion_tokens": 1}))[0] == 0.0  # never negative
    assert reasoning_amount(_o(chars=400)) == (100.0, "chars")
    assert reasoning_amount(_o()) == (0.0, "chars")


def test_median_and_spearman():
    assert median([]) is None and median([3.0]) == 3.0 and median([1.0, 4.0]) == 2.5
    assert spearman([1.0]) is None
    assert spearman([1.0, 2.0, 3.0]) == pytest.approx(1.0)
    assert spearman([3.0, 2.0, 1.0]) == pytest.approx(-1.0)
    assert spearman([5.0, 5.0, 5.0]) == 0.0  # flat
    assert spearman([1.0, 3.0, 2.0, 4.0]) == pytest.approx(0.8)
    assert spearman([1.0, 1.0, 2.0]) == pytest.approx(0.866, abs=1e-3)  # tied ranks


# (r_low, r_top, t_low, t_top, kwargs, expected)
EFFECT_TABLE = [
    # the 1.5× edge
    (200, 300, 400, 600, {}, "scales"),
    (400, 599.9, 400, 600, {}, "weak"),  # below 1.5×, ≥ 1.2×, top ≥ 512 (#367)
    # time must also grow; reasoning that grows without it is latency noise (#366)
    (200, 1500, 400, 400, {}, "not_assessed"),
    (200, 1500, 400, 400.1, {}, "scales"),
    (100, 160, 20000, 19000, {}, "not_assessed"),  # the review's example
    # the 128-token edge: below it the puzzle needed no reasoning
    (0, 128, 10, 300, {}, "scales"),
    (0, 127.9, 10, 300, {}, "not_assessed"),
    (127, 127, 300, 300, {}, "not_assessed"),  # never flat
    # the 512-token edge of flat / weak: an adaptive model may think little (#367)
    (100, 140, 300, 320, {}, "not_assessed"),  # the review's example
    (300, 300, 600, 600, {}, "not_assessed"),
    (511.9, 511.9, 600, 600, {}, "not_assessed"),
    (512, 512, 600, 600, {}, "flat"),
    (600, 600, 1200, 1200, {}, "flat"),
    (2000, 2100, 4000, 4100, {}, "flat"),  # substantial at both levels, no growth
    # the 1.2× edge of weak
    (500, 599.9, 1000, 1100, {}, "flat"),
    (500, 600, 1000, 1100, {}, "weak"),
    # Spearman edge on the full suite: grown but out of order is weak at most
    (200, 1500, 400, 3000, {"full": True, "rho": 0.6}, "scales"),
    (200, 1500, 400, 3000, {"full": True, "rho": 0.599}, "weak"),
    (200, 1500, 400, 3000, {"full": True, "rho": None}, "weak"),
    (200, 400, 400, 3000, {"full": True, "rho": 0.0}, "not_assessed"),  # top < 512
    (1000, 1000, 400, 3000, {"full": True, "rho": 0.0}, "flat"),
    (200, 1500, 400, 3000, {"rho": 0.0}, "scales"),  # rho only counts on full
    # missing data
    (None, 1500, 400, 3000, {}, "not_assessed"),
    (200, 1500, None, 3000, {}, "not_assessed"),
    # compare mode
    (600, 600, 1200, 1200, {"baseline": "scales"}, "ignored_by_relay"),
    (200, 200, 400, 400, {"baseline": "scales"}, "ignored_by_relay"),  # baseline proves it
    (500, 600, 1000, 1100, {"baseline": "scales"}, "ignored_by_relay"),
    (600, 600, 1200, 1200, {"baseline": "flat"}, "not_assessed"),
    (600, 600, 1200, 1200, {"baseline": "not_assessed"}, "flat"),
    (200, 1500, 400, 3000, {"baseline": "flat"}, "scales"),
    (200, 1500, 400, 400, {"baseline": "scales"}, "not_assessed"),  # grew, time did not
]


@pytest.mark.parametrize(("r_low", "r_top", "t_low", "t_top", "kw", "expected"), EFFECT_TABLE)
def test_judge_effect(r_low, r_top, t_low, t_top, kw, expected):
    assert judge_effect(r_low, r_top, t_low, t_top, **kw) == expected


# (r_low, r_top, t_low, t_top, reported, ceiling, kwargs, expected); times in ms.
# Phantom: ΔR / ceiling exceeds ΔT by more than max(spread, 1 s).
BILLING_TABLE = [
    # the 256-token edge
    (200, 455.9, 400, 400, True, 1500, {}, "consistent"),
    (0, 456, 400, 400, True, 1500, {}, "consistent"),  # 0.3 s missing: noise (#366)
    # the noise floor: 3000 tokens need 2 s at 1500 tok/s, so 1 s may be missing
    (0, 3000, 400, 1400, True, 1500, {}, "consistent"),
    (0, 3000, 400, 1399, True, 1500, {}, "phantom"),
    (0, 3000, 400, 400, True, 1500, {}, "phantom"),  # no extra time at all
    (0, 3000, 500, 400, True, 1500, {}, "phantom"),  # less time
    # a wider spread between samples raises the floor
    (0, 3000, 400, 400, True, 1500, {"spread_ms": 2000}, "consistent"),
    (0, 3000, 400, 400, True, 1500, {"spread_ms": 1999}, "phantom"),
    (0, 3000, 400, 400, True, 1500, {"spread_ms": 500}, "phantom"),  # floor wins
    # the review's example: 400 tokens 0.1 s faster on a ~1000 tok/s host
    (0, 400, 5000, 4900, True, 1500, {}, "consistent"),
    (0, 400, 5000, 4900, True, 1000, {}, "consistent"),
    # clear padding: many tokens, no extra time beyond noise
    (200, 7500, 400, 3000, True, 1500, {}, "phantom"),
    (0, 6000, 1000, 1200, True, 1500, {"spread_ms": 300}, "phantom"),
    # honest mock numbers: 1300 tokens in 2.6 s = 500 tok/s
    (200, 1500, 400, 3000, True, 1500, {}, "consistent"),
    (200, 1500, 400, 3000, True, 300, {}, "phantom"),  # 4.3 s needed at 300 tok/s
    # estimates are no billing evidence
    (200, 9000, 400, 400, False, 1500, {}, "not_assessed"),
    (None, 1500, 400, 3000, True, 1500, {}, "not_assessed"),
]


@pytest.mark.parametrize(
    ("r_low", "r_top", "t_low", "t_top", "reported", "ceiling", "kw", "expected"), BILLING_TABLE
)
def test_judge_billing(r_low, r_top, t_low, t_top, reported, ceiling, kw, expected):
    assert judge_billing(r_low, r_top, t_low, t_top, reported=reported,
                         ceiling=ceiling, **kw) == expected


def test_thresholds_are_named_and_shared_with_the_timing_check():
    """#366/#367: the thresholds are named constants; billing uses the timing
    check's token floor, and the flat floor sits above the effect floor."""
    assert BILLING_MIN_DELTA == TIMING_MIN_TOKENS
    assert BILLING_NOISE_FLOOR_MS == 1000
    assert EFFECT_MIN_TOP_TOKENS < EFFECT_FLAT_MIN_TOP_TOKENS == 512
    assert 1 < EFFECT_WEAK_RATIO < EFFECT_RATIO


def _stats(medians: dict[str, float | None]) -> dict[str, dict]:
    return {lv: {"answered": 0 if m is None else 2, "median_reasoning": m,
                 "median_latency_ms": None if m is None else 1000 + m}
            for lv, m in medians.items()}


def test_rank_correlation_needs_three_levels():
    """#371: a missing median is not silently dropped from the ranking."""
    levels = ["low", "medium", "high", "xhigh"]
    ok = _stats({"low": 200, "medium": 600, "high": 1500, "xhigh": 3000})
    assert _judge(levels, ok, True) == ("scales", {"ratio": 15.0, "rho": 1.0})
    # two middle levels failed: two points left, no ranking, no verdict
    gaps = _stats({"low": 200, "medium": None, "high": None, "xhigh": 3000})
    key, metrics = _judge(levels, gaps, True)
    assert key == "not_assessed" and metrics["reason"] == "too_few_levels"
    assert metrics["rho"] is None
    # three of four answered: ranked over those
    one_gap = _stats({"low": 200, "medium": None, "high": 1500, "xhigh": 3000})
    assert _judge(levels, one_gap, True)[0] == "scales"
    # a two-level ladder on full is judged as on deep (nothing to rank)
    two = _stats({"none": 200, "high": 1500})
    assert _judge(["none", "high"], two, True) == ("scales", {"ratio": 7.5, "rho": None})


def test_a_failed_top_level_falls_back_to_the_highest_answering_level():
    """#392: the contrast is the highest and the lowest level that answered,
    not the ladder's ends; too few answering levels stay not assessed."""
    levels = ["none", "minimal", "low", "medium", "high", "xhigh", "max"]
    # the run from the issue: `max` refused (400) on a local runtime
    run = _stats({"none": 506, "minimal": 373, "low": 483.5, "medium": 417,
                  "high": 618.5, "xhigh": 780, "max": None})
    key, metrics = _judge(levels, run, True)
    assert metrics == {"ratio": 1.54, "rho": 0.6}
    assert key == "scales"
    deltas = _deltas(levels, {lv: {**st, "reported": True} for lv, st in run.items()})
    assert deltas["delta_reasoning"] == 780 - 506
    # the lowest level failed too: judged from the next one up
    no_low = _stats({"low": None, "medium": 200, "high": 1500})
    assert _judge(["low", "medium", "high"], no_low, False)[1]["ratio"] == 7.5
    # one level left on deep: nothing to compare
    key, metrics = _judge(["low", "high"], _stats({"low": 200, "high": None}), False)
    assert key == "not_assessed" and metrics["reason"] == "too_few_levels"
    assert _deltas(["low", "high"], _stats({"low": 200, "high": None}))["delta_reasoning"] is None


def test_billing_ceiling_sources():
    assert billing_ceiling(None) == (BILLING_CEILING_TPS, "constant")
    assert BILLING_CEILING_TPS == 10000
    assert billing_ceiling((40.0, 120.0)) == (360.0, "profile")
    assert billing_ceiling((40.0, 120.0), 500.0) == (1500.0, "baseline")
    assert billing_ceiling(None, 0.0) == (BILLING_CEILING_TPS, "constant")


def test_the_scale_matches_the_issue_and_nothing_is_high():
    rows = {(o.check, o.outcome): (o.score, o.status, o.severity) for o in SCALE.outcomes}
    assert rows == {
        (EFFECT, "scales"): (100.0, Status.PASS, Severity.INFO),
        (EFFECT, "flat"): (30.0, Status.FAIL, Severity.MEDIUM),
        (EFFECT, "weak"): (60.0, Status.WARN, Severity.LOW),
        (EFFECT, "ignored_by_relay"): (15.0, Status.FAIL, Severity.MEDIUM),
        (EFFECT, "not_assessed"): (None, Status.INCONCLUSIVE, Severity.LOW),
        (BILLING, "consistent"): (100.0, Status.PASS, Severity.INFO),
        (BILLING, "phantom"): (30.0, Status.FAIL, Severity.MEDIUM),
        (BILLING, "not_assessed"): (None, Status.INCONCLUSIVE, Severity.LOW),
        (NONE, "honoured"): (100.0, Status.PASS, Severity.INFO),
        (NONE, "ignored"): (50.0, Status.WARN, Severity.MEDIUM),
        (NONE, "not_assessed"): (None, Status.INCONCLUSIVE, Severity.LOW),
        (APPLICABLE, "not_claimed"): (None, Status.INFO, Severity.INFO),
        (APPLICABLE, "no_reference"): (None, Status.INFO, Severity.INFO),
    }
    assert all(o.severity != Severity.HIGH for o in SCALE.outcomes)


# --------------------------------------------------------------------------- #
# The detector against the mock relay
# --------------------------------------------------------------------------- #
async def test_honest_relay_deep(reasoning_audit_context, reasoning_server):
    ctx = reasoning_audit_context
    result = await _run(ctx)
    assert _keys(result) == ("scales", "consistent")
    assert result.score == 100.0 and result.status == Status.PASS
    # exactly 4, interleaved low, high, low, high
    assert _sent(reasoning_server) == ["low", "high", "low", "high"]
    p0, p1 = (make_puzzle(ctx.run_nonce, seed=f"reasoning_effort.{i}").prompt for i in (0, 1))
    assert p0 != p1
    prompts = [b["messages"][0]["content"] for b in reasoning_server.requests]
    assert prompts == [p0, p0, p1, p1]  # one puzzle per round, the same for every level
    for body in reasoning_server.requests:
        assert body["max_completion_tokens"] == 8192
        assert "max_tokens" not in body and "temperature" not in body
        assert not body.get("stream") and body["model"] == REASONING_MODEL
    effect = _finding(result, EFFECT)
    assert effect.subject == "high" and effect.id == f"{EFFECT}.high"
    ev = effect.evidence
    assert ev["levels"] == ["low", "high"] and ev["rho"] is None
    low, high = ev["per_level"]
    assert low["median_reasoning"] == 200 and high["median_reasoning"] == 1500
    assert [s["source"] for s in high["samples"]] == ["reported", "reported"]
    assert high["median_latency_ms"] == pytest.approx(3000, abs=50)
    assert low["median_latency_ms"] == pytest.approx(400, abs=50)
    assert ev["ratio"] == 7.5
    billing = _finding(result, BILLING).evidence
    assert billing["delta_reasoning"] == 1300
    assert billing["implied_rate"] == pytest.approx(500, rel=0.05)
    assert billing["ceiling_tps"] == 10000 and billing["ceiling_source"] == "constant"
    assert result.evidence["calls"] == 4 and result.baseline_compared is False


async def test_honest_relay_full_sends_every_level_twice_interleaved(
    reasoning_audit_context, reasoning_server
):
    ctx = reasoning_audit_context
    ctx.options.suite = "full"
    _use(ctx, reasoning_server, efforts=["minimal", "low", "medium", "high", "xhigh"],
         default="medium")
    result = await _run(ctx)
    assert _keys(result) == ("scales", "consistent")
    assert result.status == Status.PASS
    levels = ["minimal", "low", "medium", "high", "xhigh"]
    assert _sent(reasoning_server) == levels + levels
    effect = _finding(result, EFFECT)
    assert effect.subject == "xhigh" and effect.evidence["rho"] == 1.0
    assert [lv["level"] for lv in effect.evidence["per_level"]] == levels
    assert result.evidence["calls"] == 10


async def test_full_with_a_non_monotone_ladder_is_weak(reasoning_audit_context, reasoning_server):
    """Top ≥ 1.5× lowest, but the levels in between do not rank (ρ < 0.6):
    a weak increase, at most a warning without a baseline (#367)."""
    ctx = reasoning_audit_context
    ctx.options.suite = "full"
    _use(ctx, reasoning_server, efforts=["minimal", "low", "medium", "high"], default="medium")
    reasoning_server.reasoning_tokens_by_effort = {
        "minimal": 1000, "low": 3000, "medium": 200, "high": 1600}
    result = await _run(ctx)
    effect = _finding(result, EFFECT)
    assert effect.evidence["rho"] == 0.0
    assert _keys(result)[0] == "weak"
    assert effect.status == Status.WARN and effect.severity == Severity.LOW
    assert effect.recommendation


@pytest.mark.parametrize("knob", [{"strip_effort": True}, {"pin_effort": "medium"}])
@pytest.mark.parametrize("suite", ["deep", "full"])
async def test_dropped_or_pinned_effort_is_flat_medium(
    reasoning_audit_context, reasoning_server, knob, suite
):
    reasoning_audit_context.options.suite = suite
    for k, v in knob.items():
        setattr(reasoning_server, k, v)
    result = await _run(reasoning_audit_context)
    assert _keys(result) == ("flat", "consistent")
    effect = _finding(result, EFFECT)
    assert effect.severity == Severity.MEDIUM and effect.status == Status.FAIL
    assert effect.recommendation
    assert result.score == 65.0


async def _with_baseline(ctx: AuditContext, base: MockServer) -> DetectorResult:
    target = TargetConfig(name="base", kind="baseline", base_url="http://base.test/v1",
                          api_key="sk-base", model=REASONING_MODEL)
    async with OpenAICompatibleClient(target, transport=base.transport) as client:
        _fit_client(client, ctx.profile)
        ctx.baseline, ctx.baseline_client = target, client
        return await _run(ctx)


@pytest.mark.parametrize("knob", [{"strip_effort": True}, {"pin_effort": "low"}])
async def test_flat_against_a_scaling_baseline_is_ignored_by_relay(
    reasoning_audit_context, reasoning_server, knob, virtual_clock
):
    for k, v in knob.items():
        setattr(reasoning_server, k, v)
    base = MockServer.for_reasoning(reasoning_control())
    result = await _with_baseline(reasoning_audit_context, base)
    assert _keys(result) == ("ignored_by_relay", "consistent")
    effect = _finding(result, EFFECT)
    assert effect.severity == Severity.MEDIUM and effect.score == 15.0
    assert effect.evidence["baseline"]["effect"] == "scales"
    assert result.baseline_compared is True
    assert _sent(base) == ["low", "high", "low", "high"]
    assert result.evidence["calls"] == 8
    # the baseline's own rate sets the billing ceiling
    assert result.evidence["ceiling_source"] == "baseline"
    assert result.evidence["ceiling_tps"] == pytest.approx(1500, rel=0.05)


async def test_both_flat_is_not_assessed(reasoning_audit_context, reasoning_server,
                                         virtual_clock):
    reasoning_server.strip_effort = True
    base = MockServer.for_reasoning(reasoning_control(), strip_effort=True)
    result = await _with_baseline(reasoning_audit_context, base)
    assert _keys(result)[0] == "not_assessed"
    assert result.status != Status.FAIL


async def test_a_failed_baseline_keeps_the_target_verdict(
    reasoning_audit_context, reasoning_server, virtual_clock
):
    reasoning_server.strip_effort = True
    base = MockServer.for_reasoning(reasoning_control(), reasoning_efforts=["minimal"])
    result = await _with_baseline(reasoning_audit_context, base)  # every level → 400
    assert _keys(result)[0] == "flat"
    assert result.baseline_compared is False


@pytest.mark.parametrize("suite", ["deep", "full"])
async def test_phantom_tokens_scale_but_are_billed_without_time(
    reasoning_audit_context, reasoning_server, suite
):
    reasoning_audit_context.options.suite = suite
    reasoning_server.phantom_reasoning_tokens = {"medium": 20000, "high": 40000}
    result = await _run(reasoning_audit_context)
    assert _keys(result) == ("scales", "phantom")
    billing = _finding(result, BILLING)
    assert billing.severity == Severity.MEDIUM and billing.status == Status.FAIL
    ev = billing.evidence
    assert ev["ceiling_source"] == "constant" and ev["ceiling_tps"] == BILLING_CEILING_TPS
    assert ev["delta_reasoning"] == 41300
    assert ev["implied_rate"] > BILLING_CEILING_TPS
    assert billing.recommendation
    assert result.score == 65.0


@pytest.mark.parametrize("suite", ["deep", "full"])
async def test_a_fast_genuine_host_without_a_measured_rate_is_consistent(
    reasoning_audit_context, reasoning_server, suite
):
    """#371: padding of a few thousand tokens over a few seconds is what a
    wafer-scale or LPU host decodes (about 2,800 tokens/s here): without a
    profile or baseline rate it is not phantom."""
    reasoning_audit_context.options.suite = suite
    reasoning_server.phantom_reasoning_tokens = {"medium": 2000, "high": 6000}
    result = await _run(reasoning_audit_context)
    assert _keys(result) == ("scales", "consistent")
    ev = _finding(result, BILLING).evidence
    assert ev["ceiling_source"] == "constant"
    assert 2000 < ev["implied_rate"] < BILLING_CEILING_TPS


async def test_a_profile_decode_rate_sets_the_ceiling(reasoning_audit_context, reasoning_server):
    ctx = reasoning_audit_context
    perf = {"performance": PerformanceReference(decode_tps=(60.0, 100.0))}
    _use(ctx, reasoning_server, profile_fields=perf)
    result = await _run(ctx)  # honest mock: 500 tok/s > 3 × 100
    assert _keys(result) == ("scales", "phantom")
    ev = _finding(result, BILLING).evidence
    assert ev["ceiling_source"] == "profile" and ev["ceiling_tps"] == 300
    reasoning_server.reasoning_log.clear()
    reasoning_server.reasoning_ms_per_token = 5.0  # 200 tok/s
    result = await _run(ctx)
    assert _keys(result) == ("scales", "consistent")


async def test_pinned_to_a_level_that_reasons_little_is_not_assessed(
    reasoning_audit_context, reasoning_server
):
    """Pinned to ``low`` (200 tokens at every level): without a baseline this
    cannot be told from an adaptive model that thinks little (#367)."""
    reasoning_server.pin_effort = "low"
    result = await _run(reasoning_audit_context)
    assert _keys(result) == ("not_assessed", "consistent")
    assert result.status != Status.FAIL


@pytest.mark.parametrize(("low", "high"), [(100, 140), (300, 330)])
async def test_an_adaptive_model_that_thinks_a_little_more_is_not_flat(
    reasoning_audit_context, reasoning_server, low, high
):
    reasoning_server.reasoning_tokens_by_effort = {"low": low, "medium": low, "high": high}
    result = await _run(reasoning_audit_context)
    assert _keys(result)[0] == "not_assessed"
    assert _finding(result, EFFECT).status == Status.INCONCLUSIVE


async def test_substantial_reasoning_without_growth_is_flat(
    reasoning_audit_context, reasoning_server
):
    reasoning_server.reasoning_tokens_by_effort = {"low": 2000, "medium": 2000, "high": 2050}
    result = await _run(reasoning_audit_context)
    assert _keys(result)[0] == "flat"
    assert _finding(result, EFFECT).status == Status.FAIL


async def test_a_weak_increase_without_baseline_warns(reasoning_audit_context, reasoning_server):
    reasoning_server.reasoning_tokens_by_effort = {"low": 800, "medium": 800, "high": 1000}
    result = await _run(reasoning_audit_context)
    effect = _finding(result, EFFECT)
    assert _keys(result)[0] == "weak"
    assert effect.status == Status.WARN and effect.score == 60.0


async def test_reasoning_that_grows_while_latency_jitters_is_not_flat(
    reasoning_audit_context, reasoning_server
):
    """Honest token growth, but the first lowest-level sample queues 3 s: the
    top level is not slower, which is neither flat (#366) nor, within the
    noise, phantom."""
    server = reasoning_server
    server.reasoning_tokens_by_effort = {"low": 300, "medium": 400, "high": 900}
    think = server._think
    calls = []

    def queued(ms: float) -> None:
        calls.append(ms)
        think(ms + (3000 if len(calls) == 1 else 0))

    server._think = queued
    result = await _run(reasoning_audit_context)
    assert _keys(result) == ("not_assessed", "consistent")
    ev = _finding(result, BILLING).evidence
    assert ev["delta_latency_ms"] < 0
    assert ev["noise_ms"] == pytest.approx(3000, abs=50)


async def test_little_reasoning_at_every_level_is_not_assessed_never_flat(
    reasoning_audit_context, reasoning_server
):
    reasoning_server.reasoning_tokens_by_effort = {"low": 20, "medium": 60, "high": 100}
    result = await _run(reasoning_audit_context)
    assert _keys(result)[0] == "not_assessed"
    assert _finding(result, EFFECT).status == Status.INCONCLUSIVE


async def test_unitemized_usage_is_no_billing_evidence(reasoning_audit_context, reasoning_server):
    reason = reasoning_server._reason

    def unitemized(body):
        out = reason(body)
        if isinstance(out, dict):
            out["reported"] = False
        return out

    reasoning_server._reason = unitemized  # type: ignore[method-assign]
    result = await _run(reasoning_audit_context)
    assert _keys(result) == ("scales", "not_assessed")
    high = _finding(result, EFFECT).evidence["per_level"][1]
    assert {s["source"] for s in high["samples"]} == {"estimated"}


async def test_failed_samples_leave_it_not_assessed(reasoning_audit_context, reasoning_server):
    respond = reasoning_server._chat_response

    def failing_high(body):
        if body.get("reasoning_effort") == "high":
            return httpx.Response(503, json={"error": {"message": "overloaded"}})
        return respond(body)

    reasoning_server._chat_response = failing_high  # type: ignore[method-assign]
    result = await _run(reasoning_audit_context)
    assert _keys(result) == ("not_assessed", "not_assessed")
    assert result.status == Status.INCONCLUSIVE and result.score is None
    assert all(f.recommendation for f in result.findings)  # what to change


@pytest.mark.parametrize("suite", ["deep", "full"])
async def test_a_refused_top_level_judges_the_highest_answering_level(
    reasoning_audit_context, reasoning_server, suite
):
    """#392: a local runtime that refuses the profile's top level (Inkling's
    ``max``, a documented alias of ``xhigh``) still gets a verdict over the
    levels that answered; the refusal stays in the evidence."""
    ctx = reasoning_audit_context
    ctx.options.suite = suite
    _use(ctx, reasoning_server, efforts=["low", "medium", "high", "xhigh", "max"],
         default="high")
    reasoning_server.reasoning_efforts = ["low", "medium", "high", "xhigh"]  # max → 400
    result = await _run(ctx)
    assert _keys(result) == ("scales", "consistent")
    top = "xhigh" if suite == "full" else "high"
    effect = _finding(result, EFFECT)
    assert effect.subject == top and effect.summary.startswith(f"{top} vs low:")
    assert _finding(result, BILLING).summary.startswith(f"{top} vs low:")
    assert effect.recommendation is None
    ev = effect.evidence
    assert ev["top"] == top and ev["lowest"] == "low"
    if suite == "full":
        assert ev["levels"][-1] == "max"
        (failed,) = ev["failed_levels"]
        assert failed["level"] == "max" and failed["status_codes"] == [400, 400]
        assert failed["error"]
        assert result.evidence["failed_levels"] == ev["failed_levels"]
    else:
        assert ev["failed_levels"] == []


async def test_a_refused_top_level_on_the_baseline_falls_back_too(
    reasoning_audit_context, reasoning_server, virtual_clock
):
    ctx = reasoning_audit_context
    ctx.options.suite = "full"
    _use(ctx, reasoning_server, efforts=["low", "medium", "high", "max"], default="high")
    reasoning_server.strip_effort = True
    base = MockServer.for_reasoning(reasoning_control(efforts=["low", "medium", "high"]))
    result = await _with_baseline(ctx, base)  # the baseline refuses max
    assert _keys(result)[0] == "ignored_by_relay"
    b = _finding(result, EFFECT).evidence["baseline"]
    assert b["effect"] == "scales" and b["top"] == "high"
    assert [f["level"] for f in b["failed_levels"]] == ["max"]
    assert _finding(result, EFFECT).evidence["failed_levels"] == []
    assert _finding(result, EFFECT).evidence["shared_levels"] == ["low", "medium", "high"]


async def test_compare_mode_judges_both_sides_over_the_same_levels(
    reasoning_audit_context, reasoning_server, virtual_clock
):
    """#392: the target refuses ``max``, the baseline answers it: both sides
    are judged over the levels that answered on both, so the baseline's
    verdict compares like with like."""
    ctx = reasoning_audit_context
    ctx.options.suite = "full"
    _use(ctx, reasoning_server, efforts=["low", "medium", "high", "max"], default="high")
    reasoning_server.reasoning_efforts = ["low", "medium", "high"]  # target: max → 400
    base = MockServer.for_reasoning(
        reasoning_control(efforts=["low", "medium", "high", "max"], default="high"))
    result = await _with_baseline(ctx, base)
    assert _keys(result) == ("scales", "consistent") and result.baseline_compared
    ev = _finding(result, EFFECT).evidence
    assert ev["shared_levels"] == ["low", "medium", "high"]
    assert (ev["lowest"], ev["top"]) == ("low", "high")
    assert (ev["baseline"]["lowest"], ev["baseline"]["top"]) == ("low", "high")
    assert [f["level"] for f in ev["failed_levels"]] == ["max"]  # target side
    assert ev["baseline"]["failed_levels"] == []  # baseline side
    assert _sent(base).count("max") == 2  # the baseline answered it


async def test_a_single_level_sends_nothing(reasoning_audit_context, reasoning_server):
    ctx = reasoning_audit_context
    for suite in ("deep", "full"):
        ctx.options.suite = suite
        _use(ctx, reasoning_server, efforts=["high"])
        result = await _run(ctx)
        assert _keys(result) == ("not_assessed", "not_assessed")
        assert _finding(result, EFFECT).evidence["reason"] == "single_level"
        assert all(f.recommendation for f in result.findings)
        assert reasoning_server.requests == []
        assert result.evidence["calls"] == 0


@pytest.mark.parametrize(
    ("profile_kwargs", "key"),
    [({"reasoning": False, "reasoning_control": None}, "not_claimed"),
     ({"reasoning_control": None}, "no_reference"),
     (None, "no_reference")],
)
async def test_not_applicable_sends_nothing_and_leaves_capability_unchanged(
    reasoning_audit_context, reasoning_server, profile_kwargs, key
):
    ctx = reasoning_audit_context
    ctx.profile = None if profile_kwargs is None else reasoning_profile(**profile_kwargs)
    result = await _run(ctx)
    assert [(f.id, f.outcome) for f in result.findings] == [(APPLICABLE, key)]
    assert result.status == Status.INFO and result.score is None
    assert reasoning_server.requests == []
    other = DetectorResult(id="capability", name="Capability",
                           dimension=result.dimension, status=Status.PASS, score=80.0)
    before = {d.dimension: d.score for d in build_dimensions([other], None)}
    after = {d.dimension: d.score for d in build_dimensions([other, result], None)}
    assert before == after


# --------------------------------------------------------------------------- #
# Suites
# --------------------------------------------------------------------------- #
def _ids(suite: str, dims: list[str] | None = None) -> set[str]:
    return {d.id for d in select_detectors(suite, has_judge=False, has_baseline=False,
                                           enabled=lambda _: True, dimensions=dims)}


def test_selected_in_deep_full_and_custom_capability_only():
    for suite in ("deep", "full"):
        assert "reasoning_effort" in _ids(suite)
    assert "reasoning_effort" in _ids("custom", ["capability"])
    assert "reasoning_effort" not in _ids("custom", ["model_identity"])
    for suite in ("smoke", "standard"):
        assert "reasoning_effort" not in _ids(suite)
    assert ReasoningEffortDetector.cost_hint == 14


# --------------------------------------------------------------------------- #
# none switches reasoning off (#398): opt-in per profile, no extra request
# --------------------------------------------------------------------------- #
def test_none_reasoning_per_sample():
    reasoning = {"completion_tokens": 600, "completion_tokens_details": {"reasoning_tokens": 506}}
    assert none_reasoning(_o(usage=reasoning)) == 506
    zero = {"completion_tokens": 10, "completion_tokens_details": {"reasoning_tokens": 0}}
    assert none_reasoning(_o(usage=zero)) == 0
    assert none_reasoning(_o(usage=zero, chars=2000)) == 500  # visible text wins over a 0
    assert none_reasoning(_o(chars=400)) == 100
    # hidden and unitemized: the output-minus-visible estimate is too coarse
    assert none_reasoning(_o(usage={"completion_tokens": 600})) is None
    assert none_reasoning(_o(status=503)) is None


@pytest.mark.parametrize(
    ("amounts", "baseline", "expected"),
    [
        ([0, 0], None, ("honoured", 0)),
        ([NONE_MAX_REASONING_TOKENS, NONE_MAX_REASONING_TOKENS], None,
         ("honoured", NONE_MAX_REASONING_TOKENS)),
        ([NONE_MAX_REASONING_TOKENS + 1] * 2, None, ("ignored", NONE_MAX_REASONING_TOKENS + 1)),
        ([506, 506], None, ("ignored", 506)),
        ([506, None], None, ("ignored", 506)),
        ([None, None], None, ("not_assessed", None)),
        ([], None, ("not_assessed", None)),
        ([506, 506], [0, 0], ("ignored", 506)),  # the vendor's own API honours it
        ([506, 506], [480, 520], ("not_assessed", 506)),  # the model, not the relay
        ([506, 506], [None], ("ignored", 506)),
    ],
)
def test_judge_none(amounts, baseline, expected):
    assert judge_none(amounts, baseline) == expected


def _none_profile(ctx: AuditContext, server: MockServer, none_disables: bool | None,
                  none_tokens: int) -> None:
    _use(ctx, server, efforts=["none", "low", "high"], default="low",
         none_disables=none_disables)
    server.reasoning_tokens_by_effort = {**server.reasoning_tokens_by_effort,
                                         "none": none_tokens}


def _none_finding(result: DetectorResult):
    return next((f for f in result.findings if f.id == NONE), None)


async def test_none_honoured_from_the_sweep_samples(reasoning_audit_context, reasoning_server):
    ctx = reasoning_audit_context
    _none_profile(ctx, reasoning_server, True, 0)
    result = await _run(ctx)
    f = _none_finding(result)
    assert f is not None and f.outcome == "honoured" and f.status == Status.PASS
    assert f.evidence["median_reasoning"] == 0 and f.evidence["per_sample"] == [0, 0]
    assert f.evidence["threshold"] == NONE_MAX_REASONING_TOKENS
    # no extra request: the effect sweep's own none samples
    assert _sent(reasoning_server) == ["none", "high", "none", "high"]
    assert result.evidence["calls"] == 4 and result.evidence["none_disables"] is True


@pytest.mark.parametrize("suite", ["deep", "full"])
async def test_none_ignored_warns_medium(reasoning_audit_context, reasoning_server, suite):
    # the issue: ~506 reasoning tokens at none
    ctx = reasoning_audit_context
    ctx.options.suite = suite
    _none_profile(ctx, reasoning_server, True, 506)
    result = await _run(ctx)
    f = _none_finding(result)
    assert f is not None and f.outcome == "ignored"
    assert f.status == Status.WARN and f.severity == Severity.MEDIUM and f.score == 50.0
    assert f.evidence["median_reasoning"] == 506
    assert f.recommendation and "none" in f.summary
    assert result.status == Status.WARN
    assert _sent(reasoning_server).count("none") == 2


@pytest.mark.parametrize("asserted", [None, False])
async def test_none_is_not_judged_unless_the_profile_asserts_it(
    reasoning_audit_context, reasoning_server, asserted
):
    # Inkling documents that none only steers toward no reasoning (false);
    # a profile that says nothing (null) is not judged either
    ctx = reasoning_audit_context
    _none_profile(ctx, reasoning_server, asserted, 506)
    result = await _run(ctx)
    assert _none_finding(result) is None
    assert result.evidence["none_disables"] is asserted
    assert len(_sent(reasoning_server)) == 4


async def test_a_refused_none_is_not_assessed(reasoning_audit_context, reasoning_server):
    ctx = reasoning_audit_context
    _none_profile(ctx, reasoning_server, True, 0)
    reasoning_server.reasoning_efforts = ["low", "high"]  # none → 400
    result = await _run(ctx)
    f = _none_finding(result)
    assert f is not None and f.outcome == "not_assessed" and f.score is None
    assert f.evidence["reason"] == "no_answer" and f.recommendation


async def test_a_baseline_that_reasons_at_none_too_is_not_assessed(
    reasoning_audit_context, reasoning_server, virtual_clock
):
    ctx = reasoning_audit_context
    _none_profile(ctx, reasoning_server, True, 506)
    base = MockServer.for_reasoning(ctx.profile.model.reasoning_control)
    base.reasoning_tokens_by_effort = {**base.reasoning_tokens_by_effort, "none": 500}
    result = await _with_baseline(ctx, base)
    f = _none_finding(result)
    assert f is not None and f.outcome == "not_assessed"
    assert f.evidence["reason"] == "baseline_reasons"
    assert f.evidence["baseline_median_reasoning"] == 500
