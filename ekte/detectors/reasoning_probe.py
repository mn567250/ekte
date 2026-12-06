"""Shared, pure judgement for the reasoning detectors.

Level selection, signal extraction, the shared puzzle prompt and outcome
classification for the reasoning detectors, kept free of clients and contexts the way
:mod:`ekte.detectors.wire_attrs` serves :mod:`ekte.detectors.protocol_attrs`,
so every rule is testable on its own.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from ekte import prompts
from ekte.detectors.helpers import stable_marker
from ekte.detectors.wire_attrs import is_rejection
from ekte.knowledge.schema import KNOWN_EFFORTS, ReasoningControl, ResolvedProfile
from ekte.models import CompletionOutcome
from ekte.perf.recorder import usage_tokens
from ekte.perf.summary import HIDDEN_REASONING_MIN_EXTRA, HIDDEN_REASONING_RATIO
from ekte.utils.tokenize import estimate_tokens

# An effort value no API accepts: a validating endpoint rejects it with a 4xx,
# one that strips or ignores the parameter answers normally.
CONTROL_VALUE = "ekte-invalid"


def profile_control(profile: ResolvedProfile | None) -> ReasoningControl | None:
    """The reasoning control the reasoning detectors probe: ``None`` (no
    request sent) unless the profile claims a reasoning model with a
    ``reasoning_control`` block."""
    model = profile.model if profile is not None else None
    if model is None or not model.reasoning:
        return None
    return model.reasoning_control


def levels_to_probe(control: ReasoningControl) -> list[str]:
    """Every known level plus the profile's own, in vocabulary order (the
    known levels lowest to highest, then the profile's other names)."""
    extra = [e for e in control.efforts if e not in KNOWN_EFFORTS]
    return [*KNOWN_EFFORTS, *extra]


def output_limit(chat: bool, unsupported: set[str], limit: int) -> tuple[int | None, dict[str, int]]:
    """``(max_tokens, extra_body)`` for a reasoning probe's output limit.

    Chat Completions takes it as ``max_completion_tokens`` only where the
    model is known to refuse ``max_tokens`` (its profile's or the client's
    learned ``unsupported_params``, e.g. OpenAI's reasoning models); every
    other chat vendor, and a relay that translates for one, gets the standard
    ``max_tokens`` a strict schema accepts (#369). The other protocols name
    their own limit field from ``max_tokens``.
    """
    if chat and "max_tokens" in unsupported and "max_completion_tokens" not in unsupported:
        return None, {"max_completion_tokens": limit}
    return limit, {}


# Statuses that say "not now", not "not this value": rate limits, timeouts and
# early-data refusals are retried by any client and prove nothing about the
# effort value, so they count as no response (#363).
TRANSIENT_STATUSES: frozenset[int] = frozenset({408, 425, 429})


def is_refusal(o: CompletionOutcome) -> bool:
    """A 4xx that refuses the request itself, not a transient one."""
    return is_rejection(o) and o.status_code not in TRANSIENT_STATUSES


def classify_control(o: CompletionOutcome, *, supported_ok: bool) -> str:
    """Outcome of the invalid control value.

    ``validated``: refused with a 4xx while at least one supported level sent
    with the same body came back 2xx, so the refusal is about the effort value,
    not the request. ``request_refused``: refused, but so was every supported level.
    ``not_validated``: accepted. ``no_response``: 5xx, network or a transient
    4xx (:data:`TRANSIENT_STATUSES`).
    """
    if is_refusal(o):
        return "validated" if supported_ok else "request_refused"
    return "not_validated" if o.ok else "no_response"


def is_candidate(supported: bool, o: CompletionOutcome, control: str) -> bool:
    """Whether a level is a HIGH candidate that must be repeated before it is
    reported: not supported, accepted, and the control proved validation."""
    return not supported and o.ok and control == "validated"


