"""Core data contracts shared across ekte.

Everything that crosses a module boundary — config, a single API call's outcome,
a detector's findings, the scored report — is defined here as a pydantic model so
the JSON report is well-typed and detectors compose cleanly. Detector authors
should treat these types as the stable interface.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# Versions of the report JSON and webhook payload schemas (MAJOR.MINOR, independent of the ekte version);
# the rules for bumping it are in ekte/schemas/__init__.py and docs/reference/stability.md.
REPORT_SCHEMA_VERSION = "1.6"
WEBHOOK_SCHEMA_VERSION = "1.1"
# Version of the evidence file lines (ekte/schemas/evidence.schema.json, see ekte.evidence).
EVIDENCE_SCHEMA_VERSION = "1.2"


# --------------------------------------------------------------------------- #
# Enums
# --------------------------------------------------------------------------- #
class Status(str, Enum):  # noqa: UP042 (StrEnum would change str()/format())
    """Outcome of a check, finding, or dimension."""

    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    INCONCLUSIVE = "inconclusive"
    NOT_RUN = "not_run"
    INFO = "info"
    ERROR = "error"


class Severity(str, Enum):  # noqa: UP042 (StrEnum would change str()/format())
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Dimension(str, Enum):  # noqa: UP042 (StrEnum would change str()/format())
    """Scoring dimensions. Each detector contributes to exactly one."""

    CONNECTIVITY = "connectivity"
    PROTOCOL = "protocol"
    CONTEXT_WINDOW = "context_window"
    MODEL_IDENTITY = "model_identity"
    CAPABILITY = "capability"
    STREAMING = "streaming"
    BILLING = "billing"
    RELIABILITY = "reliability"
    INTEGRITY = "integrity"
    SECURITY = "security"
    PERFORMANCE = "performance"


class RiskLevel(str, Enum):  # noqa: UP042 (StrEnum would change str()/format())
    """Headline 货不对板 risk classification."""

    CLEAN = "clean"          # consistent with the claimed model
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"            # strong evidence of mismatch / downgrade
    INCONCLUSIVE = "inconclusive"


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
class TargetConfig(BaseModel):
    """A relay endpoint under audit (or a trusted baseline)."""

    model_config = ConfigDict(extra="forbid")

    name: str = "target"
    kind: str = "target"  # "target" | "baseline"
    base_url: str
    api_key: str = ""
    model: str  # the model id actually sent in requests
    # The model the relay CLAIMS to serve (for KB lookup / comparison). Defaults to
    # `model`. Set it to audit an endpoint's real model id against a different claim
    # — e.g. request `doubao-...` but verify it against the `deepseek-v4-flash` profile.
    claimed_model: str | None = None
    # Wire protocol: "auto" infers from the base_url/model, or force "openai"
    # (Chat Completions) / "anthropic" (Messages API).
    api: str = "auto"

    @property
    def claimed(self) -> str:
        return self.claimed_model or self.model
    # Optional declared metadata used to pick the right knowledge-base profile and
    # to compare claims vs reality. If absent, ekte infers from the model id.
    declared_provider: str | None = None
    declared_context_window: int | None = None
    declared_max_output: int | None = None
    # Base HTTP timeout. Each completion gets more on top for its prompt size and
    # output budget (and local hosts at least 300 s), see BaseHTTPClient.
    timeout_sec: float = 60.0
    # Hard ceiling for one request, however large its budget: no call runs longer.
    max_request_sec: float = 900.0
    headers: dict[str, str] = Field(default_factory=dict)
    max_retries: int = 0


class RequestSpec(BaseModel):
    """A single chat-completion request the client should issue."""

    model_config = ConfigDict(extra="forbid")

    messages: list[dict[str, Any]]
    temperature: float | None = 0.0
    max_tokens: int | None = None
    top_p: float | None = None
    stop: str | list[str] | None = None
    seed: int | None = None
    response_format: dict[str, Any] | None = None
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    stream: bool = False
    extra_body: dict[str, Any] = Field(default_factory=dict)
    # Client-side only (never sent): keep the redacted raw JSON response body in
    # ``CompletionOutcome.raw_body`` (non-stream calls), for envelope checks.
    capture_raw: bool = False
    # Client-side only (never sent): when a short request ends at its output limit
    # with the answer missing or cut off by hidden reasoning, repeat it once with
    # room to think, or send it with that room from the start once the endpoint is
    # known to reason (BaseHTTPClient.complete). Off for probes whose budget or
    # timing is the measurement.
    reasoning_retry: bool = True
    # Client-side only (never sent): send the request exactly as specified. The
    # client otherwise leaves out sampling parameters the model refuses, renames
    # the output limit a reasoning model wants as ``max_completion_tokens`` and
    # repeats a request whose 4xx named such a parameter
    # (BaseHTTPClient.unsupported_params). On for probes that classify the raw
    # rejection.
    exact_params: bool = False
    # The reasoning effort level to ask for ("low", "high", ...), written to the
    # protocol's wire path (the profile's ``reasoning_control.params``, else
    # ``DEFAULT_EFFORT_PARAMS``) together with ``reasoning_control.extra`` (on
    # the vendor's own protocol only); the
    # client never drops or renames it. None sends nothing.
    reasoning_effort: str | None = None


# --------------------------------------------------------------------------- #
# Raw call outcome
# --------------------------------------------------------------------------- #
class CompletionOutcome(BaseModel):
    """Raw evidence from one API call. Detectors interpret these."""

    model_config = ConfigDict(extra="forbid")

    ok: bool = False
    status_code: int | None = None
    content: str = ""
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    finish_reason: str | None = None
    usage: dict[str, Any] | None = None
    model_returned: str | None = None

    # Timing
    duration_ms: float | None = None
    ttft_ms: float | None = None  # time to first streamed token
    # Time to the first streamed REASONING delta (reasoning_content, a thinking
    # block, a Responses reasoning event); None when no reasoning was streamed.
    first_reasoning_ms: float | None = None
    # Per-event arrival offsets (ms from request start), for fake-stream analysis.
    chunk_timings_ms: list[float] = Field(default_factory=list)
    chunk_count: int = 0  # content chunks only
    # Streamed reasoning deltas (events carrying reasoning text); 0 when none.
    reasoning_chunk_count: int = 0
    # Reasoning output returned (streamed or not): its total characters and the
    # channels that carried it (ekte.clients.reasoning.REASONING_KINDS, in order
    # of appearance). The text itself is not kept.
    reasoning_chars: int = 0
    reasoning_kinds: list[str] = Field(default_factory=list)

    # Transport / error evidence (redacted before it ever reaches here).
    headers: dict[str, str] = Field(default_factory=dict)
    error_type: str | None = None
    error_message: str | None = None
    # Where a failed call failed: "local" (ekte), "network" (the path to the
    # relay) or "relay" (ekte.errorclass); None when it succeeded.
    error_class: str | None = None
    # A local or network failure the client repeats: this attempt is
    # superseded by the next one and counts against nobody.
    retried: bool = False
    # Behind an HTTPS proxy that refused the tunnel to the relay (an
    # ``httpx.ProxyError``): the status it answered the CONNECT with and how
    # long it took (ekte.proxyreply); None otherwise.
    proxy_status: int | None = None
    proxy_wait_ms: float | None = None
    raw_error: dict[str, Any] | None = None
    # The redacted raw JSON body of a successful non-stream call, only when the
    # request asked for it (RequestSpec.capture_raw).
    raw_body: dict[str, Any] | None = None
    # The ``seq`` of every request record this call produced (a parameter or
    # reasoning repeat adds one), in order; empty when the client records none.
    # Detectors hand it to their findings (Finding.evidence_seqs).
    seqs: list[int] = Field(default_factory=list)

    def has_content(self) -> bool:
        return bool(self.content and self.content.strip())


# --------------------------------------------------------------------------- #
# Detector output
# --------------------------------------------------------------------------- #
class Finding(BaseModel):
    """A single evidence-bearing observation produced by a detector."""

    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    status: Status
    severity: Severity = Severity.INFO
    summary: str = ""
    evidence: dict[str, Any] = Field(default_factory=dict)
    recommendation: str | None = None
    # Set by detectors that publish a scoring scale (DetectorResult.scoring):
    # which outcome of that scale this check hit, and the 0-100 points it
    # contributed. ``score`` None means the check was not counted (e.g. it was
    # inconclusive), so it neither raises nor lowers the detector score.
    outcome: str | None = None
    score: float | None = None
    # Scale method "deductions": the points this finding took off the detector's
    # starting 100, and the ceiling it put on the detector score (None: neither).
    deduction: float | None = None
    cap: float | None = None
    # Parametrized checks: one scale check applied to many subjects (e.g. every
    # attribute of a response). ``check`` names the scale check this finding
    # scored against (None: the finding id itself); ``subject`` what was checked.
    check: str | None = None
    subject: str | None = None
    # The requests this finding rests on: their ``seq`` in
    # ``performance.requests`` (and in the run's evidence file). None when the
    # detector does not say which (then: all of the detector's requests).
    evidence_seqs: list[int] | None = None

    @property
    def scale_check(self) -> str:
        """The scoring-scale check this finding belongs to."""
        return self.check or self.id


class ScoringOutcome(BaseModel):
    """One row of a detector's scoring scale: a possible outcome of one check."""

    model_config = ConfigDict(extra="forbid")

    check: str  # the finding id of the check
    outcome: str  # stable key, unique within the check
    score: float | None = None  # None: the outcome is not counted
    # Method "deductions" (instead of ``score``): a fixed deduction from 100, or
    # one that varies per finding up to ``max_deduction``; and/or a score cap.
    deduction: float | None = None
    max_deduction: float | None = None
    cap: float | None = None
    status: Status
    severity: Severity = Severity.INFO
    label: str = ""  # English, one line: when this outcome applies


