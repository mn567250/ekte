# Handover: umbrella #401 (local reasoning-model audit findings)

Living document. Every agent reads it first and updates it last (in its own PR).

## Workflow
- Integration branch: `claude/umbrella-401-integration` (from `main`). Never commit to it directly as a sub-agent.
- Per sub-issue: branch `claude/umbrella-401-<issue>-<slug>` from the latest integration branch; PR into the integration branch (ready for review, body ends with the Claude Code footer, `Closes #<issue>` is NOT used — integration is not the default branch; write `Part of #401, implements #<issue>`).
- Commit and push often (`git push -u origin <branch>`).
- Strictly sequential, in this order: #391, #392, #393, #394, #395, #396, #397, #398, #399, #400.
- Conventions: see umbrella #401 and #246 (SCALE rows, i18n + `scripts/check_translations.py`, methodology docs + 7 translations, CHANGELOG `[Unreleased]`, tests that fail first).
- Checks before push: `.venv/bin/pytest -q -p no:cacheprovider --ignore=tests/a11y -n auto && .venv/bin/ruff check ekte tests && .venv/bin/mypy ekte` (env: `uv sync --all-extras`).

## Environment notes
- Baseline on main: 4050 passed, 16 skipped (excluding `tests/a11y`).
- `tests/a11y` fails here only because the venv's Playwright expects another browser build; not related to this work. Skip it.
- `tinker-docs.thinkingmachines.ai` and `thinkingmachines.ai` are now reachable with `curl -sL` (since #391).
- Since #391 the Inkling-2-Mini profile is in the bundled KB (`ekte/knowledge/data/thinkingmachines.yaml`); the user's local kb.db import still shadows it on their machine.

## Status / lessons learned
(append one section per issue: what changed, files, gotchas for the next agent)

### #391 Inkling-2-Mini KB profile (branch `claude/umbrella-401-391-inkling-kb`)
**What changed (user decision: add a bundled profile).**
- New `ekte/knowledge/data/thinkingmachines.yaml`: provider `thinkingmachines`, one model `thinkingmachines/Inkling-2-Mini` (aliases `Inkling-2-Mini`, `inkling-2-mini`, Tinker ids `:peft:262144`, `:peft:65536:free`). Context 1,000,000 ("up to 1M tokens", written literally rather than 1,048,576 so the context probe cannot over-claim), knowledge cutoff `2026-09-26` (model card "Post-training knowledge cutoff"), modalities text + vision/image, tools on, JSON mode/schema off (Tinker ignores `response_format`), max output and tokenizer unknown, no fingerprints (none measured).
- `ekte/knowledge/identity.py`: `VENDOR_BRANDS` group `("thinking machines", "thinkingmachines", "inkling")`; `inkling` added to `AMBIGUOUS_BRAND_WORDS` (everyday English).
- `tests/test_knowledge.py`: `_WITHOUT_MODEL_SPECIFIC["thinkingmachines"] = 1`. README counts via `scripts/update_kb_counts.py`. CHANGELOG `[Unreleased]` entry.

**Documented effort list** (`reasoning_control.efforts`: `none, minimal, low, medium, high, xhigh, max`; `default: high`; `visible: raw`; `validates` left true):
> "Thinking Machines models, such as Inkling, take a string or a number from 0.0 to 0.99. The default is 0.9. The strings map to numbers: none → 0.0, minimal → 0.1, low → 0.2, medium → 0.7, high → 0.9, and xhigh and max → 0.99."
> "A value that the model does not take returns HTTP 400, and the error message lists the values that the model accepts."
— https://tinker-docs.thinkingmachines.ai/inference/openai/chat-completions/ (read 2026-12-06)

The cookbook preset table (https://tinker-docs.thinkingmachines.ai/cookbook/inkling/thinking-effort/) lists only `none … xhigh`, with `high (default)`, and says "effort=0.0 conditions the model toward no reasoning; it does not enforce a hard no-reasoning constraint". The model card: "Setting reasoning effort to its minimum does not fully disable reasoning."

**Verdict for the issue:** `max` IS supported by the official API, but only as an alias of `xhigh` (same 0.99). The LM Studio rejection (`Supported values: none, minimal, low, medium, high, xhigh`) is a local-runtime limitation, so the profile was not changed to drop `max`.

**Gotchas for the next agent (#392, reasoning_effort detector falls back to the highest answering level):**
- With this profile, a local runtime refusing `max` is expected; the top *answering* level is `xhigh`, which is the same scalar as `max` on Tinker, so falling back to it loses nothing for Inkling. Do not treat a refused alias at the top as a substitution signal by itself.
- `none` is not "reasoning off" for Inkling: any check that expects zero reasoning tokens at `none` would false-positive. The effect check compares lowest vs top only, which is fine.
- `xhigh` and `max` are tied; a monotonicity (rho) check over all levels sees a tie at the top.
- Only Inkling-2-Mini was added. The pricing page also lists Inkling 2 Small, Inkling (retiring 2026-12-14) and Inkling-Small; the same chat-completions sentence covers their efforts, but their model cards were not read.
- `ekte kb-import --check <file>` on a packaged file warns "replaces …/… from packaged" — harmless.


### Orchestrator notes after #391
- Decision: keep `max` in the Inkling effort list (documented alias of `xhigh`, both 0.99). Local runtimes may reject it: #392/#393 must handle that gracefully.
- #398 consequence: for Inkling, `none` is documented NOT to hard-disable reasoning. A "`none` disables reasoning" check must be opt-in per profile (e.g. a KB field in `reasoning_control`, default unknown/not asserted), never assumed for every model.
- CI on PRs into the integration branch only runs a few checks (dist-contents, translations, dependency audit); the full test suite must be run locally.

### #392 reasoning_effort falls back to the highest answering level (branch `claude/umbrella-401-392-effort-fallback`)
**What changed.**
- `ekte/detectors/reasoning_effort.py`: `level_stats` adds `answered` (count of 2xx samples). New helpers `answering(levels, stats)` (ladder levels with ≥1 2xx, in order) and `failed_levels(levels, samples)` (per refused level: `level`, `status_codes`, `error_type`, `error`). `_judge`/`_deltas` contrast `live[0]` vs `live[-1]` instead of the ladder ends; `<2` answering levels → `not_assessed`, `reason: too_few_levels`. Whether the order is ranked (ρ) still depends on the WHOLE ladder length (#371): on full with a ladder of ≥3, fewer than 3 answering levels stays `not_assessed`.
- Evidence `lowest`/`top` (finding-level and `result.evidence`) are now the levels actually compared; `levels` is still the full ladder; `failed_levels` added. Compare mode (orchestrator decision): both sides are judged over the SAME levels, those that answered on both (`shared_levels` in the effect evidence, `among=` kwarg of `answering`/`_judge`/`_deltas`); `failed_levels` is recorded per side (baseline's under `baseline.failed_levels`). Fewer than 2 shared levels → baseline evidence `reason: no_shared_levels`, `baseline_compared` false, target judged alone.
- Failure advice (`_advise` → `advice.failure_advice`) now fires only when a failure decided the verdict (fewer than 2 answering levels or `too_few_levels`, or a failed sample at a compared level); a refused level outside the compared pair is evidence only.
- No SCALE label / locale change: the locale summaries already use `{top}`/`{lowest}` from evidence, so they name the compared levels automatically.
- Tests (`tests/test_reasoning_effort.py`): pure test with the issue's medians (ratio 1.54, ρ 0.6 → `scales`), detector tests for a refused `max` (deep + full), a baseline that refuses `max`, and a target that refuses `max` while the baseline answers it (both judged on `low`…`high`). The `_stats` test helper now sets `answered`.
- Docs: methodology paragraph (+7 translations); CHANGELOG `[Unreleased]` → `### Fixed`.

**Gotchas / lessons.**
- Deep's ladder is lowest + `high`, so a refused `high` on deep still has nothing to fall back to (not_assessed). Only full benefits from the fallback; deliberately not changed (deep would need to send extra levels → cost change).
- `answered` counts 2xx, not "has a reasoning median": a 2xx level without a measurable R stays in the pair and gives `not_assessed` via `judge_effect`, as before.
- Full suite: 4056 passed, 16 skipped.

**Next: #393** (a rejected effort level on a local runtime must not cap the run / the run's score). Look at how a 4xx at a refused level propagates outside this detector (e.g. `reasoning_support`, run-level failure handling, `advice.failure_advice`, any "endpoint errors" cap); `failed_levels` here is the evidence a cap rule could read to tell a refused alias from a broken endpoint.

### #393 a local runtime's refusal of a documented level does not cap the run (branch `claude/umbrella-401-393-runtime-rejection`)
**What changed.**
- `ekte/detectors/reasoning_support.py`: new SCALE row `reasoning_support.level` / `rejected_by_runtime` (Info, not counted, so neither risk nor score cap). `classify()` turns a `rejected` (no baseline) into `rejected_by_runtime` when `is_local_host(ctx.target.base_url)` (same helper `security.tls` uses). Baseline evidence still wins: a refused level is still sent to the baseline, and a baseline that accepts it makes it `dropped_by_relay`. New helpers `enumerated_levels(error, vocabulary)` (parses "Supported values: …", "one of …" lists; ≥2 known effort words, stops at `;`, sentence end or `got`) and `runtime_evidence(...)`. Finding evidence gets `runtime_evidence: local_host` and `runtime_values` (the list the error gives, when it omits the level); result evidence gets `local_host`. Own recommendation text for the new outcome.
- Tests (`tests/test_reasoning_support.py`): `enumerated_levels` parsing, SCALE row, the original run at verdict level (remote: `rejected`, risk medium, capped to 69; local 127.0.0.1 with the LM Studio error: `rejected_by_runtime`, risk clean, no cap, score 100), private hosts without a value list (192.168.x, `.lan`, localhost), remote relay with a value list stays `rejected`, local target + accepting baseline stays `dropped_by_relay`.
- i18n: 2 strings in `ekte/i18n/locales/fragments/reasoning-support/*.json` (8 languages). Methodology: new paragraph + SCALE row in `docs/guide/methodology.md` and the 7 translations. CHANGELOG `[Unreleased]` → `### Fixed`.
- Full suite: 4069 passed, 16 skipped; ruff, mypy, `check_translations.py` clean.

**Decision taken (orchestrator: confirm).** The issue proposed "local host OR an error that enumerates the supported values". Only the local-host test was implemented as the trigger; the enumeration is kept as evidence only. Reason: real vendor APIs (OpenAI "Supported values are: …", Anthropic "Input should be one of …") enumerate too, and so does the test mock, so on a remote relay the enumeration rule would turn nearly every `rejected` into Info and hide a substituted model whose vocabulary lacks the level (three existing remote-`rejected` tests broke with it). To enable it anyway, drop the `if not local: return None` early return in `runtime_evidence` and require `runtime_values`.

**Gotchas / lessons.**
- The verdict cap comes from `scoring.build_verdict`: any MEDIUM finding in a core dimension (MODEL_IDENTITY is core) gives risk medium → `RISK_SCORE_CAPS[MEDIUM] = 69`. A LOW/INFO severity never drives the risk; only HIGH/CRITICAL cap a dimension (`_CAPPING_SEVERITIES`). Use `Verdict.overall_score` / `score_cap` in tests (there is no `score` attribute).
- `tests/test_methodology_scales.py` checks every SCALE row against the English methodology and all 7 translations (status/severity/effect localized); copy the localized "Info"/"Not counted" cells from a neighbouring row.
- `MockServer._refusal` always enumerates the accepted values; to test a non-enumerating 4xx use `_answer_with(server, {level: 400})` ("status 400").
- To test a local target in the detector, `ctx.target = ctx.target.model_copy(update={"base_url": "http://127.0.0.1:1234/v1"})`; the mock transport ignores the host.

**Next: #394** (the performance probe's 128-token budget leaves reasoning models unmeasured): reasoning models spend the whole budget on thinking, so no visible tokens are measured. Look at the perf probe's `max_tokens`, how `output_limit` (`reasoning_probe.py`, #369) picks the field per vendor, and whether `reasoning_tokens` from usage can be counted toward throughput.

### Orchestrator notes after #393
- Decision: `rejected_by_runtime` triggers on local/private hosts only. An error that lists supported values is evidence, never a trigger (remote relays list values too, so it would hide a swapped model).

### #394 performance probe and reasoning models (branch `claude/umbrella-401-394-perf-reasoning`)
**What changed (design: time reasoning, never raise the budget).**
- `ekte/detectors/performance.py`: `_call` keeps, per streamed request (by `seq`, in `self._any`, reset per run), an `_AnyKind`: first token of either kind (`min(ttft_ms, first_reasoning_ms)`, as `streaming._first_ms`) and the decode rate after it counting reasoning tokens (reported output tokens, else visible tokens + `reasoning_chars / CHARS_PER_TOKEN`), via `recorder._decode_tps`. If any target probe request in the headline mode streamed reasoning deltas, TTFT/decode consistency use these values for ALL requests (metric names `FIRST_TOKEN_ANY` / `DECODE_ANY`, titles "… (reasoning included)", evidence `basis: first_token_any_kind`, `reasoning_streamed`); the summary says "p50 first token (reasoning included)" with `first_token_p50_ms` / `decode_tps_any_p50` in its evidence. Hidden reasoning with no visible token on any clean request → both checks `not_assessed` (new SCALE rows, Info, not counted; evidence `reason: reasoning_budget`, `max_tokens`), summary evidence `not_measured: reasoning_budget`. Hidden reasoning with some visible tokens → `few_samples` with the budget advice. `performance.reasoning` gets outcomes `streamed_reasoning` / `budget_spent` (own titles in `_REASONING_TITLES`); `hidden_reasoning` text kept for the case where content arrived.
- `ekte/detectors/advice.py`: `REASONING_BUDGET` (names `--performance-max-tokens`). `ekte/detectors/perf_probe.py`: two new `CONSISTENCY_TITLE` entries.
- Compatibility: no `RequestRecord`/report schema change. Per-request `ttft_ms`/`decode_tps_*` (report `performance.requests`, `ekte perf` charts, trend medians, analytics store) stay content-only, so stored runs compare as before; the reasoning-inclusive values live only in the detector's findings/evidence. Budget not raised, request count unchanged.
- i18n: new fragment `ekte/i18n/locales/fragments/perf-reasoning/*.json` (8 languages: labels, titles, recommendation, summary templates); `ekte/web/static/i18n.js` ALT templates for `performance.summary`, `performance.reasoning`, `ttft/throughput_consistency` (not_assessed). Methodology: paragraph + 4 SCALE rows (+7 translations). CHANGELOG `[Unreleased]` → `### Fixed`.
- Tests (`tests/test_performance_probe.py`): `ReasoningOnlyServer` (async SSE of reasoning deltas only, `finish_reason: length`, usage = budget as reasoning tokens): streamed → 12/12 samples, labelled; hidden → `not_assessed` + `budget_spent`. Both fail on the old code.
- Full suite: 4071 passed, 16 skipped; ruff, mypy, `check_translations.py` clean.

**Gotchas / lessons.**
- Finding titles must be literals, `IfExp` branches or a module-level dict in the SAME module looked up by subscript (`tests/test_web_locales.py::_result_titles`); `title=title` or a dict imported from another module fails. Recommendations must be `recommendation="…"` literals or constants in `advice.py` to be collected for translation.
- Localized summaries are rendered by `i18n.js` from evidence: `ALT[id]` templates first (filtered by status), then the zh/xx catalog template; a template with a missing/null placeholder is skipped. New summary shapes need evidence keys only they carry, plus a translation of the English template in a fragment.
- The mock's `_sse` builds the whole body at once; to get a measurable decode span, return `httpx.Response(content=<async generator>)` with small sleeps.
- Open point for the orchestrator: the baseline/KB throughput reference still compares content-only decode, so a reasoning model with streamed reasoning and no content gets no `performance.reference` finding.

**Next: #395** (redact home-directory paths from stored error text). Look at where error text is redacted before storage (`redact_text` in the clients, `recorder._error_text`, `errorclass`, report notes/warnings) and whether a shared helper can strip `$HOME`/`/Users/<name>`/`C:\Users\<name>` prefixes.

### Orchestrator notes after #394
- Accepted: any streamed reasoning switches TTFT/decode to the either-kind basis (consistent with the streaming detector).
- Accepted: `performance.reference` stays content-only (different basis than KB/baseline references); not extended.

### #395 home-directory paths redacted from stored text (branch `claude/umbrella-401-395-redact-paths`)
**What changed (design: extend the existing key scrubber, no parallel mechanism).**
- `ekte/utils/redact.py`: new `redact_paths(text)` (two regexes) called at the end of `redact_text`. `/Users/<x>`, `/home/<x>` and `<drive>:\Users\<x>` (case-insensitive `users`, separator `/` or one-or-more backslashes, so JSON-escaped `C:\\Users\\x\\` in raw bodies is caught; the same separator must follow the name) become `~/` (or `~` with no trailing separator). Not matched after a word char, `.` or `-`, so URL paths (`host/home/x`) stay. Idempotent.
- Because every stored upstream string already went through `redact_text` (clients' `error_message`, `redact_json` for `raw_error`, content, evidence `_body`/`error`/url/headers, `reasoning_support` evidence `error`), this covers `error_message`, `relay_error` (capability, built from `error_message`), finding summaries/evidence built from errors, and the evidence log. `perf/recorder._error_text` joins already-redacted values.
- **Decision: raw evidence bodies ARE redacted too** (request and response), same as keys there; no option. Replay stays consistent: `replay.take` runs `redact_text` over the live request body before matching the (redacted) recorded body, so both sides change alike. Only a probe prompt that itself contained a home path would stop matching an evidence file recorded before this change; no probe does (grepped `ekte/` for `/home/`, `/Users/`). `sha256`/`bytes` of a body still describe the raw bytes (as for keys). Model answers are also scrubbed (content passes `redact_text`); no detector checks for home paths in answers.
- Tests: `tests/test_redaction.py` (3 shapes, JSON-escaped, bare `/home/x`, URL untouched, idempotent, client error body + `raw_error`), `tests/test_evidence.py::test_home_paths_reach_neither_the_report_nor_the_file` (smoke audit, 500 bodies with all shapes + a `ConnectError` naming a path: report JSON and evidence file contain no user name). All 4 fail on the old code.
- Docs: new "Redaction" bullet in `docs/guide/privacy.md` + 7 translations. CHANGELOG `[Unreleased]` → `### Fixed`.

**Gotchas / lessons.**
- Orchestrator follow-up: `/var/home/<x>` (Fedora Atomic) is redacted too (optional `/var` prefix); `/root` stays (no user name). The privacy guide's evidence bullet (8 languages) now says prompts/answers are kept as they were except for removed API keys and home-directory user names.

**Next: #396** (protocol.stop: detect a stop sequence that cut the reasoning). Look at `ekte/detectors/protocol.py` stop check, how reasoning deltas/`reasoning_content` are collected in the clients, and whether the stop string appears in reasoning but not in content.

### #396 protocol.stop: a stop sequence that cut the reasoning (branch `claude/umbrella-401-396-stop-in-reasoning`)
**What changed.**
- `ekte/detectors/protocol.py`: new SCALE row `protocol.stop` / `stopped_in_reasoning` (Warning · Low, 70 pts, counted, same as `unconfirmed`). Trigger: `ok`, no content, no tool calls, `finish_reason == "stop"` and `reasoning_chars > 0`; checked before the `no_content` branch. Finding id `protocol.stop_in_reasoning`, title "Stop sequence cut the reasoning", literal recommendation (runtime applies stop to reasoning; ask it to apply stop to the answer only, or avoid stop with reasoning models there). Evidence: `finish_reason`, `reasoning_chars`, `reasoning_kinds`, `reasoning_tail` (last 160 chars, `redact_text` so #395's home-path scrub applies), `ends_before_stop` (tail's last 40 chars contain "alpha" and no "STOP"; informative only, not part of the trigger).
- The stop probe now sends `capture_raw=True` (client-side only, nothing on the wire) to read the reasoning text from the redacted raw body. New `reasoning_text(body)` in `ekte/clients/reasoning.py` (Chat `reasoning_content`/`reasoning`, Anthropic `thinking` blocks, Responses reasoning items). `CompletionOutcome` is unchanged (it still keeps no reasoning text); a client without a raw body (stream) still gets the outcome with an empty tail.
- **Decision: no retry.** Any prompt that makes the model print the stop word also makes a reasoning model think it, so a reworded retry would usually hit the same cut and costs one more call per run; the outcome is the runtime defect itself.
- i18n: new fragment `ekte/i18n/locales/fragments/stop-reasoning/*.json` (label, title, recommendation; 8 languages) and a `findings` entry `protocol.stop_in_reasoning` (title + summary template with `{finish_reason}`/`{reasoning_chars}`) in the 7 non-English main locale files. Methodology: paragraph + SCALE row (+7 translations). CHANGELOG `[Unreleased]` → `### Fixed`.
- Tests: `tests/test_protocol_stop_reasoning.py` (real OpenAI client over `httpx.MockTransport` on 127.0.0.1: the issue's reasoning tail, redaction + 160-char bound, no reasoning stays `no_content`, `finish_reason: length` not blamed, answer after reasoning still `truncated`, stub outcome without raw body, `reasoning_text` shapes). 4 fail on the old detector.
- Full suite: 4085 passed, 16 skipped; ruff, mypy, `check_translations.py` clean.

**Gotchas / lessons.**
- Clients have no `aclose()`; use `async with make_client(target, transport=httpx.MockTransport(...))`.
- The main locale JSONs hold per-finding-id `[title, summary template]` under `findings`; English has none. They round-trip exactly with `json.dumps(..., ensure_ascii=False, indent=1) + "\n"`.
- Open point for the orchestrator: 70 pts makes a local runtime's protocol score drop for a runtime defect, not a relay one; making it Info/not counted on local hosts (like #393's `rejected_by_runtime`) was not done.

**Next: #397** (the streaming detector's healthy summary shows content-only timing/chunks). Look at `ekte/detectors/streaming.py` summary/evidence and `_first_ms` (either-kind first token since #394), and the `i18n.js` ALT templates for `streaming.*`.

### Orchestrator notes after #396
- Accepted: no retry; `stopped_in_reasoning` counted (WARN/LOW) also on local hosts — it is a real runtime defect for users, unlike #393 where a parameter gap was misread as identity evidence. Rule of thumb for later agents: downgrade on local hosts only when the finding would wrongly suggest model substitution, not when it reports a defect users would hit.

### #397 streaming.healthy summary names streamed reasoning (branch `claude/umbrella-401-397-stream-summary`)
**What changed.**
- `ekte/models.py`: `CompletionOutcome.reasoning_chunk_count` (new, default 0; `chunk_count` stays content-only). Counted in all three stream loops (`ekte/clients/openai_compatible.py`, `anthropic.py`, `responses.py`) on each event that carries reasoning text (same condition that sets `first_reasoning_at`). `RequestRecord.chunk_count` (perf) untouched.
- `ekte/detectors/streaming.py`: `_healthy_summary(out)`. No streamed reasoning → today's text, unchanged. Streamed reasoning → "N content chunks (+R reasoning) over D ms; first reasoning token at X ms, first content token at Y ms." (content part dropped when there is no content token). Finding evidence gains `reasoning_chunk_count` + `first_reasoning_ms` ONLY when reasoning was streamed (so the localized ALT template does not match plain streams); `result.evidence` always gets `reasoning_chunk_count`.
- Wording: the summary gives both times separately instead of #394's "(reasoning included)" aggregate, since the issue asked for both; "content"/"reasoning" are the same words used in #394's strings.
- i18n: `ekte/web/static/i18n.js` ALT `streaming.healthy` (2 pass templates, with/without content token); new fragment `ekte/i18n/locales/fragments/stream-reasoning/*.json` (8 languages). Main locale `streaming.healthy` templates unchanged (still the plain-stream fallback).
- No methodology change: the docs describe the timing rule (already either-kind since earlier work), not the summary text. CHANGELOG `[Unreleased]` → `### Fixed`.
- Tests: `tests/test_streaming_signals.py` (issue's numbers: 233 reasoning chunks, 512/8388 ms; plain stream keeps old summary), `tests/test_reasoning_stream_timing.py` (reasoning chunk counts per client). Fail on the old code.
- Full suite: 4087 passed, 16 skipped; ruff, mypy, `check_translations.py` clean.

**Gotchas / lessons.**
- `streaming.py` tests use `SimpleNamespace` contexts and hand-built `CompletionOutcome`s (`_timed(..., **extra)`), so new outcome fields can be passed straight in.
- ALT templates are only chosen when every placeholder resolves; gate branch-specific evidence keys on the branch (omit them, do not set 0/None) to steer which template renders.

**Next: #398** (check that `none` disables reasoning). Per the orchestrator notes after #391, this must be opt-in per KB profile (e.g. a `reasoning_control` field, default unknown/not asserted): Inkling documents that `none` does NOT hard-disable reasoning, so never assume it for every model. Look at `reasoning_effort.py` (lowest level stats), the KB schema for `reasoning_control`, and `kb-import --check` validation.

### #398 effort `none` must switch reasoning off, opt-in per profile (branch `claude/umbrella-401-398-none-disables`)
**What changed.**
- KB: `ReasoningControl.none_disables: bool | None = None` (`ekte/knowledge/schema.py`; validator: error unless `none` in `efforts`, so `kb-import --check` reports `models[i].reasoning_control.none_disables`). `snapshot._RC_OMIT_WHEN_DEFAULT` gains `none_disables: None` (profiles without it keep their hash). Research prompt help in `research.py` (`_RC_HELP`).
- Bundled values: `false` for `thinkingmachines/Inkling-2-Mini` (cookbook/model card, already quoted in its notes); `true` for `glm-5.2` (notes: "none/minimal skip thinking", z.ai thinking docs = its `source`) Left `null`: Gemini 2.5 Flash/Flash-Lite (orchestrator: the KB only records the compat mapping none → budget 0, no direct quote verified today; a MEDIUM that caps at 69 needs one), OpenAI GPT-5.x/6 (no recorded statement in the KB notes; the docs hosts were not reachable from this environment) and Mistral (notes only say the thinking chunk is omitted at none). These two profiles' hashes change.
- `ekte/detectors/reasoning_probe.py`: `NONE_MAX_REASONING_TOKENS = 64`, `none_reasoning(o)` (max of reported reasoning tokens and `reasoning_chars / 4`; `None` for a failed sample or neither — the output-minus-visible estimate is deliberately not used, too coarse for 64), `judge_none(amounts, baseline)`.
- `ekte/detectors/reasoning_effort.py`: new check `reasoning_effort.none_disables` (finding id = check id): `honoured` (Pass, 100) / `ignored` (Warning · Medium, 50) / `not_assessed` (Inconclusive · Low, not counted; evidence `reason`: `no_answer` | `not_measurable` | `baseline_reasons`). `_none_check` uses the sweep's existing `none` samples (no extra call; deep's ladder starts at the lowest level, so `none` is always swept when listed). No finding at all unless `none_disables is True` and `none` is on the ladder; `result.evidence.none_disables` always records the profile value. Compare mode: a baseline whose median at none is also above 64 → not_assessed (model, not relay).
- i18n: new fragment `ekte/i18n/locales/fragments/none-disables/*.json` (labels, titles, recommendation; 8 languages) + `findings["reasoning_effort.none_disables"]` (title + summary template with `{median_reasoning}`/`{threshold}`/`{outcome}`) in the 7 main locale files. Methodology: paragraph + 3 SCALE rows (+7 translations). KB guide (+7 translations) and `docs/dev/knowledge-base.md`. CHANGELOG `[Unreleased]` → `### Added`. No report-schema change (evidence keys are not schema-pinned).
- Tests: `tests/test_reasoning_effort.py` (`none_reasoning`, `judge_none` table at the threshold edge, detector: honoured with 4 calls, issue's 506 tokens → ignored on deep and full, null/false → no finding, refused none → not_assessed, baseline reasoning at none → not_assessed), `tests/test_reasoning_control.py` (default/snapshot/hash, validator, packaged values). Fail on the old code.
- Full suite: 4108 passed, 16 skipped; ruff, mypy, `check_translations.py` clean.

**Decisions for the orchestrator.**
- Decided: Gemini 2.5 Flash/Flash-Lite back to `null` (needs a direct quote); `ignored` counted also on local hosts; no finding unless `true`.
- `ignored` is counted (Warning · Medium) also on local hosts, per the rule of thumb after #396 (a defect users would hit, not a substitution signal). CAPABILITY is one of the dimensions whose MEDIUM finding makes the risk medium, so `ignored` caps the verdict at 69 like the existing `flat`/`phantom` (MEDIUM) outcomes; the issue asked for WARN/MEDIUM, kept as is.

**Gotchas / lessons.**
- A plain (unquoted) YAML `notes:` scalar must not contain `": "`; the packaged KB then fails to load and almost every test errors.
- `tests/test_reasoning_control.py::test_validates_defaults_to_true_and_keeps_the_hash` rebuilds the "legacy" snapshot by excluding new rc fields; a new optional rc field must be excluded there too while unset.

**Next: #399** (`capability.max_output` must not warn when the model chooses to stop): look at how `capability.max_output` reads `finish_reason`/output tokens; a natural `stop` below the requested budget is the model's choice, not a relay cap; only `length` (or a cut without a stop) at a lower limit than claimed is evidence.

### Orchestrator notes after #398
- Rule: a KB assertion that can cap a verdict (MEDIUM) needs a direct, cited quote checked at the time of writing; inferred values stay `null`.

### #399 capability.max_output: a model's own stop is not a warning (branch `claude/umbrella-401-399-max-output`)
**What changed.**
- `ekte/detectors/capability.py`: new SCALE row `capability.max_output` / `chose_to_stop` (Info, not counted). New `count_ending(lines)` → `(ending, last_count, closing)`: `closing_text` (a line with a letter after the last counted line, and the last such line ends a sentence: `.!?…。！？` plus closing quotes/brackets), `cut_text` (text after the count, no sentence end), `count_only` (ends on a number continuing the count), `cut_count` (ends on a number that breaks the count, e.g. cut mid-number), `no_count`. Letter-free lines (a trailing `...`) are ignored. Trigger: not `length`, ratio < 0.25 (the two old warning branches), `finish_reason == "stop"` and `ending == "closing_text"`. The `length` path (`to_cap`/`clamped`) and the `plausible` branch are untouched.
- Evidence (non-`length` answers only, existing keys kept): `ending`, `last_count`, `closing_text` (last 160 chars, `CLOSING_TAIL_CHARS`; content is already `redact_text`ed by the client).
- i18n: new fragment `ekte/i18n/locales/fragments/max-output-stop/*.json` (label, title, ALT summary; 8 languages); `ekte/web/static/i18n.js` ALT `capability.max_output` gains an `info` template (placeholders `last_count`, `finish_reason`, `requested_max_tokens`). Main locale `capability.max_output` templates unchanged.
- Methodology: sentence in the Max output bullet + SCALE row (+7 translations). CHANGELOG `[Unreleased]` → `### Fixed`.
- Tests (`tests/test_capability_max_output.py`): the issue's answer (200 + closing sentence, stop) → `chose_to_stop`; same on a small declared max (old `stopped_early` branch); bare count / cut mid-number / cut mid-sentence / trailing `...` still `far_below` with the right `ending`; closing text without `finish_reason` stays a warning; `length` + closing text still `clamped`. 6 fail on the old code.
- Full suite: 4116 passed, 16 skipped; ruff, mypy, `check_translations.py` clean.

**Decisions for the orchestrator.**
- A bare count that ends on a complete number with `stop` (no closing remark) is still a warning: it cannot be told apart from a relay that truncates and reports `stop`. The issue's alternative "or no cut-off mid-token" alone was therefore not used as a trigger; only a complete closing sentence after the count makes it Info. Loosen in `count_ending`/the trigger if wanted.
- The probe prompt was not changed (no cost or replay change); `plausible` (≥ 25 %, Pass 90) is not touched, so a natural stop at 30 % still scores 90 while one at 10 % is not counted.

**Gotchas / lessons.**
- `tests/test_methodology_scales.py` matches the localized SCALE labels in the docs against the fragment strings; generating the doc rows from the fragment JSON avoids drift.

**Next and last: #400** (the recency probe measures the model's self-belief): label it as a self-report. Look at the recency/knowledge-cutoff probe (grep `recency` in `ekte/detectors/`), its titles/summaries and methodology text; say it reports what the model believes its cutoff is, not a measured one.

### #400 recency probe labelled as a self-report (branch `claude/umbrella-401-400-recency-self-report`)
**What changed (short-term part only).**
- `ekte/detectors/model_identity.py`: the 6 `model_identity.recency` SCALE labels start with "Self-report: the model says its training data covers / does not cover …" (inconclusive: "No KNOWN or UNKNOWN self-report to judge by."); finding titles are now "Self-reported knowledge recency …"; summaries say "The model says its training data …" and, for `consistent`/`earlier`/`corroborated`, "a self-report, not a test of what it knows". Evidence of every recency finding gains `method: self_report`. Severity, statuses, `_RECENCY_WEIGHT = 1.0`, months, prompt and request count unchanged.
- `ekte/detectors/advice.py`: new `RECENCY_SELF_REPORT` recommendation (weak evidence, weigh with other identity checks), set on `earlier`, `corroborated` and `claims_later`. `inconclusive` keeps failure advice, `baseline_also_diverged` keeps `KB_PROBE_DIVERGES_ON_BASELINE`.
- i18n: new fragment `ekte/i18n/locales/fragments/recency-self-report/*.json` (6 labels, 6 titles, recommendation; 8 languages). The 6 old recency labels were removed from `fragments/v2-scoring/*.json`; the old titles stay in `fragments/result-titles/*.json` so stored reports still translate. Summaries have no main-locale/ALT template (English only, as before).
- Methodology: one sentence in the Knowledge recency paragraph + the 6 SCALE rows (+7 translations, rows generated from the fragment JSON). CHANGELOG `[Unreleased]` → `### Changed`.
- Tests (`tests/test_model_identity_level.py`): all 6 outcomes carry "self-report" in title and summary and `method: self_report`; `earlier` has the recommendation, weight 1, LOW; SCALE labels name the self-report. 3 fail on the old code.
- Full suite: 4119 passed, 16 skipped; ruff, mypy, `check_translations.py` clean.

**Long-term follow-up (not done).** Event-based probes (ask about dated, verifiable events per month instead of "does your training data cover …") need a maintained set of facts per month; coordinate with #290 (offset calibration). A follow-up issue should be opened for it; none was opened by this agent.

**Gotchas / lessons.**
- The zh-CN methodology uses full-width parentheses around inline code (`` `x`） ``), so anchors like ``(`model_identity.recency`)`` do not match there.