def classify_level(
    supported: bool,
    o: CompletionOutcome,
    *,
    control: str,
    repeat: CompletionOutcome | None = None,
    baseline: CompletionOutcome | None = None,
    native: bool = False,
) -> str:
    """Outcome key of one effort level.

    ``supported``: the knowledge base lists the level. ``control``: the
    :func:`classify_control` key; without ``validated`` an accepted level
    proves nothing either way (``accepted_unverified`` / ``unverifiable``).
    ``repeat``: the second call of a HIGH candidate (:func:`is_candidate`);
    without a 2xx repeat the candidate is ``unstable``, never
    ``accepted_unsupported``. ``baseline``: the same probe against a trusted
    endpoint on the same protocol, when one was configured. ``native``: the
    probe ran on a protocol the vendor's own API speaks; elsewhere a
    translation layer may validate against its own vocabulary and clamp a
    real level, so the accepted level is only ``accepted_unsupported_translated``
    (MEDIUM) unless the baseline refuses it (#364).
    """
    if o.ok:
        if control != "validated":
            return "accepted_unverified" if supported else "unverifiable"
        if supported:
            return "accepted"
        if repeat is None or not repeat.ok:
            return "unstable"
        if native or (baseline is not None and is_refusal(baseline)):
            return "accepted_unsupported"
        return "accepted_unsupported_translated"
    if not is_refusal(o):
        return "no_response"
    if not supported:
        return "refused_unverified" if control == "request_refused" else "refused"
    if baseline is not None and baseline.ok:
        return "dropped_by_relay"
    if baseline is not None and is_refusal(baseline):
        return "model_limit"
    return "rejected"


# --------------------------------------------------------------------------- #
# Level selection and reasoning signals (reasoning_channel, reasoning_effort)
# --------------------------------------------------------------------------- #
def probe_level(control: ReasoningControl, ceiling: str = "high") -> str:
    """The level to probe at: ``ceiling`` when supported, else the highest
    supported level below it in :data:`KNOWN_EFFORTS` order, else the lowest
    supported level (the first vocabulary level the profile lists, or its first
    own name when it lists none)."""
    supported = set(control.efforts)
    if ceiling in supported:
        return ceiling
    known = [lv for lv in KNOWN_EFFORTS if lv in supported]
    if ceiling in KNOWN_EFFORTS:
        below = [lv for lv in known if KNOWN_EFFORTS.index(lv) < KNOWN_EFFORTS.index(ceiling)]
        if below:
            return below[-1]
    return known[0] if known else control.efforts[0]


def reported_reasoning_tokens(o: CompletionOutcome) -> int | None:
    """Reasoning tokens the usage itemizes (``None`` when it itemizes none)."""
    return usage_tokens(o.usage)["reasoning"]


def output_tokens(o: CompletionOutcome) -> tuple[int | None, int]:
    """(reported output tokens, local estimate of the visible text)."""
    return usage_tokens(o.usage)["output"], estimate_tokens(o.content or "")


def returns_reasoning_text(o: CompletionOutcome) -> bool:
    """Reasoning text (or a reasoning block) came back in the response."""
    return o.reasoning_chars > 0 or bool(o.reasoning_kinds)


def hidden_output(reported: int | None, local: int) -> bool:
    """Reported output tokens far above the visible text: hidden reasoning
    (the rule of :func:`ekte.perf.summary.hidden_reasoning`, per request)."""
    return (
        reported is not None
        and reported >= HIDDEN_REASONING_RATIO * local
        and reported - local >= HIDDEN_REASONING_MIN_EXTRA
    )


def shows_reasoning(o: CompletionOutcome) -> bool:
    """Any reasoning signal: itemized reasoning tokens, reasoning text or
    blocks, or output tokens far above the visible text."""
    if (reported_reasoning_tokens(o) or 0) > 0 or returns_reasoning_text(o):
        return True
    return hidden_output(*output_tokens(o))


# Below this many claimed reasoning tokens latency noise outweighs the rate:
# no timing judgement.
TIMING_MIN_TOKENS = 256


def claimed_reasoning_tokens(o: CompletionOutcome) -> float | None:
    """Hidden reasoning the usage claims: the itemized reasoning tokens, else
    the reported output tokens above the visible text when :func:`hidden_output`
    holds (``None`` when the usage claims none)."""
    reasoning = reported_reasoning_tokens(o)
    if reasoning:
        return float(reasoning)
    reported, local = output_tokens(o)
    if reported is not None and hidden_output(reported, local):
        return float(reported - local)
    return None


