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
