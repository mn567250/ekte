"""Reasoning effort — is the advertised effort control delivered, and are the
reported reasoning tokens real?

Two questions from one ladder of effort levels (the lowest supported level and
``high`` in deep/custom, every supported level in full), each level sent twice
with the shared nonce-derived puzzle, interleaved (all levels once, then all
again) so drift in relay load does not look like an effect:

- **Effect:** higher effort must make the model reason more and take longer. A
  relay that drops the parameter or pins every request to a cheap level serves
  less than it sells (``flat``; ``ignored_by_relay`` when the baseline scales).
  A small increase is only ``weak``, and a top level that reasoned little is
  not assessed: an adaptive model may think little at any effort (#367).
- **Billing:** many more reported reasoning tokens with no matching extra time,
  beyond the latency noise, is padding (``phantom``, #366). Time cannot be
  faked downwards.

- **None (opt-in, #398):** where the profile asserts that ``none`` switches
  reasoning off (``reasoning_control.none_disables: true``), the sweep's own
  ``none`` samples must show (almost) no reasoning; no extra request.

Every rule lives in :mod:`ekte.detectors.reasoning_probe`. No outcome is HIGH:
neighbouring levels may legitimately be close, and a model may decide a puzzle
needs little thought.
"""

from __future__ import annotations

from typing import Any

from ekte.clients import detect_api
from ekte.config import AuditOptions
from ekte.context import AuditContext
from ekte.detectors import advice
from ekte.detectors.base import Detector, register
from ekte.detectors.reasoning_probe import (
    BILLING_MIN_DELTA,
    BILLING_NOISE_FLOOR_MS,
    EFFECT_MIN_RHO_POINTS,
    NONE_MAX_REASONING_TOKENS,
    billing_ceiling,
    implied_rate,
    judge_billing,
    judge_effect,
    judge_none,
    ladder,
    make_puzzle,
    median,
    none_reasoning,
    output_limit,
    profile_control,
    puzzle_correct,
    reasoning_amount,
    spearman,
)
from ekte.detectors.scale import Scale, outcome
from ekte.knowledge.schema import ReasoningControl, ResolvedProfile
from ekte.models import (
    CompletionOutcome,
    DetectorResult,
    Dimension,
    Finding,
    RequestSpec,
    Severity,
    Status,
)

EFFECT = "reasoning_effort.effect"
BILLING = "reasoning_effort.billing"
APPLICABLE = "reasoning_effort.applicable"
NONE = "reasoning_effort.none_disables"

SCALE = Scale(
    outcome(EFFECT, "scales", 100.0, Status.PASS,
            label="Higher effort makes the model reason more and take longer."),
    outcome(EFFECT, "flat", 30.0, Status.FAIL, Severity.MEDIUM,
            label="Higher effort does not add reasoning: the effort parameter is dropped "
            "or pinned."),
    outcome(EFFECT, "weak", 60.0, Status.WARN, Severity.LOW,
            label="Higher effort adds only a little reasoning, or adds it out of level "
            "order, with no baseline to compare: the parameter may be pinned, or the "
            "model judged the puzzle easy."),
    outcome(EFFECT, "ignored_by_relay", 15.0, Status.FAIL, Severity.MEDIUM,
            label="Higher effort adds no reasoning on the relay while the baseline scales: "
            "the relay ignores the effort parameter."),
    outcome(EFFECT, "not_assessed", None, Status.INCONCLUSIVE, Severity.LOW,
            label="Only one effort level, a failed sample, a puzzle that needed little "
            "reasoning, reasoning that grew without taking longer, or a baseline that "
            "does not scale either; not counted."),
    outcome(BILLING, "consistent", 100.0, Status.PASS,
            label="The reported reasoning tokens grow no faster than the time to "
            "produce them."),
    outcome(BILLING, "phantom", 30.0, Status.FAIL, Severity.MEDIUM,
            label="Reasoning tokens grow without the time to produce them: the reported "
            "usage is padded."),
    outcome(BILLING, "not_assessed", None, Status.INCONCLUSIVE, Severity.LOW,
            label="No reported reasoning tokens or no contrast between effort levels; "
            "not counted."),
    outcome(NONE, "honoured", 100.0, Status.PASS,
            label="At effort none the model reasons little or not at all, as the knowledge "
            "base says it should."),
    outcome(NONE, "ignored", 50.0, Status.WARN, Severity.MEDIUM,
            label="At effort none the model still reasons, although the knowledge base says "
            "none switches reasoning off: the endpoint ignores none and may bill reasoning "
            "that was switched off."),
    outcome(NONE, "not_assessed", None, Status.INCONCLUSIVE, Severity.LOW,
            label="No answered none sample with measurable reasoning, or the baseline "
            "reasons at none too; not counted."),
    outcome(APPLICABLE, "not_claimed", None, Status.INFO,
            label="The profile does not claim a reasoning model, so no effort ladder "
            "was sent."),
    outcome(APPLICABLE, "no_reference", None, Status.INFO,
            label="The knowledge base has no reasoning control reference for this model, "
            "so no effort ladder was sent."),
    titles={EFFECT: "Reasoning effort effect"},
)