class DetectorScoring(BaseModel):
    """How a detector turns its checks into its score, with the full scale of
    possible outcomes so a report shows what each check could have scored."""

    model_config = ConfigDict(extra="forbid")

    # "mean_of_checks": the plain average of the counted checks' scores.
    # "deductions": start at 100, subtract every finding's deduction, then apply
    # the lowest cap any finding set (clamped to 0-100).
    method: str = "mean_of_checks"
    outcomes: list[ScoringOutcome] = Field(default_factory=list)
    # English display titles of parametrized checks (check -> title): a report
    # lists their subjects under one row with this title.
    titles: dict[str, str] = Field(default_factory=dict)


class DetectorResult(BaseModel):
    """The result of running one detector."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    dimension: Dimension
    status: Status = Status.NOT_RUN
    # 0-100 quality/health score for this detector, or None if not scorable.
    score: float | None = None
    findings: list[Finding] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    duration_ms: float | None = None
    error: str | None = None
    # True when this detector required an LLM judge to produce its verdict.
    used_judge: bool = False
    # True when this detector actually compared the target with a usable answer
    # of the trusted baseline (compare mode). Configuring a baseline is not
    # enough: only these comparisons let the verdict confidence reach "high".
    baseline_compared: bool = False
    # How ``score`` was derived; None for detectors that do not publish it yet.
    scoring: DetectorScoring | None = None

    def worst_severity(self) -> Severity:
        order = [Severity.INFO, Severity.LOW, Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL]
        worst = Severity.INFO
        for finding in self.findings:
            if order.index(finding.severity) > order.index(worst):
                worst = finding.severity
        return worst


# --------------------------------------------------------------------------- #
# Scoring & verdict
# --------------------------------------------------------------------------- #
class DimensionContribution(BaseModel):
    """One detector's share in a dimension score."""

    model_config = ConfigDict(extra="forbid")

    detector: str  # DetectorResult.id
    score: float | None = None
    status: Status = Status.NOT_RUN
    counted: bool = False  # False: no numeric score, left out of the mean


