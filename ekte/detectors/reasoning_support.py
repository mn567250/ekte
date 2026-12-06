"""Reasoning effort support — does the endpoint accept exactly the effort levels
the claimed model accepts?

Which effort levels a reasoning model takes differs between models of the same
vendor, so sending every level and comparing accepted against refused with the
knowledge base (``reasoning_control.efforts``) is cheap, near-deterministic
model-level identity evidence. An invalid control value tells a relay that
forwards the parameter to a validating endpoint from one that strips it: only
behind a validating endpoint does an accepted level prove anything, so without
one no level is counted (#368). The control counts as validated only when a
supported level sent with the same body was accepted, and transient statuses
(429, 408) are no response (#363). An accepted unsupported level is HIGH only
on the vendor's native protocol or when the baseline refuses it (#364).
A listed level refused by a local or private-network host (a self-hosted
runtime validating against its own list) is a limit of the serving runtime, not
evidence of another model: ``rejected_by_runtime``, not counted (#393).

Each level is one subject of the parametrized check ``reasoning_support.level``;
the judgement lives in :mod:`ekte.detectors.reasoning_probe`. HIGH needs the
knowledge-base reference, a validated control, a reproduced 2xx and the
native protocol (or a refusing baseline).
"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from ekte import prompts
from ekte.clients import detect_api
from ekte.config import AuditOptions
from ekte.context import AuditContext
from ekte.detectors import advice
from ekte.detectors.base import Detector, register
from ekte.detectors.helpers import stable_marker
from ekte.detectors.reasoning_probe import (
    CONTROL_VALUE,
    classify_control,
    classify_level,
    is_candidate,
    is_refusal,
    levels_to_probe,
    output_limit,
    profile_control,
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
from ekte.utils.net import is_local_host
from ekte.utils.redact import redact_text

CONTROL = "reasoning_support.control"
LEVEL = "reasoning_support.level"
APPLICABLE = "reasoning_support.applicable"

_NO_RESPONSE = "Server error or no response; not counted."

SCALE = Scale(
    outcome(CONTROL, "validated", None, Status.INFO,
            label="The invalid effort value was rejected with a 4xx while a level the "
            "knowledge base lists was accepted: the parameter reaches a validating "
            "endpoint; not counted."),
    outcome(CONTROL, "not_validated", 60.0, Status.WARN, Severity.LOW,
            label="The invalid effort value was accepted: the relay strips the parameter "
            "or does not validate it."),
    outcome(CONTROL, "not_validated_vendor", None, Status.INFO,
            label="The invalid effort value was accepted, as the knowledge base says the "
            "vendor does not validate it; not counted."),
    outcome(CONTROL, "not_validated_baseline", None, Status.INFO,
            label="The invalid effort value was accepted, and the baseline accepts it "
            "too; not counted."),
    outcome(CONTROL, "request_refused", None, Status.INCONCLUSIVE, Severity.LOW,
            label="The invalid effort value was rejected with a 4xx, but no level the "
            "knowledge base lists was accepted, so the rejection may concern the request, "
            "not the value; not counted."),
    outcome(CONTROL, "no_response", None, Status.INCONCLUSIVE, Severity.LOW,
            label=_NO_RESPONSE),
    outcome(LEVEL, "accepted", 100.0, Status.PASS,
            label="A level the knowledge base lists was accepted, while the invalid value "
            "was rejected."),
    outcome(LEVEL, "accepted_unverified", None, Status.INFO,
            label="A level the knowledge base lists was accepted, but the invalid value was "
            "not shown to be rejected, so acceptance proves nothing; not counted."),
    outcome(LEVEL, "refused", 100.0, Status.PASS,
            label="A level the knowledge base does not list was refused with a 4xx."),
    outcome(LEVEL, "refused_unverified", None, Status.INCONCLUSIVE, Severity.LOW,
            label="A level the knowledge base does not list was refused, but so was every "
            "level it lists, so the refusal may concern the request; not counted."),
    outcome(LEVEL, "rejected", 30.0, Status.WARN, Severity.MEDIUM,
            label="A level the knowledge base lists was rejected with a 4xx, with no "
            "baseline to compare."),
    outcome(LEVEL, "rejected_by_runtime", None, Status.INFO,
            label="A level the knowledge base lists was rejected with a 4xx by a local or "
            "private-network host: a limit of the serving runtime; not counted."),
    outcome(LEVEL, "dropped_by_relay", 15.0, Status.FAIL, Severity.MEDIUM,
            label="A level the knowledge base lists was rejected with a 4xx, while the "
            "baseline accepts it."),
    outcome(LEVEL, "model_limit", None, Status.INFO,
            label="A level the knowledge base lists was rejected by the baseline too: a "
            "limit of the model; not counted."),
    outcome(LEVEL, "accepted_unsupported", 0.0, Status.FAIL, Severity.HIGH,
            label="A level the claimed model refuses was accepted on two calls, while the "
            "invalid value was rejected, on the vendor's native protocol or with the "
            "baseline refusing it: another model is served."),
    outcome(LEVEL, "accepted_unsupported_translated", 30.0, Status.WARN, Severity.MEDIUM,
            label="A level the claimed model refuses was accepted on two calls, while the "
            "invalid value was rejected, but not on the vendor's native protocol: a "
            "translation layer may map the level to one the model takes."),
    outcome(LEVEL, "unverifiable", None, Status.INCONCLUSIVE, Severity.LOW,
            label="A level the knowledge base does not list was accepted, but the invalid "
            "value was not shown to be rejected, so this proves nothing; not counted."),
    outcome(LEVEL, "unstable", None, Status.INCONCLUSIVE, Severity.LOW,
            label="A level the claimed model refuses was accepted once, but not on the "
            "repeat; not counted."),
    outcome(LEVEL, "no_response", None, Status.INCONCLUSIVE, Severity.LOW,
            label=_NO_RESPONSE),
    outcome(APPLICABLE, "not_claimed", None, Status.INFO,
            label="The profile does not claim a reasoning model, so no effort level "
            "was sent."),
    outcome(APPLICABLE, "no_reference", None, Status.INFO,
            label="The knowledge base has no reasoning control reference for this model, "
            "so no effort level was sent."),
    titles={LEVEL: "Reasoning effort levels"},
)

_CONTROL_TITLES = {
    "validated": "Effort parameter validated",
    "not_validated": "Effort parameter not validated",
    "not_validated_vendor": "Effort parameter not validated by the vendor",
    "not_validated_baseline": "Effort parameter not validated by the baseline either",
    "request_refused": "Effort parameter check refused for another reason",
    "no_response": "Effort parameter check got no response",
}
_APPLICABLE_TITLES = {
    "not_claimed": "Reasoning not claimed — skipped",
    "no_reference": "No reasoning reference — skipped",
}

# Probes in flight at once, as protocol_request.
_CONCURRENCY = 3
# Room to think before the one-word answer: a level is never rejected because
# its budget is too small for its thinking.
_OUTPUT_LIMIT = 1024
_PREVIEW = 120
# Where an error starts listing the values it takes ("Supported values: …",
# "Input should be one of …"); the list ends at the first sentence end.
_ENUM_CUE = re.compile(
    r"\b(?:(?:supported|allowed|accepted|valid|permitted)\s+values?|one\s+of)\b", re.I)
_ENUM_END = re.compile(r"[;\n]|\.(?:\s|$)|\bgot\b", re.I)


def enumerated_levels(error: str | None, vocabulary: set[str]) -> list[str] | None:
    """The effort levels an error message lists as the ones it takes, or None
    when it lists fewer than two of ``vocabulary`` (#393; evidence only): LM Studio's
    "Supported values: none, minimal, low, medium, high, xhigh", OpenAI's
    "Supported values are: 'low', 'medium' and 'high'"."""
    if not error:
        return None
    for cue in _ENUM_CUE.finditer(error):
        tail = error[cue.end():]
        end = _ENUM_END.search(tail)
        words = re.findall(r"[a-z]+", (tail[:end.start()] if end else tail).lower())
        found = list(dict.fromkeys(w for w in words if w in vocabulary))
        if len(found) >= 2:
            return found
    return None


def runtime_evidence(level: str, out: CompletionOutcome, *, local: bool,
                     vocabulary: set[str]) -> dict[str, Any] | None:
    """Why a listed level's 4xx is a limit of the serving runtime, or None
    (#393): the target is on this machine or a private network (the test
    ``security.tls`` uses). The values the error lists, when it lists them,
    go with it as evidence. A remote endpoint's list alone proves nothing: a
    vendor API serving another model lists that model's values the same way,
    so there the level stays ``rejected``."""
    if not local:
        return None
    evidence: dict[str, Any] = {"runtime_evidence": "local_host"}
    values = enumerated_levels(out.error_message, vocabulary)
    if values is not None and level not in values:
        evidence["runtime_values"] = values
    return evidence


def planned_calls(control: ReasoningControl | None, *, has_baseline: bool) -> int:
    """At most the requests :class:`ReasoningSupportDetector` sends for a
    profile's control (``None``: no reference, none sent): the control, every
    level of :func:`levels_to_probe` (the vocabulary plus the profile's own
    names), a repeat of each level the profile does not list (sent only for
    one that was accepted), and in compare mode the baseline's probes, at most
    every level and the control (#371)."""
    if control is None:
        return 0
    levels = levels_to_probe(control)
    unsupported = sum(1 for lv in levels if lv not in control.efforts)
    return 1 + len(levels) + unsupported + ((len(levels) + 1) if has_baseline else 0)


def _finish(result: DetectorResult) -> DetectorResult:
    result.score = Scale.mean(result.findings)
    result.status = Scale.roll_up(result.findings)
    return result


@register
class ReasoningSupportDetector(Detector):
    id = "reasoning_support"
    name = "Reasoning effort support"
    dimension = Dimension.MODEL_IDENTITY
    min_suite = "standard"
    # The control, the 7 vocabulary levels and a repeat of each of the 6 a
    # one-level profile does not list; the profile's own count, vendor levels
    # and baseline included, is planned_calls (--dry-run uses it).
    cost_hint = 14

    @classmethod
    def planned_calls(cls, options: AuditOptions, profile: ResolvedProfile | None, *,
                      has_baseline: bool) -> int:
        return planned_calls(profile_control(profile), has_baseline=has_baseline)

    async def run(self, ctx: AuditContext) -> DetectorResult:
        result = self.new_result(scoring=SCALE.scoring())
        model = ctx.profile.model if ctx.profile else None
        control_ref = model.reasoning_control if model else None
        if model is None or not model.reasoning or control_ref is None:
            key = "not_claimed" if model is not None and not model.reasoning else "no_reference"
            result.findings.append(
                SCALE.finding(
                    APPLICABLE,
                    key,
                    calls=[],
                    title=_APPLICABLE_TITLES[key],
                    summary=SCALE.get(APPLICABLE, key).label,
                    evidence={"has_profile": model is not None,
                              "reasoning": bool(model and model.reasoning)},
                )
            )
            result.status = Status.INFO
            result.score = None
            return result

        protocol = detect_api(ctx.target)
        param_path = getattr(ctx.client, "effort_param", None)
        # One wording per run, so no fixed text marks the probe (#370); every
        # call of the run sends the same body.
        prompt = prompts.variant(
            "reasoning_support.probe", ctx.run_nonce,
            nonce=stable_marker("reasoning_support", ctx.run_nonce),
        )
        # Chat Completions reasoning models refuse max_tokens.
        chat = protocol == "openai"
        sem = asyncio.Semaphore(_CONCURRENCY)
        calls = 0

        async def send(client: Any, effort: str) -> CompletionOutcome:
            nonlocal calls
            calls += 1
            # The output limit in the field this vendor takes (#369).
            limit, limit_body = output_limit(
                chat, getattr(client, "unsupported_params", set()), _OUTPUT_LIMIT)
            spec = RequestSpec(
                messages=[{"role": "user", "content": prompt}],
                temperature=None,
                # The rejection is the measurement: no adapting, no repeat.
                exact_params=True,
                reasoning_retry=False,
                reasoning_effort=effort,
                max_tokens=limit,
                extra_body=limit_body,
            )
            async with sem:
                return await client.complete(spec)

        control_out = await send(ctx.client, CONTROL_VALUE)
        levels = levels_to_probe(control_ref)
        supported = set(control_ref.efforts)
        outs = dict(zip(levels, await asyncio.gather(*(send(ctx.client, lv) for lv in levels)),
                        strict=True))
        # The control is judged once the levels are in: its 4xx proves
        # validation only when a supported level got through with the same body.
        control = classify_control(
            control_out, supported_ok=any(outs[lv].ok for lv in levels if lv in supported)
        )
        native = ctx.profile is not None and protocol in ctx.profile.native_protocols()

        candidates = [lv for lv in levels if is_candidate(lv in supported, outs[lv], control)]
        repeats = dict(zip(candidates,
                           await asyncio.gather(*(send(ctx.client, lv) for lv in candidates)),
                           strict=True))

        local = is_local_host(ctx.target.base_url)
        vocabulary = set(levels)
        runtime: dict[str, dict[str, Any]] = {}

        def classify(lv: str, base: CompletionOutcome | None = None) -> str:
            key = classify_level(lv in supported, outs[lv], control=control,
                                 repeat=repeats.get(lv), baseline=base, native=native)
            if key == "rejected":
                # A baseline that answers decides first; without one, a
                # local runtime's refusal is a limit of the runtime.
                why = runtime_evidence(lv, outs[lv], local=local, vocabulary=vocabulary)
                if why is not None:
                    runtime[lv] = why
                    return "rejected_by_runtime"
            return key

        # A trusted baseline on the same protocol tells a relay that drops a
        # level from a model that never took it, a translation layer from
        # another model, and a vendor that does not validate the control.
        baseline: dict[str, CompletionOutcome] = {}
        base_control: CompletionOutcome | None = None
        open_levels = [lv for lv in levels
                       if classify(lv) in ("rejected", "rejected_by_runtime",
                                           "accepted_unsupported_translated")]
        check_control = control == "not_validated" and control_ref.validates
        if (open_levels or check_control) and ctx.baseline_client is not None \
                and ctx.baseline is not None and detect_api(ctx.baseline) == protocol:
            probes = [*open_levels, *([CONTROL_VALUE] if check_control else [])]
            base_outs = await asyncio.gather(*(send(ctx.baseline_client, v) for v in probes))
            base_map = dict(zip(probes, base_outs, strict=True))
            base_control = base_map.pop(CONTROL_VALUE, None)
            baseline = base_map
            result.baseline_compared = any(o.ok or is_refusal(o) for o in base_outs)
        if control == "not_validated":
            if not control_ref.validates:
                control = "not_validated_vendor"
            elif base_control is not None and base_control.ok:
                control = "not_validated_baseline"

        secrets_: list[str | None] = [ctx.target.api_key]
        result.findings.append(self._control_finding(control, control_out, base_control, secrets_))
        table: dict[str, str] = {}
        for lv in levels:
            key = classify(lv, baseline.get(lv))
            table[lv] = key
            result.findings.append(self._level_finding(
                lv, key, lv in supported, outs[lv], repeats.get(lv), baseline.get(lv), secrets_,
                runtime.get(lv) if key == "rejected_by_runtime" else None,
            ))
        result.evidence.update({
            "levels_probed": table,
            "control": control,
            "protocol": protocol,
            "native_protocol": native,
            "local_host": local,
            "param_path": param_path,
            "calls": calls,
        })
        return _finish(result)

    @staticmethod
    def _control_finding(key: str, out: CompletionOutcome, base_out: CompletionOutcome | None,
                         secrets_: list[str | None]) -> Finding:
        evidence: dict[str, Any] = {"value": CONTROL_VALUE, "status_code": out.status_code}
        if out.error_message and not out.ok:
            evidence["error"] = redact_text(out.error_message, extra_secrets=secrets_)[:_PREVIEW]
        if base_out is not None:
            evidence["baseline_status_code"] = base_out.status_code
        recommendation: str | None = None
        if key == "not_validated":
            recommendation = ("A relay that forwards the effort parameter unchanged lets the "
                              "model validate it; one that strips it hides which model answers.")
        elif key == "no_response":
            recommendation = advice.failure_advice(out)
        return SCALE.finding(
            CONTROL,
            key,
            calls=[out],
            title=_CONTROL_TITLES[key],
            summary=f"Invalid effort value {CONTROL_VALUE!r}: {SCALE.get(CONTROL, key).label}",
            evidence=evidence,
            recommendation=recommendation,
        )

    @staticmethod
    def _level_finding(
        level: str,
        key: str,
        supported: bool,
        out: CompletionOutcome,
        repeat: CompletionOutcome | None,
        baseline: CompletionOutcome | None,
        secrets_: list[str | None],
        runtime: dict[str, Any] | None = None,
    ) -> Finding:
        evidence: dict[str, Any] = {
            "level": level,
            "outcome": key,
            "expected": "supported" if supported else "not supported",
            "status_code": out.status_code,
        }
        if out.error_message and not out.ok:
            evidence["error"] = redact_text(out.error_message, extra_secrets=secrets_)[:_PREVIEW]
        if runtime:
            evidence.update(runtime)
        if repeat is not None:
            evidence["repeat_status_code"] = repeat.status_code
        if baseline is not None:
            evidence["baseline_status_code"] = baseline.status_code
        recommendation: str | None = None
        if key == "accepted_unsupported":
            recommendation = ("The served model accepts an effort level the claimed model "
                              "refuses: ask the relay which model it serves.")
        elif key == "accepted_unsupported_translated":
            recommendation = ("Run the check on the vendor's native protocol, or in compare "
                              "mode against the vendor's API, to tell a translation layer "
                              "from another model.")
        elif key in ("rejected", "dropped_by_relay"):
            recommendation = ("A conformant relay forwards every effort level the claimed "
                              "model supports.")
        elif key == "rejected_by_runtime":
            recommendation = ("The local runtime refuses a level the claimed model "
                              "documents: a limit of the runtime, not evidence of another "
                              "model. Update the runtime, or use a level it lists.")
        return SCALE.finding(
            LEVEL,
            key,
            calls=[o for o in (out, repeat) if o is not None],
            subject=level,
            title=f"Effort level {level}",
            summary=f"{level}: {SCALE.get(LEVEL, key).label}",
            evidence=evidence,
            recommendation=recommendation,
        )
