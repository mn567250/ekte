"""Performance probe — controlled latency / TTFT / throughput measurement.

The audit's own requests mix prompt and output sizes, so their timings describe
nothing in particular. This probe sends N uniform streaming requests per
endpoint instead, and every one is uncacheable: a random request id opens the
prompt (prompt caches key on the prefix, response caches on the whole request),
the topic rotates, no cache controls are sent, and the prompt stays far below
the 1024-token automatic-caching minimum. A response that still comes back
cached, or repeats an earlier one verbatim, is flagged and left out of the stats.

Order of work, per endpoint (target and baseline alternate in compare mode so
network drift during the run hits both equally):

1. three ``GET /models`` pings (``Cache-Control: no-cache``) — network round trip
2. one warm-up request — reported as cold start, excluded from the stats
3. N probe requests per request mode
4. (deep/full) a burst at the reliability concurrency — throughput under load

Requests stream by default; ``performance_streaming=False`` measures relays that
cannot stream. The full suite measures both modes, interleaved.

No reasoning-effort parameter is sent, so a reasoning model thinks at its
default effort (the report says so); the reasoning detectors are the ones that
send effort levels, and only from a profile's ``reasoning_control``.

A reasoning model can spend the whole output budget on thinking (#394). When the
target streams its reasoning, TTFT and decode are timed from the first token of
either kind (reasoning or content) and the decode rate counts the reasoning
tokens, labelled "reasoning included" in the findings; the per-request
``ttft_ms`` / ``decode_tps_*`` the report and its charts keep stay content-only,
so stored runs compare as before. When the reasoning is hidden and no visible
token arrived, TTFT and decode are ``not_assessed`` and the finding names the
budget. The budget itself is never raised: it is part of the measurement, and
a larger one would change both cost and comparability with earlier runs.

The probe scores the performance dimension, mostly on *consistency* — steady
latency, TTFT and throughput, few failures, little slowdown under load — so an
endpoint that is slow but steady (a local or self-hosted model) is not marked
down for not being a data centre. Speed itself is one check: compared with the
trusted baseline, or else with the knowledge base's published reference range,
where only a much faster target (consistent with a smaller model) counts
against it. Findings are at most LOW severity: they move the score, never the
risk verdict. Runs on deep/full/custom, and with 5 requests on the standard
suite in compare mode (too few samples for the consistency checks).
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ekte import prompts
from ekte.config import AuditOptions
from ekte.context import AuditContext
from ekte.detectors import advice, perf_probe
from ekte.detectors.base import Detector, register
from ekte.detectors.perf_probe import (
    PINGS,
    STANDARD_COMPARE_REQUESTS,
    burst_size,
    consistency_outcomes,
    error_outcomes,
    load_outcomes,
    planned_probe_requests,
)
from ekte.detectors.perf_probe import Endpoint as _Endpoint
from ekte.detectors.perf_probe import deep as _deep
from ekte.detectors.perf_probe import fmt as _fmt
from ekte.detectors.perf_probe import r as _r
from ekte.detectors.perf_probe import signed as _signed
from ekte.detectors.perf_probe import tail_key as _tail_key
from ekte.detectors.perf_probe import tail_ratio as _tail_ratio
from ekte.detectors.reasoning_probe import CHARS_PER_TOKEN
from ekte.detectors.scale import Scale, outcome
from ekte.knowledge.schema import PerformanceReference
from ekte.models import (
    CompletionOutcome,
    DetectorResult,
    Dimension,
    EndpointPerformance,
    Finding,
    RequestRecord,
    RequestSpec,
    Severity,
    Status,
)
from ekte.perf import summarize_endpoint
from ekte.perf.recorder import _decode_tps as decode_rate
from ekte.perf.recorder import last_record
from ekte.perf.summary import failed_seqs, hidden_reasoning
from ekte.utils.stats import percentile

__all__ = [
    "PINGS",
    "STANDARD_COMPARE_REQUESTS",
    "PerformanceDetector",
    "_deep",
    "_tail_key",
    "_tail_ratio",
    "burst_size",
    "estimated_calls",
    "planned_probe_requests",
    "probe_modes",
    "stream_mode",
]

# Decode throughput this far above the reference suggests a smaller model.
_FAST_RATIO = 2.0
# Minimum clean samples per side before comparing throughput.
_MIN_COMPARE_SAMPLES = 5


def probe_modes(options: AuditOptions) -> list[bool]:
    """Request modes to probe (True = streaming), headline mode first."""
    if options.suite == "full":
        return [True, False]
    return [options.performance_streaming]


def stream_mode(options: AuditOptions) -> str:
    """The configured probe request mode: "stream", "non_stream" or "both"."""
    modes = probe_modes(options)
    if len(modes) > 1:
        return "both"
    return "stream" if modes[0] else "non_stream"


def estimated_calls(options: AuditOptions, *, has_baseline: bool) -> int:
    """API calls the probe makes across all endpoints — for ``--dry-run``."""
    n = planned_probe_requests(options, has_baseline=has_baseline)
    if n == 0:
        return 0
    per_endpoint = PINGS + 1 + (n + burst_size(options, n)) * len(probe_modes(options))
    return per_endpoint * (2 if has_baseline else 1)


_consistency = consistency_outcomes

# The consistency titles when TTFT and decode count reasoning tokens (#394).
FIRST_TOKEN_ANY = "First token (reasoning included)"
DECODE_ANY = "Decode throughput (reasoning included)"
perf_probe.CONSISTENCY_TITLE.setdefault(
    FIRST_TOKEN_ANY, "First token consistency (reasoning included)"
)
perf_probe.CONSISTENCY_TITLE.setdefault(
    DECODE_ANY, "Decode throughput consistency (reasoning included)"
)

# TTFT and decode could not be measured: the output budget went to reasoning.
REASONING_BUDGET_ADVICE = (
    "The model spent the probe's output budget on reasoning before any visible token, and "
    "the relay does not stream the reasoning: raise --performance-max-tokens (for example "
    "to 1024) to leave room for the answer, or audit through an endpoint that streams the "
    "reasoning."
)


@dataclass
class _AnyKind:
    """A streamed probe request timed from its first token of either kind."""

    first_ms: float | None
    decode_tps: float | None
    reasoning: bool  # reasoning deltas were streamed


def _any_kind(outcome: CompletionOutcome, record: RequestRecord) -> _AnyKind:
    """First token of either kind (reasoning or content, as the streaming
    detector times it) and the decode rate after it, counting the reasoning
    tokens: the reported output tokens (which include them), else the visible
    tokens plus the streamed reasoning text at :data:`CHARS_PER_TOKEN`."""
    first = min(
        (t for t in (outcome.ttft_ms, outcome.first_reasoning_ms) if t is not None), default=None
    )
    tokens = record.output_tokens_reported
    if tokens is None:
        tokens = (record.output_tokens_local or 0) + round(outcome.reasoning_chars / CHARS_PER_TOKEN)
    return _AnyKind(
        first_ms=first,
        decode_tps=decode_rate(tokens, outcome.duration_ms, first),
        reasoning=outcome.first_reasoning_ms is not None,
    )


# Consistency first: an endpoint that is slow but steady scores well.
SCALE = Scale(
    outcome("performance.summary", "measured", None, Status.INFO,
            label="Latency, TTFT and throughput were measured."),
    outcome("performance.summary", "no_success", None, Status.INCONCLUSIVE,
            label="None of the probe requests succeeded."),
    *_consistency("performance.latency_consistency", "Latency"),
    *_consistency("performance.ttft_consistency", "Time to first token"),
    outcome("performance.ttft_consistency", "not_assessed", None, Status.INFO,
            label="Not assessed: the output budget went to hidden reasoning before any "
            "visible token."),
    *_consistency("performance.throughput_consistency", "Throughput"),
    outcome("performance.throughput_consistency", "not_assessed", None, Status.INFO,
            label="Not assessed: the output budget went to hidden reasoning before any "
            "visible token."),
    *error_outcomes(),
    *load_outcomes(),
    outcome("performance.cache_hit", "cached", 60, Status.WARN, Severity.LOW,
            label="Unique probe prompts came back from a cache (left out of the statistics)."),
    outcome("performance.cache_hit", "baseline_cached", None, Status.INFO,
            label="The baseline served unique probe prompts from a cache (not scored)."),
    outcome("performance.reference", "matches", 100, Status.PASS,
            label="Throughput is in line with the reference for this model."),
    outcome("performance.reference", "slower", None, Status.INFO,
            label="Slower than the reference (e.g. local or smaller hardware); not a failure."),
    outcome("performance.reference", "faster", 60, Status.WARN, Severity.LOW,
            label="Much faster than the reference (consistent with a smaller model)."),
    outcome("performance.reasoning", "hidden_reasoning", None, Status.INFO,
            label="The model spends hidden reasoning tokens; TTFT includes thinking."),
    outcome("performance.reasoning", "streamed_reasoning", None, Status.INFO,
            label="The model streams its reasoning; TTFT and decode count reasoning tokens."),
    outcome("performance.reasoning", "budget_spent", None, Status.INFO,
            label="The output budget went to hidden reasoning; TTFT and decode were not "
            "measured."),
    outcome("performance.relay_overhead", "compared", None, Status.INFO,
            label="Latency compared with the trusted baseline (informational)."),
    outcome("performance.skipped", "disabled", None, Status.INFO,
            label="The performance probe was disabled."),
)


@register
class PerformanceDetector(Detector):
    id = "performance"
    name = "Performance probe"
    dimension = Dimension.PERFORMANCE
    min_suite = "standard"
    cost_hint = 120

    @classmethod
    def applies(cls, suite: str, *, has_baseline: bool) -> bool:
        return perf_probe.probe_applies(suite, has_baseline=has_baseline)

    def __init__(self) -> None:
        self._counter = 0
        # The suite caps the probe below the consistency minimum (set per run).
        self._capped = False
        # Per streamed request (by seq): timed from the first token of either kind.
        self._any: dict[int, _AnyKind] = {}
        self._max_tokens = 0

    # -- request building --------------------------------------------------- #
    def _spec(self, max_tokens: int, *, stream: bool) -> RequestSpec:
        topics: list[str] = prompts.get("performance.topics")
        topic = topics[self._counter % len(topics)]
        self._counter += 1
        content = prompts.text("performance.probe", nonce=secrets.token_hex(8), topic=topic)
        # The fixed output budget is part of the measurement: never repeated. A
        # model that wants max_completion_tokens gets it from the client, which
        # renames the limit (profile or first 4xx) and keeps the rejection out of
        # the stats as a ``param_retry`` record.
        return RequestSpec(
            messages=[{"role": "user", "content": content}],
            temperature=None,
            max_tokens=max_tokens,
            stream=stream,
            reasoning_retry=False,
        )

    async def _call(self, ep: _Endpoint, max_tokens: int, stream: bool) -> RequestRecord | None:
        outcome = await ep.client.complete(self._spec(max_tokens, stream=stream))
        record = last_record()
        if record is None:
            return None
        if stream and outcome.ok:
            self._any[record.seq] = _any_kind(outcome, record)
        # A verbatim repeat of an earlier answer to a unique prompt is a cache hit.
        text = (outcome.content or "").strip()
        if outcome.ok and text:
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if digest in ep.seen:
                record.cached = True
            ep.seen.add(digest)
        return record

    # -- run ---------------------------------------------------------------- #
    async def run(self, ctx: AuditContext) -> DetectorResult:
        result = self.new_result(scoring=SCALE.scoring())
        result.score = None
        opts = ctx.options
        n = planned_probe_requests(opts, has_baseline=ctx.has_baseline)
        if n <= 0:
            result.status = Status.NOT_RUN
            result.findings.append(
                SCALE.finding(
                    "performance.skipped",
                    "disabled",
                    title="Performance probe disabled",
                    summary="performance_requests <= 0; no probe requests were sent.",
                    evidence={"performance_requests": opts.performance_requests},
                    recommendation=perf_probe.ENABLE_PROBE,
                )
            )
            return result

        endpoints = perf_probe.endpoints_of(ctx)
        recorder, attached = perf_probe.attach_recorder(ctx, endpoints)
        first = len(recorder.records)
        max_tokens = max(1, opts.performance_max_tokens)
        self._max_tokens = max_tokens
        self._any = {}
        conc = max(1, opts.reliability_concurrency)
        burst = burst_size(opts, n)
        modes = probe_modes(opts)

        async def call(ep: _Endpoint, stream: bool) -> None:
            await self._call(ep, max_tokens, stream)

        try:
            await perf_probe.run_phases(
                endpoints, call, n=n, modes=modes, burst=burst, conc=conc
            )
        finally:
            for client in attached:
                client.recorder = None

        records = recorder.records[first:]
        # Findings describe the headline mode (streaming when it was probed).
        summaries = {
            ep.label: summarize_endpoint(records, ep.label, concurrency=conc, stream=modes[0])
            for ep in endpoints
        }
        result.evidence["performance_probe"] = {
            "requests_per_endpoint": n,
            "max_tokens": max_tokens,
            "burst": burst,
            "modes": ["stream" if m else "non_stream" for m in modes],
            "concurrency": conc,
            # The client renamed the limit for a model known (or found) to
            # refuse max_tokens.
            "max_completion_tokens": {
                ep.label: "max_tokens" in getattr(ep.client, "unsupported_params", ())
                for ep in endpoints
            },
        }
        self._capped = perf_probe.probe_capped(opts, has_baseline=ctx.has_baseline)
        self._findings(
            result, records, summaries, n, stream=modes[0], reference=ctx.performance_reference()
        )
        result.score = Scale.mean(result.findings)
        result.status = (
            Scale.roll_up(result.findings) if summaries["target"].successes else Status.INCONCLUSIVE
        )
        return result

    # -- findings ----------------------------------------------------------- #
    @staticmethod
    def _headline(ep: EndpointPerformance) -> dict[str, float | int | str | None]:
        return {
            "requests": ep.requests,
            "successes": ep.successes,
            "latency_p50_ms": _r(ep.latency_ms.p50),
            "latency_p95_ms": _r(ep.latency_ms.p95),
            "ttft_p50_ms": _r(ep.ttft_ms.p50),
            "decode_tps_p50": _r(ep.decode_tps_local.p50),
            "network_rtt_p50_ms": _r(ep.network_rtt_ms.p50),
        }

    def _findings(
        self,
        result: DetectorResult,
        records: Sequence[RequestRecord],
        summaries: dict[str, EndpointPerformance],
        n: int,
        *,
        stream: bool = True,
        reference: PerformanceReference | None = None,
    ) -> None:
        target = summaries["target"]
        baseline = summaries.get("baseline")
        head = self._headline(target)
        head["mode"] = "stream" if stream else "non_stream"
        pool = self._pool(records, stream)
        streamed = self._reasoning_streamed(pool) if stream else 0
        spent = stream and not streamed and self._budget_spent(pool)
        first: float | None = None
        tps: float | None = None
        if streamed:
            clean = [self._any[r.seq] for r in pool if r.ok and not r.cached and r.seq in self._any]
            first = _r(percentile([a.first_ms for a in clean if a.first_ms], 50))
            tps = _r(percentile([a.decode_tps for a in clean if a.decode_tps], 50))
            head.update(ttft_basis="first_token_any_kind", reasoning_streamed=streamed,
                        first_token_p50_ms=first, decode_tps_any_p50=tps)
        elif spent:
            head.update(not_measured="reasoning_budget", max_tokens=self._max_tokens)
        if target.successes and streamed:
            summary = (
                f"{target.successes} of {target.requests} probe requests succeeded; "
                f"p50 latency {_fmt(target.latency_ms.p50, 'ms')}, "
                f"p50 first token (reasoning included) {_fmt(first, 'ms')}, "
                f"p50 decode (reasoning included) {_fmt(tps, 'tok/s')}."
            )
        elif target.successes and spent:
            summary = (
                f"{target.successes} of {target.requests} probe requests succeeded; "
                f"p50 latency {_fmt(target.latency_ms.p50, 'ms')}; TTFT and decode not "
                f"measured: the {self._max_tokens}-token output budget went to reasoning "
                "before any visible token."
            )
        elif target.successes and stream:
            summary = (
                f"{target.successes} of {target.requests} probe requests succeeded; "
                f"p50 latency {_fmt(target.latency_ms.p50, 'ms')}, "
                f"p50 TTFT {_fmt(target.ttft_ms.p50, 'ms')}, "
                f"p50 decode {_fmt(target.decode_tps_local.p50, 'tok/s')}."
            )
        elif target.successes:
            summary = (
                f"{target.successes} of {target.requests} non-streaming probe requests "
                f"succeeded; p50 latency {_fmt(target.latency_ms.p50, 'ms')}, "
                f"p50 end-to-end {_fmt(target.e2e_tps_local.p50, 'tok/s')}."
            )
        else:
            summary = f"None of the {target.requests} probe requests succeeded."
        probes = [
            r for r in records
            if r.endpoint == "target" and r.phase == "probe" and r.op == "complete"
            and r.stream == stream and not r.retried
        ]
        result.findings.append(
            SCALE.finding(
                "performance.summary",
                "measured" if target.successes else "no_success",
                title="Performance probe results",
                summary=summary,
                evidence=head,
                recommendation=None if target.successes else advice.failure_advice(
                    next((r for r in probes if not r.ok), None)
                ),
                calls=None if target.successes else [r.seq for r in probes],
            )
        )

        self._consistency_findings(result, records, stream=stream, capped=self._capped)
        perf_probe.error_finding(
            SCALE, result, target, failed_seqs(records, "target", stream=stream)
        )
        perf_probe.load_finding(
            SCALE, result, target, perf_probe.load_calls(records, "complete", stream=stream)
        )

        for label in summaries:
            cached = [
                r for r in records
                if r.endpoint == label and r.phase in ("probe", "probe_concurrent") and r.cached
            ]
            if cached:
                result.findings.append(
                    SCALE.finding(
                        "performance.cache_hit",
                        "cached" if label == "target" else "baseline_cached",
                        title="Unique probe prompts were served from a cache",
                        summary=f"{len(cached)} {label} probe request(s) reported cached input "
                        "tokens or repeated an earlier answer verbatim, although every prompt "
                        "was unique. They were left out of the statistics.",
                        evidence={"endpoint": label, "cached": len(cached)},
                        recommendation="A relay that caches unique prompts may be serving "
                        "stored answers; compare with a trusted baseline.",
                        calls=[r.seq for r in cached],
                    )
                )

        probe_records = [r for r in records if r.op == "complete"]
        self._reasoning_finding(result, probe_records, pool, streamed=streamed, spent=spent)

        if baseline is not None:
            result.baseline_compared = baseline.successes > 0
            self._overhead_finding(result, target, baseline, head)
            self._baseline_reference(result, target, baseline, stream=stream)
        elif reference is not None:
            self._kb_reference(result, target, reference, stream=stream)

    def _reasoning_finding(
        self,
        result: DetectorResult,
        probe_records: Sequence[RequestRecord],
        pool: Sequence[RequestRecord],
        *,
        streamed: int,
        spent: bool,
    ) -> None:
        """What reasoning did to the timings: streamed (TTFT and decode count it),
        hidden with the budget spent (not measured), or hidden (TTFT includes it)."""
        if not streamed and not hidden_reasoning(probe_records):
            return
        default = " ekte sets no reasoning effort, so the model thinks at its default effort."
        evidence: dict[str, int | str | None] = {
            "reasoning_tokens": sum(r.reasoning_tokens or 0 for r in probe_records),
        }
        requests = len([r for r in pool if not r.retried])
        if streamed:
            key, title = "streamed_reasoning", "Reasoning streamed in the probe"
            summary = (
                f"The model streams its reasoning ({streamed} of {requests} probe requests): "
                "TTFT is the time to the first token of either kind (reasoning or content) and "
                "the decode rate counts the reasoning tokens." + default
            )
            evidence.update(reasoning_streamed=streamed, requests=requests)
        elif spent:
            key, title = "budget_spent", "Output budget spent on reasoning"
            summary = (
                f"The model spent the {self._max_tokens}-token output budget on hidden reasoning: "
                "no visible token arrived, so TTFT and decode were not measured." + default
            )
            evidence.update(max_tokens=self._max_tokens, requests=requests)
        else:
            key, title = "hidden_reasoning", "Reasoning tokens in the probe"
            summary = (
                "The model spends hidden reasoning tokens: TTFT is the time to the first visible "
                "token and includes thinking." + default
            )
        result.findings.append(
            SCALE.finding(
                "performance.reasoning", key, title=title, summary=summary, evidence=evidence,
                recommendation=REASONING_BUDGET_ADVICE if spent else None,
            )
        )

    # -- reasoning-model timing (#394) --------------------------------------- #
    @staticmethod
    def _pool(records: Sequence[RequestRecord], stream: bool) -> list[RequestRecord]:
        """The target's sequential probe requests in one mode."""
        return [
            r for r in records
            if r.endpoint == "target" and r.phase == "probe" and r.op == "complete"
            and r.stream == stream
        ]

    def _reasoning_streamed(self, pool: Sequence[RequestRecord]) -> int:
        """Probe requests that streamed reasoning deltas (0: TTFT and decode stay
        on the visible tokens)."""
        return sum(1 for r in pool if r.ok and (a := self._any.get(r.seq)) and a.reasoning)

    @staticmethod
    def _budget_spent(pool: Sequence[RequestRecord]) -> bool:
        """Hidden reasoning, and no clean request got a visible token."""
        clean = [r for r in pool if r.ok and not r.cached and not r.retried]
        return (
            bool(clean) and hidden_reasoning(clean) and all(r.ttft_ms is None for r in clean)
        )

    # -- consistency ---------------------------------------------------------- #
    def _consistency_findings(
        self,
        result: DetectorResult,
        records: Sequence[RequestRecord],
        *,
        stream: bool,
        capped: bool = False,
    ) -> None:
        """Tail ratios of the target's sequential probe requests in the headline
        mode; each finding counts the requests it left out and why."""
        pool = self._pool(records, stream)
        metrics: list[tuple[str, str, str, Callable[[RequestRecord], float | None], bool, str | None]] = [
            ("performance.latency_consistency", "Latency", "ms",
             lambda r: r.duration_ms, False, None),
        ]
        streamed = self._reasoning_streamed(pool) if stream else 0
        clean = [r for r in pool if r.ok and not r.cached and not r.retried]
        hidden = bool(clean) and not streamed and hidden_reasoning(clean)
        if streamed:
            # Timed from the first token of either kind, reasoning tokens counted.
            def first_any(r: RequestRecord) -> float | None:
                a = self._any.get(r.seq)
                return a.first_ms if a else None

            def decode_any(r: RequestRecord) -> float | None:
                a = self._any.get(r.seq)
                return a.decode_tps if a else None

            metrics.append(("performance.ttft_consistency", FIRST_TOKEN_ANY, "ms",
                            first_any, False, advice.NO_STREAM_DELTAS))
            metrics.append(("performance.throughput_consistency", DECODE_ANY, "tok/s",
                            decode_any, True, advice.TOO_SHORT_FOR_DECODE))
        elif stream and hidden and all(r.ttft_ms is None for r in clean):
            # Not one visible token: the budget went to hidden reasoning.
            for check, what in (("performance.ttft_consistency", "Time to first token"),
                                ("performance.throughput_consistency", "Decode throughput")):
                result.findings.append(self._not_assessed(check, what, pool))
        elif stream:
            # A visible token on some requests only: the rest spent the budget on
            # hidden reasoning (when the usage says so), else the relay did not stream.
            no_ttft_advice = REASONING_BUDGET_ADVICE if hidden else advice.NO_STREAM_DELTAS
            metrics.append(("performance.ttft_consistency", "Time to first token", "ms",
                            lambda r: r.ttft_ms, False, no_ttft_advice))
            # No TTFT means no decode speed either; with a TTFT, the answer was too short.
            no_ttft = sum(1 for r in pool if r.ok and not r.cached and r.ttft_ms is None)
            metrics.append(("performance.throughput_consistency", "Decode throughput", "tok/s",
                            lambda r: r.decode_tps_local, True,
                            no_ttft_advice if no_ttft else advice.TOO_SHORT_FOR_DECODE))
        else:
            metrics.append(("performance.throughput_consistency", "End-to-end throughput",
                            "tok/s", lambda r: r.e2e_tps_local, True, advice.FAILURE_ADVICE["empty"]))
        for check, what, unit, value, higher, missing in metrics:
            perf_probe.consistency_finding(
                SCALE, result, check, what, unit, pool, value, higher,
                missing_advice=missing, capped=capped,
            )
            if streamed and check != "performance.latency_consistency":
                result.findings[-1].evidence.update(
                    basis="first_token_any_kind", reasoning_streamed=streamed
                )

    def _not_assessed(self, check: str, what: str, pool: Sequence[RequestRecord]) -> Finding:
        """TTFT or decode not assessed: the budget went to hidden reasoning."""
        live = [r for r in pool if not r.retried]
        clean = [r for r in live if r.ok and not r.cached]
        return SCALE.finding(
            check, "not_assessed",
            title=perf_probe.CONSISTENCY_TITLE[what],
            summary=f"Not assessed: {len(clean)} of {len(live)} probe requests spent the "
            f"{self._max_tokens}-token output budget on hidden reasoning before any visible "
            "token.",
            evidence={
                "samples": 0, "requests": len(live), "missing": len(clean),
                "reason": "reasoning_budget", "max_tokens": self._max_tokens,
            },
            recommendation=REASONING_BUDGET_ADVICE,
            calls=[r.seq for r in live],
        )

    # -- reference speed ---------------------------------------------------- #
    @staticmethod
    def _overhead_finding(
        result: DetectorResult,
        target: EndpointPerformance,
        baseline: EndpointPerformance,
        head: dict,
    ) -> None:
        lat_t, lat_b = target.latency_ms.p50, baseline.latency_ms.p50
        ttft_t, ttft_b = target.ttft_ms.p50, baseline.ttft_ms.p50
        if lat_t is None or lat_b is None:
            return
        result.findings.append(
            SCALE.finding(
                "performance.relay_overhead",
                "compared",
                title="Latency versus the baseline",
                summary=f"Target p50 latency {_fmt(lat_t, 'ms')} vs baseline "
                f"{_fmt(lat_b, 'ms')} ({_signed(lat_t - lat_b)} ms)"
                + (
                    f"; p50 TTFT {_fmt(ttft_t, 'ms')} vs {_fmt(ttft_b, 'ms')} "
                    f"({_signed(ttft_t - ttft_b)} ms)."
                    if ttft_t is not None and ttft_b is not None
                    else "."
                ),
                evidence={
                    "target_latency_p50_ms": _r(lat_t),
                    "baseline_latency_p50_ms": _r(lat_b),
                    "latency_p50_delta_ms": _r(lat_t - lat_b),
                    "ttft_p50_delta_ms": _r(ttft_t - ttft_b)
                    if ttft_t is not None and ttft_b is not None
                    else None,
                    "target": head,
                    "baseline": PerformanceDetector._headline(baseline),
                },
            )
        )

    @staticmethod
    def _baseline_reference(
        result: DetectorResult,
        target: EndpointPerformance,
        baseline: EndpointPerformance,
        *,
        stream: bool,
    ) -> None:
        # Non-streamed calls have no first token: compare end-to-end speed.
        if stream:
            tps_t, tps_b = target.decode_tps_local, baseline.decode_tps_local
        else:
            tps_t, tps_b = target.e2e_tps_local, baseline.e2e_tps_local
        if (
            tps_t.count < _MIN_COMPARE_SAMPLES
            or tps_b.count < _MIN_COMPARE_SAMPLES
            or not tps_t.p50
            or not tps_b.p50
        ):
            return
        ratio = tps_t.p50 / tps_b.p50
        key = "faster" if ratio >= _FAST_RATIO else "slower" if ratio < 1 / _FAST_RATIO else "matches"
        summary = (
            f"Target decodes at {_fmt(tps_t.p50, 'tok/s')} vs baseline "
            f"{_fmt(tps_b.p50, 'tok/s')} ({ratio:.1f}x)."
        )
        if key == "faster":
            summary += (
                " The same model normally decodes at a similar speed; a much faster "
                "target is consistent with a smaller model."
            )
        result.findings.append(
            SCALE.finding(
                "performance.reference",
                key,
                title="Throughput versus the reference",
                summary=summary,
                evidence={
                    "reference": "baseline",
                    "target_tps_p50": _r(tps_t.p50),
                    "reference_range": f"{tps_b.p50:.0f}",
                    "ratio": round(ratio, 2),
                    "metric": "decode" if stream else "end_to_end",
                    "samples": min(tps_t.count, tps_b.count),
                },
                recommendation="Weigh this together with the model-identity findings; "
                "speed alone is not proof of substitution." if key == "faster" else None,
            )
        )

    @staticmethod
    def _kb_reference(
        result: DetectorResult,
        target: EndpointPerformance,
        reference: PerformanceReference,
        *,
        stream: bool,
    ) -> None:
        # The published figures are decode speeds: only a streamed probe compares.
        tps = target.decode_tps_local
        if not stream or reference.decode_tps is None or tps.count < _MIN_COMPARE_SAMPLES or not tps.p50:
            return
        low, high = reference.decode_tps
        key = "faster" if tps.p50 >= high * _FAST_RATIO else "slower" if tps.p50 < low else "matches"
        summary = (
            f"Target decodes at {_fmt(tps.p50, 'tok/s')}; the model's native API typically "
            f"runs at {low:.0f}–{high:.0f} tok/s."
        )
        if key == "faster":
            summary += " A much faster target is consistent with a smaller model."
        result.findings.append(
            SCALE.finding(
                "performance.reference",
                key,
                title="Throughput versus the reference",
                summary=summary,
                evidence={
                    "reference": "knowledge_base",
                    "target_tps_p50": _r(tps.p50),
                    "reference_range": f"{low:.0f}–{high:.0f}",
                    "ratio": round(tps.p50 / high, 2),
                    "metric": "decode",
                    "samples": tps.count,
                    "source": reference.source,
                    "measured": reference.measured,
                },
                recommendation="Weigh this together with the model-identity findings; "
                "speed alone is not proof of substitution." if key == "faster" else None,
            )
        )