class StatusOverride(BaseModel):
    """Why a dimension's status differs from what its detectors concluded."""

    model_config = ConfigDict(extra="forbid")

    from_status: Status
    to_status: Status
    severity: Severity  # the finding severity that forced the change
    findings: list[str] = Field(default_factory=list)  # ids of those findings


class DimensionScoreCap(BaseModel):
    """Why a dimension scores below the mean of its detectors: a detector with
    a HIGH/CRITICAL (non-advisory) finding caps the dimension at its score."""

    model_config = ConfigDict(extra="forbid")

    detector: str  # DetectorResult.id of the capping detector
    findings: list[str] = Field(default_factory=list)  # its HIGH/CRITICAL finding ids
    cap: float  # the capping detector's score, now the dimension score
    uncapped_score: float  # the equal-weight mean before the cap


class DimensionBreakdown(BaseModel):
    """How a dimension's score and status were derived from its detectors."""

    model_config = ConfigDict(extra="forbid")

    # "mean_of_detectors": equal-weight average of the counted detector scores.
    method: str = "mean_of_detectors"
    detectors: list[DimensionContribution] = Field(default_factory=list)
    # Worst status the detectors concluded, before any severity override.
    detector_status: Status = Status.NOT_RUN
    status_override: StatusOverride | None = None
    # Set when a serious finding capped the score below the mean (report
    # schema 1.6; absent in older reports and when no cap applied).
    score_cap: DimensionScoreCap | None = None


class DimensionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: Dimension
    score: float | None = None
    weight: float = 0.0
    status: Status = Status.NOT_RUN
    reason: str = ""
    breakdown: DimensionBreakdown | None = None


class ReliabilitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requests: int = 0
    successes: int = 0
    success_rate: float = 0.0
    # HTTP 429s — the relay correctly throttling a concurrency burst, an honest
    # behavior. Tracked apart from `errors` so it doesn't tank the success rate.
    rate_limited: int = 0
    latency_ms: dict[str, float | None] = Field(default_factory=dict)
    # Relay failures by error type.
    errors: dict[str, int] = Field(default_factory=dict)
    # Requests that failed in ekte or on the network path (after the client's
    # repeats), by "<class>:<error type>"; excluded from success_rate.
    impaired: dict[str, int] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Performance
# --------------------------------------------------------------------------- #
class RequestRecord(BaseModel):
    """Timing and token evidence for one API call made during an audit.

    Numbers only — never prompt or response text. ``phase`` says why the call was
    made: ``passive`` (an ordinary detector request), ``probe`` / ``probe_concurrent``
    (the dedicated performance probe), ``warmup`` (the probe's cold-start request,
    kept out of the stats) or ``ping`` (a ``GET /models`` round-trip measurement).
    """

    model_config = ConfigDict(extra="forbid")

    seq: int
    endpoint: str = "target"  # "target" | "baseline"
    detector: str | None = None
    phase: str = "passive"
    op: str = "complete"  # "complete" | "embed" | "rerank" | "list_models"
    stream: bool = False
    start_ms: float = 0.0  # offset from the start of the audit

    ok: bool = False
    status_code: int | None = None
    error_type: str | None = None
    # Where a failed request failed: "local" (ekte itself), "network" (a
    # proxy, DNS, connect or TLS failure before the relay answered) or "relay".
    # Only "relay" failures count against the relay. None when it succeeded,
    # and in reports saved before the classification (see
    # ekte.errorclass.record_class).
    error_class: str | None = None
    # A local or network failure that was repeated: the next record is its
    # repeat, and this one is left out of every count.
    retried: bool = False
    timeout: bool = False
    rate_limited: bool = False
    # A network failure at an HTTPS proxy: the status it answered the CONNECT
    # with (4xx: the proxy refused; 502/503/504: it could not reach the relay
    # host, ekte.errorclass.proxy_reason) and how long it took to answer.
    # None otherwise, and in reports saved before they were recorded.
    proxy_status: int | None = None
    proxy_wait_ms: float | None = None

    duration_ms: float | None = None
    ttft_ms: float | None = None
    chunk_count: int = 0
    # Gaps between streamed content chunks (a chunk may carry several tokens).
    itl_mean_ms: float | None = None
    itl_p50_ms: float | None = None
    itl_p95_ms: float | None = None
    itl_jitter_ms: float | None = None  # stdev of the gaps

    input_tokens_reported: int | None = None
    output_tokens_reported: int | None = None
    input_tokens_local: int | None = None
    output_tokens_local: int | None = None
    tokens_exact: bool = False  # kept for report compatibility; counts are always estimates
    reasoning_tokens: int | None = None
    cached_input_tokens: int | None = None

    # Output tokens per second: decode = after the first token, e2e = whole call.
    decode_tps_reported: float | None = None
    decode_tps_local: float | None = None
    e2e_tps_reported: float | None = None
    e2e_tps_local: float | None = None

    # Transport breakdown from httpx trace hooks (None on a reused connection).
    connect_ms: float | None = None  # TCP connect, including DNS
    tls_ms: float | None = None
    headers_ms: float | None = None  # request start -> response headers
    # Request fully sent -> response headers (a stream: -> first token).
    server_ms: float | None = None
    # Upstream processing time a relay reports in its own headers (untrusted).
    relay_processing_ms: float | None = None

    # A cache served (part of) this request; it is excluded from the stats.
    cached: bool = False