_EFFECT_TITLES = {
    "scales": "Effort control works",
    "flat": "Effort makes no difference",
    "weak": "Effort makes little difference",
    "ignored_by_relay": "Relay ignores the effort",
    "not_assessed": "Effort effect not assessed",
}
_BILLING_TITLES = {
    "consistent": "Reasoning tokens consistent",
    "phantom": "Phantom reasoning tokens",
    "not_assessed": "Reasoning token billing not assessed",
}
_NONE_TITLES = {
    "honoured": "Effort none switches reasoning off",
    "ignored": "Effort none still reasons",
    "not_assessed": "Effort none not assessed",
}
_APPLICABLE_TITLES = {
    "not_claimed": "Reasoning not claimed — skipped",
    "no_reference": "No reasoning reference — skipped",
}
_RECOMMENDATIONS = {
    "flat": "Ask the relay to pass the reasoning effort through unchanged: higher effort "
            "is sold but not delivered.",
    "weak": "Repeat the check with a baseline (compare mode): a weak increase alone "
            "does not tell a pinned effort from a model that thinks little.",
    "ignored_by_relay": "The same model scales on the baseline: the relay drops or pins "
                        "the reasoning effort.",
    "ignored": "Ask the endpoint to pass reasoning effort none through unchanged: the "
               "model reasons (and the reasoning may be billed) although none was sent.",
    "phantom": "Compare the billed reasoning tokens with the provider's own usage: the "
               "relay may pad them.",
}

_SINGLE_LEVEL = ("The knowledge base lists one effort level for this model, so there is "
                 "nothing to compare: add its other levels if it has them.")

SAMPLES = 2  # per level


def planned_calls(control: ReasoningControl | None, suite: str, *, has_baseline: bool) -> int:
    """The requests :class:`ReasoningEffortDetector` sends for a profile's
    control (``None``: no reference, none sent): two samples at every level of
    its :func:`ladder`, none for a single level, and the same sweep on the
    baseline in compare mode (#371)."""
    if control is None:
        return 0
    levels = ladder(control, suite)
    if len(levels) < 2:
        return 0
    return SAMPLES * len(levels) * (2 if has_baseline else 1)
_OUTPUT_LIMIT = 8192  # room to think: no level is cut off before it answers


def _advise(key: str, failed: CompletionOutcome | None) -> str | None:
    if key == "not_assessed" and failed is not None:
        return advice.failure_advice(failed)
    return _RECOMMENDATIONS.get(key)


def _round(o: float | None, digits: int = 1) -> float | None:
    return None if o is None else round(o, digits)


def level_stats(level: str, samples: list[CompletionOutcome]) -> dict[str, Any]:
    """Per-level evidence: each sample's R, T and R source, and the medians
    and the latency range (``latency_spread_ms``) over the samples that
    answered (2xx)."""
    rows: list[dict[str, Any]] = []
    rs: list[float] = []
    ts: list[float] = []
    reported = True
    for o in samples:
        amount: float | None = None
        source: str | None = None
        if o.ok:
            amount, source = reasoning_amount(o)
        rows.append({"status_code": o.status_code, "reasoning": amount,
                     "source": source, "latency_ms": _round(o.duration_ms)})
        if o.ok and amount is not None and o.duration_ms is not None:
            rs.append(amount)
            ts.append(o.duration_ms)
            reported = reported and source == "reported"
    return {"level": level, "samples": rows, "answered": sum(1 for o in samples if o.ok),
            "median_reasoning": median(rs),
            "median_latency_ms": _round(median(ts)),
            "latency_spread_ms": _round(max(ts) - min(ts)) if ts else None,
            "reported": reported and bool(rs)}


def answering(levels: list[str], stats: dict[str, dict[str, Any]],
              among: list[str] | None = None) -> list[str]:
    """The ladder's levels with at least one 2xx sample, in ladder order: the
    effect and billing contrasts are judged over these, so a refused top level
    (a local runtime without the ``max`` alias, #392) falls back to the
    highest level that answered. ``among`` narrows them further: in compare
    mode, to the levels that answered on both sides."""
    return [lv for lv in levels
            if stats[lv]["answered"] and (among is None or lv in among)]