def timing_plausible(o: CompletionOutcome, ceiling: float) -> bool:
    """Whether the time the request took could have produced the reasoning
    tokens its usage claims: at most ``ceiling`` tokens per second over the
    whole request (#370). Usage that claims fewer than
    :data:`TIMING_MIN_TOKENS`, or a request without a measured latency, is not
    judged. The whole request time includes prefill and the visible answer, so
    the rate is never overstated."""
    tokens = claimed_reasoning_tokens(o)
    if tokens is None or tokens < TIMING_MIN_TOKENS or o.duration_ms is None:
        return True
    rate = implied_rate(tokens, o.duration_ms)
    return rate is not None and rate <= ceiling


def timing_rate(o: CompletionOutcome) -> float | None:
    """Claimed reasoning tokens per second over the whole request (``None``
    below :data:`TIMING_MIN_TOKENS` or without a latency)."""
    tokens = claimed_reasoning_tokens(o)
    if tokens is None or tokens < TIMING_MIN_TOKENS or o.duration_ms is None:
        return None
    return implied_rate(tokens, o.duration_ms)


# Reasoning text of at least this share of the claimed reasoning tokens (at
# :data:`CHARS_PER_TOKEN`) is the reasoning itself, not a summary of it (#365):
# summaries are a small fraction, and the share leaves room for scripts that
# take fewer characters per token.
RAW_TEXT_MIN_SHARE = 0.25
CHARS_PER_TOKEN = 4
# Channels that carry raw reasoning, never a summary, on their own protocol.
RAW_KINDS: dict[str, frozenset[str]] = {"responses": frozenset({"reasoning_text"})}


def raw_text(o: CompletionOutcome, protocol: str | None = None, *, native: bool = False) -> bool:
    """Reasoning text that is the raw reasoning: its length is consistent with
    the reasoning tokens the usage claims (:data:`RAW_TEXT_MIN_SHARE`), or it
    arrived on a raw-only channel of the protocol it was probed on, when that
    protocol is the vendor's own (``native``)."""
    if o.reasoning_chars <= 0:
        return False
    if native and set(o.reasoning_kinds) & RAW_KINDS.get(protocol or "", frozenset()):
        return True
    tokens = claimed_reasoning_tokens(o)
    return tokens is not None and o.reasoning_chars / CHARS_PER_TOKEN >= RAW_TEXT_MIN_SHARE * tokens


def usable(o: CompletionOutcome) -> bool:
    """A 2xx answer with visible content."""
    return o.ok and bool((o.content or "").strip())


# --------------------------------------------------------------------------- #
# The shared puzzle (reasoning_channel, reasoning_effort)
# --------------------------------------------------------------------------- #
# Pairwise coprime moduli: the answer is unique below their product.
_MODULI: tuple[tuple[int, int, int], ...] = (
    (5, 7, 9), (7, 9, 11), (5, 8, 9), (7, 8, 9), (4, 7, 9), (5, 7, 11),
    (8, 9, 11), (5, 9, 11), (7, 9, 10), (7, 10, 11), (5, 7, 13), (7, 11, 13),
)
# Below this the smallest number is found by trying a few candidates.
_PUZZLE_MIN_ANSWER = 60
_ANSWER_RE = re.compile(r"ANSWER\W{0,6}(-?\d[\d,]*)", re.IGNORECASE)
_INT_RE = re.compile(r"-?\d[\d,]*")
# The answer keyword and the tag prefix vary with the run like the wording
# (#370); the first of each is the wording of runs without a nonce.
_KEYWORDS = ("ANSWER", "RESULT", "FINAL", "SOLUTION")
_TAG_PREFIXES = ("PUZZLE", "TASK", "REF", "CASE", "Q")


@dataclass(frozen=True)
class Puzzle:
    """One run's multi-step puzzle: the prompt text, its single answer and
    the keyword the prompt asks the final line to start with."""

    prompt: str
    answer: int
    moduli: tuple[int, int, int]
    remainders: tuple[int, int, int]
    keyword: str = "ANSWER"