class PerfStats(BaseModel):
    """Distribution of one metric. A percentile is None below its sample floor."""

    model_config = ConfigDict(extra="forbid")

    count: int = 0
    min: float | None = None
    mean: float | None = None
    p50: float | None = None
    p75: float | None = None
    p90: float | None = None
    p95: float | None = None
    p99: float | None = None
    max: float | None = None
    stdev: float | None = None


class ConcurrencyPerformance(BaseModel):
    """The probe's burst at the configured concurrency."""

    model_config = ConfigDict(extra="forbid")

    concurrency: int = 0
    requests: int = 0
    successes: int = 0
    wall_ms: float | None = None
    # Summed output tokens of all successful requests / wall-clock time.
    aggregate_tps_reported: float | None = None
    aggregate_tps_local: float | None = None
    latency_ms: PerfStats = Field(default_factory=PerfStats)
    ttft_ms: PerfStats = Field(default_factory=PerfStats)


class InputSizeBucket(BaseModel):
    """TTFT / latency for requests of a given prompt size (local token count)."""

    model_config = ConfigDict(extra="forbid")

    label: str
    min_tokens: int
    max_tokens: int | None = None
    count: int = 0
    ttft_p50_ms: float | None = None
    latency_p50_ms: float | None = None


class EndpointPerformance(BaseModel):
    """Headline performance of one endpoint (target or baseline)."""

    model_config = ConfigDict(extra="forbid")

    endpoint: str = "target"
    source: str = "passive"  # "probe" | "passive" — where the headline stats come from
    requests: int = 0
    successes: int = 0
    # Requests the relay failed (local and network failures are not its errors).
    errors: int = 0
    timeouts: int = 0
    rate_limited: int = 0
    cached_excluded: int = 0
    # Requests that finally failed on ekte's side or on the network path to the
    # relay (after their repeats); excluded from ``error_rate``.
    network_errors: int = 0
    local_errors: int = 0
    # Attempts that failed locally or on the network and were repeated.
    retried: int = 0
    # errors / (requests - network_errors - local_errors)
    error_rate: float | None = None
    timeout_rate: float | None = None
    rate_limited_rate: float | None = None

    latency_ms: PerfStats = Field(default_factory=PerfStats)
    ttft_ms: PerfStats = Field(default_factory=PerfStats)
    decode_tps_reported: PerfStats = Field(default_factory=PerfStats)
    decode_tps_local: PerfStats = Field(default_factory=PerfStats)
    e2e_tps_reported: PerfStats = Field(default_factory=PerfStats)
    e2e_tps_local: PerfStats = Field(default_factory=PerfStats)
    itl_ms: PerfStats = Field(default_factory=PerfStats)
    itl_jitter_ms: PerfStats = Field(default_factory=PerfStats)
    connect_ms: PerfStats = Field(default_factory=PerfStats)
    tls_ms: PerfStats = Field(default_factory=PerfStats)
    server_ms: PerfStats = Field(default_factory=PerfStats)
    relay_processing_ms: PerfStats = Field(default_factory=PerfStats)
    network_rtt_ms: PerfStats = Field(default_factory=PerfStats)  # GET /models pings

    cold_start_ms: float | None = None
    cold_start_ttft_ms: float | None = None
    concurrency: ConcurrencyPerformance | None = None
    ttft_by_input: list[InputSizeBucket] = Field(default_factory=list)
    reasoning_tokens_seen: bool = False


class PerformanceComparison(BaseModel):
    """One target-vs-baseline metric (compare mode)."""

    model_config = ConfigDict(extra="forbid")

    metric: str
    unit: str
    target: float | None = None
    baseline: float | None = None
    delta: float | None = None  # target - baseline
    ratio: float | None = None  # target / baseline
    higher_is_better: bool = False  # e.g. tokens/s; latencies and error rates are lower-is-better

    @property
    def target_better(self) -> bool | None:
        """True / False when the target is better / worse than the baseline;
        None when they are within 2% of each other or a side is missing."""
        if self.delta is None or self.target is None or self.baseline is None:
            return None
        scale = max(abs(self.target), abs(self.baseline))
        if scale == 0 or abs(self.delta) / scale < 0.02:
            return None
        return (self.delta > 0) == self.higher_is_better


