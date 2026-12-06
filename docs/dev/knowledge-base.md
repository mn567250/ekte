# Maintaining the knowledge base

## Editing the knowledge base

Profiles live in `ekte/knowledge/data/<provider>.yaml`, one file per provider.
Each model carries its native context window, max output, knowledge cutoff,
tokenizer, modalities, capability flags, unsupported parameters, identity
keywords and fingerprints (see `ekte/knowledge/schema.py`). When you change a
numeric field, **cite an authoritative source** (the provider's official model
card, pricing or docs) in the pull request: a wrong value causes false positives
against honest relays. `ekte kb-import --check <file>` runs the same checks as
the user import (schema, limits, unsafe regular expressions, prompts, id
collisions).

The README and its translations state how many models and providers ship
("… model profiles from … providers"). After adding or removing one, run
`uv run python scripts/update_kb_counts.py`: it changes only those two numbers
in each README. `test_readme_kb_counts_are_current` fails until you do.

Provider-level `fingerprints` run on every model of the provider. A probe whose
expectation holds only for some models (a knowledge cutoff, a Pro-tier recall
check, a reasoning trap) belongs in those models' own `fingerprints`, or a
truthful answer from another model counts as a divergence.

Always fill `identity_keywords` with the vendor and model-family words the
model uses for itself. The identity check also counts the provider key, the
display name and the model id as the genuine brand, widened to the vendor's
other names in `VENDOR_BRANDS` (`ekte/knowledge/identity.py`, which is also the
detector's rival-brand list); the import fills empty keywords from these names
with a warning. Add a new vendor's brand words there as one group.

## Model-specific fingerprints

Most of what the identity check runs holds for every model of a vendor: the
self-identification, the provider-level fingerprints and often the knowledge
cutoff. Only a model's own pure-code fingerprints (in the model's
`fingerprints`, `pure_code_checkable: true`, `max_tokens` at most 512) can
tell it from a cheaper sibling, so a relay serving `gpt-4o-mini` for `gpt-4o`
passes everything else. The detector runs a model's own probes before the
provider's, records how many answered as `model_specific_checks`, and when
that is 0 (and no baseline or judge was used) reports
`model_identity.model_specific`: the vendor is consistent, the model was not
verified. `test_chat_profiles_without_a_model_specific_fingerprint_do_not_grow`
in `tests/test_knowledge.py` pins, per provider, how many chat profiles have
none; lower the number when you add one, it must never rise.

The knowledge cutoff needs no fingerprint: the detector asks every model whose
`knowledge_cutoff` is `YYYY-MM` or `YYYY-MM-DD` for `CUTOFF=YYYY-MM` and
compares the answer (methodology, `model_identity.cutoff`), and asks KNOWN or
UNKNOWN for months computed from it at run time (`model_identity.recency`).
Write the cutoff in that form when the provider documents the month; a vague
value ("~2025", "not officially published") switches both probes off for that
model, which is better than a guessed month.