def make_puzzle(nonce: str, seed: str = "reasoning.puzzle") -> Puzzle:
    """The puzzle for a run (``AuditContext.run_nonce``): find the smallest
    positive number with three given remainders (a small Chinese remainder
    problem). The moduli and remainders come from ``nonce`` and ``seed``, so
    every run asks a different instance and no relay can keep a table of
    answers; the same arguments always give the same puzzle.

    The wording, the tag prefix and the answer keyword vary with them too
    (#370): no fixed phrase marks the probe, so a relay cannot recognise it by
    a pattern and route only it to the real model."""
    material = f"{nonce}|{seed}".encode()
    counter = 0
    while True:
        digest = hashlib.sha256(material + str(counter).encode()).digest()
        moduli = _MODULI[digest[0] % len(_MODULI)]
        rems = (1 + digest[1] % (moduli[0] - 1), 1 + digest[2] % (moduli[1] - 1),
                1 + digest[3] % (moduli[2] - 1))
        answer = _solve(moduli, rems)
        if answer >= _PUZZLE_MIN_ANSWER:
            break
        counter += 1
    m1, m2, m3 = moduli
    r1, r2, r3 = rems
    key = f"{nonce}|{seed}" if nonce else ""
    keyword = _KEYWORDS[digest[4] % len(_KEYWORDS)] if nonce else _KEYWORDS[0]
    prefix = _TAG_PREFIXES[digest[5] % len(_TAG_PREFIXES)] if nonce else _TAG_PREFIXES[0]
    text = prompts.variant(
        "reasoning.puzzle",
        key,
        tag=stable_marker(seed, nonce, prefix=prefix),
        keyword=keyword,
        m1=m1, r1=r1, m2=m2, r2=r2, m3=m3, r3=r3,
    )
    return Puzzle(prompt=text, answer=answer, moduli=moduli, remainders=rems, keyword=keyword)


def _solve(moduli: tuple[int, int, int], rems: tuple[int, int, int]) -> int:
    product = moduli[0] * moduli[1] * moduli[2]
    return next(
        n for n in range(1, product + 1)
        if all(n % m == r for m, r in zip(moduli, rems, strict=True))
    )


def puzzle_answer(text: str, keyword: str = "ANSWER") -> int | None:
    """The number an answer gives: the last ``<keyword>: <n>``, else the last
    ``ANSWER: <n>``, else the last number in the text (``None`` without one)."""
    own = re.compile(rf"{re.escape(keyword)}\W{{0,6}}(-?\d[\d,]*)", re.IGNORECASE)
    hits = (own.findall(text or "") or _ANSWER_RE.findall(text or "")
            or _INT_RE.findall(text or ""))
    if not hits:
        return None
    try:
        return int(hits[-1].replace(",", ""))
    except ValueError:
        return None


def puzzle_correct(puzzle: Puzzle, text: str) -> bool:
    """Whether ``text`` gives the puzzle's answer."""
    return puzzle_answer(text, puzzle.keyword) == puzzle.answer


# --------------------------------------------------------------------------- #
# Effort ladder and its judges (reasoning_effort)
# --------------------------------------------------------------------------- #
# Thresholds of the effort judges. All are uncalibrated first estimates from
# the mock relay; calibration against live models is #290.
#
# Effect: the top level must reason this many times the lowest level ...
EFFECT_RATIO = 1.5
# ... and, on the full suite, the level order must rank the reasoning this well.
EFFECT_MIN_RHO = 0.6
# Levels with a median the rank correlation needs on a ladder of three or more
# (#371): with fewer, the order is not assessed.
EFFECT_MIN_RHO_POINTS = 3
# Below this median at the top level the puzzle needed no reasoning: no verdict.
EFFECT_MIN_TOP_TOKENS = 128
# ``flat`` / ``weak`` need at least this median at the top level (#367): an
# adaptive-thinking model may decide a small puzzle needs little thought at any
# effort, so a top level below it says nothing about the parameter.
EFFECT_FLAT_MIN_TOP_TOKENS = 512
# A top level at least this many times the lowest that misses the scaling rule
# is a weak increase: at most a warning without a baseline (#367).
EFFECT_WEAK_RATIO = 1.2
# Billing: a difference smaller than this is not judged as padding (the
# per-request timing floor of :func:`timing_plausible`).
BILLING_MIN_DELTA = TIMING_MIN_TOKENS
# Ceiling multiplier on a reference decode rate (profile or baseline).
BILLING_CEILING_FACTOR = 3.0
# Implied reasoning rate (tokens/s) above which reported tokens are padding,
# when neither the profile nor a baseline gives a measured decode rate. Well
# above the fastest public hosts of reasoning models (wafer-scale and LPU
# hosts decode about 2,000-3,000 tokens/s), so a fast genuine host is never
# judged by it; it still catches usage that claims thousands of reasoning
# tokens with next to no time spent (#371).
BILLING_CEILING_TPS = 10000.0
# Latency noise that is never a contradiction (#366): the time the extra tokens
# need at the ceiling must exceed the extra time spent by more than this, or by
# more than the spread between a level's samples when that is larger.
BILLING_NOISE_FLOOR_MS = 1000.0
# ``none`` switches reasoning off (#398): a profile that asserts it
# (``reasoning_control.none_disables``) must reason no more than this at
# ``none`` (median over the sweep's ``none`` samples, reported reasoning tokens
# or visible reasoning characters / 4). Room for an empty think block or a
# one-line preamble; the run that found #398 reasoned ~506 tokens at none.
NONE_MAX_REASONING_TOKENS = 64