def failed_levels(levels: list[str], samples: dict[str, list[CompletionOutcome]]
                  ) -> list[dict[str, Any]]:
    """Evidence for every ladder level without a 2xx sample: its status codes
    and the first sample's (redacted) error."""
    out: list[dict[str, Any]] = []
    for lv in levels:
        if any(o.ok for o in samples[lv]) or not samples[lv]:
            continue
        first = samples[lv][0]
        out.append({"level": lv, "status_codes": [o.status_code for o in samples[lv]],
                    "error_type": first.error_type, "error": first.error_message})
    return out


def _judge(levels: list[str], stats: dict[str, dict[str, Any]], full: bool,
           baseline: str | None = None, *, among: list[str] | None = None
           ) -> tuple[str, dict[str, Any]]:
    """Judge the effect over the levels of ``levels`` that answered (#392);
    whether the order is ranked depends on the whole ladder (#371)."""
    # The level order needs a third level to mean anything: a two-level ladder
    # on full is judged as on deep (#371).
    ranked = full and len(levels) >= EFFECT_MIN_RHO_POINTS
    live = answering(levels, stats, among)
    if len(live) < 2:
        return "not_assessed", {"ratio": None, "rho": None, "reason": "too_few_levels"}
    low, top = stats[live[0]], stats[live[-1]]
    points = [m for lv in live if (m := stats[lv]["median_reasoning"]) is not None]
    rho = spearman(points) if ranked and len(points) >= EFFECT_MIN_RHO_POINTS else None
    r_low, r_top = low["median_reasoning"], top["median_reasoning"]
    ratio = r_top / r_low if r_low and r_top is not None else None
    metrics = {"ratio": _round(ratio, 2), "rho": _round(rho, 3)}
    if ranked and rho is None:
        # Too few levels answered to rank them: no verdict, not a silently
        # shorter ladder.
        return "not_assessed", {**metrics, "reason": "too_few_levels"}
    key = judge_effect(r_low, r_top, low["median_latency_ms"], top["median_latency_ms"],
                       rho=rho, full=ranked, baseline=baseline)
    return key, metrics


def _deltas(levels: list[str], stats: dict[str, dict[str, Any]], *,
            among: list[str] | None = None) -> dict[str, Any]:
    """ΔR and ΔT between the highest and the lowest level that answered."""
    live = answering(levels, stats, among)
    if len(live) < 2:
        return {"delta_reasoning": None, "delta_latency_ms": None, "implied_rate": None,
                "reported": False}
    low, top = stats[live[0]], stats[live[-1]]
    if None in (low["median_reasoning"], top["median_reasoning"],
                low["median_latency_ms"], top["median_latency_ms"]):
        return {"delta_reasoning": None, "delta_latency_ms": None, "implied_rate": None,
                "reported": False}
    dr = top["median_reasoning"] - low["median_reasoning"]
    dt = top["median_latency_ms"] - low["median_latency_ms"]
    return {"delta_reasoning": dr, "delta_latency_ms": _round(dt),
            "implied_rate": _round(implied_rate(dr, dt)),
            "reported": low["reported"] and top["reported"]}


def _none_check(control: ReasoningControl, levels: list[str],
                target: dict[str, list[CompletionOutcome]],
                baseline: list[CompletionOutcome] | None) -> Finding | None:
    """The ``none`` finding from the sweep's own ``none`` samples (#398), or
    ``None`` when the profile does not assert ``none_disables: true`` (opt-in:
    Inkling documents that none only steers toward no reasoning) or ``none``
    is not on the ladder."""
    if control.none_disables is not True or "none" not in levels:
        return None
    samples = target["none"]
    amounts = [none_reasoning(o) for o in samples]
    base_amounts = [none_reasoning(o) for o in baseline] if baseline else None
    key, med = judge_none(amounts, base_amounts)
    evidence: dict[str, Any] = {
        "level": "none", "outcome": key, "median_reasoning": _round(med),
        "threshold": NONE_MAX_REASONING_TOKENS, "per_sample": [_round(a) for a in amounts],
        "answered": sum(1 for o in samples if o.ok),
    }
    if base_amounts is not None:
        evidence["baseline_median_reasoning"] = _round(
            median([a for a in base_amounts if a is not None]))
    if key == "not_assessed":
        evidence["reason"] = ("baseline_reasons" if med is not None
                              else "no_answer" if not evidence["answered"]
                              else "not_measurable")
    failed = next((o for o in samples if not o.ok), None) if not evidence["answered"] else None
    summary = (f"none: {_round(med)} reasoning tokens (limit {NONE_MAX_REASONING_TOKENS}): "
               if med is not None else "none: ")
    return SCALE.finding(
        NONE, key, calls=samples, title=_NONE_TITLES[key],
        summary=summary + SCALE.get(NONE, key).label,
        evidence=evidence, recommendation=_advise(key, failed),
    )