class PerformanceModeReport(BaseModel):
    """Probe results for a second request mode (the full suite measures both
    streaming and non-streaming)."""

    model_config = ConfigDict(extra="forbid")

    mode: str  # "stream" | "non_stream"
    target: EndpointPerformance = Field(default_factory=EndpointPerformance)
    baseline: EndpointPerformance | None = None
    comparison: list[PerformanceComparison] = Field(default_factory=list)


class ProbeCost(BaseModel):
    """What the dedicated performance probe cost (tokens summed over endpoints)."""

    model_config = ConfigDict(extra="forbid")

    requests: int = 0
    input_tokens_reported: int = 0
    output_tokens_reported: int = 0
    input_tokens_local: int = 0
    output_tokens_local: int = 0


class PerformanceReport(BaseModel):
    """Latency / TTFT / throughput of the audited endpoint(s). The performance
    detector scores the probe's consistency in its own dimension; these stats
    themselves never move the verdict's risk level."""

    model_config = ConfigDict(extra="forbid")

    source: str = "passive"  # "probe" | "passive"
    # Request mode of the headline stats: "stream" / "non_stream" (probe) or
    # "mixed" (passive). ``modes`` holds any further probed mode.
    mode: str = "mixed"
    probe_requests: int = 0  # per endpoint and mode; 0 when the probe did not run
    probe_max_tokens: int | None = None
    tokenizer: str | None = None
    tokens_exact: bool = False  # kept for report compatibility; counts are always estimates
    target: EndpointPerformance = Field(default_factory=EndpointPerformance)
    baseline: EndpointPerformance | None = None
    comparison: list[PerformanceComparison] = Field(default_factory=list)
    modes: list[PerformanceModeReport] = Field(default_factory=list)
    probe_cost: ProbeCost | None = None
    requests: list[RequestRecord] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class RunOutcomes(BaseModel):
    """What happened to the run's requests: every request record on the
    ``target`` endpoint (all ops and phases), one outcome each
    (:func:`ekte.errorclass.outcome`); repeated attempts and ekte's
    ``param_retry`` calls are not counted. Built by
    :func:`ekte.perf.outcomes.run_outcomes`.

    ``requests_judged`` is ``requests_total`` minus the ``network`` and
    ``local`` failures. ``success_rate``, ``error_rate`` (relay timeout, 5xx,
    4xx and other failures), ``rate_limited_rate`` and ``timeout_rate`` are
    over ``requests_judged``; ``impaired_rate`` (network + local) is over
    ``requests_total``. A rate is None when its base is 0.
    """

    model_config = ConfigDict(extra="forbid")

    requests_total: int = 0
    requests_judged: int = 0
    # Outcome -> count, every outcome listed (0 when none had it).
    counts: dict[str, int] = Field(default_factory=dict)
    # Op -> outcome -> count, only the outcomes that occurred.
    by_op: dict[str, dict[str, int]] = Field(default_factory=dict)
    success_rate: float | None = None
    error_rate: float | None = None
    rate_limited_rate: float | None = None
    timeout_rate: float | None = None
    impaired_rate: float | None = None


class VerdictScoreCap(BaseModel):
    """Why the overall score is below the weighted mean of the dimensions:
    the risk level caps it (``RISK_SCORE_CAPS`` in ekte/scoring.py)."""

    model_config = ConfigDict(extra="forbid")

    risk_level: RiskLevel  # the risk level whose cap applied
    cap: float  # the highest overall score that risk level allows
    findings: list[str] = Field(default_factory=list)  # ids of the findings that set the risk


class VerdictRatingLimit(BaseModel):
    """Why the rating is lower than the overall score gives, or withheld:
    too little of the audit was judged (``Verdict.coverage``), or a core
    dimension ran but could not be judged (``COVERAGE_*`` in ekte/scoring.py)."""

    model_config = ConfigDict(extra="forbid")

    reason: str  # "low_coverage" | "core_not_judged"
    limit: str | None = None  # the best rating allowed; None: no rating (withheld)
    unlimited_rating: str | None = None  # the rating the overall score alone gives