Do not write dated cutoff or recency fingerprints: they go stale with the next
model or a corrected cutoff (#362). A test fails when a packaged fingerprint's
`prompt` or `expect_*` names a year or an English month name, unless the
probe declares `date_bound`, a reason why the date is the measurement (a
dated public fact, scoped to the models whose cutoff postdates it).

Adding a model-specific fingerprint:

1. **Find a separating behaviour** on the model's official documentation or by
   experiment: a fact, format or reasoning step the genuine model gets right
   and its cheaper siblings do not. The answer must fit in 512 tokens and be
   checkable with `expect_contains`, `expect_contains_any`,
   `expect_not_contains` or `expect_regex`. `expect_contains` and
   `expect_contains_any` match substrings; `expect_not_contains` terms match
   whole words (`helpers.contains_term`: `meta` is not in `metadata`, `qwen`
   is in `Qwen2.5`, CJK and token-like terms such as `<|User|>` still match
   inside text).
2. **Measure it against the genuine model** through the provider's own API
   (not a relay) at the probe's `temperature`, several times, and against each
   sibling you want it to separate. Keep the probe only if the genuine model
   meets the expectation every time and the siblings miss it. Never commit an
   expectation you have not measured: a wrong one makes honest relays diverge.
3. **Record the measurement** on the probe: `separates_from` lists the sibling
   ids that missed it, `verified` the ISO date of the measurement (required
   with `separates_from`). Both appear in the finding's evidence. In the pull
   request, give the provider, the model ids, the dates and the raw answers.
4. Put the probe in the model's own `fingerprints`, never in the provider's,
   and lower the model's provider in `_WITHOUT_MODEL_SPECIFIC`.

```yaml
- id: gpt-4o
  knowledge_cutoff: "2023-10"
  fingerprints:
    - id: example-separating-probe
      signal: example separating behaviour
      prompt: "..."
      pure_code_checkable: true
      expect_contains: ["..."]
      max_tokens: 64
      separates_from: [gpt-4o-mini]
      verified: "2026-11-01"
```

In compare mode every fingerprint also goes to the trusted baseline. A probe
that the baseline misses too is reported as `baseline_also_diverged` (Info, no
deduction): that is a knowledge-base bug, so fix or remove the probe.

## Reasoning control

A reasoning model (`reasoning: true`) can carry one optional block that says how
its effort is controlled on the native API and what reasoning it returns. The
reasoning detectors use it as their reference; a model without it gets no
reasoning probes (an INFO "no reference" finding), so fill it only from the
provider's official documentation.

```yaml
- id: example-reasoner
  reasoning: true
  reasoning_control:
    efforts: [low, medium, high, xhigh, max]   # accepted values, lowest to highest
    default: medium                            # level used when none is sent; null = unknown
    visible: summary                           # raw | summary | none (reasoning text returned by default)
    params:                                    # optional, only where the protocol default does not fit
      openai: reasoning_effort
    extra: {}                                  # optional body fields sent with every effort probe (native protocol only)
    validates: true                            # optional; false = the native API accepts any effort value
    none_disables: null                        # optional; true/false = the source says none does / does not switch reasoning off
    source: https://docs.example.test/reasoning
    verified: 2026-11                          # YYYY-MM the block was checked against source
```

`ReasoningControl` in `ekte/knowledge/schema.py` enforces the rules: `efforts`
non-empty, unique and lower-case; `default` one of `efforts`; `params` keys
`openai`, `responses` or `anthropic` with dotted paths of plain identifiers;
`extra` must not contain the effort path itself and is sent only on the
vendor's native protocol (`ResolvedProfile.native_protocols()`), never through
a translation layer on another one (#369); `source` an http(s) URL or
empty; `verified` `YYYY-MM`; the whole block only with `reasoning: true`.
Unknown fields are errors. The order of `efforts` matters: the reasoning
checks take it as lowest to highest, vendor-specific names included, so list
a level such as `ultra` where the vendor ranks it. `default` is informational:
no check reads it, since every probe names its level (#371).

The wire parameter per protocol is defined once, in `DEFAULT_EFFORT_PARAMS`
next to the schema: Chat Completions `reasoning_effort`, Responses
`reasoning.effort`, Anthropic Messages `output_config.effort`. A profile
overrides it in `params` only where the model differs. `KNOWN_EFFORTS`
(`none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, lowest to highest)
is the vocabulary `reasoning_support` probes refused levels from; an `efforts`
entry outside it is accepted, but the import warns about it. Import errors name
the path, e.g. `models[3].reasoning_control.default`.

Every packaged profile with `reasoning: true` has either the block or a
sentence in its `notes` that starts with `No reasoning_control block:` and says
why (no named effort levels, only an on/off switch, levels recorded without
`visible`, conflicting sources, a retired id). Fill a block only from what the
research recorded; when that is missing or ambiguous, write the sentence
instead: a wrong block raises false HIGH findings. A packaged block's `source`
is one of the provider's `sources` (official vendor documentation, never a
relay listing or aggregator), its `verified` the month of that research, and
its `efforts` use only `KNOWN_EFFORTS`. `tests/test_reasoning_control.py`
enforces all of this, so a new reasoning profile with neither fails CI.

`snapshot()` (`ekte/knowledge/snapshot.py`) leaves `reasoning_control` out while
it is `None`, so the `profile_hash` of every profile without the block stays
what it was: Monitors and Analytics group runs by that hash. Add any later
optional model field to `_OMIT_WHEN_NONE` there for the same reason; a later
`reasoning_control` field with a default goes into `_RC_OMIT_WHEN_DEFAULT`
(as `validates: true` does), so blocks that do not set it keep their hash.

`validates: false` records a vendor whose native API accepts an effort value
outside `efforts` instead of rejecting it; `reasoning_support` then reports an
accepted control value as INFO (#368). Set it only from documentation or an
observation against the vendor's own API.

`none_disables` (#398) records whether the level `none` switches reasoning
off: `null` (the default, left out of the snapshot) = not asserted, `true` =
the vendor documents it, `false` = the vendor documents that `none` still
reasons (Inkling: "does not enforce a hard no-reasoning constraint"). It is an
error without `none` in `efforts`. `reasoning_effort` judges the sweep's own
`none` samples against `NONE_MAX_REASONING_TOKENS` (`reasoning_probe.py`) only
for `true`, so the check is opt-in: never set `true` by analogy with another
model of the vendor. Packaged `true`: GLM-5.2 (z.ai thinking docs: none/minimal
skip thinking) and Gemini 2.5 Flash/Flash-Lite (the OpenAI-compatibility docs
map none to thinking budget 0, which turns thinking off on those models).

The knowledge base stores no native protocol per vendor;
`ResolvedProfile.native_protocols()` derives it from fields it already has: the
model's `tool_format` (or the provider's `default_tool_format`)
`anthropic_tool_use` means Anthropic Messages; `openai_function` with
`openai_compatible: true` means Chat Completions, plus the Responses API for
the `openai` provider; anything else (e.g. `gemini_function`) is no protocol
ekte speaks. `reasoning_support` raises `accepted_unsupported` (HIGH) only on
one of these protocols or with a same-protocol baseline that refuses the level
(#364).

### Reasoning checks: open calibration

The reasoning detectors were built and tested against the mock relay only.
These values are first estimates and should be checked against live models
before the thresholds are trusted (and adjusted, with a CHANGELOG note, if
they do not hold):

- **Puzzle difficulty.** `reasoning_channel` and `reasoning_effort` send a
  small remainder puzzle (`make_puzzle` in `ekte/detectors/reasoning_probe.py`)
  assumed to cost a few hundred reasoning tokens at `high`. Whether it does,
  and how much less it costs at the lowest level, is not measured.
- **Effect thresholds.** `EFFECT_MIN_TOP_TOKENS` (128: below it the top level
  did not need to reason, so the effect is not assessed) and `EFFECT_RATIO`
  (1.5: the top level must reason at least that much more than the lowest)
  depend on that cost; `EFFECT_MIN_RHO` (0.6, `full` only) on how monotonic
  real models are. `EFFECT_FLAT_MIN_TOP_TOKENS` (512: without a scaling
  baseline, `flat` or `weak` needs the top level to reason at least this much,
  as adaptive-thinking models may think little at any effort) and
  `EFFECT_WEAK_RATIO` (1.2: a smaller increase is `flat`, a larger one that
  misses the rule `weak`) follow from how much adaptive models vary (#367).
- **Billing ceiling.** Without a baseline or a profile `performance.decode_tps`,
  `reasoning_effort.billing` and the `reasoning_channel` timing check use
  `BILLING_CEILING_TPS` (10,000 tokens/s) as the fastest plausible reasoning
  rate: well above the fastest public hosts (about 2,000-3,000 tokens/s), so
  a fast genuine host is not judged without a measured rate (#371).
  `BILLING_NOISE_FLOOR_MS` (1 s) is the least latency noise granted before the
  time the extra tokens need at the ceiling contradicts the extra time spent
  (the samples' own spread raises it); `BILLING_MIN_DELTA` is the timing
  check's `TIMING_MIN_TOKENS` (256) (#366).
- **Anthropic effort path.** `DEFAULT_EFFORT_PARAMS["anthropic"]` is
  `output_config.effort`, confirmed against the effort guide and the Messages
  API reference (2026-12), not yet against a live call. The 5.x models think
  by default and reject `thinking: {type: enabled}` (and some `disabled`), so
  their `extra` stays empty; Opus 4.8, 4.7, 4.6 and Sonnet 4.6 think only with
  `thinking: {type: adaptive}`, which their blocks send in `extra`.

[#347](https://github.com/mn567250/ekte/issues/347) filled the blocks from the
vendors' documentation (2026-12); every other reasoning profile says in its
notes what is missing (for Gemini 3.x/4, whether the OpenAI-compatible layer
rejects `reasoning_effort: none` is not documented). Running `ekte check --suite full`
against the official APIs of the models with a block is the natural next step
to record what these checks see.

## Tokenizer factors

The context-window probe sizes its haystacks in real tokens, but ekte only
has a stdlib heuristic count. `FILLER_REAL_PER_HEURISTIC` in
`ekte/utils/tokenize.py` holds, per `tokenizer:` value of the profiles, how
many real tokens the probe's filler counts per heuristic token; a family
without an entry uses 1.2. The entries are data measured offline, never a
run-time tokenizer import. When you add a tokenizer family whose tokenizer is
published on Hugging Face, or a family's tokenizer changes, add its sources
(repository and pinned revision) to `SOURCES` in
`scripts/measure_tokenizer_factors.py` and run it in a separate virtual
environment (it needs `tokenizers` and `huggingface_hub`, which are not ekte
dependencies, and network access to huggingface.co):

```bash
python -m venv /tmp/tokvenv
/tmp/tokvenv/bin/pip install -e . tokenizers huggingface_hub
/tmp/tokvenv/bin/python scripts/measure_tokenizer_factors.py --cache-dir /tmp/tok-cache
```

It only loads `tokenizer.json` with the `tokenizers` library (no repository
code). A gated official repository is measured through an ungated mirror whose
file must have the same SHA-256 (`same_as`); a tokenizer published only as
tiktoken files is measured through a conversion that must match the official
vocabulary and split pattern (`tiktoken_of`). Copy the printed factor and
spread into the table with a comment naming the sources and revisions, and
list the change in `CHANGELOG.md`: it changes probe sizes. The script is not
run in CI. `--latest` re-measures the repositories' current revisions.

## Keeping the knowledge base current

Provider and model data ages quickly, and every verdict depends on it, so ekte
is honest about how old it is. Each packaged provider profile carries
`last_verified`, the date its data was last checked against the provider's
documentation. The oldest of these dates is the **knowledge-base date**: it is
stored in every report (`knowledge.kb_date`), shown by `ekte kb` and in the
Markdown, HTML and PDF reports, and exposed by `ekte kb --json`. When it is
older than `STALE_AFTER_DAYS` (180 days, in `ekte/knowledge/freshness.py`),
the report gets a warning that points to updating ekte or adding your own
entries. The warning never changes the verdict.

The update process:

- **Sources.** Only official provider pages: the model list and model cards,
  pricing and limits pages, the deprecation and retirement notices and the
  release notes. Record the link in the pull request.
- **Who.** The maintainers. Anyone can propose a change with the
  "Knowledge base update" issue form (provider, model id, change, source link
  and its date) or a pull request.
- **How often.** At least once before every minor release, and in an
  out-of-band patch release when a major model change happens (a flagship
  launch, a retirement, a renamed model id). The release checklist includes it.
- **Review.** A pull request that changes `ekte/knowledge/data/*.yaml` needs a
  cited source for every changed value and a second pair of eyes, and
  `ekte kb-import --check` must pass. Set `last_verified` on a provider only
  after you have checked the whole provider file, not just the lines you
  changed.
- **Changelog.** Every change to the bundled data is listed in `CHANGELOG.md`,
  because it can change verdicts.