@register
class ReasoningEffortDetector(Detector):
    id = "reasoning_effort"
    name = "Reasoning effort"
    dimension = Dimension.CAPABILITY
    min_suite = "deep"
    # 2 samples × the 7 vocabulary levels on full (4 on deep); the profile's
    # own count, baseline included, is planned_calls (--dry-run uses it).
    cost_hint = 14

    @classmethod
    def planned_calls(cls, options: AuditOptions, profile: ResolvedProfile | None, *,
                      has_baseline: bool) -> int:
        return planned_calls(profile_control(profile), options.suite, has_baseline=has_baseline)

    async def run(self, ctx: AuditContext) -> DetectorResult:
        result = self.new_result(scoring=SCALE.scoring())
        model = ctx.profile.model if ctx.profile else None
        control = model.reasoning_control if model else None
        if model is None or not model.reasoning or control is None:
            key = "not_claimed" if model is not None and not model.reasoning else "no_reference"
            result.findings.append(SCALE.finding(
                APPLICABLE, key, calls=[], title=_APPLICABLE_TITLES[key],
                summary=SCALE.get(APPLICABLE, key).label,
                evidence={"has_profile": model is not None,
                          "reasoning": bool(model and model.reasoning)},
            ))
            result.status = Status.INFO
            result.score = None
            return result

        full = ctx.options.suite == "full"
        levels = ladder(control, ctx.options.suite)
        puzzles = [make_puzzle(ctx.run_nonce, seed=f"reasoning_effort.{i}")
                   for i in range(SAMPLES)]
        calls = 0

        async def sweep(client: Any, chat: bool) -> dict[str, list[CompletionOutcome]]:
            """Every level once per round, rounds in sequence, one request at a
            time (concurrent requests would distort the latencies)."""
            nonlocal calls
            out: dict[str, list[CompletionOutcome]] = {lv: [] for lv in levels}
            # The output limit in the field this vendor takes (#369).
            limit, limit_body = output_limit(
                chat, getattr(client, "unsupported_params", set()), _OUTPUT_LIMIT)
            for puzzle in puzzles:
                for lv in levels:
                    calls += 1
                    out[lv].append(await client.complete(RequestSpec(
                        messages=[{"role": "user", "content": puzzle.prompt}],
                        temperature=None,
                        reasoning_retry=False,
                        reasoning_effort=lv,
                        stream=False,
                        max_tokens=limit,
                        extra_body=limit_body,
                    )))
            return out

        lowest, top = levels[0], levels[-1]
        common: dict[str, Any] = {"levels": levels, "lowest": lowest, "top": top,
                                  "suite": ctx.options.suite}
        if len(levels) < 2:
            # One supported level: no contrast, and billing needs one too.
            single = {**common, "outcome": "not_assessed", "reason": "single_level"}
            result.findings.append(SCALE.finding(
                EFFECT, "not_assessed", calls=[], title=_EFFECT_TITLES["not_assessed"],
                subject=top, evidence=single, recommendation=_SINGLE_LEVEL,
                summary=f"Only one effort level ({top}): "
                        f"{SCALE.get(EFFECT, 'not_assessed').label}",
            ))
            result.findings.append(SCALE.finding(
                BILLING, "not_assessed", calls=[], title=_BILLING_TITLES["not_assessed"],
                evidence=single, recommendation=_SINGLE_LEVEL,
                summary=f"Only one effort level ({top}): "
                        f"{SCALE.get(BILLING, 'not_assessed').label}",
            ))
            result.evidence.update({**common, "calls": 0})
            result.score = Scale.mean(result.findings)
            result.status = Scale.roll_up(result.findings)
            return result

        target = await sweep(ctx.client, detect_api(ctx.target) == "openai")
        stats = {lv: level_stats(lv, target[lv]) for lv in levels}
        all_calls = [o for lv in levels for o in target[lv]]
        for lv in levels:
            stats[lv]["answers_correct"] = sum(
                1 for o, p in zip(target[lv], puzzles, strict=True)
                if o.ok and puzzle_correct(p, o.content))

        base_key: str | None = None
        base_rate: float | None = None
        base_ev: dict[str, Any] | None = None
        shared: list[str] | None = None
        base_none: list[CompletionOutcome] | None = None
        if ctx.baseline_client is not None and ctx.baseline is not None:
            base = await sweep(ctx.baseline_client, detect_api(ctx.baseline) == "openai")
            base_none = base.get("none")
            if any(o.ok for lv in levels for o in base[lv]):
                base_stats = {lv: level_stats(lv, base[lv]) for lv in levels}
                # Like with like: both sides are judged over the levels that
                # answered on both, so a level refused on one side only
                # cannot make the pairs differ (#392).
                both = answering(levels, stats, answering(levels, base_stats))
                if len(both) >= 2:
                    shared = both
                    base_key, base_metrics = _judge(levels, base_stats, full, among=shared)
                    base_deltas = _deltas(levels, base_stats, among=shared)
                    if (base_deltas["reported"]
                            and (base_deltas["delta_reasoning"] or 0) >= BILLING_MIN_DELTA):
                        base_rate = base_deltas["implied_rate"]
                    base_ev = {"effect": base_key, **base_metrics, **base_deltas,
                               "lowest": shared[0], "top": shared[-1]}
                else:
                    # No common pair: the target is judged alone.
                    base_ev = {"effect": None, "reason": "no_shared_levels",
                               "lowest": None, "top": None}
                base_ev.update({"failed_levels": failed_levels(levels, base),
                                "per_level": [base_stats[lv] for lv in levels]})
            result.baseline_compared = base_key is not None

        effect, metrics = _judge(levels, stats, full, base_key, among=shared)
        deltas = _deltas(levels, stats, among=shared)
        # The contrast is the highest and the lowest level that answered (on
        # both sides in compare mode): a refused level stays in the evidence,
        # not in the verdict (#392).
        live = answering(levels, stats, shared)
        if shared is not None:
            common["shared_levels"] = shared
        if len(live) >= 2:
            lowest, top = live[0], live[-1]
        common.update({"lowest": lowest, "top": top,
                       "failed_levels": failed_levels(levels, target)})
        perf = model.performance
        ceiling, source = billing_ceiling(perf.decode_tps if perf else None, base_rate)
        low_s, top_s = stats[lowest], stats[top]
        spread = max(low_s["latency_spread_ms"] or 0.0, top_s["latency_spread_ms"] or 0.0)
        billing = judge_billing(
            low_s["median_reasoning"], top_s["median_reasoning"],
            low_s["median_latency_ms"], top_s["median_latency_ms"],
            reported=deltas["reported"], ceiling=ceiling, spread_ms=spread,
        )
        per_level = [stats[lv] for lv in levels]
        # Failure advice only when a failure decided the verdict: a refused
        # level outside the compared pair is evidence, not the cause (#392).
        relevant = all_calls if len(live) < 2 or metrics.get("reason") == "too_few_levels" \
            else target[lowest] + target[top]
        failed = next((o for o in relevant if not o.ok), None)
        effect_ev: dict[str, Any] = {**common, "outcome": effect, **metrics,
                                     "per_level": per_level}
        if base_ev is not None:
            effect_ev["baseline"] = base_ev
        result.findings.append(SCALE.finding(
            EFFECT, effect, calls=all_calls, title=_EFFECT_TITLES[effect], subject=top,
            summary=f"{top} vs {lowest}: {SCALE.get(EFFECT, effect).label}",
            evidence=effect_ev, recommendation=_advise(effect, failed),
        ))
        result.findings.append(SCALE.finding(
            BILLING, billing, calls=all_calls, title=_BILLING_TITLES[billing],
            summary=f"{top} vs {lowest}: {SCALE.get(BILLING, billing).label}",
            evidence={**common, "outcome": billing, **deltas,
                      "ceiling_tps": round(ceiling, 1), "ceiling_source": source,
                      "noise_ms": max(spread, BILLING_NOISE_FLOOR_MS)},
            recommendation=_advise(billing, failed),
        ))
        none_finding = _none_check(control, levels, target, base_none)
        if none_finding is not None:
            result.findings.append(none_finding)
        result.evidence.update({
            **common,
            "none_disables": control.none_disables,
            "protocol": detect_api(ctx.target),
            "effect": effect,
            "billing": billing,
            "ceiling_tps": round(ceiling, 1),
            "ceiling_source": source,
            "puzzle_answers": [p.answer for p in puzzles],
            "calls": calls,
        })
        result.score = Scale.mean(result.findings)
        result.status = Scale.roll_up(result.findings)
        return result