def none_reasoning(o: CompletionOutcome) -> float | None:
    """Reasoning at ``none`` for one sample: the larger of the reported
    reasoning tokens and the visible reasoning characters / 4; ``None`` when
    the sample failed or neither is there (hidden, unreported reasoning: the
    output-minus-visible estimate is too coarse for a threshold this small)."""
    if not o.ok:
        return None
    reported = reported_reasoning_tokens(o)
    chars = o.reasoning_chars / CHARS_PER_TOKEN if o.reasoning_chars else None
    if reported is None and chars is None:
        return None
    return max(float(reported or 0), chars or 0.0)


def judge_none(amounts: list[float | None], baseline: list[float | None] | None = None
               ) -> tuple[str, float | None]:
    """(outcome, median) of the ``none`` check (#398): ``honoured`` when the
    median reasoning at ``none`` is at most :data:`NONE_MAX_REASONING_TOKENS`,
    ``ignored`` above it, ``not_assessed`` when no sample is measurable or a
    baseline (the vendor's own API) reasons at ``none`` too: then the model,
    not the relay, ignores it."""
    m = median([a for a in amounts if a is not None])
    if m is None:
        return "not_assessed", None
    if m <= NONE_MAX_REASONING_TOKENS:
        return "honoured", m
    if baseline is not None:
        b = median([a for a in baseline if a is not None])
        if b is not None and b > NONE_MAX_REASONING_TOKENS:
            return "not_assessed", m
    return "ignored", m


def supported_levels(control: ReasoningControl) -> list[str]:
    """The profile's levels lowest to highest, in the profile's own order
    (``efforts`` is listed lowest to highest), so a vendor-specific name sits
    where the vendor ranks it, not after ``max`` (#371)."""
    return list(control.efforts)


def ladder(control: ReasoningControl, suite: str) -> list[str]:
    """Levels to compare, lowest first. ``full``: every supported level;
    otherwise the lowest and :func:`probe_level`. One level = no contrast."""
    levels = supported_levels(control)
    if suite == "full":
        return levels
    top = probe_level(control)
    return [levels[0]] if top == levels[0] else [levels[0], top]


def reasoning_amount(o: CompletionOutcome) -> tuple[float, str]:
    """(reasoning amount R, its source) for one sample: reported reasoning
    tokens (``reported``); else reported output tokens minus the local
    estimate of the visible text (``estimated``); else reasoning characters / 4
    (``chars``)."""
    reasoning = reported_reasoning_tokens(o)
    if reasoning is not None:
        return float(reasoning), "reported"
    reported, local = output_tokens(o)
    if reported is not None:
        return float(max(0, reported - local)), "estimated"
    return o.reasoning_chars / 4, "chars"


def median(values: list[float]) -> float | None:
    if not values:
        return None
    s = sorted(values)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1  # ties share the mean rank
        i = j + 1
    return ranks


def spearman(values: list[float]) -> float | None:
    """Spearman rank correlation between position (level order) and
    ``values``; ``None`` below two points, 0.0 when ``values`` are all equal."""
    if len(values) < 2:
        return None
    x, y = _ranks([float(i) for i in range(len(values))]), _ranks(values)
    mx, my = sum(x) / len(x), sum(y) / len(y)
    cov = sum((a - mx) * (b - my) for a, b in zip(x, y, strict=True))
    vx = sum((a - mx) ** 2 for a in x)
    vy = sum((b - my) ** 2 for b in y)
    if vy == 0:
        return 0.0
    return cov / (vx * vy) ** 0.5