class Verdict(BaseModel):
    """The headline judgement a user reads first."""

    model_config = ConfigDict(extra="forbid")

    overall_score: float | None = None
    rating: str | None = None  # A-F
    risk_level: RiskLevel = RiskLevel.INCONCLUSIVE
    headline: str = ""
    confidence: str = "low"  # low | medium | high
    summary: str = ""
    key_findings: list[str] = Field(default_factory=list)
    # Dimensions whose findings set ``risk_level`` (scoring order), and the
    # dimensions that produced a usable result. Empty in reports from before
    # they were recorded.
    drivers: list[str] = Field(default_factory=list)
    checked: list[str] = Field(default_factory=list)
    # The weighted mean of the dimension scores before the risk cap, and the
    # cap when it lowered ``overall_score`` (report schema 1.6; None in older
    # reports, ``score_cap`` also None when no cap applied).
    uncapped_score: float | None = None
    score_cap: VerdictScoreCap | None = None
    # Coverage: the share (0..1) of the dimension weight that was judged, over
    # the dimensions that ran (not selected / not in the suite / informational
    # only do not count); ``not_judged`` lists the dimensions that ran but
    # produced no usable result, and ``rating_limit`` says when coverage
    # lowered or withheld ``rating`` (report schema 1.6; None / empty in older
    # reports, ``coverage`` also None when no dimension ran).
    coverage: float | None = None
    not_judged: list[str] = Field(default_factory=list)
    rating_limit: VerdictRatingLimit | None = None


class RedactedTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    kind: str
    base_url: str
    model: str
    claimed_model: str | None = None
    declared_provider: str | None = None
    api_key_fingerprint: str | None = None
    # Wire protocol the run spoke: "openai" (Chat Completions), "anthropic"
    # (Messages) or "responses" (OpenAI Responses), and whether it was
    # auto-detected from the base_url/model (False: set by hand). None in
    # reports from before this was recorded.
    api: str | None = None
    api_auto: bool | None = None


class KnowledgeEntryRef(BaseModel):
    """A user knowledge-base entry (kb.db) that shaped the audited profile."""

    model_config = ConfigDict(extra="forbid")

    id: int
    kind: str  # "provider" | "model"
    provider: str
    model_id: str | None = None
    updated_ts: float | None = None
    origin: str | None = None


class KnowledgeUsage(BaseModel):
    """Which knowledge-base profile a run audited against — and where it came from.

    ``profile`` is the full resolved profile (provider-level fields plus the one
    matched model) exactly as used, and ``profile_hash`` its content hash, so a
    report stays verifiable after the knowledge base changes. How the requested
    id matched (``match_confidence``) is a result of the run, not part of the
    profile.
    """

    model_config = ConfigDict(extra="forbid")

    requested_model: str
    # Date (ISO) up to which the bundled knowledge base was verified: the oldest
    # ``last_verified`` of the packaged profiles. None in reports from before
    # this was recorded.
    kb_date: str | None = None
    matched: bool = False
    match_confidence: str | None = None  # exact | alias | fuzzy
    provider: str | None = None
    model_id: str | None = None
    # packaged:<file> | kb_dir:<path> | kb.db:entry/<id>
    provider_source: str | None = None
    model_source: str | None = None
    # The source a user entry replaced (a packaged or EKTE_KB_DIR model).
    shadows: str | None = None
    user_entries: list[KnowledgeEntryRef] = Field(default_factory=list)
    # False when the run left the user's kb.db out (--no-user-kb).
    user_kb: bool = True
    # True when the profile is a watch's pinned snapshot, not the live KB.
    pinned: bool = False
    pinned_at: float | None = None
    profile_hash: str | None = None
    profile: dict[str, Any] | None = None
    # kb.db entries skipped while loading (invalid, unknown provider, ...).
    warnings: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Top-level report
# --------------------------------------------------------------------------- #
class EvidenceRef(BaseModel):
    """The evidence file of a run (see :mod:`ekte.evidence`): where its raw
    request/response pairs are and how to check the file is the one written."""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    # The file's name (``<run_id>.jsonl.zst`` in the data directory's
    # ``evidence`` folder, or the name given to ``--evidence``).
    file: str
    sha256: str
    # Exchange lines in the file (the header line not counted).
    exchanges: int = 0
    bytes: int = 0
    schema_version: str = EVIDENCE_SCHEMA_VERSION
    # False when writing failed part-way (e.g. the disk filled up): the file
    # holds the exchanges up to the failure.
    complete: bool = True


