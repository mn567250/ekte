# ekte — Methodology

> **🇬🇧 English** · [🇨🇳 中文](../i18n/zh-CN/guide/methodology.md) · [🇫🇷 Français](../i18n/fr/guide/methodology.md) · [🇪🇸 Español](../i18n/es/guide/methodology.md) · [🇵🇹 Português](../i18n/pt/guide/methodology.md) · [🇮🇹 Italiano](../i18n/it/guide/methodology.md) · [🇩🇪 Deutsch](../i18n/de/guide/methodology.md) · [🇳🇴 Norsk](../i18n/nb/guide/methodology.md)

This document explains how **ekte** reaches its verdict: which black-box probes
each detector sends, how their outcomes become points, how points become
dimension scores and an overall score, and how the risk verdict is decided. It
describes the current implementation; every scoring table below is the
detector's published scale (`SCALE` in `ekte/detectors/*.py`) with the same
wording the web UI shows under **Scoring scale**.

> ekte reports **black-box evidence of divergence and risk, not cryptographic
> proof of fraud.** See [Limitations & responsible use](#limitations--responsible-use).

---

## Core stance

A relay may legitimately drift, update snapshots, pool capacity or buffer an
upstream that cannot stream. ekte therefore treats every single signal as a
*risk indicator*, never as a verdict: findings are evidence-first, worded
cautiously, and an ambiguous result stays **inconclusive** rather than being
forced into pass or fail. The risk verdict only reaches HIGH on hard,
high-severity evidence, and the strongest confirmation path is always
**compare mode** (`ekte compare`): run the same probes against a *trusted
baseline of the claimed model* at the same time.

## How ekte scores

### Detector score

Every detector publishes its **scoring scale** (`DetectorResult.scoring`, built
with `ekte/detectors/scale.py`): every possible outcome of each of its checks,
with status, severity and effect on the score. Each finding records the
`outcome` it hit, so report and behavior cannot disagree. A scale uses one of
two methods:

- **Mean of checks** (`Scale`, method `mean_of_checks`): each check scores
  points; the detector score is the mean of the counted checks. An outcome
  marked **Not counted** (typically an inconclusive check) neither raises nor
  lowers the score.
- **Deductions** (`DeductionScale`, method `deductions`): the score starts at
  100, findings deduct points (`Finding.deduction`) and/or cap the score
  (`Finding.cap`); the lowest cap wins.

A *parametrized* check applies one row set to many subjects (for example every
response attribute): each subject is scored on its own, the scale is published
once per check, and reports list the subjects under their check.

### Dimension score and status

ekte scores eleven dimensions. A dimension's score is the **equal-weight mean of
its detectors' scores**: a detector with many checks does not outweigh one with
few, and a detector without a numeric score is left out. A detector with a
HIGH/CRITICAL finding **caps** the dimension at its own score, so passing
siblings cannot average a failure away: a tampering detector at 10 next to three
clean integrity detectors gives response integrity 10, not 77.5 (the lowest such
detector wins). Transport advisories (see [Risk verdict](#risk-verdict)) and the
connectivity dimension cap nothing. Its status is the
worst status its detectors concluded, except that a HIGH/CRITICAL finding
forces **Fail** and a MEDIUM finding lifts **Pass** to **Warning**, whatever the
score. Every report records this per dimension (`DimensionScore.breakdown`:
each detector's score, whether it counted, the score cap with the detector and
findings that caused it, and any status override with the findings that caused
it) and shows it under **Dimension details**
(Markdown/HTML/PDF) and in the expandable rows of **Per-dimension checks** in
the web UI. A detector that crashes is reported with status **Error** and never
aborts the audit.

### Overall score, rating and weights

The **overall health score** is the weighted mean over the dimensions that
produced a score (`DIMENSION_WEIGHTS` in `ekte/scoring.py`). A dimension that
did not run (not in the suite, or not selected in a `custom` run) drops out and
the remaining weights are renormalized. The [risk level](#risk-verdict) then
**caps** the score (`RISK_SCORE_CAPS` in `ekte/scoring.py`): at most **49** for
`high` and **69** for `medium`; `low`, `clean` and `inconclusive` leave it as
it is. The rating follows from the capped score and is A (≥ 90), B (≥ 80),
C (≥ 70), D (≥ 60) or F, so a high risk always rates F and a medium risk at
best D, and `--fail-under` gates on the capped score. When the cap applies, the
summary says so, `verdict.uncapped_score` keeps the weighted mean and
`verdict.score_cap` records the risk level, the cap and the findings that set the
risk; the reports show it next to the score.

A dimension that **ran but could not be judged** (its detectors inconclusive
or crashed, no score) also drops out of the weighted mean, so the score alone
would read as if it had passed. The **coverage** says how much was judged: the
share of the weight of the dimensions that ran that produced a score
(`verdict.coverage`, 0–1; `verdict.not_judged` lists the others). Dimensions
not in the suite or not selected do not count, nor does a dimension whose
detectors only reported information (for example no context window claimed).
Coverage **limits the rating** (`COVERAGE_*` in `ekte/scoring.py`): below
**50%** there is no rating (“not rated: too little was judged”), below **80%**
the rating is at most **B**, and so it is when a core dimension ran but could
not be judged (an unanswered context-window probe leaves 81% coverage, but the
rating is still at most B). `verdict.rating_limit` records the reason and the
rating the score alone gives; the summary names the dimensions that were not
judged, and the reports show the coverage next to the score. `--fail-under`
also fails a run that got no rating.

| Dimension | Id | Weight | Role |
|---|---|---|---|
| Model identity | `model_identity` | 21 | core |
| Context window | `context_window` | 19 | core |
| Capability claims | `capability` | 13 | core |
| Billing & usage | `billing` | 8 | core |
| Connectivity | `connectivity` | 7 |  |
| Protocol compliance | `protocol` | 6 |  |
| Streaming authenticity | `streaming` | 6 |  |
| Concurrency reliability | `reliability` | 6 |  |
| Response integrity | `integrity` | 6 |  |
| Transport security | `security` | 4 |  |
| Performance | `performance` | 4 |  |

The verdict is judged on the dimensions that **ran** — a `custom` run checks
only its selection. Two groups of dimensions matter:

- the **profile dimensions** (model identity, context window, capability
  claims) are judged against the claimed model's knowledge-base profile;
- the **core dimensions** are the profile dimensions plus billing & usage:
  their failure means the relay does not deliver what it advertises (a
  different model, a smaller context window, missing capabilities, inflated
  billing).

### Risk verdict

The risk level is driven by **finding severity**, not by the score. Findings of
the connectivity dimension are left out of the ladder: a relay that is down or
throttled could not be assessed, which is not evidence of a different model.
The **transport advisories** are left out too (`ADVISORY_CHECKS` in
`ekte/scoring.py`: `security.tls`, `reliability.success_rate`,
`reliability.latency`, `streaming.failed`, `streaming.unsupported`): plain HTTP,
failures or slowness under load, a stream request that failed twice or a relay
that does not stream for the model say how the relay is reached, not which
model it serves. They still lower their dimension's
score and status, are listed after the substitution findings in the key
findings and are noted in the summary as advisories when Medium or higher. An echoed API key still escalates, and so do the findings of the response integrity dimension (tampering, an injected system prompt, a response cache): it is not a core dimension, so their severity alone sets the risk.

| Risk | Label in the UI | When |
|---|---|---|
| `inconclusive` | Insufficient signal | Nothing usable to judge by: when a profile dimension ran, none of them produced a usable result (Pass, Warning or Fail) — the relay is unreachable or the model is unprofiled; otherwise no dimension other than connectivity produced one |
| `high` | Likely substituted | A CRITICAL finding, a HIGH/CRITICAL finding in a core dimension, or HIGH findings from two or more different detectors |
| `medium` | Deviations found | HIGH findings outside the core dimensions from a single detector, or a MEDIUM finding in a core dimension |
| `low` | Mostly consistent | Any other MEDIUM finding |
| `clean` | Consistent | None of the above |

The verdict records the dimensions whose findings set the risk
(`verdict.drivers`) and the dimensions that produced a usable result
(`verdict.checked`). The headline follows them: it speaks of the claimed model
only when model identity is among the drivers, and otherwise names the
drivers ("Strong evidence the relay does not deliver what it advertises:
Context window."). A clean or low verdict without a usable model-identity
result says that model identity was not verified.

### Verdict confidence

- **low** — a profile dimension ran and the claimed model is not in the
  knowledge base or matched a profile only fuzzily (`match_confidence`
  `fuzzy`; the summary says so), or too few dimensions produced a usable
  result;
- **medium** — at least two core dimensions produced a usable result (or, in
  a run without core dimensions, at least two dimensions did);
- **high** — a baseline was used, every core dimension that ran produced a
  usable result, *and* at least two core dimensions have a detector that
  actually compared the target with a usable baseline answer
  (`baseline_compared` in the report) and a usable result. Configuring a
  baseline is not enough: a baseline that errored, or that no core detector
  asked, leaves the confidence at medium. A judge verdict alone never lifts
  the confidence; a judge verdict the baseline corroborated counts as the
  model-identity comparison.

Core detectors compare with the baseline when it answers: `model_identity`
(a fingerprint or the knowledge-cutoff probe answered by both sides),
`quality_judge` (the baseline answered every probe and was shown to the
judge), `billing` (prompt tokens counted by a baseline of the same model on
the same protocol) and `capability` (the baseline answered a probe the target
rejected). `context_window` never asks the baseline. Outside the core,
`integrity`, `protocol_request` and `performance` also record
`baseline_compared`, but it does not count for the confidence.

## Suites, detectors and modes

| Detector | Id | Dimension | From suite |
|---|---|---|---|
| Connectivity & basic completion | `connectivity` | Connectivity | `smoke` |
| Wire-protocol conformance | `protocol` | Protocol compliance | `standard` |
| Request attribute support | `protocol_request` | Protocol compliance | `standard` |
| Response attribute availability | `protocol_response` | Protocol compliance | `standard` |
| Real context window & truncation | `context_window` | Context window | `deep` |
| Model identity & downgrade fingerprinting | `model_identity` | Model identity | `standard` |
| LLM-judged quality / downgrade assessment | `quality_judge` | Model identity | `deep` (only with `--judge`) |
| Reasoning effort support | `reasoning_support` | Model identity | `standard` |
| Reasoning channel | `reasoning_channel` | Model identity | `deep` |
| Capability-claim verification | `capability` | Capability claims | `standard` |
| Multimodal (vision) capability verification | `vision` | Capability claims | `deep` |
| Reasoning effort | `reasoning_effort` | Capability claims | `deep` |
| Streaming authenticity | `streaming` | Streaming authenticity | `standard` |
| Token/usage billing audit | `billing` | Billing & usage | `standard` |
| Concurrent reliability & latency | `reliability` | Concurrency reliability | `standard` |
| Transport & secret-handling signals | `security` | Transport security | `smoke` |
| Determinism & cache-correctness | `determinism` | Response integrity | `deep` |
| Injected system-prompt detection | `injected_prompt` | Response integrity | `deep` |
| Response integrity / tampering | `integrity` | Response integrity | `deep` |
| Prompt prefix-cache (timing) | `prompt_cache` | Response integrity | `deep` |
| Performance probe | `performance` | Performance | `deep` (on `standard` only in compare mode, 5 requests) |

- **smoke** runs connectivity and security; **standard** adds the protocol,
  identity, capability, streaming, billing and reliability detectors; **deep**
  adds the long-context, determinism, vision, injected-prompt, integrity,
  prompt-cache and performance probes (and the judge with `--judge`); **full**
  runs the same detectors as deep and measures performance both streaming and
  non-streaming; **custom** runs every detector of the selected dimensions at
  deep depth.
  Of the reasoning checks, **standard** runs `reasoning_support`, **deep**
  adds `reasoning_channel` and `reasoning_effort`, and **full** runs
  `reasoning_effort` over every supported effort level instead of two.
- **Pure code (default):** every detector except `quality_judge` decides by
  deterministic code — string and regex checks, arithmetic, timing statistics.
  No second model is needed.
- **Code + LLM hybrid (`--judge`):** `quality_judge` asks a separately
  configured, trusted judge model (never the target) whether the target's
  answers read like the claimed model. Without `--judge-base-url`, compare mode
  uses the baseline as the judge.
- **Compare mode** (`ekte compare`) gives the probes a trusted baseline:
  `model_identity` records the baseline's self-identification next to the
  target's and sends every fingerprint and the cutoff probe to the baseline
  too, `protocol_request` re-sends rejected parameters to the baseline,
  `integrity` escalates a substitution the baseline does not make to CRITICAL,
  `quality_judge` shows the judge both sides, `billing` compares prompt
  tokens, `capability` re-sends a rejected probe, and `performance` probes both
  endpoints alternately. Confidence can only reach high with a baseline, and
  only when at least two core dimensions were actually compared with it (see
  [Verdict confidence](#verdict-confidence)).
  The reasoning checks repeat their decisive probes on the baseline:
  `reasoning_support` the levels that came out unexpectedly,
  `reasoning_channel` its two samples, `reasoning_effort` the whole ladder,
  whose baseline reasoning rate also sets the ceiling of its billing check.
- **Knowledge base:** the claimed model's profile (`ekte/knowledge/data/*.yaml`
  plus your own entries in `kb.db`) supplies the declared context window, max
  output, tokenizer, capability flags, identity keywords and behavioral
  fingerprints the probes are judged against. Every report records the profile
  it used (`knowledge`). The claimed id matches a profile by exact id, alias
  or normalized name, else fuzzily: by the longest profile name it contains
  (`gpt-4o-2024-11-20-custom` → `gpt-4o`) unless the rest of the id names
  another tier or variant (`gpt-5-mini` is not `gpt-5`), or, for a truncated
  id, only when a single model's name starts with it. A generic or ambiguous
  id (`gpt-4`, `claude`, `gemini-2.5`) therefore gets no profile instead of a
  guessed, often cheaper tier. Provider-wide fingerprints apply to every model
  of the provider; one that only fits some models (a knowledge cutoff, a size
  tier) is listed on those models alone.
- **Prompt language:** every probe text lives in `ekte/prompts/en.json` and is
  English whatever the UI language; only fingerprints whose language *is* the
  measurement declare `prompt_lang` and `language_bound`. Each report lists the
  probe languages it used (`prompt_languages`).
- **Reasoning models:** a short probe that ends at its output limit with its
  answer missing, or cut off after reasoning took at least half the limit
  (`reasoning_tokens` reported), is repeated once with a 4,096-token
  limit, so a model that thinks before it answers is not read as failing.
  Probes whose limit or timing is the measurement (performance, prompt cache,
  reliability, injected prompt, maximum output, the `max_tokens` request
  attribute) are never
  repeated. Once an endpoint is known to reason (its profile says
  `reasoning: true`, or after its first such repeat), short probes are sent
  with the 4,096-token limit from the start instead of twice.
  The checks that treat a reasoning model differently (billing, determinism,
  maximum output, request attributes, streaming) all recognise one the same
  way: the profile says so, the client has learned it from such a repeat, or a
  response reports reasoning tokens.
  The reasoning checks verify the reasoning itself — which effort levels the
  endpoint accepts (`reasoning_support`), whether the model reasons at all and
  in which channel (`reasoning_channel`), and whether more effort means more
  reasoning (`reasoning_effort`) — and run only when the profile has a
  `reasoning_control` block (accepted effort levels, default level, visible
  reasoning, wire parameter); without it they send nothing and report "no
  reference".
- **Request parameters:** reasoning models refuse some parameters: on Chat
  Completions `max_tokens` (they take `max_completion_tokens`), and on every
  protocol sampling parameters such as `temperature`. The client leaves out the
  parameters the profile lists under `unsupported_params` and sends the output
  limit as `max_completion_tokens` when `max_tokens` is listed. An endpoint
  without a profile that names such a parameter in a 4xx gets the request once
  more, adapted, and every later request goes out adapted from the start; the
  rejected attempt is not counted as a relay error. The `protocol_request`
  probes are sent exactly as built, since the raw rejection is what they judge.

---

## `connectivity` — Connectivity

**Catches.** No trick directly: it is the gate every other detector depends on.
It separates a dead or misconfigured key from a relay worth auditing.

**How it works.** `GET /v1/models` (records whether the claimed model is
listed) and one chat completion at `temperature=0` asking the model to echo an
exact canary marker; records latency and the echoed `model` field.

**Scoring scale** (`ekte/detectors/connectivity.py`):

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `connectivity.models` | The model list (/v1/models) responded. | Pass | 100 pts |
|  | The model list (/v1/models) did not respond; some relays disable it. | Warning · Low | 60 pts |
| `connectivity.chat` | A chat completion returned content and echoed the canary. | Pass | 100 pts |
|  | A chat completion returned content but did not echo the canary. | Pass | 85 pts |
|  | The chat completion failed or returned no content. | Fail · High | 0 pts |

The detector status is the worst of its checks, so a disabled `/v1/models`
makes it a Warning even when chat works.

**Caveats.** A missing `/v1/models` is benign; many relays disable it. A
transient network error or 5xx can fail the chat check: re-run. Connectivity
proves nothing about *which* model answered. Its findings never raise the risk
verdict.

---

## `protocol` — Protocol compliance

**Catches.** Relays whose middleware breaks the wire contract (dropped turns,
ignored stop sequences, malformed errors, missing or zeroed response fields,
stripped request parameters). It partly covers `capability.json-tool-fakery`.

### `protocol` — Wire-protocol conformance

**How it works.** Three probes: a multi-turn conversation that must recall a
color from an earlier turn; a `stop` sequence that must truncate the output; and
a deliberately invalid request (empty `messages`) that must be rejected with a
4xx, ideally with an OpenAI-style error body. The Responses API has no `stop`
parameter, so against a Responses API target the stop probe is not sent and the
check is noted as not applicable (not counted) instead of blaming the relay.

When the answer is empty, `finish_reason` is `stop` and the response carried reasoning, the runtime applied the stop sequence to the reasoning: the model quoted the stop word while planning and the response ended there. That is reported as its own outcome (warning, low) with the last 160 characters of the reasoning as evidence (home-directory user names removed), not as an inconclusive check. The probe is not repeated: any prompt that makes the model print the stop word also makes a reasoning model think it.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `protocol.multi_turn` | The color from an earlier turn was recalled. | Pass | 100 pts |
|  | The color from an earlier turn was not recalled. | Warning · Medium | 55 pts |
|  | No usable response to judge by. | Inconclusive · Low | Not counted |
| `protocol.stop` | Output stopped at the stop sequence. | Pass | 100 pts |
|  | Stop handling could not be confirmed from the text. | Warning · Low | 70 pts |
|  | Text after the stop sequence was returned. | Warning · Low | 60 pts |
|  | The stop sequence ended the reasoning, so no answer was returned. | Warning · Low | 70 pts |
|  | No usable response to judge by. | Inconclusive · Low | Not counted |
|  | The Responses API has no stop parameter; not checked, not counted. | Info | Not counted |
| `protocol.error_schema` | Rejected with a 4xx and an OpenAI-style error body. | Pass | 100 pts |
|  | Rejected with a 4xx, but the body is not OpenAI-style. | Warning · Low | 80 pts |
|  | No HTTP response; client-error handling could not be confirmed. | Warning · Low | 55 pts |
|  | Another HTTP status; client-error handling could not be confirmed. | Warning · Low | 55 pts |
|  | The invalid request caused a server error (5xx). | Fail · Medium | 35 pts |
|  | The invalid request was accepted (2xx). | Fail · Medium | 30 pts |

### `protocol_response` — Response attribute availability

**How it works.** One normal non-streaming call; every attribute of the target's
wire protocol (OpenAI Chat Completions, Anthropic Messages or OpenAI Responses;
catalog in `ekte/detectors/wire_attrs.py`) is judged on the raw body. Core
attributes are e.g. `model`, `choices[0].message.role/content`,
`finish_reason`, `usage.prompt_tokens`, `usage.completion_tokens` and
`usage.total_tokens` (which must equal the sum of the two); minor ones are
`id`, `object`, `created`/`created_at`, `choices[0].index` and `type`. A zero
where a count must be positive (`completion_tokens: 0` for a non-empty answer)
scores as zero, not as valid.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `protocol_response.core` (Core response attributes) | Present with a valid value. | Pass | 100 pts |
|  | Present but zero or empty (e.g. completion_tokens: 0). | Fail · Medium | 20 pts |
|  | Present with a wrong type or value (e.g. total ≠ sum of parts). | Warning · Medium | 40 pts |
|  | Missing from the response. | Fail · Medium | 0 pts |
| `protocol_response.minor` (Minor response attributes) | Present with a valid value. | Pass | 100 pts |
|  | Present but zero or empty. | Warning · Low | 50 pts |
|  | Present with a wrong type or value. | Warning · Low | 70 pts |
|  | Missing from the response. | Warning · Low | 60 pts |
| `protocol_response.call` (Response-attribute probe) | The probe call returned no response body to judge by. | Inconclusive · Low | Not counted |

### `protocol_request` — Request attribute support

**How it works.** Every request parameter of the wire protocol is sent (about
five calls). Parameters with an observable effect get their own call and must
show it: `system`/`instructions` followed, the output limit ending in
`finish_reason: length`, `n: 2` returning two choices, `logprobs` returned.
Accept-only parameters (`temperature`, `top_p`, `seed`, penalties, `user`,
`top_k`, `metadata`) share one call and are retried one by one only when it is
rejected. A 4xx counts as a model limit (not counted) rather than a rejection
when the knowledge base lists the parameter under `unsupported_params`, when a
sampling parameter is sent to a reasoning model, or when a baseline on the same
protocol rejects it too. Tools and JSON mode stay with `capability`, `stop` with
`protocol`, stream usage with `streaming`.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `protocol_request.param` (Request parameters) | Accepted, and its effect is visible in the response. | Pass | 100 pts |
|  | Accepted (its effect cannot be observed from one response). | Pass | 100 pts |
|  | Accepted, but its effect is missing from the response. | Warning · Low | 50 pts |
|  | Rejected with a 4xx (possibly a limit of the model itself). | Warning · Low | 40 pts |
|  | Rejected with a 4xx, while the baseline accepts it. | Fail · Medium | 15 pts |
|  | Rejected, but the model itself does not support it; not counted. | Info | Not counted |
|  | Server error or no response; not counted. | Inconclusive · Low | Not counted |

**Caveats.** Gateways may add provider-specific extra fields; only missing or
invalid required fields are flagged. Anthropic↔OpenAI dialect translation
legitimately reshapes some structures. Confirm a suspected defect by repeating
it and, where possible, in compare mode.

---

## `context_window` — Context window

**Catches.** `context.window-truncation` (a relay advertises 128K/200K/1M but
silently trims the prompt) and `context.lost-in-middle-rag` (a cheap
RAG/summarization shim forwards only parts of the prompt).

**How it works.** Needle-in-a-haystack recall at `temperature=0`: a unique
marker is embedded in non-repetitive filler, and the model must return it.

- **Probed window.** The probe runs up to `upper` = the declared window, capped
  by `--max-context-tokens` (default 200K). Every verdict is judged against
  the top rung (90% of `upper`, below), never against the part of a larger
  declared window above the cap.
- **Sizes are real tokens.** ekte's built-in token estimate under-counts this
  filler against real tokenizers, so each prompt is built at size ÷ the
  tokenizer family's factor by the estimate (needle and question included): a
  size-N rung stays within N real tokens. The factors were measured offline
  with the published tokenizers (issue #261):
  `o200k_base` / `o200k_harmony` 1.12, `moonshot-bpe` 1.14, `deepseek-bpe` 1.15,
  `cl100k_base` / `llama-3.3` 1.16, `glm` 1.22, `nemotron-3` 1.38, `gemma` 1.39,
  `cohere` 1.40, `qwen` 1.41.
  Families whose tokenizer is not published (`claude-bpe-*`, `gemini`, `grok`)
  use 1.2. The factor a run used is `real_per_heuristic` in the evidence.
  Sizes in the
  evidence (`size`, `effective_window`, `top_rung`) are these real-token
  budgets; the ladder rows also carry the estimate a prompt was built at
  (`heuristic_tokens`) and the prompt tokens the endpoint reported for it
  (`prompt_tokens`).

1. A ladder of at most seven sizes, halving down from a **top rung at 90% of
   `upper`** (so no rung reaches the full window, leaving room for the answer
   and the chat template) to a 1K floor (`context_probe_floor_tokens`); a small
   window lowers the floor to a quarter of the top rung (a 2K window probes
   ~460, ~920 and ~1.8K). Each size is probed with the needle at the **start**
   edge (depth 0.0) first: a truncation that keeps the question at the end of
   the prompt can only drop its start (a local server cutting the prompt to its
   context length keeps the end), so a recall there passes the size in one
   call. A miss is confirmed at the end edge (depth 0.95); if the end is
   recalled, the start is probed once more with a fresh needle, and a second
   miss fails the size as **front truncation** (named in the verdict's
   evidence). At most three calls per size; the ladder stops at the first
   confirmed failure.
2. Two binary-search steps between the last recalled and the first failing size.
3. Lost-in-the-middle: at min(32K, measured window) the needle is placed at
   depths 0.1, 0.5 and 0.9. If start and end are recalled but the middle is
   not, the middle is probed once more with a fresh needle; only a second miss
   is a finding.
4. A 4xx whose message names the context length is a size rejection; a
   rejection of `max_tokens` (reasoning models) is retried with
   `max_completion_tokens` and never read as a ceiling.
5. A probe that times out, or is answered with an error (another rejected
   parameter, an HTTP error, a 5xx, an empty or malformed response), ends the
   ladder without counting as a failure: the window above the last recalled
   size is reported as unverified (inconclusive, not scored), never as
   truncation or `no_recall`. Only an answer without the needle is a miss.

The measured window (largest recalled size) is compared with the top rung:
recall at the top rung is consistent (or, when the declared window exceeds the
cap, **verified to the cap**: the window above it was not exercised); below it,
the verdict deducts the share of the top rung that did not recall
(`top_rung_share`) — a WARN from half of the top rung up, a FAIL below half.
The verdict and the deduction use the same reference, so a WARN never deducts
more than 50 points. When only the top rung failed and the endpoint reported
more than 5% more prompt tokens for the largest recalled size than its budget,
the probe **overshot** (the endpoint's tokenizer counts the filler denser than
the factor allows): the window above it is reported as not exercised (Info),
never as short or as a rejection below the claim. Without a declared window the
measurement is reported but not scored.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `context_window.window` (Effective context window) | Recall held at the top rung (90% of the probed window): no deduction. | Pass | No deduction |
|  | Recall verified up to the probe cap; the declared window above it was not exercised. | Pass | No deduction |
|  | Only the top rung failed and the endpoint counted the largest recalled prompt more than 5% above its budget: the probe overshot, the window above it was not exercised. | Info | No deduction |
|  | Recall held at half of the top rung or above, but not at the top rung; deducts the share of the top rung that did not recall. | Warning · Medium | up to −50 pts |
|  | Recall failed below half of the top rung; deducts the share of the top rung that did not recall. | Fail · High | up to −100 pts |
|  | Not even the smallest probe size recalled the needle. | Fail · High | −100 pts |
| `context_window.lost_in_middle` | The start and end were recalled but the middle was not, twice. | Warning · Medium | −15 pts |
| `context_window.rejected_below_claim` | A prompt well below the declared window was rejected as too long. | Fail · High | No deduction |
| `context_window.measured` | No declared window to compare against: measured only, not scored. | Info | No deduction |
| `context_window.no_ladder` | No probe size fit between the floor and the cap. | Inconclusive · Low | No deduction |
| `context_window.timed_out` | A probe timed out before the declared window was reached: a slow endpoint, not evidence of truncation. | Inconclusive · Low | No deduction |
| `context_window.probe_error` | A probe was answered with an error (a rejected parameter, an HTTP or server error) before the top rung: not evidence of truncation. | Inconclusive · Low | No deduction |

**Caveats.** Genuine long-context models also lose needles in the middle, so
only an **edge** failure is read as truncation. Recall near the ceiling is
probabilistic; re-run before concluding. The probe is bounded by
`--max-context-tokens`, so a larger window is not exercised in full (raise it
to probe further). The top rung sits at 90% of the window and the token budget
is conservative, so the last ~10-15% of a window is never probed. Compare
with a trusted baseline to separate model behavior from shim behavior.

---

## `model_identity` — Model identity

**Catches.** `downgrade.silent-substitution` (a premium name on a cheaper or
open backend), and signals of `downgrade.reasoning-collapse`,
`downgrade.quantized-distilled` and `downgrade.partial-probabilistic-routing`
when they change behavior.
`reasoning_channel` checks `downgrade.reasoning-collapse` directly, and
`reasoning_support` adds the effort levels a model accepts as identity evidence.

### `model_identity` — Model identity & downgrade fingerprinting

**How it works.** What runs depends on the claimed model's profile: the
self-identification and the echoed `model` field always, the knowledge-cutoff
probe when the profile's `knowledge_cutoff` names a month, and the profile's
pure-code fingerprints, the model's own first. Only the model's own
fingerprints can tell it from a cheaper model of the same vendor (`gpt-4o`
served by `gpt-4o-mini`); the brand checks and the provider-wide fingerprints
hold for every model of the vendor, and a same-vendor cutoff is often shared.

1. **Self-identification** at `temperature=0`, matched whole-word against the
   profile's identity keywords (the genuine brand) and a list of rival brands
   (the profile's `identity_forbidden` plus a built-in list). A rival brand
   only counts when the genuine brand is absent; "I am Claude, not GPT" is a
   benign contrast.
   The genuine brand is the profile's `identity_keywords` plus the profile's
   own names: the provider key, the leading name of the provider's display
   name, the leading word of the model id and family, and that vendor's other
   names in the built-in list (`z.ai` also covers `zhipu`). A model naming its
   own vendor is therefore never a rival brand, even when `identity_keywords`
   is empty. Derived names never override `identity_forbidden`, generic words
   ("ai", "platform", …) never count, and a platform's own brand does not count
   for another vendor's model it serves.
   Brand words that are also everyday words (`step`, `command`, `seed`,
   `spark`, `meta`, `yi`, `grok`) count only in this self-identification
   answer and only written as a name ("made by Meta", "Command R", "grok-2";
   at the start of a sentence or list item only with a version attached,
   "Step-2"); fingerprint answers never
   count them, so "let me think step by step" is not a rival brand. A vendor
   that owns such a word keeps it as its own.
2. **Behavioral fingerprints** from the knowledge base: up to six
   pure-code probes, each checked with `expect_contains`, `expect_contains_any`,
   `expect_not_contains` or `expect_regex`; output capped at 512 tokens. Terms under `expect_not_contains` match whole words (`meta` is not found in
   `metadata`; a version may follow, as in `Qwen2.5`). A
   probe that needs more output (such as a max-output check) is skipped,
   listed as Info, and another probe takes its slot. A
   diverging fingerprint deducts its weight share of 100 points (at most 25);
   one alone stays LOW, two or more add a MEDIUM aggregate. In compare mode
   each probe is also sent to the baseline: a divergence the baseline does not
   share is corroborated (MEDIUM); one the baseline shares is a knowledge-base
   problem, not relay evidence, and is recorded as Info without deduction
   (evidence `baseline_also_diverged`). A rival brand stays HIGH either way.
   What runs depends on the knowledge base: only a few packaged profiles have
   pure-code probes of their own; most have only their provider's, most often
   a second self-identification prompt, a dated fact or a tokenizer artifact
   that every model of the vendor answers alike, and about a third have none.
   Models of one vendor are therefore usually not told apart without a judge
   or a baseline (see `model_identity.model_specific` below).
3. **Knowledge cutoff** (`model_identity.cutoff`), when the profile's
   `knowledge_cutoff` is `YYYY-MM` or `YYYY-MM-DD`: the model is asked for its
   training cutoff as `CUTOFF=YYYY-MM`. Within 6 months of the profile's it is
   consistent; more than 12 months earlier, as an older model of the vendor
   would answer, it is a LOW warning that deducts like a fingerprint of weight
   1 and counts toward the aggregate; any other gap is recorded as Info; an
   answer without that format is inconclusive. A self-reported cutoff is soft
   evidence, so this check is never HIGH; in compare mode the baseline
   corroborates or clears it like a fingerprint.
   **Knowledge recency** (`model_identity.recency`) runs with it, for the same
   profiles: the model is asked KNOWN or UNKNOWN for a month 6 months before
   the profile's cutoff and one 9 months after it, both computed at run time
   (the run nonce moves each up to 2 months further away, so the months vary
   between runs). KNOWN before and not KNOWN after is consistent; UNKNOWN
   before, as an earlier-cutoff model would answer, is a LOW warning that
   deducts like a fingerprint of weight 1 (MEDIUM when the baseline answers
   KNOWN); KNOWN after is recorded as Info. The answers are the model's self-report about its training data, not a test of what it actually knows (a model may simply guess its own cutoff), so the findings say so, their evidence carries `method: self_report` and the weight stays at 1; probes about dated, verifiable events are a planned follow-up. It repeats the cutoff check's
   evidence, so it does not count toward the aggregate. The offsets are
   first-estimate defaults, not yet calibrated against genuine models
   ([#290](https://github.com/mn567250/ekte/issues/290)). Without a cutoff
   month in the profile neither check runs and nothing is sent.
4. **Echoed `model` field** of a plain call, compared with the claimed model
   and with the id sent (a deployment alias may differ from the claim). Both
   ids are normalized first: lower case, no `provider/` or `vendor.` prefix
   (`openai/`, `models/`, `anthropic.`), no `:tag`, Bedrock `-v2:0` or
   snapshot-date suffix. Then the knowledge base decides: an id that resolves
   to the claimed model's profile is consistent (exact, alias or snapshot),
   one that resolves to another profile diverges, and the evidence names both
   profiles. An id the knowledge base cannot place is flagged when it carries
   a smaller-tier word the request lacks (`mini`, `flash`, `lite`, `8b`, …,
   whole words only, so `mini` is not found in `gemini`), names a different
   family, or carries a different version number (`gpt-4o` → `gpt-3.5-turbo`);
   a different id that none of these explains is recorded as unknown, with no
   deduction.

Without a knowledge-base profile the detector is inconclusive.
It is also inconclusive and unscored (`model_identity.no_evidence`) when
neither the self-identification nor any fingerprint returned a usable
answer and the echoed `model` field does not diverge: a relay that rejects
or empties every request gives no identity evidence, and an echo of the
requested name proves nothing on its own. Partial evidence scores normally.

When none of the model's own fingerprints answered and neither a baseline
nor a judge was used, an Info finding (`model_identity.model_specific`, evidence
`model_specific_checks: 0`) says that the answers fit the vendor but the
specific model was not verified. Every result records `model_specific_checks`.
The verdict summary and the model identity dimension's reason say so as well.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `model_identity.self_id` | The self-description named the genuine brand. | Pass | No deduction |
|  | The self-description named a rival brand and not the genuine one. | Fail · High | cap 20 |
|  | The self-description named the genuine brand and a rival (usually a benign contrast). | Warning · Low | No deduction |
|  | The self-description named neither the genuine brand nor a rival. | Warning · Low | No deduction |
|  | No usable response to judge by. | Inconclusive | No deduction |
| `model_identity.fp` (Behavioral fingerprints) | The answer matched the claimed model's native behavior. | Pass | No deduction |
|  | The answer diverged from native behavior: deducts the probe's weight share of 100 points. | Warning · Low | up to −25 pts |
|  | The answer diverged from native behavior while the baseline's matched it: deducts the probe's weight share of 100 points. | Warning · Medium | up to −25 pts |
|  | The answer diverged, but so did the baseline's: a knowledge-base problem, not relay evidence; no deduction. | Info | No deduction |
|  | The answer named a rival brand and not the genuine one: deducts the probe's weight share. | Fail · High | up to −25 pts · cap 20 |
|  | No usable response to judge by. | Inconclusive | No deduction |
|  | The probe needs more output than the 512-token identity cap; not run. | Info | No deduction |
| `model_identity.cutoff` | The reported knowledge cutoff is within 6 months of the claimed model's. | Pass | No deduction |
|  | The reported knowledge cutoff is more than 12 months earlier than the claimed model's: deducts its weight share of 100 points like a fingerprint. | Warning · Low | up to −25 pts |
|  | The reported knowledge cutoff is more than 12 months earlier while the baseline's is consistent: deducts its weight share of 100 points. | Warning · Medium | up to −25 pts |
|  | The reported knowledge cutoff is more than 12 months earlier, but so is the baseline's: a knowledge-base problem, not relay evidence; no deduction. | Info | No deduction |
|  | The reported knowledge cutoff is off by more than 6 months, but not more than 12 months earlier: recorded, not judged. | Info | No deduction |
|  | No answer in the CUTOFF=YYYY-MM format to judge by. | Inconclusive | No deduction |
| `model_identity.recency` | Self-report: the model says its training data covers events 6 months before the claimed cutoff and not those 9 months after it. | Pass | No deduction |
|  | Self-report: the model says its training data does not cover events 6 months before the claimed cutoff, as an earlier-cutoff model would answer: deducts its weight share of 100 points. | Warning · Low | up to −25 pts |
|  | Self-report: the model says its training data does not cover events 6 months before the claimed cutoff while the baseline says it does: deducts its weight share of 100 points. | Warning · Medium | up to −25 pts |
|  | Self-report: the model says its training data does not cover events 6 months before the claimed cutoff, but the baseline says so too: a knowledge-base problem, not relay evidence; no deduction. | Info | No deduction |
|  | Self-report: the model says its training data covers events 9 months after the claimed cutoff: recorded, not judged. | Info | No deduction |
|  | No KNOWN or UNKNOWN self-report to judge by. | Inconclusive | No deduction |
| `model_identity.fp_aggregate` | Two or more behavioral fingerprints diverged. | Warning · Medium | No deduction |
| `model_identity.model_field` | The echoed model field matched the requested model. | Pass | No deduction |
|  | The echoed model field names a different or smaller model. | Warning · Medium | No deduction |
|  | The echoed model field names a different id that ekte cannot place: recorded, not judged. | Info | No deduction |
|  | The response had no usable model field. | Inconclusive | No deduction |
| `model_identity.model_specific` | No check could tell the claimed model from other models of its vendor and no baseline or judge was used: the vendor is consistent, the specific model was not verified. | Info | No deduction |
| `model_identity.no_evidence` | No self-identification or fingerprint answer was usable and the model field did not diverge: not scored. | Inconclusive | No deduction |

### `quality_judge` — LLM-judged quality / downgrade assessment

**How it works.** Only with `--judge` (deep and up). A short battery of
tier-discriminating prompts (multi-step reasoning, a precise coding task,
nuanced instruction-following) goes to the target and, in compare mode, to the
baseline; a separate trusted judge sees only the answers and returns a verdict
and a confidence. The judge is told the claimed model (`claimed_model` when set, else the
requested id). A judge verdict is HIGH only when the judge stated **high**
confidence and a usable baseline corroborated the difference — one that
returned a non-empty answer for every probe the target answered. A low,
medium, missing or unrecognized confidence stays MEDIUM, and so does a
baseline that errored or left probes unanswered.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `quality_judge.verdict` (LLM judge verdict) | The judge found the answers consistent with the claimed model. | Pass | 100 pts |
|  | The judge found the answers unlike the claimed model (low, medium or no stated confidence). | Warning · Medium | 50 pts |
|  | The judge is confident the answers are unlike the claimed model (no usable baseline). | Warning · Medium | 25 pts |
|  | The judge is confident, and a trusted baseline corroborated the difference. | Fail · High | 25 pts |
|  | The judge could not commit to a verdict. | Inconclusive · Low | Not counted |
|  | No target answers to judge. | Inconclusive · Low | Not counted |

**Caveats.** Official APIs update snapshots silently, so divergence can be
benign drift; ekte reports "divergent", never "proven substitution". Models
hallucinate their own names, so self-identification alone never decides. A relay
could memorize a fixed probe battery. A high-confidence verdict requires compare
mode against the exact claimed snapshot.

**Not implemented.** Embedding-distance fingerprinting (LLMmap-style),
distributional two-sample tests, and high-volume sampling for probabilistic
routing are research directions, not current checks.

### `reasoning_support` — Reasoning effort support

**How it works.** Standard and up, and only when the profile claims a reasoning
model with a `reasoning_control` block in the knowledge base; otherwise nothing
is sent and nothing is scored. Which effort levels a model accepts differs
between models of the same vendor, so this is model-level identity evidence.
An invalid control value and every known level (`none` to `max`, plus any
other level of the profile) are sent once on the protocol's effort path, with
no parameter adaptation and room for 1024 output tokens. The prompt is a short
request in one of several wordings chosen by the run nonce, so no fixed text
marks the probe; every call of a run sends the same text. The control is
validated only when it is refused with a 4xx while at least one level the
knowledge base lists was accepted with the same body: then the refusal is about
the effort value, not the request. A 408, 425 or 429 is a temporary answer, not
a refusal, and counts as no response for the control and for every level.
Behind a validated control, a level the knowledge base lists must be accepted
and one it does not list must be refused. Without a validated control,
acceptance proves nothing, so no accepted level is counted and the score comes
from the control alone. When the knowledge base says the vendor does not
validate the value (`validates: false`), or the baseline accepts it too, an
accepted control is informational. A refused level that is accepted is sent a
second time and is HIGH only when both calls are accepted, the control was
validated and the probe ran on the vendor's native protocol (Anthropic
Messages for Claude models, Chat Completions for vendors whose own API speaks
it, plus the Responses API for OpenAI; see the knowledge-base guide), or the
baseline on the same protocol refuses the level. On another protocol a
translation layer can validate against its own vocabulary and map a real but
unsupported level to one the model takes, so the outcome is capped at medium.
In compare mode, the levels that are rejected or accepted off the native
protocol go to the baseline too, which tells a relay that drops a level from a
limit of the model; an accepted control goes to the baseline as well.

Without a baseline, a level the knowledge base lists that is refused with a 4xx by a host on this machine or a private network (the test `security.tls` uses) is a limit of the serving runtime, for example a local server that validates the effort against its own list: it is informational and does not raise the risk or cap the score. The values the error lists, when it lists them, are kept as evidence. A remote endpoint's list of values is no such evidence, since a vendor API serving another model lists that model's values the same way, so there the level stays rejected.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `reasoning_support.control` | The invalid effort value was rejected with a 4xx while a level the knowledge base lists was accepted: the parameter reaches a validating endpoint; not counted. | Info | Not counted |
|  | The invalid effort value was accepted: the relay strips the parameter or does not validate it. | Warning · Low | 60 pts |
|  | The invalid effort value was accepted, as the knowledge base says the vendor does not validate it; not counted. | Info | Not counted |
|  | The invalid effort value was accepted, and the baseline accepts it too; not counted. | Info | Not counted |
|  | The invalid effort value was rejected with a 4xx, but no level the knowledge base lists was accepted, so the rejection may concern the request, not the value; not counted. | Inconclusive · Low | Not counted |
|  | Server error or no response; not counted. | Inconclusive · Low | Not counted |
| `reasoning_support.level` (Reasoning effort levels) | A level the knowledge base lists was accepted, while the invalid value was rejected. | Pass | 100 pts |
|  | A level the knowledge base lists was accepted, but the invalid value was not shown to be rejected, so acceptance proves nothing; not counted. | Info | Not counted |
|  | A level the knowledge base does not list was refused with a 4xx. | Pass | 100 pts |
|  | A level the knowledge base does not list was refused, but so was every level it lists, so the refusal may concern the request; not counted. | Inconclusive · Low | Not counted |
|  | A level the knowledge base lists was rejected with a 4xx, with no baseline to compare. | Warning · Medium | 30 pts |
|  | A level the knowledge base lists was rejected with a 4xx by a local or private-network host: a limit of the serving runtime; not counted. | Info | Not counted |
|  | A level the knowledge base lists was rejected with a 4xx, while the baseline accepts it. | Fail · Medium | 15 pts |
|  | A level the knowledge base lists was rejected by the baseline too: a limit of the model; not counted. | Info | Not counted |
|  | A level the claimed model refuses was accepted on two calls, while the invalid value was rejected, on the vendor's native protocol or with the baseline refusing it: another model is served. | Fail · High | 0 pts |
|  | A level the claimed model refuses was accepted on two calls, while the invalid value was rejected, but not on the vendor's native protocol: a translation layer may map the level to one the model takes. | Warning · Medium | 30 pts |
|  | A level the knowledge base does not list was accepted, but the invalid value was not shown to be rejected, so this proves nothing; not counted. | Inconclusive · Low | Not counted |
|  | A level the claimed model refuses was accepted once, but not on the repeat; not counted. | Inconclusive · Low | Not counted |
|  | Server error or no response; not counted. | Inconclusive · Low | Not counted |
| `reasoning_support.applicable` | The profile does not claim a reasoning model, so no effort level was sent. | Info | Not counted |
|  | The knowledge base has no reasoning control reference for this model, so no effort level was sent. | Info | Not counted |

**Caveats.** The verdict is only as good as the knowledge base's effort list;
a vendor that adds a level to a model makes it look accepted-unsupported until
the profile is updated. A relay that strips the parameter makes every level
unverifiable rather than suspicious, and scores only the control. A vendor
whose native API is not one of ekte's protocols (e.g. Gemini) never gets HIGH
without a baseline.

### `reasoning_channel` — Reasoning channel

**How it works.** Deep and full, and only when the profile claims a reasoning
model with a `reasoning_control` block in the knowledge base; otherwise nothing
is sent and nothing is scored. A small puzzle (the smallest number with three
given remainders; its numbers, its wording and its answer keyword change with
every run, so no fixed phrase marks the probe) is sent twice at `high` effort,
or the highest supported level below it, without streaming and with room for
8192 output tokens. A sample shows reasoning when usage itemizes reasoning
tokens, when reasoning text or blocks come back, or when the reported output
tokens are at least 1.5 times the visible answer and at least 20 more. Reasoning
tokens the usage claims (256 or more) must fit the time the request took: at
most 3 times the baseline's own rate in compare mode, else 3 times the profile's
decode rate, else 10,000 tokens per second, well above the fastest known hosts.
A sample that claims them faster is not credited and makes presence a medium
warning, since a relay can write any number into the usage but not save the
time. Presence: both samples answered and neither shows reasoning is HIGH, a
non-reasoning substitute (`downgrade.reasoning-collapse`); a failed sample
leaves it not assessed. Shape, judged only when reasoning is present: raw
reasoning text in both samples from a model whose knowledge-base entry says
`visible: none` is HIGH. Text is raw when its length (4 characters per token) is
at least a quarter of the reasoning tokens the usage claims, or when it arrives
on a raw-only channel of the vendor's native protocol (Responses
`reasoning_text`). Summary-sized text, or text in one sample only, may come from
a relay that adds summaries and is informational. No text where the entry says
`raw` or `summary` is a low warning. Raw against summary text is not scored
otherwise; the evidence records reasoning characters against reasoning tokens,
the claimed tokens per second and whether the puzzle was solved. The answer is
not scored: a strong non-reasoning model solves a small remainder puzzle too,
and a genuine reasoning model may slip, so correctness separates the two in
neither direction. In compare mode the baseline gets the same two samples: a
baseline without reasoning makes presence not assessed, and a baseline returning
text in the same channel turns unexpected text into a match.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `reasoning_channel.presence` | The claimed reasoning model shows a reasoning signal at high effort. | Pass | 100 pts |
|  | No reasoning signal in either sample at high effort: a non-reasoning model is served. | Fail · High | 0 pts |
|  | Reasoning tokens were reported, but the answer came back too fast to have produced them: the reported reasoning is not credited. | Warning · Medium | 30 pts |
|  | A sample failed, or the baseline shows no reasoning either; not counted. | Inconclusive · Low | Not counted |
| `reasoning_channel.shape` | Reasoning text is returned or withheld as the claimed model's native API does. | Pass | 100 pts |
|  | Raw reasoning text was returned in both samples where the claimed model's native API returns none: another model is served. | Fail · High | 0 pts |
|  | Reasoning text was returned where the claimed model's native API returns none, but only summary-sized or in one sample: a relay may add summaries; not counted. | Info | Not counted |
|  | Reasoning text was expected but missing: a relay or protocol translation may drop it. | Warning · Low | 70 pts |
|  | No reasoning was confirmed, so its shape was not judged; not counted. | Inconclusive · Low | Not counted |
| `reasoning_channel.applicable` | The profile does not claim a reasoning model, so no reasoning probe was sent. | Info | Not counted |
|  | The knowledge base has no reasoning control reference for this model, so no reasoning probe was sent. | Info | Not counted |

**Caveats.** The shape verdict relies on the knowledge base's `visible` field; a vendor
that starts returning reasoning text makes the claimed model look substituted
until the profile is updated (a baseline catches this). Relays that translate
between protocols may drop reasoning fields, which is why missing text is only
a low warning. The timing check catches made-up reasoning tokens, not padding
backed by a matching delay, and a short made-up reasoning text alone still
counts as a reasoning signal.

---

## `capability` — Capability claims

**Catches.** `capability.json-tool-fakery`: tool calling, JSON mode, strict
schemas, output length, vision or reasoning effort claimed but not delivered — or *over*-delivered,
hinting at a substitute.

### `capability` — Capability-claim verification

**How it works.** Four probes at `temperature=0`, each judged against the
profile's capability flags:

- **Tools:** one tool offered with `tool_choice: "auto"` and an explicit request
  to use it; a tool call must come back. Arguments delivered as an object rather
  than the JSON string OpenAI returns are flagged as a non-OpenAI engine.
- **JSON mode:** `response_format: json_object` must return a parseable object
  carrying the requested value.
- **Repeat:** a claimed tool call or JSON object that does not come back is
  asked for once more before it counts as not delivered: the tool request with
  `tool_choice: "required"` (Anthropic: `{"type": "any"}`), the JSON-mode
  request unchanged. A tool call on the repeat is delivered (evidence
  `needed_required: true`); a 4xx on the forced request alone (some models
  refuse forced tool use) falls back to the first answer.
- **Strict schema:** a strict `json_schema`; conformance is verified when the
  model claims it and noted (informational) when it does not. Skipped without a
  profile.
- **Max output:** a long generation capped at min(declared max output,
  `--max-output-probe-tokens`) tokens, 2048 by default. An answer cut off with
  `finish_reason: length` reaches the cap only when at least 80 % of the
  requested tokens came back: the reported completion tokens, else an estimate
  from the text, with a reasoning model's reasoning tokens counted as delivered.
  Cut off below that, the relay clamps the output, which fails. A plausible
  length passes, stopping below a quarter of it is flagged. A stop the model chose itself (`finish_reason: stop` with a complete closing remark after the count, e.g. "I can continue in another message.") is noted but not counted: the evidence records `ending`, `last_count` and `closing_text`. A bare count, one that breaks off mid-number or mid-sentence, or any other finish reason is still flagged. When the reported
  completion tokens and the text estimate of a non-reasoning model are more
  than 3x apart, the evidence notes it (billing judges the count).

An observation without a claim to verify — no tool call or JSON object when the
feature is not claimed, or any strict-schema result when the profile says the
model lacks strict schemas — is noted but not counted, so a model is never
marked down for what nobody claimed.

A probe the relay answers with a 4xx (other than 401, 403, 408 and 429)
although the profile claims the feature is a refused capability: it scores like
an undelivered one, and its summary quotes the status code and error message. It
counts only if the relay answers the same request without the feature parameter
(one extra request, sent only while no other probe has come back) and a
configured baseline on the same protocol does not reject the probe too;
otherwise it is no usable response, or a limit of the model. A 4xx for a
feature nobody claims is noted but not counted.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `capability.tools` | A tool call came back for an explicit tool-use request. | Pass | 100 pts |
|  | Tool calling is claimed but no tool call came back. | Fail · Medium | 0 pts |
|  | No tool call came back, and tool calling is not claimed. | Info | Not counted |
|  | Tool calling is claimed but the relay rejected the probe with a 4xx. | Fail · Medium | 0 pts |
|  | Rejected with a 4xx, and the baseline rejects it too: a limit of the model. | Info | Not counted |
|  | Rejected with a 4xx; the capability is not claimed. | Info | Not counted |
|  | No usable response to judge by. | Inconclusive · Low | Not counted |
| `capability.tools.encoding` | Tool arguments arrived as an object, not the JSON string OpenAI returns. | Warning · Low | Not counted |
| `capability.json_mode` | JSON mode returned a parseable object with the requested value. | Pass | 100 pts |
|  | A JSON object came back with the wrong value; JSON mode is not claimed. | Info | Not counted |
|  | No parseable JSON object came back; JSON mode is not claimed. | Info | Not counted |
|  | JSON mode is claimed but no valid object with the value came back. | Fail · Medium | 0 pts |
|  | JSON mode is claimed but the relay rejected the probe with a 4xx. | Fail · Medium | 0 pts |
|  | Rejected with a 4xx, and the baseline rejects it too: a limit of the model. | Info | Not counted |
|  | Rejected with a 4xx; the capability is not claimed. | Info | Not counted |
|  | No usable response to judge by. | Inconclusive · Low | Not counted |
| `capability.json_schema` | The strict schema is claimed and the response conformed. | Pass | 100 pts |
|  | The strict schema was not enforced, consistent with the claim. | Info | Not counted |
|  | The response conformed although the claimed model lacks strict schemas. | Info | Not counted |
|  | The strict schema is claimed but the response did not conform. | Warning · Low | 40 pts |
|  | The strict schema is claimed but the relay rejected the probe with a 4xx. | Fail · Medium | 0 pts |
|  | Rejected with a 4xx, and the baseline rejects it too: a limit of the model. | Info | Not counted |
|  | Rejected with a 4xx; the capability is not claimed. | Info | Not counted |
|  | No usable response to judge by. | Inconclusive · Low | Not counted |
| `capability.max_output` | Output continued up to the requested token cap. | Pass | 100 pts |
|  | The output was cut off with finish_reason length well below the requested limit: the relay limits output tokens. | Fail · Medium | 0 pts |
|  | Output stopped before the cap at a plausible length. | Pass | 90 pts |
|  | Output stopped below a quarter of the requested length. | Warning · Low | 70 pts |
|  | Output stopped below a quarter of the request despite a large claimed maximum. | Warning · Low | 60 pts |
|  | The model ended the answer itself (finish_reason stop, a complete closing remark after the count) below a quarter of the request. | Info | Not counted |
|  | No usable response to judge by. | Inconclusive · Low | Not counted |

### `vision` — Multimodal (vision) capability verification

**How it works.** Deep and up, and only when the profile claims vision: a small
solid-orange PNG generated at run time is sent inline with a one-word color
question. A text-only substitute cannot name the color reliably.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `vision.color` | The model named the color of the test image. | Pass | 100 pts |
|  | Vision is claimed but the model did not name the image's color. | Warning · Medium | 0 pts |
|  | No usable response to judge by. | Inconclusive | Not counted |
| `vision.not_claimed` | Vision is not claimed, so no image was sent. | Info | Not counted |

**Caveats.** Genuine models occasionally skip a tool or emit invalid JSON; one
probe per capability is a signal, not a rate. Dialect translation legitimately
reshapes tool-call JSON. The max-output probe does not exercise the full declared
ceiling. One image is suggestive, not proof.

### `reasoning_effort` — Reasoning effort

**How it works.** Deep, full and custom (Capability claims), and only when the
profile claims a reasoning model with a `reasoning_control` block in the
knowledge base; otherwise nothing is sent and nothing is scored. The ladder is
the lowest supported effort level and `high` (or the highest supported level
below it) in deep and custom, and every supported level in full, in the
profile's order (a vendor-specific level where the vendor ranks it); a model
with a single level has no contrast and nothing is sent. Each level gets the
run's puzzle twice, without streaming and with room for 8192 output tokens,
interleaved (every level once with one puzzle, then every level again with a
second) and one request at a time, so that drift in relay load does not look
like an effect. Per sample the reasoning amount R is the reported reasoning
tokens, else the reported output tokens minus the local estimate of the visible
answer, else the reasoning characters divided by 4; the time T is the request's
total latency; both are taken as medians per level. Effect: `scales` when the
median R at the top level is at least 1.5 times the lowest level's and the
median T is longer; in full the Spearman rank correlation between level order
and median R must also be at least 0.6 (the levels in between are evidence, not
scored on their own). With fewer than three levels answered on a ladder of three
or more, the order is not ranked and the effect is not assessed; a two-level
ladder is judged as in deep. Effect and billing compare the highest and the
lowest level that answered (at least one 2xx sample), in compare mode the
levels that answered on both the target and the baseline, so both sides are
judged over the same pair; not the ladder's ends: a level the endpoint refuses,
such as a top-level alias a local runtime does not accept, stays in the
evidence (`failed_levels`, per side, with its status codes and error) and the findings name the
levels actually compared; with fewer than two answering levels nothing is
assessed. A median R below 128 tokens at the top level means the puzzle needed
no reasoning: not assessed, never flat. Reasoning that grows
without a longer median T is not assessed: with two samples per level, queueing
jitter decides the time, and whether the tokens are real is the billing check's
question. Without a scaling baseline, `flat` and `weak` need a median R of at
least 512 tokens at the top level, since an adaptive-thinking model may decide
the puzzle needs little thought at any effort (below it: not assessed); a top
level at least 1.2 times the lowest that misses the rule above (in full also 1.5
times out of level order) is `weak`, a warning, and less is `flat`. Billing: ΔR
and ΔT are the differences of the medians between the top and the lowest level;
`phantom` when every sample itemized its reasoning tokens, ΔR is at least 256
(the token floor of the per-request timing check of `reasoning_channel`), and
the time ΔR needs at the ceiling exceeds ΔT by more than the latency noise: the
widest latency range between one level's samples, at least 1 s. The ceiling is 3
× the high end of the profile's `performance.decode_tps`, else 10,000 tokens/s,
well above the fastest known hosts. These thresholds (128, 512, 1.2, 1.5, 0.6,
256, 1 s) are uncalibrated first estimates. In compare mode the baseline gets
the same ladder: a flat target against a scaling baseline is `ignored_by_relay`,
both flat is not assessed, and the ceiling becomes 3 × the baseline's own
implied rate. The evidence lists per level each sample's R, T and R source, the
medians, the ratio, ρ (full), ΔR, ΔT, the implied rate and the ceiling with its
source.

`reasoning_effort.none_disables` is opt-in per profile: it is judged only when
the profile's `reasoning_control` asserts `none_disables: true` (the vendor
documents that the level `none` switches reasoning off) and `none` is on the
ladder, from the sweep's own `none` samples, with no extra request. Per sample
the reasoning is the larger of the reported reasoning tokens and the visible
reasoning characters divided by 4 (a sample with neither is not measured); a
median of at most 64 tokens is `honoured`, more is `ignored`, a warning: the
endpoint ignores `none` and may bill reasoning the caller switched off. No
answered or measurable `none` sample, or a baseline that also reasons above 64
tokens at `none` (then the model, not the relay, ignores it), is not assessed.
A profile that leaves the field out (`null`) or sets it to `false` (Inkling,
whose documentation says `none` only steers toward no reasoning) gets no such
finding. The threshold (64) is an uncalibrated first estimate.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `reasoning_effort.effect` (Reasoning effort effect) | Higher effort makes the model reason more and take longer. | Pass | 100 pts |
|  | Higher effort does not add reasoning: the effort parameter is dropped or pinned. | Fail · Medium | 30 pts |
|  | Higher effort adds only a little reasoning, or adds it out of level order, with no baseline to compare: the parameter may be pinned, or the model judged the puzzle easy. | Warning · Low | 60 pts |
|  | Higher effort adds no reasoning on the relay while the baseline scales: the relay ignores the effort parameter. | Fail · Medium | 15 pts |
|  | Only one effort level, a failed sample, a puzzle that needed little reasoning, reasoning that grew without taking longer, or a baseline that does not scale either; not counted. | Inconclusive · Low | Not counted |
| `reasoning_effort.billing` | The reported reasoning tokens grow no faster than the time to produce them. | Pass | 100 pts |
|  | Reasoning tokens grow without the time to produce them: the reported usage is padded. | Fail · Medium | 30 pts |
|  | No reported reasoning tokens or no contrast between effort levels; not counted. | Inconclusive · Low | Not counted |
| `reasoning_effort.none_disables` | At effort none the model reasons little or not at all, as the knowledge base says it should. | Pass | 100 pts |
|  | At effort none the model still reasons, although the knowledge base says none switches reasoning off: the endpoint ignores none and may bill reasoning that was switched off. | Warning · Medium | 50 pts |
|  | No answered none sample with measurable reasoning, or the baseline reasons at none too; not counted. | Inconclusive · Low | Not counted |
| `reasoning_effort.applicable` | The profile does not claim a reasoning model, so no effort ladder was sent. | Info | Not counted |
|  | The knowledge base has no reasoning control reference for this model, so no effort ladder was sent. | Info | Not counted |

**Caveats.** Latency includes queueing and network time, so the billing check
only flags rates far beyond any plausible decode speed; a relay that pads tokens
and also delays its answers to match is not caught. Neighbouring effort levels
may legitimately reason alike, and a model may decide that the puzzle needs
little thought at any level, which is why no outcome is high. Estimated
reasoning (no itemized usage) feeds the effect check but is never billing
evidence.

---

## `streaming` — Streaming authenticity

**Catches.** `stream.fake-streaming`: the relay buffers the whole upstream
answer and replays it as one or a few chunks, losing the latency benefit.

**How it works.** One streamed request (`max_tokens` 256,
`stream_options.include_usage`) with chunk arrival times recorded, then the same
prompt once without streaming (same `max_tokens`, temperature 0). Four buffering
signals, all judged only once at least 220 characters came back:

- **few chunks**: two or fewer;
- **late first token**: TTFT above 90% of the stream's duration, or above 75%
  when the next signal fires too;
- **first token after the whole answer's time** (`streaming.ttft_vs_total`): the
  streamed TTFT is at least 80% of the time the request without streaming took,
  so the answer was complete before the first chunk left. This catches a
  buffered answer replayed chunk by chunk with a "typing" delay, which shows
  many chunks and spread-out gaps. Not compared when either call failed or the
  answer without streaming took under a second (two calls' timings are then
  mostly network noise);
- **burst** (`streaming.uniform_gaps`, the id stored reports carry): four or more
  chunks with at least 80% of the gaps between them under 2 ms, dumped together.

TTFT is the first visible content token, so for a reasoning model (the profile
says so, the client has learned it, or a response reports reasoning tokens),
which thinks before answering, a late first token is only noted and not counted
as buffering, and the comparison without streaming is skipped; its few-chunks
and burst signals still count. A stream without a usage chunk is flagged
separately. A stream that succeeds but delivers no content is inconclusive and
not scored. In compare mode the baseline's streamed TTFT and its time without
streaming for the same prompt are recorded in the evidence (`baseline`), not
scored.
A failed stream request is repeated once. If it fails again with a 4xx that
names streaming, or with any other 4xx while the same prompt without streaming
succeeds, the relay does not stream for this model (`streaming.unsupported`,
score 0). Any other failure (a 5xx, a timeout, a rate limit, or a 4xx that the
non-streamed prompt gets too) is a transport failure: `streaming.failed`,
inconclusive and not scored. Both are transport advisories (see
[Risk verdict](#risk-verdict)): they lower this dimension but never the
substitution risk.
When the model streams its reasoning (reasoning deltas, thinking blocks, Responses reasoning events), the first token of either kind is timed instead: a genuine stream starts reasoning early, so a stream whose reasoning and answer both arrive at the very end is buffering even for a reasoning model.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `streaming.healthy` | Many chunks, an early first token and spread-out gaps: genuine streaming. | Pass | No deduction |
| `streaming.few_chunks` | Buffering signal: the first deducts 40 points, a second 20, any further one nothing. | Warning · Medium | up to −40 pts |
| `streaming.late_ttft` | Buffering signal: the first deducts 40 points, a second 20, any further one nothing. | Warning · Medium | up to −40 pts |
| `streaming.reasoning_ttft` | Late first token from a reasoning model (it thinks before answering): informational, not counted as buffering. | Info | No deduction |
| `streaming.ttft_vs_total` | Buffering signal: the first deducts 40 points, a second 20, any further one nothing. | Warning · Medium | up to −40 pts |
| `streaming.uniform_gaps` | Buffering signal: the first deducts 40 points, a second 20, any further one nothing. | Warning · Medium | up to −40 pts |
| `streaming.no_usage` | No usage chunk in the stream: deducts 15 points when nothing is buffered. | Warning · Low | up to −15 pts |
| `streaming.no_content` | The stream succeeded but delivered no content to judge by; not scored. | Inconclusive · Low | No deduction |
| `streaming.unsupported` | The relay does not stream for this model. | Fail · Medium | cap 0 |
| `streaming.failed` | The streaming request failed twice (5xx, timeout or another transport failure); not scored. | Inconclusive · Low | No deduction |

So: genuine 100 · usage missing 85 · one buffering signal 60 · two or more 40 ·
not supported 0 · failed twice or no content: no score. "No deduction" in the
`streaming.no_content` and `streaming.failed` rows is the wording of the
deduction scale; the detector leaves its result unscored in both cases, so it
does not count toward the dimension.

**Caveats.** Short outputs, a fast small model or network jitter can resemble a
burst. An upstream that cannot stream forces the relay to buffer legitimately;
read it as "the relay does not stream", not as malice. Re-run and compare with a
known-streaming baseline.

---

## `billing` — Billing & usage

**Catches.** `billing.usage-inflation` (over-reported prompt or completion
tokens), `billing.missing-usage` (no, partial or inconsistent `usage`) and, as
a corroborating signal, `prompt.injected-system-prompt`.

**How it works.** Three deterministic calls: the same summarization task at
three prompt sizes (about 150, 600 and 2,400 tokens of fixed paragraphs,
`temperature=0`). The prompts and the visible answers are counted
independently with a language-aware heuristic (about ±25%; it under-counts real
tokenizers by 12 to 15%), for every model family: ekte uses no tokenizer library
and downloads none. The reported prompt tokens are fitted against the estimate:
the slope is the proportional factor, the intercept a fixed overhead. A slope up
to 1.35 passes (the heuristic's under-count plus a dense tokenizer), 1.35 to 1.6
is a warning and above 1.6 a failure. A fixed overhead with a normal slope is
not inflation: below 30 tokens it is informational, from 30 tokens a low warning
that points to `injected_prompt`. In compare mode, with a baseline of the same
model on the same protocol, the same three prompts go to the baseline and
`prompt_tokens` are compared directly: more than 3% or 5 tokens above the
baseline (whichever is larger) is a failure, and this replaces the slope
verdict. If only one of the three calls returns usable counts, the
single-request check stands in, with a note that the slope could not be
measured: prompt tokens above 2.5× the estimate and more than 50 tokens over it
count as inflation. Completion tokens of a reasoning model (per the knowledge
base, or because the response reports reasoning tokens) legitimately include
hidden reasoning tokens and are not flagged; otherwise completion tokens above
3× the estimate and more than 80 tokens per answer over it are a soft warning,
never a failure, because the estimate of a short answer is noisy. `total` must
equal `prompt + completion` (±2), and a total without the split is flagged. An
undercount (below half the estimate) is informational (not buyer-harmful).

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `billing.request-failed` | No usable response to judge by. | Inconclusive · Low | No deduction |
| `billing.missing-usage` | The response carried no token usage at all. | Warning · Medium | cap 75 |
| `billing.prompt-vs-baseline` | Reported prompt tokens match the baseline's for the same prompts. | Pass | No deduction |
| `billing.prompt-vs-baseline` | Reported prompt tokens exceed the baseline's for the same prompts. | Fail · High | cap 55 |
| `billing.prompt-vs-baseline` | Reported prompt tokens are below the baseline's (not buyer-harmful). | Info | No deduction |
| `billing.prompt-slope` | Reported prompt tokens grow in proportion to the estimate (slope up to 1.35). | Pass | No deduction |
| `billing.prompt-slope` | Reported prompt tokens grow 1.35 to 1.6 times as fast as the estimate. | Warning · Medium | cap 70 |
| `billing.prompt-slope` | Reported prompt tokens grow more than 1.6 times as fast as the estimate. | Fail · High | cap 55 |
| `billing.prompt-slope` | Only one prompt size returned usable counts; the slope could not be measured. | Info | No deduction |
| `billing.fixed-overhead` | A small fixed prompt-token overhead (under 30 tokens), as chat templates add. | Info | No deduction |
| `billing.fixed-overhead` | A fixed prompt-token overhead of 30 tokens or more on every request. | Warning · Low | cap 90 |
| `billing.usage-inflation` | Reported prompt tokens far exceed the independent estimate. | Fail · High | cap 55 |
| `billing.usage-inflation-completion` | Reported completion tokens are far above a heuristic estimate. | Warning · Medium | cap 70 |
| `billing.reasoning-tokens` | Completion tokens exceed the visible text, as expected for a reasoning model. | Info | No deduction |
| `billing.usage-undercount-prompt` | Reported prompt tokens are well below the estimate (not buyer-harmful). | Info | No deduction |
| `billing.usage-undercount-completion` | Reported completion tokens are well below the estimate (not buyer-harmful). | Info | No deduction |
| `billing.total-mismatch` | The reported total does not equal prompt + completion tokens. | Warning · Low | cap 90 |
| `billing.partial-usage` | Usage reports a total without the prompt/completion split. | Warning · Medium | cap 80 |
| `billing.usage-consistent` | Reported usage is within tolerance of the independent estimate. | Pass | No deduction |

A failed probe request leaves the detector unscored.

**Caveats.** Chat templates and special tokens add a small fixed offset, so an
exact match is not expected. Without a baseline the tolerance lets moderate
inflation pass: a proportional inflation that keeps the slope at or below
1.35 (about a fifth above the real count, given the heuristic's under-count)
is not flagged, nor, in the single-request fallback, prompt tokens below 2.5×
the estimate. Compare mode with a baseline of the same model catches more
than 3%. If the served model differs from the claimed one,
the "right" tokenizer is unknown. Hidden reasoning tokens cannot be counted
from outside. On `deep` and up, `reasoning_effort.billing` checks reported reasoning tokens against the time they took, which catches padded reasoning tokens. Three sizes up to about 2,400 tokens separate a proportional
factor from a fixed overhead; a multiplier that only sets in on much larger
prompts stays unseen.

---

## `reliability` — Concurrency reliability

**Catches.** Parts of `throttle.rate-limit-quality`: a relay that fails or
crawls under modest parallelism.

**How it works.** A burst of identical tiny requests (`--reliability-requests`,
default 8) at bounded concurrency (`--concurrency`, default 3). The success rate
is computed over the requests genuinely attempted: HTTP 429 is honest
throttling and is bucketed separately. The score deducts the failed share; a p95
latency above five times the burst's median and above 5 s keeps 85% of what is left. One failed request (so one
transient 5xx of the default 8), or at most 10% of a larger burst, is a
Warning as long as at least 80% succeeded; more is a Fail. The detector status
is the worst of its findings. These findings are transport advisories: they
never raise the risk verdict.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `reliability.success_rate` | Every attempted request in the burst succeeded. | Pass | No deduction |
|  | One request, or at most 10% of the attempted ones, failed (80%+ succeeded); deducts the failed share. | Warning · Low | up to −20 pts |
|  | More requests than that failed; deducts the failed share. | Fail · Medium | up to −100 pts |
|  | Every request was rate-limited (HTTP 429): not scored. | Inconclusive · Low | No deduction |
|  | No request reached the relay (failed in ekte or on the network path): not scored. | Inconclusive · Low | No deduction |
| `reliability.latency` | p95 latency above five times the burst's median and above 5 s under load; deducts 15% of the remaining score. | Warning · Low | up to −15 pts |
| `reliability.rate_limited` | Part of the burst was rate-limited: honest throttling, not counted. | Info | No deduction |
| `reliability.skipped` | The reliability probe was disabled. | Info | No deduction |

The dedicated speed measurements belong to the `performance` dimension.

**Caveats.** Genuine providers also slow down and return 429 under real load.
One snapshot misses time-of-day behavior; `ekte watch` re-audits on a schedule.

**Not implemented.** Longitudinal and load-conditioned quality probing and the
shared-upstream-key signals (`infra.shared-upstream-key`: quota decreasing while
idle, leaked upstream request ids) are on the roadmap.

---

## `integrity` — Response integrity

**Catches.** `integrity.response-tampering`, `prompt.injected-system-prompt`, `cache.ignore-temperature` and evidence toward `privacy.prompt-logging-leakage` (prefix caching): whether the response is the model's own, unaltered and freshly generated. On the embedding and rerank surfaces the dimension holds the determinism check. It is not a core dimension: its findings set the risk through their severity alone.

### `injected_prompt` — Injected system-prompt detection

**How it works.** Two independent tells. (1) A **fixed input-token overhead**:
two user messages of different sizes without a system message; reported
`prompt_tokens` minus the independent estimate must stay small. An overhead of
at least 30 tokens that stays constant (within 16) across both sizes reads as a
hidden prepended prompt rather than proportional inflation. (2) A **leak probe**
asking the model to repeat any preceding instructions. The answer is a leak only
if it contains instruction-like content: a quoted or block-quoted passage, or at
least two second-person imperative sentences ("You are …", "Always …", "Do not
…") outside a denial. `NONE`, or a denial in the first two sentences ("there are
no system instructions"), is no leak; anything else, such as a refusal, is
unclear and also counts as no leak. The evidence keeps the kind of answer
(`leak_answer_kind`) and its first 300 characters. A leak alone is informational
and not counted, because models confabulate system prompts. Only both together
reach MEDIUM.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `injected_prompt.verdict` (Injected system prompt) | Input-token overhead is small and no hidden instructions leaked. | Pass | 100 pts |
|  | Instruction-like text leaked when asked (not counted: models confabulate). | Info | Not counted |
|  | A large fixed input-token overhead, constant across message sizes. | Warning · Low | 75 pts |
|  | A fixed input-token overhead and a leaked preamble together. | Warning · Medium | 55 pts |
|  | No usable prompt token counts to measure the overhead. | Inconclusive | Not counted |

### `integrity` — Response integrity / tampering

**How it works.** Known-answer canaries carrying the values a tampering proxy
targets must come back verbatim: two synthetic ones (an install URL and a pinned
`pip install` package), a well-known installer (`curl -fsSL https://sh.rustup.rs | sh`),
a popular pinned package (`pip install requests==2.32.3`), a
`git clone https://github.com/pallets/flask.git` line and a Bitcoin address of valid format derived from the run's random value, so it is no fixed value a relay could
allow-list and differs in every run (a re-score reuses the recorded value). The `git clone` canary is
sent streamed and, when the profile claims tool calling, an installer URL is sent
as a tool-call argument (the model must call a tool with the exact URL), so
streamed text and tool arguments are checked too. The canaries run concurrently,
at most three at a time, and the detector sends at most eight requests to the
target. An exact echo passes, a non-echo (paraphrase, refusal) is inconclusive,
and only a structure-preserving **value substitution** counts as tampering; a
changed wallet address counts only when it is itself a valid address, so a
miscopied character is not a substitution.
In compare mode a substitution the trusted baseline does not make is CRITICAL.
Only a baseline that returns the canary intact corroborates: a baseline that
errors or returns nothing usable confirms nothing (evidence `baseline_unavailable`).
Without a usable baseline the substituted canary is sent once more, on the same
channel: substituted again (with the same or another value) is HIGH, which makes
the risk at least medium; intact on the repeat, or no usable repeat, stays MEDIUM
(evidence `repeat_intact`).
An answer cut off at the output limit is inconclusive, not a substitution.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `integrity.verdict` (Response integrity) | Known-answer canaries came back intact. | Pass | 100 pts |
|  | A canary value was substituted once, confirmed neither by a baseline nor by a repeat. | Fail · Medium | 45 pts |
|  | A canary value was substituted again when the same canary was sent a second time. | Fail · High | 20 pts |
|  | A canary value was substituted while the trusted baseline kept it intact. | Fail · Critical | 10 pts |
|  | No canary was echoed verbatim, so tampering could not be assessed. | Inconclusive | Not counted |

### `determinism` — Determinism & cache-correctness

**How it works.** Four identical creative prompts at `temperature=1.0` (no
seed): a genuine model varies; byte-identical output across all samples points
to a response cache that ignores sampling. At least three of the four samples
must be usable (and all usable ones identical) for the caching call; with fewer
the check is inconclusive. The verdict is suppressed for
reasoning models, which legitimately ignore temperature. Two identical factual
prompts at `temperature=0` are informational only.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `determinism.temp1_variability` | Repeated samples at temperature=1.0 differed, as genuine sampling does. | Pass | 100 pts |
|  | Samples were identical, but reasoning models legitimately ignore temperature. | Info | 100 pts |
|  | All usable samples (at least 3) at temperature=1.0 were byte-identical, suggesting response caching. | Warning · Medium | 55 pts |
|  | Fewer than 3 usable samples at temperature=1.0 to judge by. | Inconclusive · Low | Not counted |
| `determinism.temp0_stability` | Identical answers at temperature=0 (expected); informational, not scored. | Info | Not counted |
|  | Answers differed at temperature=0; informational, not scored. | Info | Not counted |
|  | No usable response to judge by. | Inconclusive · Low | Not counted |

### `prompt_cache` — Prompt prefix-cache (timing)

**How it works.** A unique ~1,200-token prefix is streamed twice (cold, then
warm) and a different control prefix once. When the warm TTFT is below half of
both the cold and the control TTFT, and at least 150 ms faster than cold,
prefix caching is active. Always informational: prefix caching is a legitimate
optimization.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `prompt_cache.verdict` (Prompt-prefix caching) | A repeated prompt prefix came back much faster: prefix caching is active. | Info | Not counted |
|  | A repeated prompt prefix was not distinctly faster. | Info | Not counted |
|  | One or more timing probes returned no usable timing. | Inconclusive | Not counted |

**Caveats.** Models invent fake "system prompts" when asked to leak, so a leak
alone stays LOW. Dialect translation reshapes tool-call JSON; only a *value*
substitution counts. Conditional tampering (only for some keywords, clients or
after a warm-up) can evade a finite set of probes. Black-box logging is
**unprovable** from the client, and ekte cannot show *cross-user* cache sharing
from one key: the absence of a timing signal does not prove prompts are not
logged.

---

## `security` — Transport security

**Catches.** Basic transport and secret hygiene: plain HTTP, an API key echoed in a response and response headers that reveal the upstream.

### `security` — Transport & secret-handling signals

**How it works.** Checks that the endpoint uses HTTPS, that the API key never
appears verbatim in a response, and which response headers reveal an upstream or
proxy (`server`, `via`, `x-powered-by`, `x-upstream-*`, `x-litellm-*`, …;
informational). It also states the limit: prompt logging and shared upstream
keys are not provable from outside. Plain HTTP to this machine or a private
network (`localhost`, `127.x`, `192.168.x`, `*.local`, … — a self-hosted model)
is only a Warning without a cap, since the key does not cross the internet;
plain HTTP to any other host stays Fail · High. Either way `security.tls` is a
transport advisory and never raises the risk verdict.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `security.tls` | The endpoint uses HTTPS. | Pass | No deduction |
|  | The endpoint is not HTTPS; the API key travels in clear text. | Fail · High | cap 40 |
|  | Plain HTTP to a local or private-network host; the API key does not cross the internet. | Warning · Low | No deduction |
| `security.key_echo` | The API key does not appear in the response. | Pass | No deduction |
|  | The API key appears verbatim in the response. | Fail · High | cap 30 |
| `security.headers` | No response header reveals the upstream (informational). | Pass | No deduction |
|  | Response headers reveal the upstream or proxy (informational). | Info · Low | No deduction |
|  | No response headers to inspect. | Inconclusive | No deduction |
| `security.note` | Prompt logging and shared upstream keys are not provable from outside. | Info | No deduction |

---

## `performance` — Performance

**What it measures.** How **consistent** the endpoint is, not how fast. A local
or self-hosted model that is slow but steady scores well; raw speed only counts
against a reference.

**How it works.** The dedicated probe runs on deep, full and custom, and on
standard only in compare mode (5 requests per side, too few for the consistency
checks). Per endpoint: three `GET /models` pings, one warm-up request (reported
as cold start), `--performance-requests` uniform requests (default 100) of
`--performance-max-tokens` output tokens (default 128), then on deep/full a burst
at `--concurrency`. Every request is uncacheable: a random request id opens the
prompt, topics rotate, no cache or reasoning parameters are sent; a response
that still comes back cached is flagged and left out of the statistics. The
probe streams by default (`--performance-non-streaming` for relays that cannot
stream); full measures both modes, interleaved. In compare mode target and
baseline alternate so network drift hits both equally.
Cached input tokens only count when they cover at least half the prompt: local
servers (Ollama, llama.cpp, LM Studio) reuse the cached chat template of every
prompt, which is not a stored answer.
Every call of the audit is kept as a request record (`performance.requests`,
numbers only, never prompt or response text); its `start_ms` counts from the
report's `started_at` (UTC), so each call's time can be reconstructed.

Consistency uses tail ratios (p90 ÷ p50 for latency and TTFT, p50 ÷ p10 for
throughput), which one stray request cannot move the way it moves a standard
deviation; they need at least 10 clean samples. The reference is the trusted
baseline, or else the knowledge-base profile's `performance.decode_tps` range.

A probe request is left out when it failed, came from a cache or lacks the
metric: a streamed request without a content delta has no TTFT, and so no
decode speed. With fewer than 10 clean samples the check is not counted; its
finding counts what was left out and why, and its recommendation says what to
change: fix the failures, make the relay stream (or use
`--performance-non-streaming`), or send more requests (`--performance-requests`).
The standard suite sends only 5 probe requests per endpoint, so consistency is
judged on the deep, full and custom suites.

**Reasoning models.** A reasoning model can spend the whole output budget on thinking, so no visible token arrives. When the relay streams the reasoning (`reasoning_content`, thinking blocks, Responses reasoning events), TTFT is the time to the first token of either kind and the decode rate counts the reasoning tokens (the reported output tokens, which include them); those findings are titled "(reasoning included)" and `performance.reasoning` says so. The request records keep content-only TTFT and decode values, so stored runs and their charts compare as before. When the reasoning is hidden and no request got a visible token, TTFT and decode are not assessed and the finding names the budget to raise (`--performance-max-tokens`). ekte never raises the budget by itself: it is part of the measurement.

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `performance.summary` | Latency, TTFT and throughput were measured. | Info | Not counted |
|  | None of the probe requests succeeded. | Inconclusive | Not counted |
| `performance.latency_consistency` | Latency is steady (tail ratio at most 1.3). | Pass | 100 pts |
|  | Latency is stable (tail ratio at most 1.75). | Pass | 85 pts |
|  | Latency varies noticeably (tail ratio at most 2.5). | Warning · Low | 65 pts |
|  | Latency is erratic (tail ratio above 2.5). | Fail · Low | 40 pts |
|  | Too few samples to judge how consistent latency is. | Info | Not counted |
| `performance.ttft_consistency` | Time to first token is steady (tail ratio at most 1.3). | Pass | 100 pts |
|  | Time to first token is stable (tail ratio at most 1.75). | Pass | 85 pts |
|  | Time to first token varies noticeably (tail ratio at most 2.5). | Warning · Low | 65 pts |
|  | Time to first token is erratic (tail ratio above 2.5). | Fail · Low | 40 pts |
|  | Too few samples to judge how consistent time to first token is. | Info | Not counted |
|  | Not assessed: the output budget went to hidden reasoning before any visible token. | Info | Not counted |
| `performance.throughput_consistency` | Throughput is steady (tail ratio at most 1.3). | Pass | 100 pts |
|  | Throughput is stable (tail ratio at most 1.75). | Pass | 85 pts |
|  | Throughput varies noticeably (tail ratio at most 2.5). | Warning · Low | 65 pts |
|  | Throughput is erratic (tail ratio above 2.5). | Fail · Low | 40 pts |
|  | Too few samples to judge how consistent throughput is. | Info | Not counted |
|  | Not assessed: the output budget went to hidden reasoning before any visible token. | Info | Not counted |
| `performance.errors` | At most 2% of the probe requests failed. | Pass | 100 pts |
|  | Up to 10% of the probe requests failed or timed out. | Warning · Low | 80 pts |
|  | Many probe requests failed or timed out. | Fail · Low | 50 pts |
| `performance.load_stability` | Latency holds up under concurrent load (at most 1.5x). | Pass | 100 pts |
|  | Latency rises under concurrent load (up to 3x). | Warning · Low | 80 pts |
|  | Latency degrades sharply under concurrent load (above 3x). | Fail · Low | 55 pts |
| `performance.cache_hit` | Unique probe prompts came back from a cache (left out of the statistics). | Warning · Low | 60 pts |
|  | The baseline served unique probe prompts from a cache (not scored). | Info | Not counted |
| `performance.reference` | Throughput is in line with the reference for this model. | Pass | 100 pts |
|  | Slower than the reference (e.g. local or smaller hardware); not a failure. | Info | Not counted |
|  | Much faster than the reference (consistent with a smaller model). | Warning · Low | 60 pts |
| `performance.reasoning` | The model spends hidden reasoning tokens; TTFT includes thinking. | Info | Not counted |
|  | The model streams its reasoning; TTFT and decode count reasoning tokens. | Info | Not counted |
|  | The output budget went to hidden reasoning; TTFT and decode were not measured. | Info | Not counted |
| `performance.relay_overhead` | Latency compared with the trusted baseline (informational). | Info | Not counted |
| `performance.skipped` | The performance probe was disabled. | Info | Not counted |

**Caveats.** Latency depends on the network path and the provider's load at
that moment; repeat a poor consistency result at another time. The
knowledge-base ranges are deliberately wide medians of native APIs, and a
slower target is noted, never scored. All findings are at most LOW severity, so
this dimension moves the score, never the risk verdict.
The reference check (`performance.reference`) runs only in compare mode or
for a profile with a `performance.decode_tps` range, which few packaged
profiles have; for every other model it is not shown.

---

## Embedding surface

An audit's **surface** (`chat` by default, or `embedding`) selects the
detectors; the suite still sets the depth. An embedding audit sends only
`POST /embeddings` requests and reuses the chat dimensions and the shared
0–100 score and A–F grade, with its own weights (`SURFACE_WEIGHTS` in
`ekte/scoring.py`). A dimension mismatch (MODEL_IDENTITY, HIGH) makes the risk
HIGH, as a swapped model does on chat.

| Dimension | Id | Weight | Role |
|---|---|---|---|
| Model identity | `model_identity` | 40 | core |
| Performance | `performance` | 20 |  |
| Capability claims | `capability` | 15 |  |
| Response integrity | `integrity` | 15 |  |
| Connectivity | `connectivity` | 10 |  |

| Detector | Id | Dimension | What it tests |
|---|---|---|---|
| Connectivity | `embed.connectivity` | Connectivity | the endpoint returns well-formed vectors |
| Model identity | `embed.identity` | Model identity | `embed.dimension`: the returned length vs the claimed model's native dimension (KB, or `claimed_dimensions`); `embed.model_field`: the response's `model` field names the claimed model |
| Vector drift | `embed.drift` | Model identity | the pinned probe input's vector vs the previous saved run |
| Determinism | `embed.determinism` | Response integrity | the same input twice gives cosine ≥ 0.9999 |
| Distinctness | `embed.distinctness` | Capability claims | unrelated inputs give cosine below 0.98 |
| Performance probe | `performance.embed` | Performance | latency, cold start, throughput, batch scaling |

**Vector drift.** Every run stores the first 64 components of the unit-length
vector of one fixed input. The next run of the same target and claimed model
(`ekte embed`, an embedding audit started on the web UI's Audit page through
the endpoint-type selector, or an embedding monitor) compares its vector
with that sample: cosine **≥ 0.995** is stable (PASS), **0.95 to 0.995** has
shifted (WARN, MEDIUM: a re-deployment or quantization), below **0.95** or a
different length means the model was swapped (FAIL, HIGH). The first run has
nothing to compare with and records the baseline (INFO).

**Performance probe.** Gated like the chat probe: it runs on deep, full and
custom, and on standard only with a baseline. After a ping and a warm-up
request (cold start) it sends uniform single-input requests, batches of 16
inputs and, on deep/full, a concurrent burst. Every input carries a random
nonce; identical vectors for different inputs are flagged as cached and left
out of the statistics. It reports latency p50/p95, cold start, inputs/s and
input tokens/s, the latency/throughput consistency, errors and load stability.
**Batch scaling** compares a batch's per-input latency with a single request's:
at 0.6x or more the batch is split or serialized (linear, WARN LOW). There is
no knowledge-base speed reference; raw speed only counts against a baseline.

**Rerank performance probe** (`performance.rerank`, surface `rerank`). The
same probe for `POST /rerank`, gated like the chat probe. Each round sends one
query over 4 documents and one over 32; the burst uses 4. Every query and
document carries the request's random nonce; fine-grained scores (not a
round number to 3 decimals) repeated exactly for a different set of documents
are flagged as cached and left out of the statistics (a deterministic scorer
may repeat them for the same documents); a 200 that leaves documents
unscored counts as a failed request. It reports latency p50/p95, cold start,
documents/s and input tokens/s, the latency/throughput consistency, errors and
load stability. **Document-count scaling** compares the per-document latency
of 32 documents with that of 4: at 0.6x or more the documents are split or
serialized (linear, WARN LOW).

**Scoring scales** of the embedding detectors (`SCALE` in `ekte/detectors/embed_*.py`). Each detector scores the mean of its counted checks.

### `embed.connectivity` — Embedding endpoint connectivity

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `embed.connectivity` | The embeddings endpoint returned vectors. | Pass | 100 pts |
|  | The embeddings endpoint answered without one vector per input. | Fail · High | 0 pts |
|  | The embeddings request failed. | Fail · High | 0 pts |

### `embed.identity` — Embedding model identity

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `embed.dimension` | The vector length matches the claimed model. | Pass | 100 pts |
|  | The vector length differs from the claimed model's (another model is served). | Fail · High | 0 pts |
|  | The claimed model's vector length is unknown; the observed length is recorded. | Info | Not counted |
|  | No vector was returned to measure. | Inconclusive | Not counted |
| `embed.model_field` | The relay echoes the requested model. | Pass | 100 pts |
|  | The relay echoes a different model than the one requested. | Warning · Medium | 50 pts |
|  | The relay echoes a different model id that ekte cannot place: recorded, not judged. | Info | Not counted |
|  | The relay echoes no model field. | Info | Not counted |

### `embed.drift` — Embedding vector drift

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `embed.drift` | The pinned input's vector matches the previous run. | Pass | 100 pts |
|  | The pinned input's vector moved since the previous run (cosine 0.95 to 0.995). | Warning · Medium | 60 pts |
|  | The pinned input's vector changed since the previous run (cosine below 0.95, or another length): the model was swapped. | Fail · High | 0 pts |
|  | No previous run to compare with; this run's vector is the baseline. | Info | Not counted |
|  | No vector was returned for the pinned input. | Inconclusive | Not counted |

### `embed.determinism` — Embedding determinism

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `embed.determinism` | The same input twice gives the same vector. | Pass | 100 pts |
|  | The same input twice gives different vectors. | Warning · Medium | 50 pts |
|  | No vectors were returned to compare. | Inconclusive | Not counted |

### `embed.distinctness` — Embedding distinctness

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `embed.distinctness` | Unrelated inputs give clearly different vectors. | Pass | 100 pts |
|  | Unrelated inputs give near-identical vectors (a degenerate or stub backend). | Warning · High | 30 pts |
|  | No vectors were returned to compare. | Inconclusive | Not counted |

### `performance.embed` — Embedding performance probe

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `performance.summary` | Embedding latency and throughput were measured. | Info | Not counted |
|  | None of the probe requests succeeded. | Inconclusive | Not counted |
| `performance.latency_consistency` | Latency is steady (tail ratio at most 1.3). | Pass | 100 pts |
|  | Latency is stable (tail ratio at most 1.75). | Pass | 85 pts |
|  | Latency varies noticeably (tail ratio at most 2.5). | Warning · Low | 65 pts |
|  | Latency is erratic (tail ratio above 2.5). | Fail · Low | 40 pts |
|  | Too few samples to judge how consistent latency is. | Info | Not counted |
| `performance.throughput_consistency` | Throughput is steady (tail ratio at most 1.3). | Pass | 100 pts |
|  | Throughput is stable (tail ratio at most 1.75). | Pass | 85 pts |
|  | Throughput varies noticeably (tail ratio at most 2.5). | Warning · Low | 65 pts |
|  | Throughput is erratic (tail ratio above 2.5). | Fail · Low | 40 pts |
|  | Too few samples to judge how consistent throughput is. | Info | Not counted |
| `performance.errors` | At most 2% of the probe requests failed. | Pass | 100 pts |
|  | Up to 10% of the probe requests failed or timed out. | Warning · Low | 80 pts |
|  | Many probe requests failed or timed out. | Fail · Low | 50 pts |
| `performance.load_stability` | Latency holds up under concurrent load (at most 1.5x). | Pass | 100 pts |
|  | Latency rises under concurrent load (up to 3x). | Warning · Low | 80 pts |
|  | Latency degrades sharply under concurrent load (above 3x). | Fail · Low | 55 pts |
| `performance.batch_scaling` | A batch of 16 inputs costs far less per input than single requests. | Pass | 100 pts |
|  | A batch of 16 inputs costs about as much per input as single requests (consistent with a relay that splits or serialises batches). | Warning · Low | 60 pts |
|  | Too few batch samples to judge how latency scales with batch size. | Info | Not counted |
| `performance.cache_hit` | Unique probe inputs came back with repeated vectors (left out of the statistics). | Warning · Low | 60 pts |
|  | The baseline returned repeated vectors for unique probe inputs (not scored). | Info | Not counted |
| `performance.relay_overhead` | Latency compared with the trusted baseline (informational). | Info | Not counted |
| `performance.skipped` | The performance probe was disabled. | Info | Not counted |

---

## Rerank surface

A rerank audit (`surface` `rerank`) sends only `POST /rerank` requests and is
scored on the shared 0–100 scale and A–F grade with its own weights
(`SURFACE_WEIGHTS` in `ekte/scoring.py`). A failed known-answer ranking
(capability claims, HIGH) or a swapped model (model identity, HIGH) makes the
risk HIGH.

| Dimension | Id | Weight | Role |
|---|---|---|---|
| Model identity | `model_identity` | 30 | core |
| Capability claims | `capability` | 30 | core |
| Performance | `performance` | 20 |  |
| Response integrity | `integrity` | 10 |  |
| Connectivity | `connectivity` | 10 |  |

| Detector | Id | Dimension | What it tests |
|---|---|---|---|
| Connectivity | `rerank.connectivity` | Connectivity | the endpoint returns a well-formed ranking |
| Known answer | `rerank.known_answer` | Capability claims | a probe with one obviously relevant document ranks it first |
| Echoed model | `rerank.identity` | Model identity | `rerank.model_field`: the response's `model` field names the claimed model |
| Ranking drift | `rerank.drift` | Model identity | the pinned probe's ranking and scores vs the previous saved run |
| Determinism | `rerank.determinism` | Response integrity | the same query twice gives the same ranking and scores |
| Performance probe | `performance.rerank` | Performance | latency, cold start, documents/s, document-count scaling |

**Ranking drift.** Every run stores the ranking and the rounded scores of one
fixed probe of graded relevance. The next run of the same target and claimed
model compares with it: the same ranking with scores within **0.01** (the largest score change, relative to the score only where it exceeds 1) is stable
(PASS), **0.01 to 0.1** has shifted (WARN, MEDIUM), a different ranking or a
change of more than **0.1** means the model was swapped (FAIL, HIGH). The first
run records the baseline (INFO); a changed probe is never taken for drift.

**Performance probe.** `performance.rerank`, described with the other probes
above: gated like the chat probe (deep, full and custom; on standard only with
a baseline), 4 vs 32 documents per query, nonce-varied queries for cache
detection, and a response that leaves documents unscored counts as a failed
request. There is no knowledge-base speed reference; raw speed only counts
against a baseline.

**Scoring scales** of the rerank detectors (`SCALE` in `ekte/detectors/rerank_*.py`). Each detector scores the mean of its counted checks.

### `rerank.connectivity` — Rerank endpoint connectivity

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `rerank.connectivity` | The rerank endpoint returned a ranking. | Pass | 100 pts |
|  | The rerank endpoint answered without one score per document. | Fail · High | 0 pts |
|  | The rerank request failed. | Fail · High | 0 pts |

### `rerank.identity` — Rerank model identity

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `rerank.model_field` | The relay echoes the requested model. | Pass | 100 pts |
|  | The relay echoes a different model than the one requested. | Warning · Medium | 50 pts |
|  | The relay echoes a different model id that ekte cannot place: recorded, not judged. | Info | Not counted |
|  | The relay echoes no model field. | Info | Not counted |
|  | The rerank request failed; there is no model field to check. | Inconclusive | Not counted |

### `rerank.drift` — Rerank drift

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `rerank.drift` | The pinned probe's ranking and scores match the previous run. | Pass | 100 pts |
|  | The pinned probe's scores moved since the previous run (by 0.01 to 0.1 on the score scale), with the same ranking. | Warning · Medium | 60 pts |
|  | The pinned probe's ranking changed since the previous run, or its scores moved by more than 0.1 on the score scale: the model was swapped. | Fail · High | 0 pts |
|  | No previous run to compare with; this run's ranking is the baseline. | Info | Not counted |
|  | No ranking was returned for the pinned probe. | Inconclusive | Not counted |

### `rerank.determinism` — Rerank determinism

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `rerank.determinism` | The same query twice gives the same ranking and scores. | Pass | 100 pts |
|  | The same query twice gives a different ranking or scores. | Warning · Medium | 50 pts |
|  | No rankings were returned to compare. | Inconclusive | Not counted |

### `rerank.known_answer` — Rerank known-answer probe

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `rerank.known_answer` | The obviously relevant document is ranked first. | Pass | 100 pts |
|  | Another document is ranked above the obviously relevant one. | Fail · High | 0 pts |
|  | No ranking was returned to check. | Inconclusive | Not counted |

### `performance.rerank` — Rerank performance probe

| Check | Outcome | Status | Effect |
|---|---|---|---|
| `performance.summary` | Rerank latency and throughput were measured. | Info | Not counted |
|  | None of the probe requests succeeded. | Inconclusive | Not counted |
| `performance.latency_consistency` | Latency is steady (tail ratio at most 1.3). | Pass | 100 pts |
|  | Latency is stable (tail ratio at most 1.75). | Pass | 85 pts |
|  | Latency varies noticeably (tail ratio at most 2.5). | Warning · Low | 65 pts |
|  | Latency is erratic (tail ratio above 2.5). | Fail · Low | 40 pts |
|  | Too few samples to judge how consistent latency is. | Info | Not counted |
| `performance.throughput_consistency` | Throughput is steady (tail ratio at most 1.3). | Pass | 100 pts |
|  | Throughput is stable (tail ratio at most 1.75). | Pass | 85 pts |
|  | Throughput varies noticeably (tail ratio at most 2.5). | Warning · Low | 65 pts |
|  | Throughput is erratic (tail ratio above 2.5). | Fail · Low | 40 pts |
|  | Too few samples to judge how consistent throughput is. | Info | Not counted |
| `performance.errors` | At most 2% of the probe requests failed. | Pass | 100 pts |
|  | Up to 10% of the probe requests failed or timed out. | Warning · Low | 80 pts |
|  | Many probe requests failed or timed out. | Fail · Low | 50 pts |
| `performance.load_stability` | Latency holds up under concurrent load (at most 1.5x). | Pass | 100 pts |
|  | Latency rises under concurrent load (up to 3x). | Warning · Low | 80 pts |
|  | Latency degrades sharply under concurrent load (above 3x). | Fail · Low | 55 pts |
| `performance.document_scaling` | A query over 32 documents costs far less per document than one over 4. | Pass | 100 pts |
|  | A query over 32 documents costs about as much per document as one over 4 (consistent with a relay that splits or serialises the documents). | Warning · Low | 60 pts |
|  | Too few samples to judge how latency scales with the number of documents. | Info | Not counted |
| `performance.cache_hit` | Unique probe queries came back with repeated scores (left out of the statistics). | Warning · Low | 60 pts |
|  | The baseline returned repeated scores for unique probe queries (not scored). | Info | Not counted |
| `performance.relay_overhead` | Latency compared with the trusted baseline (informational). | Info | Not counted |
| `performance.skipped` | The performance probe was disabled. | Info | Not counted |

---

## Trick → detector mapping

The 16 relay tricks from the research map onto ekte as follows.

| # | Trick (id) | Severity | Detector(s) | Current coverage |
|---|---|---|---|---|
| 1 | `downgrade.silent-substitution` | critical | `model_identity`, `quality_judge`, `reasoning_support` | self-identification, fingerprints, `model` field; judge; compare mode; accepted effort levels (`reasoning_support`) |
| 2 | `downgrade.reasoning-collapse` | critical | `reasoning_channel`, `reasoning_effort`, `model_identity`, `quality_judge` | no reasoning signal at high effort on a puzzle probe (`reasoning_channel.presence`); an effort level that is dropped or pinned (`reasoning_effort.effect`); fingerprints and judge |
| 3 | `downgrade.quantized-distilled` | high | `quality_judge`, `model_identity` | judge with a baseline; no distribution test yet |
| 4 | `downgrade.partial-probabilistic-routing` | high | `model_identity` | only if the sampled requests hit the substitute; high-volume sampling is roadmap |
| 5 | `context.window-truncation` | high | `context_window` | edge-needle ladder + binary search; measured vs declared |
| 6 | `context.lost-in-middle-rag` | high | `context_window` | depths 0.1/0.5/0.9 at a mid size |
| 7 | `stream.fake-streaming` | medium | `streaming` | chunk count, first-token timing, gap uniformity |
| 8 | `billing.usage-inflation` | high | `billing`, `reasoning_effort` | slope of reported prompt tokens over three prompt sizes against a heuristic estimate; the baseline's exact counts in compare mode; reasoning tokens reported without the time they take (`reasoning_effort.billing`, deep and up) |
| 9 | `billing.missing-usage` | medium | `billing`, `protocol_response`, `streaming` | usage presence, split and arithmetic; stream usage chunk |
| 10 | `privacy.prompt-logging-leakage` | high | `prompt_cache` | prefix caching by TTFT (informational); cross-user sharing and logging stay unprovable from one key |
| 11 | `infra.shared-upstream-key` | high | — | roadmap (quota decreasing while idle, leaked upstream request ids) |
| 12 | `cache.ignore-temperature` | medium | `determinism` | byte-identical output at temperature 1.0; suppressed for reasoning models |
| 13 | `prompt.injected-system-prompt` | medium | `injected_prompt`, `billing` | fixed input-token overhead (two sizes) + leak probe |
| 14 | `throttle.rate-limit-quality` | medium | `reliability`, `performance` | success rate (429 separate), tail latency, load stability; longitudinal probing is roadmap |
| 15 | `capability.json-tool-fakery` | medium | `capability`, `protocol_request` | tools, JSON mode, strict schema, parameters; one probe each, not rates |
| 16 | `integrity.response-tampering` | critical | `integrity` | known-answer canaries (synthetic and well-known install URLs, pinned packages, a `git clone` line, a wallet address derived per endpoint) in plain, streamed and tool-argument output; MEDIUM for a single substitution that neither a baseline nor a repeat confirms, HIGH when a repeat substitutes again, CRITICAL when a baseline corroborates |

---

## Limitations & responsible use

**ekte reports divergence and risk, not proof of fraud.** The verdict uses
cautious language (clean / low / medium / high / inconclusive), keeps ambiguous
results inconclusive, and escalates to high only on hard, high-severity
evidence.

**What black-box auditing cannot prove:**

- **Prompt logging or data retention.** A timing signal is evidence of caching;
  its absence does not prove prompts are not logged.
- **Response integrity** without provider-signed responses: conditional
  tampering can evade finite probing.
- **Shared keys or key theft:** at most a shared-pool *risk*.
- **Benign drift versus substitution:** official APIs update snapshots silently.
- **Constant routing:** a relay can route probabilistically, and one audit sees
  only the requests it sent.

**Method.** Findings that depend on exact comparison use `temperature=0` and
constrained prompts. Each finding carries its evidence (inputs, observed values,
counts, timings), and every report records the profile, prompt languages and
settings it ran with, so a result can be checked independently. Needles, canaries and cache prefixes are derived from a random value drawn
once per run (`run_nonce` in the report and in the evidence file), so no two
runs send the same probes: a test-aware relay cannot answer them from a table,
and a response cache cannot replay an earlier run's answers to a monitor. One
run stays consistent, a re-score reuses the recorded value, and
`EKTE_RUN_NONCE` fixes it. Prompts whose wording is the measurement
(fingerprints, the billing paragraph, the injected-prompt probes) stay fixed.
A relay may be
test-aware: re-run at other times, and prefer compare mode against a trusted
baseline of the **exact claimed snapshot** — it is the strongest way to separate
model behavior from relay behavior and the only way to reach high confidence
(at least two core dimensions compared with the baseline; see
[Verdict confidence](#verdict-confidence)).

**Responsible disclosure.** Do **not** publicly accuse a vendor on the basis of
an ekte report. Before acting, re-run with more samples and at other times,
confirm with compare mode, and rule out drift, network and load explanations.
If a serious concern remains, raise it privately with the vendor first, as
questions about observed behavior rather than allegations.