def judge_effect(
    r_low: float | None,
    r_top: float | None,
    t_low: float | None,
    t_top: float | None,
    *,
    rho: float | None = None,
    full: bool = False,
    baseline: str | None = None,
) -> str:
    """``scales`` / ``weak`` / ``flat`` / ``ignored_by_relay`` / ``not_assessed``
    from the median reasoning amount R and time T at the lowest and top level.

    ``scales``: R at the top level ≥ :data:`EFFECT_RATIO` × the lowest's, T
    longer, and on ``full`` ``rho`` (Spearman over all levels) ≥
    :data:`EFFECT_MIN_RHO`. Reasoning that grows without taking longer is
    ``not_assessed``: two samples' latency jitter must not turn it into ``flat``
    (#366); whether the tokens are real is :func:`judge_billing`'s question.
    ``baseline`` is the baseline's own verdict in compare mode: a target that
    does not scale against a scaling baseline is ``ignored_by_relay``; both flat
    says the probe does not discriminate (``not_assessed``). Without that
    contrast, ``flat`` and ``weak`` need a top level that reasoned at least
    :data:`EFFECT_FLAT_MIN_TOP_TOKENS` (else ``not_assessed``: an adaptive model
    may think little at any effort), and a top level ≥
    :data:`EFFECT_WEAK_RATIO` × the lowest, or one that grew but out of order on
    ``full``, is ``weak`` (a warning), not ``flat`` (#367)."""
    if r_low is None or r_top is None or t_low is None or t_top is None:
        return "not_assessed"
    if r_top < EFFECT_MIN_TOP_TOKENS:
        return "not_assessed"
    grows = r_top >= EFFECT_RATIO * r_low
    ordered = not full or (rho is not None and rho >= EFFECT_MIN_RHO)
    if grows and ordered:
        return "scales" if t_top > t_low else "not_assessed"
    if baseline == "scales":
        return "ignored_by_relay"
    if baseline == "flat":
        return "not_assessed"
    if r_top < EFFECT_FLAT_MIN_TOP_TOKENS:
        return "not_assessed"
    if grows or r_top >= EFFECT_WEAK_RATIO * r_low:
        return "weak"
    return "flat"


def implied_rate(delta_r: float, delta_t_ms: float) -> float | None:
    """Reasoning tokens per second the extra time would have to produce;
    ``None`` when no extra time was spent."""
    return None if delta_t_ms <= 0 else delta_r / (delta_t_ms / 1000)


def judge_billing(
    r_low: float | None,
    r_top: float | None,
    t_low: float | None,
    t_top: float | None,
    *,
    reported: bool,
    ceiling: float,
    spread_ms: float = 0.0,
) -> str:
    """``consistent`` / ``phantom`` / ``not_assessed``. ``reported``: every
    sample behind the medians itemized its reasoning tokens (an estimate from
    the visible text is no billing evidence). Phantom: ΔR ≥
    :data:`BILLING_MIN_DELTA`, and the time ΔR needs at ``ceiling`` tokens per
    second exceeds the extra time ΔT by more than the latency noise: the larger
    of ``spread_ms`` (the widest latency range between one level's samples) and
    :data:`BILLING_NOISE_FLOOR_MS` (#366). The ceiling is the one the
    per-request check :func:`timing_plausible` uses (:func:`billing_ceiling`)."""
    if not reported or r_low is None or r_top is None or t_low is None or t_top is None:
        return "not_assessed"
    delta_r = r_top - r_low
    if delta_r < BILLING_MIN_DELTA:
        return "consistent"
    missing_ms = delta_r / ceiling * 1000 - (t_top - t_low)
    return "phantom" if missing_ms > max(spread_ms, BILLING_NOISE_FLOOR_MS) else "consistent"


def billing_ceiling(
    decode_tps: tuple[float, float] | None, baseline_rate: float | None = None
) -> tuple[float, str]:
    """(ceiling in tokens/s, source): 3 × the baseline's own implied rate in
    compare mode (``baseline``), else 3 × the profile's decode rate high end
    (``profile``), else :data:`BILLING_CEILING_TPS` (``constant``)."""
    if baseline_rate is not None and baseline_rate > 0:
        return BILLING_CEILING_FACTOR * baseline_rate, "baseline"
    if decode_tps is not None:
        return BILLING_CEILING_FACTOR * decode_tps[1], "profile"
    return BILLING_CEILING_TPS, "constant"