class RescoredVerdict(BaseModel):
    """The verdict a re-scored report had before its latest re-score."""

    model_config = ConfigDict(extra="forbid")

    risk_level: str | None = None
    overall_score: float | None = None
    rating: str | None = None


class RescoreRef(BaseModel):
    """What a re-scored report was replayed from (see :mod:`ekte.replay`)."""

    model_config = ConfigDict(extra="forbid")

    # The recorded run: its evidence file's run id and hash, and the ekte
    # version and time of the original recording. A report re-scored again
    # keeps these from its first re-score: they always name the audit itself,
    # never an earlier scoring.
    run_id: str
    evidence_sha256: str
    tool_version: str | None = None
    generated_at: str | None = None
    # The history id of the run, when it was re-scored from history (a
    # re-score replaces that run in place, so this is its own id).
    report_id: int | None = None
    # When this scoring was made (the report's own generated_at), and the
    # verdict the report had before it (report schema 1.6).
    rescored_at: str | None = None
    previous_verdict: RescoredVerdict | None = None
    # Requests answered from the file, requests nothing in the file answered
    # (per detector; such a detector reads inconclusive), recorded exchanges
    # no request asked for.
    replayed: int = 0
    missing: dict[str, int] = Field(default_factory=dict)
    unused: int = 0


class AuditReport(BaseModel):
    """The serializable artifact ekte produces. JSON form is the LLM-facing API."""

    model_config = ConfigDict(extra="forbid")

    # Version of the report JSON schema (ekte/schemas/report.schema.json), independent
    # of the tool version. Reports written before it existed read as the current one.
    schema_version: str = REPORT_SCHEMA_VERSION
    tool_version: str
    mode: str  # "check" | "compare"
    generated_at: str | None = None  # ISO timestamp, stamped by the runner
    # When the audit started (ISO UTC): the instant every request record's
    # ``start_ms`` is measured from. None in reports from before this was recorded.
    started_at: str | None = None
    command: str | None = None
    suite: str
    # What kind of endpoint was audited ("chat", "embedding" or "rerank"). Reports from
    # before this was recorded are chat audits.
    surface: str = "chat"
    # The vector length claimed for an embedding audit (``embedding_dimensions``;
    # 0 = taken from the knowledge base, and for the other surfaces). Reports from
    # before this was recorded read as 0.
    embedding_dimensions: int = 0
    # The dimensions a ``custom`` suite ran (None for the fixed suites).
    dimensions_selected: list[str] | None = None
    # Request mode the performance probe was configured with: "stream",
    # "non_stream" or "both" (the full suite). The streaming-authenticity
    # detector always streams. None in reports from before this was recorded.
    stream_mode: str | None = None

    target: RedactedTarget
    baseline: RedactedTarget | None = None

    verdict: Verdict
    dimensions: list[DimensionScore] = Field(default_factory=list)
    detectors: list[DetectorResult] = Field(default_factory=list)
    baseline_detectors: list[DetectorResult] = Field(default_factory=list)
    reliability: ReliabilitySummary | None = None
    performance: PerformanceReport | None = None
    # One outcome per request and the run's success, error and 429 rates
    # (None in reports from before schema 1.3).
    outcomes: RunOutcomes | None = None

    judge_used: bool = False
    judge_model: str | None = None

    notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    # Languages of the prompts sent to the audited endpoint: the English prompt
    # library (ekte/prompts/en.json) plus any language-bound knowledge-base
    # fingerprints (e.g. "zh" for the Chinese fluency probes of China-native
    # models). Independent of the UI and alert language.
    prompt_languages: list[str] = Field(default_factory=list)
    # The knowledge-base profile the target was audited against, its sources
    # and a full snapshot of it (None in reports from before this existed).
    knowledge: KnowledgeUsage | None = None
    # The run's evidence file: every raw request/response pair (None when the
    # run kept none, and in reports from before schema 1.2).
    evidence: EvidenceRef | None = None
    # Set when this report re-scores a recorded run with this ekte version,
    # replaying its evidence instead of contacting the relay.
    rescored_from: RescoreRef | None = None
    # The run's random value: every needle, canary and cache prefix the run
    # sent is derived from it, so two runs never send the same probes. A
    # replay reuses it. None in reports from before it existed (fixed seeds).
    run_nonce: str | None = None
