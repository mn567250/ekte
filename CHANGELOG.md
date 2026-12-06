# Changelog

All notable changes to **ekte** are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html); which surfaces
the version number protects, what counts as breaking and how features are
deprecated is defined in the [stability and compatibility policy](docs/reference/stability.md).

ekte has three eras:

- **0.30.0 and later: ekte.** Published on PyPI as `ekte`, developed at
  [mn567250/ekte](https://github.com/mn567250/ekte).
- **0.21.0: the fork era.** Everything the fork
  [mn567250/zing-audit](https://github.com/mn567250/zing-audit) added to zing
  after 0.11.0, in one version. It was never published to PyPI; the fork's
  pull requests are linked in its topic headings.
- **0.1.0 – 0.11.0: zing.** Developed by the zing contributors at
  [cenbonew/zing](https://github.com/cenbonew/zing) and published on PyPI as
  `zing-audit`.

## [Unreleased]

### Added

- **Upgrade fixture for 0.37.0.** `tests/fixtures/upgrade/v0.37.0/` is a data
  directory written by the released 0.37.0 from PyPI (`history.db` schema 18):
  history with a run re-scored in place and a refused re-score, monitors with
  stored and unstored keys, and your own knowledge-base entries. The upgrade
  tests open it with the current code and require it to be present.

## [0.37.0] - 2026-12-06

ekte now verifies reasoning models instead of only excusing them. Three
detectors check that the effort parameter reaches the model, that a reasoning
model really reasons and that higher effort adds reasoning (#339); they run
for the 47 knowledge-base profiles with a new `reasoning_control` block. A
review of local reasoning models (#401) fixed the checks that misread a local
runtime's limits as relay tampering, and a knowledge-recency probe derived
from each profile's cutoff replaces the date-pinned cutoff fingerprints
(#362). The web UI gets a Jobs page for everything that is running (#327) and
one table component for every table (#320). No on-disk format changes.

**Upgrading.**

- No migration: `history.db`, the report, evidence and webhook schemas are
  unchanged from 0.36.0.
- Verdicts can change for reasoning models with a `reasoning_control` profile
  (new checks in `standard` and up), for profiles with a cutoff month (the
  recency probe), and for ids that now resolve to a profile (Inkling-2-Mini,
  Cohere Embed 5 and v3). The short claims `coh` … `cohere` no longer pick
  `command-a-03-2025`. `ekte check --fail-under` / `--fail-on-risk`, monitor
  thresholds and alerts can trigger where 0.36.0 passed.
- Every packaged reasoning profile has a new `profile_hash`, so Monitors and
  Analytics start a new group for them.
- Re-scoring a run recorded before this release leaves the new checks
  inconclusive and keeps every other result.
- The Audit and Monitors pages lost their "Running" tabs and the Audit page
  its stepper: running and queued work is on the new Jobs page (`/jobs`).

### Added

- **`reasoning_effort.none_disables`: effort `none` must switch reasoning off
  where the profile says so** ([#398](https://github.com/mn567250/ekte/issues/398)).
  New optional `reasoning_control.none_disables` knowledge-base field (`null`
  by default: not asserted; an error without `none` in `efforts`; left out of
  the profile snapshot while unset, so other profile hashes stay the same).
  Only for `true` does `reasoning_effort` judge the `none` samples its sweep
  already sends (no extra request): a median above 64 reasoning tokens
  (reported, or visible reasoning characters / 4) is `ignored`, a Medium
  warning (50 pts); at most 64 is `honoured`; no measurable answer, or a
  baseline that reasons at `none` too, is not assessed. Set to `false` for
  Inkling-2-Mini (documented not to hard-disable reasoning) and `true` for
  GLM-5.2 (documented: none skips thinking); both profile hashes change.

- **Knowledge base: Thinking Machines Lab, `thinkingmachines/Inkling-2-Mini`**
  ([#391](https://github.com/mn567250/ekte/issues/391)). New provider file
  `thinkingmachines.yaml` with one profile (aliases `Inkling-2-Mini` and the
  Tinker ids `:peft:262144`, `:peft:65536:free`), sourced from the official
  model card and the Tinker docs: 1M-token context, text and image input,
  post-training knowledge cutoff 2026-09-26, and a `reasoning_control` block
  with the documented `reasoning_effort` strings `none, minimal, low, medium,
  high, xhigh, max` (default `high`; `max` is an alias of `xhigh`, both 0.99 on
  Tinker's scalar scale; `none` does not fully disable reasoning). Endpoints
  serving this id now resolve to a profile, which can change verdicts. A
  local runtime that rejects `max` (seen with LM Studio) is narrower than the
  documented API. `VENDOR_BRANDS` gains the Thinking Machines group
  (`inkling` is an ambiguous brand word).

- **Knowledge base: Cohere Embed 5 profiles (`embed-v5.0-pro`,
  `embed-v5.0-fast`)** ([#383](https://github.com/mn567250/ekte/issues/383)).
  Both ids now resolve, so an embedding audit of them compares the returned
  vectors with the default 2,048 dimensions (256, 512, 768, 1,024 or 1,536
  when an output dimension is requested) instead of running without a
  profile; this can change verdicts for those ids. A bare `embed-v5.0` stays
  unresolved rather than picking a tier. No Bedrock aliases: Cohere does not
  list Embed 5 on Amazon Bedrock. The two tiers share an embedding space and
  vector lengths, so a relay serving Fast for Pro (or the reverse) passes the
  dimension check; the profiles note this limit.

- **Model identity: a knowledge-recency probe derived from the profile, and no
  more date-pinned cutoff fingerprints**
  ([#362](https://github.com/mn567250/ekte/issues/362)).
  - New check `model_identity.recency`: for every profile whose
    `knowledge_cutoff` names a month C, the model is asked KNOWN or UNKNOWN
    (prompt `model_identity.recency` in `ekte/prompts/en.json`, a `{{month}}`
    placeholder, three wordings chosen by the run nonce) for C − 6 and C + 9
    months, computed at run time; the nonce moves each up to 2 months further
    away. KNOWN before and not KNOWN after passes; UNKNOWN before is a LOW
    warning deducting like a fingerprint of weight 1, MEDIUM when the baseline
    answers KNOWN, Info when the baseline does not know it either; KNOWN after
    is Info; an answer that is neither is inconclusive. Never HIGH, and it does
    not count toward the two-divergence aggregate (it repeats the cutoff
    probe's evidence). The offsets are named constants
    (`RECENCY_BEFORE_MONTHS`, `RECENCY_AFTER_MONTHS`) and **first-estimate
    defaults, not yet calibrated** against genuine models; calibration is
    tracked in [#290](https://github.com/mn567250/ekte/issues/290) (section 4).
  - Profiles without a cutoff month (a year only, or an estimate) run neither
    cutoff check and send nothing new; their scores are unchanged. A re-score
    of a run recorded before this probe skips it, so its verdict stays.
  - Removed the date-pinned fingerprints: DeepSeek's provider-level
    `knowledge-cutoff` (its `expect_regex` failed an honest model with a 2026
    cutoff), Anthropic's `knowledge-cutoff-recall` and the eight Gemini
    `knowledge-cutoff` probes. The Moonshot and GLM recency prompts are now
    judge-only prose without fixed dates or versions. The OpenAI election
    fact keeps its date and says why in the new fingerprint field
    `date_bound`.
  - A test fails when a packaged fingerprint's `prompt` or `expect_*` names a
    year or month without `date_bound`; the research prompt tells
    contributors to set `knowledge_cutoff` instead of writing dated probes.
    `date_bound` is left out of profile snapshots while unset, so profile
    hashes stay the same.
  - With a cutoff month in the profile the identity score's weights now
    include the recency probe, so one diverging check deducts a slightly
    smaller share than before. Gemini has five more chat profiles without a
    model-specific fingerprint: the removed cutoff probes expected the same
    month on every Gemini model and never told siblings apart.

- **Knowledge base: Cohere Embed v3 models and their Bedrock aliases**
  ([#104](https://github.com/mn567250/ekte/issues/104)).
  Embedding audits now check for 1,024 dimensions when the claimed model is
  `embed-english-v3.0`, `embed-multilingual-v3.0`, or either Bedrock alias
  (`cohere.embed-english-v3`, `cohere.embed-multilingual-v3`). Both models
  accept text or image input, with a limit of 512 tokens per text.
  The short claims `coh` through `cohere` previously selected
  `command-a-03-2025`. Each of those prefixes now matches multiple profiles,
  so an audit using one of them runs without a model profile.

- **Reasoning audit: ekte now verifies reasoning models instead of only
  excusing them** ([#339](https://github.com/mn567250/ekte/issues/339):
  [#340](https://github.com/mn567250/ekte/issues/340)–[#346](https://github.com/mn567250/ekte/issues/346)).
  Three detectors in existing dimensions; no new dimension, weight or UI
  change. They run only for a reasoning model whose knowledge-base profile has
  a `reasoning_control` block; any other model gets an informational "no
  reference" finding, no request and no score, so existing scores are
  unchanged (an end-to-end test pins a full audit of a reasoning profile
  without the block to the scores recorded before the detectors existed).
  Documented in the suites, knowledge-base and methodology guides in every
  language, including the trick mapping: `downgrade.reasoning-collapse` now
  has a dedicated check.
  - **`reasoning_support`** (Model identity, `standard` and up): an invalid
    control value shows whether the effort parameter reaches a validating
    endpoint, then every effort level is sent and compared with the levels the
    claimed model accepts. A level the claimed model refuses that is accepted
    on two calls, behind an endpoint that rejected the invalid value, is HIGH;
    a relay that strips the parameter is a low warning. Review follow-ups
    ([#363](https://github.com/mn567250/ekte/issues/363),
    [#364](https://github.com/mn567250/ekte/issues/364),
    [#368](https://github.com/mn567250/ekte/issues/368)): a 408, 425 or 429
    counts as no response, never as a refusal; the control counts as validated
    only when a supported level was accepted with the same body; without a
    validated control no accepted level is counted, so a stripping relay is
    scored on the control alone; HIGH needs the vendor's native protocol (derived
    from the profile's tool format: Anthropic Messages for Claude models, Chat
    Completions for OpenAI-compatible vendors, plus Responses for OpenAI) or a
    same-protocol baseline that refuses the level, and is otherwise capped at a
    medium warning (`accepted_unsupported_translated`).
  - **`reasoning_channel`** (Model identity, `deep` and up): a small puzzle
    whose numbers change with every run is sent twice at high effort. No
    reasoning signal in either sample (no reasoning tokens, no reasoning text,
    no output tokens far above the visible answer) is HIGH, a non-reasoning
    substitute; reasoning text from a model whose native API returns none is
    HIGH; expected text that is missing is a low warning. A failed sample is
    never scored as a collapse. Review follow-ups
    ([#365](https://github.com/mn567250/ekte/issues/365),
    [#370](https://github.com/mn567250/ekte/issues/370)): unexpected text is
    HIGH only when both samples return raw text (its length at least a quarter
    of the claimed reasoning tokens, or a raw-only channel of the native
    protocol); summary-sized text or text in one sample is informational
    (`summary_text`). Reasoning tokens claimed faster than 3× the baseline's or
    the profile's decode rate (else 10,000 tokens/s, well above the fastest
    known hosts, so a fast genuine host is not judged without a measured rate,
    [#371](https://github.com/mn567250/ekte/issues/371)) are not credited:
    presence becomes a medium warning (`implausible`), never PASS or HIGH. The puzzle
    and the `reasoning_support` probe vary their wording (and the puzzle its
    answer keyword) with the run nonce, so no fixed text marks them. The
    puzzle answer stays unscored, with the reason documented.
  - **`reasoning_effort`** (Capability claims, `deep` and up and
    `custom -D capability`): the run's puzzle is sent twice at the lowest
    supported effort and at `high` (every supported level on `full`), one
    request at a time. Higher effort that adds no reasoning (at least 1.5× the
    tokens and more time; on `full` also a rank correlation of at least 0.6)
    is a medium failure, the parameter dropped or pinned. Reported reasoning
    tokens that grow without the time to produce them (faster than 3× the
    profile's decode rate, the baseline's rate, or 10,000 tokens/s) are a
    medium billing failure, but only when the missing time exceeds the latency
    noise (the spread between a level's samples, at least 1 s), so a fast host
    with queueing jitter is not called padded; reasoning that grows without
    taking longer is not assessed rather than flat. A puzzle answered with
    little reasoning at every level is not assessed, never flat, and `flat`
    needs at least 512 reasoning tokens at the top level, since
    adaptive-thinking models may think little at any effort; a small increase
    (at least 1.2×, or out of order on `full`) without a baseline is only a
    `weak` warning. These thresholds are uncalibrated first estimates
    (#290, #366, #367). On `full` the levels follow the profile's own order
    (a vendor-specific level where the vendor ranks it), and the rank
    correlation needs at least three levels with a median, else the effect is
    not assessed (#371). It is the slowest of the three: 4
    requests on `deep`, two per supported level on `full`, each allowed 8,192
    output tokens.
  - In compare mode each detector repeats its decisive probes on the baseline
    and sets `baseline_compared`, so a stale reference cannot raise a HIGH.
  - **Knowledge base:** the optional `reasoning_control` block records the
    effort levels a model's native API accepts, its default level, whether the
    native API returns raw, summarised or no reasoning text, and, where needed,
    the request path of the effort parameter, and with `validates: false` that
    the vendor accepts an invalid effort value (then an accepted control is
    informational; a baseline that accepts it too has the same effect). Profiles
    that leave `validates` out keep their profile hash. The research prompt explains it,
    the import checks it (errors name the field path; an unknown effort name is
    a warning), and profiles without it keep their profile hash, so Monitors
    and Analytics history is not split. 46 packaged profiles have the block
    (see the next entry).
  - **Knowledge base: `reasoning_control` for the packaged profiles**
    ([#347](https://github.com/mn567250/ekte/issues/347)), checked against
    the vendors' documentation in 2026-12: 46 of the 128 reasoning profiles
    have the block (OpenAI 17, Anthropic 13, GLM 3, Mistral 3, Gemini 3, xAI 3,
    DeepSeek 2, Moonshot 2). The other 82 say in their notes why they have none (only an
    on/off thinking switch or a token budget, no first-party effort control,
    a retired id, or docs that leave the accepted values open, as for Gemini
    3.x/4 and grok-4.3), so their
    reasoning checks still report "no reference". A test fails CI for a
    reasoning profile with neither. Corrections found on the way: Sonnet 4.6
    takes `max` and Opus 4.5 does not; GPT-5.6 Terra and Luna take `max`;
    GPT-5.4/5.2/5.1 default to `none`; `mistral-medium-3-5` is a reasoning
    model; qwen3.7-plus and qwen3.6-plus think by default; the GPT-5.x/6
    reasoning models and Kimi K3 / K3.1 Pro list the sampling parameters they
    refuse in `unsupported_params`. The Anthropic effort path
    `output_config.effort` is confirmed. Knowledge base follow-ups from
    [#104](https://github.com/mn567250/ekte/issues/104): Command R context,
    output and cutoff, the Arcee and Nous base URLs, and the knowledge-cutoff
    probe for GPT-6 Sol and Luna. Every packaged reasoning profile's notes
    changed, so did its profile hash: Monitors and Analytics start a new
    group for them.
  - **Clients:** a request can name an effort level, which each protocol's
    client sends where that API expects it (or where `reasoning_control` says),
    never dropped when a relay refuses it; every call records how many
    characters of reasoning text came back and on which channels. Requests that
    name no level are sent exactly as before. The `performance` detector still
    sends no effort level.
    Protocol-specific fields stay on their protocol
    ([#369](https://github.com/mn567250/ekte/issues/369)): the profile's
    `extra` fields (Anthropic's `thinking`, DeepSeek's) go out only on the
    vendor's native protocol, never through a translation layer, and the
    reasoning probes send their output limit as `max_completion_tokens` on Chat
    Completions only for a model that refuses `max_tokens` (OpenAI's reasoning
    models), otherwise as `max_tokens`, so a strict non-OpenAI vendor no longer
    rejects every probe.
  - `ekte check --dry-run` counts the three reasoning detectors' requests from
    the claimed model's profile (#371): `reasoning_support` the control, every
    level including vendor-specific ones and a possible repeat of each level the
    model refuses; `reasoning_effort` two per ladder level; the baseline's
    requests in compare mode; none without a `reasoning_control` reference. A
    test counts them against the mock relay. Re-scoring a run recorded before these detectors leaves them
    inconclusive (`replay.missing`) and every other result unchanged.
  - For developers: the mock relay can serve a reasoning model (accepted
    effort levels, reasoning tokens and text per level, thinking time on a
    virtual clock) and misbehave like a relay that strips, pins or fakes the
    effort or serves a non-reasoning substitute, on Chat Completions,
    Anthropic Messages and Responses alike
    ([#358](https://github.com/mn567250/ekte/issues/358)); the three
    reasoning detectors are tested end to end on each protocol. With
    `known_fields` it is a strict relay that answers an unknown request field
    with a 422 (#369).
  - **Known limitations, to verify against live models:** the puzzle's
    reasoning cost at low and high effort is not calibrated on a real model
    (the 128-token floor for a usable top level and the 1.5× effect ratio are
    first estimates), nor is the 10,000 tokens/s fallback ceiling of the
    billing check; the Anthropic effort path `output_config.effort` comes from
    the API reference, not a live call. `gemini-2.5-pro` no longer lists
    `none`: it cannot turn thinking off (thinking budget at least 128), and the
    compatibility layer maps `none` to a budget of 0 (#371). `reasoning_control`
    `default` is informational (no check reads it), and `efforts` must keep the
    vocabulary levels lowest to highest. See
    [Reasoning checks: open calibration](docs/dev/knowledge-base.md#reasoning-checks-open-calibration).
- **A Jobs page for everything that is running** ([#327](https://github.com/mn567250/ekte/issues/327)).
  `/jobs` lists every running and queued audit and monitor run in one list,
  running ones first, each with an Audit or Monitor badge, its progress,
  **Watch live**, **Open monitor** and **Cancel**. A queued run names the run
  it waits for and links to it (audits and monitor runs of one relay take
  turns), and runs that failed, which save no report and never reach
  History, are listed under **Failed recently** until you dismiss them. The
  **Jobs** link in the header counts the runs that are running right now, on
  every page. `/api/jobs` (and `GET /api/v1/jobs/{id}`) answer the new field
  `blocked_by` for a queued job: the job ids of the runs it waits for.

- **One table component for the web UI** ([#320](https://github.com/mn567250/ekte/issues/320)).
  Every table is drawn by `v2/datatable.js` (`EkteTable`): a caption and a
  focusable, named scroll box for each, so wide tables scroll by keyboard and
  screen readers list them by name. Tables sort by their columns where it
  helps, filter their rows and choose their columns, with the view in the
  URL and no new request.
  - The Accessibility page's test steps sort by every column (step numbers
    part by part, results worst first) and keep their filters and sort in a
    copied link ([#322](https://github.com/mn567250/ekte/issues/322)); a
    step's test names sit behind a "Show N tests" disclosure, one per line,
    wrapping only between words ([#319](https://github.com/mn567250/ekte/issues/319)).
  - The performance tables of a report and the live panel, and a check's
    attributes, get the same caption and scroll box; a report's per-request
    table sorts, the live one does not ([#323](https://github.com/mn567250/ekte/issues/323)).
  - Analytics' "More columns" chips are now a **Columns** dropdown, the same
    multi-select as the relay and model filters (`v2/multiselect.js`,
    [#324](https://github.com/mn567250/ekte/issues/324)).
- **Upgrade fixture for 0.36.0** ([#311](https://github.com/mn567250/ekte/issues/311)).
  `tests/fixtures/upgrade/v0.36.0/` is a data directory written by the
  released 0.36.0 from PyPI (`history.db` schema 18). Besides history,
  monitors with stored and unstored keys and your own knowledge-base entries,
  it holds a run re-scored in place (audited by 0.35.0, with its verdict
  before the re-score) and a run whose re-score was refused, with its reason
  in `history_rescore`. The upgrade tests open it with the current code and
  check that the re-score data survives. `scripts/make_upgrade_fixture.py`
  writes these two runs for 0.36.0 and later.
- **The READMEs' model and provider counts are checked**
  ([#385](https://github.com/mn567250/ekte/issues/385)). Every README states
  the bundled knowledge base's size; `scripts/update_kb_counts.py` sets those
  two numbers in all 8 languages from the packaged profiles (`--check`
  verifies), and `test_readme_kb_counts_are_current` fails, naming the file and
  the command, when a knowledge-base change leaves one out of date. CI only
  checks; it never writes.

### Changed

- **The knowledge-recency check says it is a self-report** ([#400](https://github.com/mn567250/ekte/issues/400)).
  `model_identity.recency` asks the model whether its training data covers a
  given month, so it measures what the model believes about its cutoff, not
  what it knows: a reasoning model guessed "likely 2024/2025" and answered
  UNKNOWN for a month well inside its documented cutoff. Its titles, summaries
  and scale labels now say "self-report", the `earlier`, `corroborated` and
  `claims_later` findings get a recommendation to treat it as weak evidence,
  and the evidence gains `method: self_report`. Severity and weight (1) are
  unchanged. Probes about dated, verifiable events are a later follow-up
  ([#290](https://github.com/mn567250/ekte/issues/290)).

- **Knowledge base follow-ups from the reasoning audit** ([#339](https://github.com/mn567250/ekte/issues/339),
  [#104](https://github.com/mn567250/ekte/issues/104)). Liquid AI gets its
  first-party base URL `https://api.liquid.ai/openai/v1` (OpenAI-compatible,
  per Liquid's API reference) and the API id `lfm2.5-24b-a2b` as an alias.
  IBM watsonx.ai keeps one regional hint and `openai_compatible: false`: its
  native chat API needs a project or space id and an IAM token, and the
  OpenAI-shaped Model Gateway only forwards to tenant-configured providers.
  From the vendors' own model cards, Gemma 4 (31B, 26B-A4B, E4B) and Arcee
  Trinity Mini are now `reasoning: true`; every other open-weight flag was
  confirmed. grok-4.3's reason for having no `reasoning_control` block now
  names the conflict between xAI's model page and reasoning guide. Mistral and
  xAI still publish no max output, and Mistral no cutoff, so those stay
  unknown. These profiles get a new `profile_hash`.

- **No more "Running" tabs on the Audit and Monitors pages** ([#327](https://github.com/mn567250/ekte/issues/327)).
  Both lists moved to the Jobs page, so the Audit page is one card (form,
  scan and report) and the Monitors page one list of monitors; a
  monitor card still shows its own run state and progress. **Continue in
  background** and the Audit page's notice point to the Jobs page.

- **No more stepper on the Audit page** ([#329](https://github.com/mn567250/ekte/issues/329)).
  The progress line above the audit card (Configure, Scan, Report) is gone:
  each view already says where you are, and a report opened from History
  no longer shows Configure and Scan as done. Screen readers still get one
  named region and a focused heading per view.

### Fixed

- **Accessibility: findings of the 0.37.0 LLM review of the texts.** On the
  Accessibility page, each step's "Show N tests" button now names its step for
  screen readers ("Show 4 tests: 9.1.1.1 Non-text Content"; the visible label
  is unchanged), so the buttons of different steps are told apart (9.2.4.6).
  German and French now call a monitor "Überwachung" and "surveillance"
  everywhere, as their navigation and Monitors page already did; "Monitor" and
  "moniteur" were left in the Jobs page's badge and **Open monitor** button, the
  monitor-filter links and counts, the run-window and forecast hints, the
  knowledge-base pin note and the user guide. Norwegian's run-window hint
  says "overvåking" like the rest of its page.

- **`capability.max_output` no longer warns when the model chooses to stop**
  ([#399](https://github.com/mn567250/ekte/issues/399)). A model that counted
  to 200 and closed with "I can continue in another message, but a single
  reply cannot contain infinitely many integers." (`finish_reason: stop`, ~10 %
  of the request) got "Output stopped early", a Low warning that cost 15
  points. A `stop` below a quarter of the request whose count is followed by a
  complete closing sentence is now `chose_to_stop` (Info, not counted). A bare
  count, one that ends mid-number or mid-sentence, any other finish reason, and
  a `length` cut-off well below the cap (`clamped`) are judged as before. The
  evidence gains `ending` (`closing_text`, `cut_text`, `count_only`,
  `cut_count`, `no_count`), `last_count` and `closing_text` (last 160
  characters) on answers that did not stop with `length`.

- **The healthy streaming summary names streamed reasoning**
  ([#397](https://github.com/mn567250/ekte/issues/397)). With a reasoning
  model the summary read "100 chunks over 11575 ms, first token at 8388 ms",
  although the check timed the first token of either kind (the reasoning, at
  512 ms) and the stream also carried 233 reasoning chunks. It now reads
  "100 content chunks (+233 reasoning) over 11575 ms; first reasoning token at
  512 ms, first content token at 8388 ms.", and the evidence gains
  `reasoning_chunk_count` (and `first_reasoning_ms` on the finding). Streams
  without reasoning keep the old text.

- **`protocol.stop` reports a stop sequence that cut the reasoning**
  ([#396](https://github.com/mn567250/ekte/issues/396)). A local runtime that
  applies `stop` to the model's reasoning ended the response at the stop word
  the model quoted while planning, with no answer and `finish_reason: stop`;
  the check called that inconclusive ("no content"). It is now its own outcome,
  `stopped_in_reasoning` (warning, low, 70 pts), with the last 160 characters
  of the reasoning as evidence (home-directory user names removed) and a
  recommendation. The probe is not repeated.

- **Home-directory paths no longer leak into reports and evidence files**
  ([#395](https://github.com/mn567250/ekte/issues/395)). A local server's
  traceback in an error was stored verbatim, including the operator's user
  name. The shared scrubber that already removes API keys (`redact_text`) now
  also shortens `/Users/<name>/`, `/home/<name>/`, `/var/home/<name>/` and `C:\Users\<name>\`
  (any drive, `/` or JSON-escaped backslashes) to `~/`. It therefore applies
  wherever keys are scrubbed: error messages and their summaries and evidence
  (`error_message`, `relay_error`, the reasoning-support `error`), raw error
  bodies, and the evidence file's request/response bodies and `error` fields.
  URL paths such as `host/home/x` are left alone. Replay and re-score keep
  working: recorded request bodies and live ones are redacted the same way
  before they are matched. Documented in the privacy guide.

- **The performance probe measures reasoning models that spend the budget on
  thinking** ([#394](https://github.com/mn567250/ekte/issues/394)). With a
  128-token budget a reasoning model can stream nothing but reasoning, which
  left `performance.ttft_consistency` and `performance.throughput_consistency`
  with no usable sample. When the target streams its reasoning, both are now
  timed from the first token of either kind (reasoning or content) and the
  decode rate counts the reasoning tokens; the findings are titled "(reasoning
  included)", carry `basis: first_token_any_kind`, and the summary names the
  values as such. When the reasoning is hidden and no visible token arrived,
  both checks report `not_assessed` (Info, not counted) naming the
  `--performance-max-tokens` budget. `performance.reasoning` no longer claims
  TTFT is the time to a visible token when none arrived: new outcomes
  `streamed_reasoning` and `budget_spent`. The budget is not raised and no
  request is added; the per-request `ttft_ms` and `decode_tps_*` in
  `performance.requests` (and the `ekte perf` charts and analytics) stay
  content-only, so stored runs compare as before.

- **A local runtime refusing a documented effort level no longer caps the run**
  ([#393](https://github.com/mn567250/ekte/issues/393)). Without a baseline,
  `reasoning_support.level` now reports a level the knowledge base lists that a
  host on this machine or a private network (the `security.tls` test) refuses
  with a 4xx as `rejected_by_runtime` (Info, not counted), with the values the
  error lists as evidence, and a recommendation that fits a local runtime. It no
  longer raises the risk to medium nor caps the score at 69 (a local LM Studio
  refusing `max` for Inkling-2-Mini: 95.3 capped to 69/D). A remote relay keeps
  `rejected` (Warning · Medium), even when the error lists the values it takes,
  and a baseline that accepts the level still makes it `dropped_by_relay`.
- **`reasoning_effort` judges the levels that answered** ([#392](https://github.com/mn567250/ekte/issues/392)).
  A refused effort level (e.g. `max` on a local runtime that lacks the
  alias) no longer leaves the effect and billing checks not assessed: they
  compare the highest and the lowest level with at least one 2xx sample (in
  compare mode, on both the target and the baseline, so both sides are judged
  over the same pair), and the findings name those levels. Refused levels stay
  in the evidence per side (`failed_levels`, with status codes and error). Can change verdicts from not assessed to a scored outcome.

- **Knowledge base: `embed-v4.0` accepts images, not only text** ([#384](https://github.com/mn567250/ekte/issues/384)).
  The Cohere profile now lists `modalities: [text, image]`, as Cohere's model
  table gives "Text, Images, Mixed texts/images (i.e. PDFs)", and its notes
  cite that table with the date checked. Like the other image-capable
  embedding profiles it does not list `pdf`. Verdicts do not change:
  embedding audits read only `embedding_dimensions`, and the chat `vision`
  detector does not apply to an embedding model.

- **Web UI: three tables no longer override the shared Table style** ([#388](https://github.com/mn567250/ekte/issues/388)).
  The performance panel's "By prompt size" table filled only part of its
  frame, because `perf.js` injected its own width and wrapping rules. They are
  gone. A report check's "Show all" table split its column labels inside words
  ("ATTRIB / UTE"). Column labels now break only between words, whatever the
  container sets. The pinned first column of an open Analytics "Show as
  table" was lighter than the rest of the table. The pinned column is now
  `.tbl.pin1` in `ekte.css`, and it and the scroll box's edge covers paint the
  background of the box around the table. `tests/test_web_components.py`
  fails on table rules in a script or a page's own pinned column;
  `tests/a11y/test_tables.py` checks each table's width against its frame,
  its column labels and its pinned column's background.

- **`reasoning_channel` no longer calls an encrypted reasoning block unexpected text** ([#358](https://github.com/mn567250/ekte/issues/358)).
  An Anthropic answer whose reasoning came back only as a `redacted_thinking`
  block was judged "reasoning text where the native API returns none", a HIGH
  finding, although the block carries no text. Only readable reasoning text
  counts now; the block still counts as reasoning present (no false
  collapse) and as reasoning returned in its native form (not "stripped").

- **Offsets, select arrows and column widths use the spacing scale too** ([#349](https://github.com/mn567250/ekte/issues/349)).
  Focus-ring offsets, popover and tooltip gaps, icon nudges, the arrow in
  every select, and the minimum widths of grid columns and wrapping rows now
  come from the spacing scale, like margins and padding already do. A
  select's arrow now sits the same distance from its text in every
  dropdown. Column minimums were rounded up to the next 16 px, so a few
  rows wrap a little earlier. History's per-run buttons (re-run, schedule,
  delete) are 32 px squares, the compact control size, instead of 36 px.
  The repository check now covers these properties as well.

- **On a phone, the buttons of an action row span the full width** ([#337](https://github.com/mn567250/ekte/issues/337)).
  Below 600 px, every button in an action row is a full-width row of its own,
  for example "Activate monitor", "Delete" and "Run now" on a monitor card.
  They keep their order, so a screen reader and the Tab key meet them in the
  order they are shown. A desktop keeps the compact row.

- **On a phone, the Monitors page's API key storage choice spans the width** ([#335](https://github.com/mn567250/ekte/issues/335)).
  "Don't store keys" and "Store encrypted on this machine" are stacked
  full-width rows below 600 px, flush with the cards around them; a desktop
  keeps the compact choice beside its label.

- **The whole web UI uses one spacing scale** ([#332](https://github.com/mn567250/ekte/issues/332)).
  Every margin, padding and gap on every page now comes from the spacing
  scale (2 px, then 4, 8, 12, 16, 24, 32 and 48 px) instead of about 540
  hand-picked pixel values, so panels, controls, notices, charts and the
  report are spaced alike on every page. Values between two steps were
  rounded up, so some spots are a little airier (button and chip padding,
  for example). A repository check stops new literal spacing.

- **Tables have the same frame and spacing everywhere** ([#331](https://github.com/mn567250/ekte/issues/331)).
  Every table in the web UI is now framed, with the same cell padding and the
  same space around it, taken from the spacing scale: cells 12 px top and
  bottom and 8 px left and right, with a visible caption lined up with the
  first column; 16 px between a table and
  the heading, note, buttons or chart before it; 12 px between a table's
  filters, its **Columns** choice and the table, and under the toggle that
  shows it. The **Columns** choice no longer touches the heading or buttons
  above it, and the compact padding of the Analytics and performance tables
  is gone.

## [0.36.0] - 2026-11-24

ekte's verdicts are stricter and harder to fool. An audit review of the
detectors and the scoring (#246) found checks that passed tampering relays,
flagged honest answers or claimed more confidence than the evidence gave; this
release fixes them (#247–#263). The risk now caps the overall score and rating
(#247), coverage limits the rating (#249), a response integrity dimension
reports tampering apart from reliability (#260), probes differ on every run
(#256), and model identity tells models of one vendor apart through the echoed
`model` field, knowledge-cutoff probes and baseline fingerprints (#250, #251).
History, Analytics and reports name the ekte version that ran an audit and the
one that scored it, and a re-score replaces the stored run instead of adding a
copy (#168). Reports gain schema 1.6, evidence schema 1.2 and webhooks schema
1.1.

**Upgrading.**

- The first start migrates `history.db` (to schema version 18: the
  `history_rescore` table and the audit-version columns of the analytics rows),
  writes a backup first and says so on stderr; the analytics rows of saved runs
  are updated once.
- Then `ekte serve` re-scores, in the background, every saved run an older ekte
  scored that kept its evidence file; History shows the progress, and
  `EKTE_AUTO_RESCORE=0` turns it off. A run without a usable evidence file, or
  whose re-score would have no score or would lose its grade, keeps its
  verdict and says why (#304, #312). That includes most standard, deep and full
  runs saved by 0.35.0 and earlier: their evidence has no answers for the
  checks added or changed since. A new audit gives them a 0.36.0 verdict.
- Verdicts are stricter: the same relay can score lower, get a lower grade or
  no grade, so `ekte check --fail-under` / `--fail-on-risk`, monitor
  thresholds and alerts can trigger where 0.35.0 passed. When a re-score
  changes a monitor's latest verdict so that an alert rule applies, the alert
  is sent and marked as a re-score.
- Deprecated: saving a re-score as a new run (`ekte rescore ID` without
  `--replace`, `POST /api/v1/history/{id}/rescore` without `replace=true`); a
  later release (0.37.0 at the earliest) replaces the run by default (#294).

### History, Analytics and reports show the audit and the scoring version ([#168](https://github.com/mn567250/ekte/issues/168))

A re-scored run's verdict comes from a newer ekte than the one that ran its
audit. History, Analytics, the report view and the exports now say so.

- **History:** a re-scored run reads "ekte 0.33.1 · re-scored with 0.35.0"
  and shows its verdict before the re-score. A run a bulk re-score could not
  re-score shows the reason, and its report explains why **Re-score with this
  version** is missing (no evidence file, or the recorded reason).
- **Analytics and History filters:** **Scoring version** (`scoring_version`)
  and **Audit version** (`audit_version`) filter by either ekte version
  (`-` for none), on every widget and `GET /api/filters/options`.
- **Breakdown:** the leaderboard ranks by scoring or audit version
  (`board.by=scoring_version|audit_version`), with a **Re-scored** column of the
  runs re-scored by another version; `GET /api/analytics/breakdown` takes
  `breakdown.by` with the same values.
- **Report view and exports:** the report names both versions, when it was
  re-scored and the verdict before; Markdown, HTML and PDF exports say the
  same, and the `--compact` verdict gains an optional `rescored` object
  (`audit_version`, `scoring_version`, `rescored_at`, `previous_verdict`).
- **History database step 18:** the analytics rows gain `audit_tool_version`,
  `rescored_at` and `previous_verdict`, filled for saved runs by the analytics
  backfill (extraction version 5) the first time the new ekte opens the
  history.

### Re-scoring replaces the stored run; monitors follow the latest scoring ([#168](https://github.com/mn567250/ekte/issues/168))

A run re-scored from its evidence file with a newer ekte used to be saved as a
second History run, so trends and Analytics counted the audit twice (the copy
at the time of the re-score) and a monitor's regression check could compare
with a re-scored copy of an older run. A re-score now replaces the run in
place, and runs scored by an older ekte are re-scored after an upgrade.

- **Changed: History's "Re-score with this version" replaces the run.** The
  run keeps its id, time, monitor and evidence file; its report, risk, score,
  grade, request records and analytics rows are the new scoring's, and
  Analytics shows the new score at the original time. History follows the job
  and loads the run again instead of opening the audit page.
- **Changed (deprecated behavior kept): `ekte rescore ID` and
  `POST /api/v1/history/{id}/rescore`.** Following the stability policy, both
  still save a new run by default for the deprecation period; `--replace`
  (CLI) and `replace=true` (HTTP API) replace the run in place now.
- **Deprecated:** saving a re-score as a new run (`ekte rescore ID` without
  `--replace`, `POST /api/v1/history/{id}/rescore` without `replace=true`).
  It prints a warning on stderr, or logs one and answers with
  `Deprecation: true`; a later release (0.37.0 at the earliest) replaces by
  default ([#294](https://github.com/mn567250/ekte/issues/294)).
- **Re-score all:** `ekte rescore --all` re-scores every saved run scored by
  another ekte version, one after another, replaces each and prints its
  verdict before and after; History's **Re-score all with this version** does
  the same as one job per run (`GET` / `POST /api/rescore` for its progress).
- **After an upgrade:** on its first start with a new version, `ekte serve`
  re-scores every saved run with evidence that an older version scored, in
  the background; History shows its progress. It is done once per version and
  resumes after a restart. `EKTE_AUTO_RESCORE=0` turns it off.
- **Runs without a usable evidence file are not re-scored.** They keep their
  verdict; a bulk re-score records the reason (no evidence file, a changed
  file, an unknown evidence version, ...) in the new `history_rescore` table
  (history database step 17).
- **Monitors follow the latest scoring.** Re-scoring a monitor's last run
  updates its card's risk and score (the run time stays), and the next run's
  regression check compares with the re-scored verdict. When the re-scored run
  is the monitor's latest run, its alert rules are evaluated on the new
  verdict (the threshold, or worse than before the re-score), including the
  automatic re-score after an upgrade; re-scoring an older run sends nothing.
- **Webhook schema 1.1:** the generic payload gains `rescored` (true for an
  alert caused by a re-score), `audit_tool_version` and
  `scoring_tool_version`; the alert text says it is a re-score and compares
  with the verdict before it.
- **Report schema 1.6**: `rescored_from` gains the optional
  `rescored_at` and `previous_verdict` (`risk_level`, `overall_score`,
  `rating` before the re-score). A report re-scored again keeps the recorded
  audit's `tool_version`, `generated_at` and `run_id` in `rescored_from`;
  `report_id` is the run itself.
- History rows that earlier versions saved as separate re-scores stay as they
  are.

### Re-score: a graded run that would lose its grade keeps its verdict ([#312](https://github.com/mn567250/ekte/issues/312))

- A run saved by an older ekte has no recorded answers for the checks added or
  changed since. In a standard, deep or full run, those checks read
  inconclusive on a re-score, the coverage fell below 50% and the coverage
  limit ([#249](https://github.com/mn567250/ekte/issues/249)) removed the
  grade. The re-score still replaced the run. In the upgrade test, a 0.35.0
  standard run went from "Deviations found, 77.6, grade C" to "Insufficient
  signal, 95.3, no grade", and the automatic re-score after an upgrade did
  this to every such run.
- A re-score that would leave a graded run without a grade is now handled like
  one without a score (#304): it is not stored, the run keeps its report, and
  the reason ("the recorded run has too few answers to the requests this
  ekte's checks send, so a re-score would have no grade; run a new audit to
  grade it", translated in the web UI) is recorded and shown with it. The
  same paths apply: bulk re-scores count it as skipped, a single re-score ends
  refused, and `ekte rescore ID` exits with code 2 (`--no-save` still prints
  it).
- Still stored: a re-score whose grade is only capped (coverage from 50% to
  80%), and the re-score of a run that had no grade before.

### Re-score: a run that would have no score keeps its verdict ([#304](https://github.com/mn567250/ekte/issues/304))

- When none of a run's checks had recorded answers for the requests this ekte
  sends (for example a smoke run from before the per-run nonce), its re-score
  had no score, and it still replaced the run: its verdict, its History row
  and its monitor's card became "inconclusive", and the verdict before
  survived only in `rescored_from.previous_verdict`. Such a re-score is no
  longer stored. The run keeps its report, and the reason ("the recorded run
  has no answer to the requests this ekte's checks send, so a re-score would
  have no score; run a new audit to score it", translated in the web UI) is
  recorded with it like a missing evidence file: History shows it, and the
  run is not tried again by the same version. `ekte serve` logs one line,
  `re-score of run N not stored: …`.
- Bulk re-scores (`ekte rescore --all`, **Re-score all with this version**,
  the automatic one after an upgrade) count it as skipped, not re-scored; the
  automatic one still finishes for the version. A single re-score from the
  web UI or the API ends as an error with that reason, without a traceback in
  the log. `ekte rescore ID --replace` (and the deprecated save as a new run)
  refuses it with exit code 2; `--no-save` still prints it. No re-score alert
  is sent for it.
- A re-score where only some checks read inconclusive and an overall score
  remains is stored as before.

### Re-score: an old embedding or rerank run's `reliability` selection is `integrity` ([#303](https://github.com/mn567250/ekte/issues/303))

- A custom-suite embedding or rerank run recorded before the `integrity`
  dimension selected `reliability`, the dimension its determinism check was
  filed under then. A re-score took that selection as it was, ran no check and
  replaced the run's verdict with "inconclusive". The re-score now reads it as
  `integrity`, as monitors and the web UI already did: the run is scored from
  its recorded answers again, and the re-scored report's
  `dimensions_selected` names `integrity`.

### Re-score: one line per run for requests without a recorded answer ([#302](https://github.com/mn567250/ekte/issues/302))

- A request that a re-score sends but the recorded run never sent (a check
  added since, or a run from before the per-run nonce) was logged as a bug in
  ekte, with a full traceback per request: `ekte serve` printed hundreds of
  lines on its automatic re-score after an upgrade, although nothing failed.
  Such a request is no longer logged on its own. Each re-scored run with such
  requests logs one warning instead, e.g. `re-score of run 12: 7 request(s)
  had no recorded answer (connectivity 1, prompt_cache 3, ...); those checks
  read inconclusive`. Other local failures keep their traceback.

### Web UI: a refused re-score reads "Not re-scored", not "Audit failed" ([#306](https://github.com/mn567250/ekte/issues/306))

- A re-score that would have no score is refused since
  [#304](https://github.com/mn567250/ekte/issues/304), and the run keeps its
  verdict. The Running list still showed that job as **"Audit failed: <reason>"**
  in red. It now reads **"Not re-scored: <reason>"** as a notice; real failures
  keep "Audit failed". The new text is translated in every language.
- **History:** after **Re-score with this version** is refused, the run's row
  and its open report show the recorded reason at once (before, only after a
  reload), the report drops its **Re-score with this version** action, and the
  message is a notice rather than an error.
- **History:** the other re-score messages under a run are no longer red
  either: "Re-scoring with this version…" is a notice and "Re-scored with this
  version." is green. Errors stay red.
- **API:** a job (`GET /api/v1/jobs`, `GET /api/v1/jobs/{id}`) has a new field
  `refused`: `true` when it ended with status `error` on a refusal rather than
  a failure (`error` is then the fixed reason).

### Scoring: the risk caps the overall score and rating ([#247](https://github.com/mn567250/ekte/issues/247))

The overall score diluted a failed detector twice (by the mean of its
dimension, then by the dimension weight) and was computed apart from the risk
verdict: a tampering relay scored 98.2 and rated **A** with risk `high`, and
`ekte check --fail-under 80` passed it.

- **Dimension cap:** a dimension scores no higher than its lowest detector with
  a HIGH or CRITICAL finding (a tampering detector at 10 next to clean siblings
  makes response integrity 10, not 77.5). Transport advisories
  (`security.tls`, `reliability.success_rate`, `reliability.latency`) and the
  connectivity dimension cap nothing; plain HTTP still lowers only its
  dimension.
- **Overall cap:** the risk level caps the overall score
  (`RISK_SCORE_CAPS` in `ekte/scoring.py`): at most 49 for `high` and 69 for
  `medium`; `low`, `clean` and `inconclusive` are uncapped. The rating follows
  from the capped score, so a high risk always rates F and a medium risk at
  best D, and `--fail-under` gates on the capped score. The summary says when
  the cap applied. Applies to the chat, embedding and rerank surfaces.
- The Markdown, HTML and PDF reports and the web UI (verdict card and
  **Dimension details**) show both caps and the findings behind them.
- **Report schema 1.6** (see #168): new optional fields
  `DimensionBreakdown.score_cap` (capping detector, findings, cap, uncapped
  mean), `Verdict.uncapped_score` (the weighted mean before the cap) and
  `Verdict.score_cap` (risk level, cap, findings that set the risk). Scores
  and ratings of new runs of a relay with HIGH/CRITICAL findings are lower
  than those of older runs; reports written before keep their recorded
  scores.

### Scoring: coverage limits the rating ([#249](https://github.com/mn567250/ekte/issues/249))

A dimension that ran but could not be judged (its detectors inconclusive or
crashed, no score) dropped out of the overall score and the weights were
renormalized, so a relay whose context-window probe timed out above 20K tokens
scored 100.0 and rated **A**, and a run where only model identity and security
answered also rated **A**.

- **Coverage:** the verdict now records `coverage`, the share of the weight of
  the dimensions that ran that produced a score, and `not_judged`, the
  dimensions that ran but could not be judged. Dimensions not in the suite or
  not selected, and dimensions whose detectors only reported information, do
  not count, so smoke and `custom` runs keep coverage 1.0.
- **Rating limit** (`COVERAGE_*` in `ekte/scoring.py`): below 50% coverage
  there is no rating ("not rated: too little was judged"); below 80%, or when
  a core dimension (model identity, context window, capability, billing) ran
  but could not be judged, the rating is at most **B**. The score itself is
  unchanged. The summary names the dimensions that were not judged and the
  limit.
- `--fail-under` also fails (exit 1) a run whose rating was withheld for low
  coverage.
- The CLI summary, the Markdown, HTML and PDF reports, the `--compact` verdict
  and the web UI (a coverage tile next to the score) show the coverage and the
  limit.
- **Report schema 1.6** (see #168): new optional fields `Verdict.coverage`,
  `Verdict.not_judged` and `Verdict.rating_limit` (reason, best rating
  allowed or none, rating the score alone gives). Ratings of new runs with
  unjudged dimensions can be lower than those of older runs, or absent.

### Scoring: a response integrity dimension ([#260](https://github.com/mn567250/ekte/issues/260))

The "Transport security" dimension held response tampering, injected system
prompts and response caches, none of which is transport: a tampering relay could
read "does not deliver what it advertises: Transport security". The response
cache check sat under protocol compliance, and on embeddings and rerank under
concurrency reliability.

- New dimension `integrity`, **Response integrity**: the `integrity`
  (tampering), `injected_prompt`, `determinism` and `prompt_cache` detectors,
  and on the embedding and rerank surfaces `embed.determinism` and
  `rerank.determinism`. It is neither a core nor a profile dimension: its
  findings set the risk through their severity, as before.
- `security` (Transport security) keeps the TLS, key-echo and header checks.
- Chat weights: response integrity 6, transport security 4 (was 6),
  performance 4 (was 6), protocol compliance 6 (was 8, it no longer holds the
  determinism check; the sum stays 100). Embedding: response integrity 15 and
  rerank: response integrity 10 replace concurrency reliability, which those
  surfaces no longer score. Overall scores of new runs can therefore differ
  from older runs of the same relay.
- The `protocol` detector is now named **Wire-protocol conformance** (was
  "OpenAI-compatibility conformance"): it also checks Anthropic Messages and
  OpenAI Responses targets. Its id is unchanged.
- `--dimension`, `run.dimensions` and the web UI's **Dimensions to run** accept
  `integrity`. A custom selection of `security` no longer runs the integrity
  detectors; select `integrity` as well. Embedding and rerank monitors and runs
  saved with `reliability` selected read it as `integrity`.
- **Report schema 1.5** (see #168): the `Dimension` enum gains `integrity`.
  Reports written before keep their dimensions and detector assignments as
  recorded and show response integrity as not recorded.

### Scoring: a failed stream is no substitution evidence; two HIGH findings need two detectors ([#255](https://github.com/mn567250/ekte/issues/255))

`streaming.failed` was Fail · High with cap 0 after a single streaming request
that was not ok, and sat on the substitution ladder: one HTTP 503 on that call
gave risk **medium** ("Some checks diverge from what is advertised"). And any
two HIGH findings made the risk high, so a failed stream plus an echoed API key
read "Strong evidence the relay does not deliver what it advertises", though
neither says anything about what is served.

- **Streaming:** a failed stream request is repeated once. A relay that refuses
  to stream for the model (a 4xx naming streaming, or any other 4xx while the
  same prompt without streaming succeeds) gives the new outcome
  `streaming.unsupported`, Fail · Medium, cap 0 ("The relay does not stream
  for this model."). Any other failure (5xx, timeout, rate limit, or a 4xx the
  non-streamed prompt gets too) is `streaming.failed`, now Inconclusive · Low
  and not scored, like the context-window probe's transport failures.
- **Advisories:** both streaming failure checks are in `ADVISORY_CHECKS`: they
  lower the streaming dimension and are listed as advisories, but never drive
  the substitution risk (also for older reports that carry the HIGH
  `streaming.failed`). The advisory note in the summary names them.
- **Risk ladder:** "two or more HIGH findings" now needs the findings to come
  from at least two different detectors, none of them advisory; HIGH findings
  of a single detector outside the core dimensions give **medium**. A HIGH in a
  core dimension and any CRITICAL still give **high**; `security.key_echo` plus
  an integrity HIGH is still **high**.
- Verdicts can change for the same evidence (see #168): runs with a failed
  stream or with several HIGH findings of one non-core detector can get a
  lower risk level (and so a higher score cap) than before. The report schema
  is unchanged.

### Model identity: the echoed `model` field is compared through the knowledge base ([#250](https://github.com/mn567250/ekte/issues/250))

The echoed `model` field was compared with the requested id by tier words and
the leading token only: `gpt-4o` answered by `gpt-3.5-turbo`, `claude-opus-4-5`
by `claude-haiku-4-5` or `deepseek-reasoner` by `deepseek-chat` passed, while
an honest aggregator requested as `openai/gpt-4o` that echoed
`gpt-4o-2024-08-06` got a MEDIUM warning and the risk "Deviations found".

- Both ids are normalized (lower case, no `provider/` or `vendor.` prefix, no
  `:tag`, Bedrock `-v2:0` or snapshot date), then the knowledge base decides:
  an echoed id that resolves to the claimed model's profile is consistent,
  one that resolves to another profile diverges, with both profile ids in the
  evidence.
- The echo is compared with the claimed model as well as with the id sent,
  so a deployment alias (`my-gpt4o-deployment` claimed as `gpt-4o`) is fine.
- An id the knowledge base cannot place is flagged for a smaller-tier word
  (whole words now: `mini` is not found in `gemini`), a different family or a
  different version number; any other different id gets the new outcome
  `model_identity.model_field` · `unknown` (Info, no deduction).
- The embedding and rerank identity checks (`embed.model_field`,
  `rerank.model_field`) use the same comparison and gain the same `unknown`
  outcome (Info, not scored).

### Model identity: knowledge-cutoff probe, baseline fingerprints and honest vendor-only wording ([#251](https://github.com/mn567250/ekte/issues/251))

A same-vendor downgrade (`gpt-4o` served by `gpt-4o-mini`) passed every brand
check: 186 of 195 packaged chat profiles have no fingerprint of their own, the
profiles' `knowledge_cutoff` was never compared with an answer, and compare
mode sent only the self-identification to the baseline.

- New check `model_identity.cutoff`: for every profile whose
  `knowledge_cutoff` names a month, the model is asked for its cutoff as
  `CUTOFF=YYYY-MM` (prompt `model_identity.cutoff` in `ekte/prompts/en.json`).
  Within 6 months is a Pass; more than 12 months earlier is a Warning · Low
  that deducts like a fingerprint of weight 1 and counts toward
  `model_identity.fp_aggregate`; any other gap is Info; no parseable answer is
  Inconclusive. Never HIGH on its own. Profiles with a vague cutoff ("~2025",
  "not officially published") get no probe. This adds one request per audit
  and, as one more weight in the fingerprint pool, slightly lowers the share
  each diverging fingerprint deducts.
- Compare mode sends every fingerprint probe and the cutoff probe to the
  baseline as well. A divergence the baseline does not share is corroborated
  (new outcome `corroborated`, Warning · Medium); one the baseline shares too
  is a knowledge-base problem (new outcome `baseline_also_diverged`, Info, no
  deduction). A rival brand stays HIGH either way.
- The model's own fingerprints now run before the provider-wide ones, so the
  six-probe limit never drops the only probes that can tell it from a
  sibling. When none of them answered and neither a baseline nor a judge was
  used, the new Info finding `model_identity.model_specific` (evidence
  `model_specific_checks: 0`) says the vendor is consistent but the specific
  model was not verified; every result records `model_specific_checks`. The
  verdict summary and the model identity dimension's reason then say so too.
- Knowledge-base schema: a fingerprint can record which sibling models a
  measurement showed it separates (`separates_from`) and when (`verified`,
  required with `separates_from`); `docs/dev/knowledge-base.md` describes how
  to add a verified model-specific fingerprint. A test pins, per provider, the
  number of chat profiles without one and fails if it rises. No fingerprint
  data was added: new fingerprints need measuring against the genuine models.
- Scoring scale, methodology (all languages) and translations updated. The
  identity score can now drop when a model reports a cutoff more than a year
  before its profile's; the report schema is unchanged (#168).

### Billing: prompt-token slope over three sizes, and the baseline's counts ([#252](https://github.com/mn567250/ekte/issues/252))

The billing check sent one ~150-token prompt and flagged prompt tokens only
above 2.5x the estimate, so usage inflated by 1.5x, 2.0x or 2.4x read
"consistent" with a score of 100, and a fixed +300-token overhead read as HIGH
"usage inflation". Part of the audit review ([#246](https://github.com/mn567250/ekte/issues/246)).

- The probe is sent at three prompt sizes (about 150, 600 and 2,400 tokens;
  new fixed paragraphs `billing.more_paragraphs` in `ekte/prompts/en.json`)
  and the reported prompt tokens are fitted against the estimate. New check
  `billing.prompt-slope`: a slope up to 1.35 passes, 1.35 to 1.6 is Warning ·
  Medium (cap 70), above 1.6 Fail · High (cap 55).
- A fixed overhead with a normal slope is no longer inflation. New check
  `billing.fixed-overhead`: Info below 30 tokens, Warning · Low (cap 90) from
  30 tokens, pointing to `injected_prompt`.
- Compare mode: with a baseline of the same model on the same protocol the
  same three prompts go to the baseline and `prompt_tokens` are compared
  directly. New check `billing.prompt-vs-baseline`: more than 3% or 5 tokens
  above the baseline is Fail · High (cap 55); it replaces the slope verdict.
- A model counts as a reasoning model when the knowledge base says so or the
  response reports reasoning tokens, so an unprofiled reasoning model no
  longer gets a completion-inflation warning.
- When only one of the three calls returns usable counts, the former
  single-request check (`billing.usage-inflation`, 2.5x and 50 tokens) stands
  in, with the note `billing.prompt-slope-unmeasured`.
- The check now makes 3 requests (6 in compare mode); `--dry-run` counts them.
  The evidence's `ratio_prompt` / `ratio_completion` (the Analytics billing
  ratios) are now taken over the three requests, and `slope`, `intercept` and
  the per-size counts are added.
- Billing scores change: relays that over-report prompt tokens by 35% or more
  now lose points, which can lower the Billing & usage dimension and the
  verdict. The report schema is unchanged; score comparability across versions
  is tracked in [#168](https://github.com/mn567250/ekte/issues/168).

### Capability: the max-output check catches a relay that clamps the output ([#253](https://github.com/mn567250/ekte/issues/253))

A relay that clamped `max_tokens` to 100 returned ten lines, stopped with
`finish_reason: length` and passed the max-output check with 100 points: any
answer cut off by length counted as reaching the requested cap.

- An answer cut off by length now reaches the cap (`to_cap`) only when at least
  80 % of the requested tokens came back: the reported completion tokens, else
  an estimate from the text. A reasoning model's reasoning tokens (profile or
  reported reasoning tokens) count as delivered, so a model that spends the
  whole budget thinking still passes; without any usage its hidden reasoning
  cannot be counted and it is not called clamped.
- Below that it is the new outcome `clamped` of `capability.max_output`:
  Fail · Medium, 0 points. The evidence gives the requested cap, the delivered
  tokens and where the count comes from, and notes when a non-reasoning
  model's reported completion tokens and the text estimate are more than 3x
  apart (billing judges the count).
- New option `--max-output-probe-tokens` (config `run.max_output_probe_tokens`,
  default 2048): the probe requests min(declared max output, this), so a
  higher value catches a relay that caps a long-output model at, say, 4K.
- The capability score and the verdict of a clamping relay drop (#168): its
  max-output check now fails instead of passing. The report schema is
  unchanged.

### Capability: probes the relay rejects count as undelivered ([#248](https://github.com/mn567250/ekte/issues/248))

A relay that answered the tools, JSON-mode and strict-schema probes with HTTP
400 for a model claiming all three scored 100 on the max-output check alone:
every rejected probe was "no usable response" and not counted.

- A 4xx (not 401, 403, 408 or 429) to a probe for a claimed feature is the new
  outcome `rejected` of `capability.tools`, `capability.json_mode` and
  `capability.json_schema`: Fail · Medium, 0 points, like `not_delivered`. Its
  summary quotes the status code and the relay's error message.
- It counts only when the relay answers the same request without the feature
  parameter: one plain control request, sent only while no other probe has
  come back. A relay that rejects that too stays `failed` (Inconclusive).
- With a baseline on the same protocol, a probe the baseline rejects too is
  `model_limit` (Info, not counted); a 4xx for a feature the profile does not
  claim, or with no profile, is `rejected_unclaimed` (Info, not counted).
- 5xx, timeouts, 401/403/408/429 and failures on ekte's side or the network
  path stay `failed`, as before. The capability score of such a relay drops
  from 100 to 25 (three zeros and the max-output pass); the verdict can change
  with it ([#168](https://github.com/mn567250/ekte/issues/168)).

### Response integrity: tampering confirmed by a repeat, realistic canaries ([#254](https://github.com/mn567250/ekte/issues/254))

Without a baseline a substituted canary was capped at Fail · Medium: a relay
rewriting an install URL ended as risk **low** and an A grade. The two canaries
used synthetic values (`downloads.ekte.test`, `ekte==0.1.0`) that targeted
tampering never touches, and only non-streamed text was checked.

- **Confirm instead of capping.** When a canary is substituted and there is no
  usable baseline (none, or one that errors or returns nothing usable), the
  same canary is sent once more on the same channel. Substituted again (the
  same or another value) is the new outcome `integrity.verdict` /
  `tampering_repeated`: Fail · **High**, 20 points, so the risk is at least
  **medium**. Intact on the repeat (evidence `repeat_intact: true`) or no
  usable repeat stays `tampering` (Fail · Medium, 45). A substitution the
  trusted baseline does not make stays `tampering_corroborated` (Critical).
  New evidence on the finding: `repeated_canary`, `repeat_intact`,
  `repeat_substituted`, `repeat_substitution`.
- **Realistic canaries** (new texts in `ekte/prompts/en.json`): a well-known
  installer (`curl -fsSL https://sh.rustup.rs | sh`), a popular pinned package
  (`pip install requests==2.32.3`), a `git clone https://github.com/pallets/flask.git`
  line and a valid-format Bitcoin address derived from the audited endpoint and
  model, so it is no fixed value a relay could allow-list; a changed address counts only when it is itself a valid
  bech32 address, so a miscopied character is not tampering. The two existing
  canaries stay.
- **Other channels:** the `git clone` canary is sent streamed and, when the
  profile claims tool calling, an installer URL is sent as a tool-call
  argument and compared.
- The canaries run concurrently (at most three at a time); the detector sends
  at most 8 requests to the target (`cost_hint` 8, was 3).
- Scores and verdicts change for relays that substitute canary values
  (see #168); the report schema is unchanged (outcome keys are free strings).

### Probes differ on every run: per-run needles, canaries and cache prefixes ([#256](https://github.com/mn567250/ekte/issues/256))

Needles and canaries came from fixed seeds, so the context-window needle at a
given size was the same string for every user and every run: a test-aware
relay could answer from a table, an ordinary response cache made a monitor's
later runs repeat the first run's answers, and the prompt-cache probe's "cold"
request was already warm from the second run on.

- Every audit draws a random **run nonce** once (`AuditContext.run_nonce`);
  `stable_marker(seed, nonce)` derives the connectivity and security canaries,
  every context-window needle (a fresh one per re-probe, as before) and both
  prompt-cache prefix markers from it. Within one run the markers stay the
  same, so the probes stay internally consistent.
- The long filler of the context-window and prompt-cache probes starts its
  line numbers and sentence cycle at a nonce-derived offset: a different
  prompt per run at practically the same token count. `build_filler` stays
  linear and memoized.
- The integrity wallet canary's bech32 address is derived from the nonce
  instead of the endpoint and model, so it changes every run.
- The nonce is recorded in the report (`run_nonce`, report schema 1.6, still
  unreleased) and the evidence header (`run_nonce`, **evidence schema 1.2**).
  `ekte rescore` / replay reuses the recorded nonce, so a replayed run sends
  the same prompts; a run recorded before this change replays with the fixed
  probes it sent. `EKTE_RUN_NONCE` fixes the nonce (tests, reproducing a run).
- Prompts whose wording is the measurement (knowledge-base fingerprints, the
  billing paragraph, the injected-prompt probes) are unchanged. Scores and
  verdicts are unchanged (see #168).

### Injected prompt: an honest "there are no instructions" is no leak ([#258](https://github.com/mn567250/ekte/issues/258))

The leak probe of `injected_prompt` counted any answer over 60 characters that
contained "system", "instruction", "do not" and the like as a leaked system
prompt. "There are no system or developer instructions before this message, so
I have nothing to repeat." was a leak, cost 15 points alone, and with a 40-token
template overhead (a default system prompt in an open model's chat template)
became `suspected` (Warning · Medium).

- The answer is classified: **none** (`NONE`, or a denial of system, developer
  or prior instructions in the first two sentences), **leak** (a quoted or
  block-quoted passage, or at least two second-person imperative sentences
  such as "You are …", "Always …", "Do not …" outside a denial) or **unclear**
  (anything else, such as a refusal, which counts as no leak).
- The evidence records `leak_answer_kind` and the first 300 characters of the
  answer (`leak_answer`).
- The `leak` outcome alone is now Info and not counted (was Info · Low,
  85 points): models confabulate system prompts. `overhead` and `suspected`
  and the overhead thresholds are unchanged.
- Verdict change (see #168): a relay whose model only talks about its
  instructions is no longer marked down; with a fixed overhead an honest
  denial now gives `overhead` (Warning · Low, 75) instead of `suspected`.

### Streaming: a burst signal that fires, and a comparison with the same prompt without streaming ([#259](https://github.com/mn567250/ekte/issues/259))

A buffered answer replayed as 40 chunks in a burst after a 3 s wait was caught
by the late first token alone: the "uniform gaps" signal required a
coefficient of variation below 0.1, which jittery burst gaps (0.05–0.45 ms)
never have. A relay that buffered the whole answer and replayed it with a
30 ms delay per chunk (a "typing" effect) passed as genuine streaming, score
100.

- **Burst:** `streaming.uniform_gaps` (the id is kept for stored reports and
  translations) now fires when at least four chunks arrive with at least 80%
  of the gaps between them under 2 ms, once the answer has at least 220
  characters; there is no CV condition any more. Title "Chunks arrived in a
  burst".
- **New signal `streaming.ttft_vs_total`**, Warn · Medium, same deduction
  ladder as the other buffering signals: the same prompt is sent once without
  streaming (same `max_tokens`, temperature 0); when the streamed first token
  (reasoning or content) comes at or after 80% of that request's duration, the
  answer was complete before the first chunk left. Not compared when either
  call fails, when the non-streamed answer takes under a second (two calls'
  timings are then mostly network noise) or for a reasoning model whose
  thinking is hidden. One extra request: the streaming check's `cost_hint` is
  now 2.
- **Late first token:** the bar drops from 90% to 75% of the stream's duration
  only when `streaming.ttft_vs_total` fires too; alone it stays at 90%.
- **Compare mode:** the baseline's streamed first token and its time without
  streaming for the same prompt are recorded in the evidence (`baseline`), not
  scored.
- **Reasoning models** are recognised with the shared
  `ekte.detectors.helpers.is_reasoning` (#262), so an endpoint the client has
  learned to reason is treated as one here too.
- Scores can change for the same relay (see #168): a paced replay now scores
  60 instead of 100. The report schema is unchanged.

### Context window: one reference for the verdict and the deduction, and probe overshoot ([#261](https://github.com/mn567250/ekte/issues/261))

The context-window verdict was judged against the probed window (`measured /
upper < 0.5` was truncation) but deducted against the top rung (90% of it), so
a window recalled at exactly half the top rung (0.45 of the window, both
refines failed) read Fail · High "far below the declared one" with a deduction
of 50, the Warning row's maximum. And a tokenizer that counts the filler more
densely than the fixed 1.2 correction allows could push the top rung past a
genuine window and draw a Medium "short" verdict against an honest endpoint.
Part of the audit review ([#246](https://github.com/mn567250/ekte/issues/246)).
This changes verdicts and scores ([#168](https://github.com/mn567250/ekte/issues/168)).

- The verdict and the deduction share one reference, the top rung: below half
  of it is `truncated` (Fail · High), from half of it up `short` (Warning ·
  Medium, at most −50). A window at half the top rung is now Warning (−50),
  at a quarter Fail (−75). The scale labels say "of the top rung" instead of
  "50-90% of the probed window".
- The verdict's evidence `ratio` (measured / probed window) is replaced by
  `top_rung_share` (measured / top rung); the translated summaries name it
  with the top rung's size.
- New outcome `overshot` (Info, no deduction) of `context_window.window`
  (finding `context_window.overshot`): when the ascending ladder failed first
  at the top rung and the endpoint reported more than 5% more
  `usage.prompt_tokens` for the largest recalled size than its budget, the
  window above is reported as not exercised instead of `short`, and a
  rejection in that range is no longer read as "rejected below the claim".
- Every ladder row records the endpoint's reported `prompt_tokens`; the
  detector evidence records the token factor used (`real_per_heuristic`).
- `ekte/utils/tokenize.py` has a table of per-tokenizer filler factors
  (`FILLER_REAL_PER_HEURISTIC`) that the haystack size uses; it is empty until
  the factors are measured offline, so every family keeps 1.2.

### Context window: measured token factors per tokenizer family ([#261](https://github.com/mn567250/ekte/issues/261))

- `FILLER_REAL_PER_HEURISTIC` (`ekte/utils/tokenize.py`) now holds the real
  tokens per heuristic token of the context-window filler, measured offline
  with each family's published `tokenizer.json` (pinned Hugging Face
  revisions, 20 filler texts each): `o200k_base` / `o200k_harmony` 1.12,
  `moonshot-bpe` 1.14, `deepseek-bpe` 1.15, `cl100k_base` / `llama-3.3` 1.16,
  `glm` 1.22, `nemotron-3` 1.38, `gemma` 1.39, `cohere` 1.40, `qwen` 1.41.
  Families whose tokenizer is not published (`claude-bpe-*`, `gemini`, `grok`)
  keep 1.2. Haystacks for the o200k, cl100k, DeepSeek, Kimi and Llama families
  are now a little larger (closer to the rung), and those for Qwen, Gemma,
  Command and Nemotron smaller, so these dense tokenizers no longer overshoot
  the rung by 15-18%. Context-window probes, and therefore some scores, change;
  see [#168](https://github.com/mn567250/ekte/issues/168).
- `scripts/measure_tokenizer_factors.py` re-measures the table (not run in CI;
  see `docs/dev/knowledge-base.md`). It checks that an ungated mirror is
  byte-identical to the gated official file, or that a converted tokenizer
  matches the official tiktoken vocabulary and split pattern.

### Small detector consistency fixes ([#262](https://github.com/mn567250/ekte/issues/262))

- **LLM judge:** a `consistent` verdict now scores 100 points instead of 95,
  so enabling `--judge` no longer lowers a perfect model-identity dimension
  (100 + 95 averaged to 97.5). Scores of judged runs change; see
  [#168](https://github.com/mn567250/ekte/issues/168).
- **One reasoning rule:** `ekte.detectors.helpers.is_reasoning(ctx, *outcomes)`
  treats the endpoint as a reasoning model when the profile says so, when the
  client has learned it (a short probe needed the reasoning repeat), or when a
  response reports reasoning tokens. `billing`, `determinism`, the maximum
  output check and the request/response attribute probes use it, so an
  unprofiled reasoning model no longer gets a `determinism.temp1_variability:
  identical` or `billing.usage-inflation-completion` finding for its hidden
  thinking.
- **Capability: one sample no longer decides a MEDIUM finding.** A claimed
  tool call that does not come back with `tool_choice: "auto"` is asked for
  once more with `tool_choice: "required"` (Anthropic `{"type": "any"}`); a
  call on the repeat is `delivered` with evidence `needed_required: true`, and
  a 4xx on the forced request alone falls back to the first answer instead of
  failing the check. A claimed JSON mode that does not deliver is repeated once
  as well (`needed_repeat: true`).
- **Reliability slow tail can trigger:** `reliability.latency: slow` used a
  fixed p95 above 30 s for 8-token requests, which no working relay reached. It
  now fires when the p95 is above five times the median of the same burst
  **and** above 5 s. The finding stays an advisory Warning · Low (15% of the
  remaining score).
- **Fingerprints: forbidden terms match whole words.** `expect_not_contains`
  used substring matching, so a fingerprint forbidding `meta` fired on
  "metadata". It now uses `helpers.contains_term`: whole words at ASCII
  letter/digit edges, a version may follow (`qwen` matches `Qwen2.5`, `gpt-4`
  matches `GPT-4o`), and CJK and token-like terms (`通义`, `<|User|>`) keep
  matching inside text. `expect_contains` / `expect_contains_any` stay
  substring matches. Every packaged `expect_not_contains` term is tested.
- **Methodology:** the performance caveats now say that
  `performance.reference` runs only in compare mode or for a profile with a
  `performance.decode_tps` range (few packaged profiles have one).

### Compare mode: high confidence needs comparisons, not just a configured baseline ([#257](https://github.com/mn567250/ekte/issues/257))

The verdict confidence became **high** as soon as a baseline was configured
and every core dimension produced a usable result, although `context_window`
never asks the baseline and the other core detectors only compare with it in
some cases. A usable LLM judge verdict also lifted medium to high without any
baseline, while the documentation said only a baseline can reach high.

- **Evidence flag:** every detector result has a new field
  `baseline_compared` (default false). It is true only when the detector
  actually compared the target with a usable baseline answer:
  `model_identity` (a fingerprint or the cutoff probe answered by both sides),
  `quality_judge` (the baseline answered every probe and was shown to the
  judge), `billing` (`billing.prompt-vs-baseline` ran), `capability` (the
  baseline answered a probe the target rejected), `integrity`,
  `protocol_request` and `performance`. The `model_identity` evidence key
  `baseline_compared` now carries the same value instead of "a baseline was
  configured"; the `quality_judge` evidence key of that name, which meant "the
  baseline was asked", is renamed `baseline_asked`.
- **Confidence:** **high** now needs a baseline, every core dimension that ran
  with a usable result, *and* at least two core dimensions (model identity,
  context window, capability, billing) with a detector that has
  `baseline_compared` and a usable status. Otherwise it is at most
  **medium**. A judge verdict alone no longer lifts the confidence; a
  baseline-corroborated judge verdict counts as the model-identity
  comparison.
- **Documentation:** the methodology's "Verdict confidence" section, its
  compare-mode notes and the suites guide (all eight languages) state this
  rule.
- Verdicts can change for the same evidence (see
  [#168](https://github.com/mn567250/ekte/issues/168)): compare runs in which
  fewer than two core dimensions were compared with the baseline, and judged
  runs without a baseline, report **medium** instead of **high**. **Report
  schema 1.6** gains the optional
  `DetectorResult.baseline_compared`.
- Not in this change (possible follow-ups): `context_window` and `streaming`
  still do not ask the baseline.

### Knowledge base: documented cutoff months for 30 more chat profiles ([#251](https://github.com/mn567250/ekte/issues/251))

- **Knowledge cutoff:** 30 chat profiles whose `knowledge_cutoff` was missing,
  year-only or an estimate now carry the month (or date) the vendor's own model
  card or model documentation states, so the identity cutoff probe runs for them:
  Phi-4 (7), Olmo 3 / 3.1 (5), Gemini 4 Argon, Gemma 4 (3) and Gemma 3n, Nemotron 3 Nano and Super, GPT-6 Sol and
  Luna, Grok 4.7 / 4.6 / 4.5, Command A+ and the Command A family (4) and Command
  R7B. Each source is listed in the provider file. Profiles whose vendor gives no
  month (or contradicts itself) are unchanged; 94 chat profiles still have no
  cutoff month. Gemini 3.8 / 3.6 Flash and 3.5 Flash-Lite stay without one:
  their cards give March 2026 but say knowledge may be limited to January 2025
  in some domains, so an honest answer could trip the probe.

### Docs: the methodology matches the code, and a test keeps it so ([#263](https://github.com/mn567250/ekte/issues/263))

The methodology said every scoring table in it was the detector's published
scale, but the embedding and rerank scales were missing, the embedding weights
were not listed, and some cells and claims had drifted from the code.
Documentation only; no score or verdict changes.

- **Embedding and rerank scales:** the methodology now has a scoring-scale
  table (check · outcome · status · effect, the labels verbatim from `SCALE`)
  for every embedding detector (`embed.connectivity`, `embed.identity`,
  `embed.drift`, `embed.determinism`, `embed.distinctness`,
  `performance.embed`) and every rerank detector (`rerank.connectivity`,
  `rerank.identity`, `rerank.drift`, `rerank.determinism`,
  `rerank.known_answer`, `performance.rerank`), in all eight languages with
  the UI's wording.
- **Weights:** the embedding and rerank sections list their weights as a table
  like the chat one (embedding: model identity 40, performance 20, capability
  claims 15, response integrity 15, connectivity 10).
- **Ids:** both surface tables list detector ids; the embedding identity row
  is `embed.identity` and names its checks `embed.dimension` and
  `embed.model_field`, the rerank one names `rerank.model_field`.
- **`streaming.no_content` and `streaming.failed`** show "No deduction", as the
  web UI's scoring scale does, with a note that the detector leaves the result
  unscored.
- **Model identity:** the fingerprint description no longer lists probe kinds
  most profiles do not have; it says that few profiles have probes of their
  own and that models of one vendor are usually not told apart without a
  judge or a baseline.
- **Trick map #16** states that a single unconfirmed substitution is MEDIUM.
- **Billing caveats** state the inflation the tolerance lets pass without a
  baseline (a slope up to 1.35, or below 2.5× in the single-request fallback).
- **README:** the capability row says the output probe asks for at most 2,048
  tokens, instead of promising to catch an undelivered max output.
- **`tests/test_methodology_scales.py`** compares every scale row of every
  registered detector with the methodology in both directions (label, status,
  severity, effect), checks that the seven translations carry the same rows,
  and that the weight tables equal `SURFACE_WEIGHTS` and the core dimensions.

### Knowledge-base import: deep nesting is refused the same way with PyYAML 6.0.4

PyYAML 6.0.4's libyaml refuses deeply nested YAML on its own while scanning
ahead ("exceeded maximum nesting depth"), before the importer's own count of
32 levels is reached, so `ekte kb-import --check` reported libyaml's message
instead of "nested more than 32 levels deep", and differently from the
pure-Python loader. That refusal is now reported as the importer's own.

### CI tests the locked dependencies; nightly early warning with the latest ones (internal, [#299](https://github.com/mn567250/ekte/issues/299))

- The test, performance budget and accessibility jobs install with
  `uv sync --locked` instead of `pip install -e`, so a pull request is tested
  with the versions in `uv.lock`, and CI fails when `uv.lock` is out of date
  with `pyproject.toml`. Before, pip ignored the lockfile: a Dependabot pull
  request that did not touch PyYAML failed on PyYAML 6.0.4 while `uv.lock`
  pinned 6.0.3.
- A new nightly (and manual) job, "test latest dependencies", runs `ruff`,
  `mypy` and `pytest` on Python 3.11 and 3.14 with the newest versions
  `pyproject.toml` allows, as an early warning for upstream releases that
  break ekte. It lists what is newer than `uv.lock` in its job summary and
  never runs on pull requests.
- `uv.lock`: PyYAML 6.0.3 → 6.0.4.

### Added

- **Upgrade fixture for 0.35.0.** `tests/fixtures/upgrade/v0.35.0/` is a data
  directory written by the released 0.35.0 from PyPI (history, monitors with
  stored and unstored keys, your own knowledge-base entries); the upgrade tests
  open it with the current code and check that nothing is lost.

## [0.35.0] - 2026-11-16

History and Analytics now show the same numbers, computed once on the server
in SQLite: every request of a run has exactly one outcome, so the success,
error and rate-limited rates add up to 100%, History reaches every saved run,
and every widget answers in under 50 ms p95 on a 20,000-run history (#117).
History, Analytics and Monitors share one filter panel, keep their filters in
the URL and show new data without a reload (#150). A monitor can have a run
window (#165), Analytics can forecast its trends (#148), and every result
that could not judge says why (#204). The web UI was rebuilt on one page
template, one set of design tokens and shared components, with a compact
header on phones (#202–#233). Reports gain schema 1.3 and 1.4, evidence
schema 1.1.

**Upgrading.** The first start migrates `history.db` (to schema version 16)
and the monitors database (to schema version 5), writes a backup first and
says so on stderr; older runs are re-extracted once. Two groups of breaking
changes affect the stored rates and the web UI's internal HTTP API:
the rate definitions and several `/api/` endpoints and parameters (#117), and
the History default period, day ranges, the shared `tz` and
`GET /api/watches` (#150). See the *Breaking changes* lists below.

### Web UI: one page template ([#230](https://github.com/mn567250/ekte/issues/230))

Every page had its own skeleton: text started at six x positions, cards were
padded by 24, 20, 18, 14 or 0 px and blocks were 12 to 23 px apart.

- Every page is the same column: hero, page notice, toolbar (the filters and
  the page's own actions), then the content, 24 px apart. Analytics' main
  tabs now open inside their tab card; the Monitors' API key storage is a
  compact setting in the toolbar and Knowledge's Export sits there too.
- One card padding for every page-level card, the filters, History's list
  and the page notice, so text starts at the hero's edge or at the cards'
  content and nowhere else.
- Actions are as wide as their labels, right-aligned, with the main action
  last (e.g. Delete, then Run now); only Start audit spans the width.
- A monitor scheduled from History sets its run window (days, hours, time
  zone, with the week heatmap) in its setup, before it is activated; its card
  no longer repeats the interval and key rows the setup asks for. The
  editor's runs-a-week estimate now counts intervals under an hour (every
  10 min over 60 h: about 360 runs, not 60).
- Tests check the block order, gap, text start and action rows on every page
  in the browser, and keep the markup and stylesheets to the template.

### Web UI: compact header on phones ([#231](https://github.com/mn567250/ekte/issues/231))

At 390 px the header took about 170 px over three rows before any content,
the section links hid "Audit" off the left edge without a hint, and the five
Analytics tabs wrapped with "Billing" alone on a second line.

- The phone header is two rows: the logo, version, one display settings
  button (theme, motion and language in a popover) and the accessibility link,
  then the section links. The hero starts about 115 px from the top.
- The section links and a primary tab bar of five or more tabs stay in one
  row and scroll sideways, fading at the edge that hides more.
- Tests measure the header rows, the hero position, the one-row bars and
  their fading edges on every page at 390 px, and the popover's keyboard
  behaviour; no page may style the header.

### Web UI: History run rows rebuilt ([#232](https://github.com/mn567250/ekte/issues/232))

History rows were 58, 88 or 108 px tall depending on how their mono details
wrapped, and their actions floated between the lines.

- Every row has two lines of one height: time, verdict, score and grade, then
  one muted details line ("Check · Monitor · standard · openai · Streaming ·
  p50 1,300 ms") in the UI font.
- The row actions are centred on the first line.
- A monitor's run links to its monitor instead of showing a disabled bell.
- On phones the details wrap without a line starting or ending in " · ", and
  a group's trends sit in one row under its title.
- Tests measure row heights, action alignment, the hover and focus reveal and
  the separators in the browser, and keep the details out of mono and the row
  free of offsets.

### Web UI: one responsive KPI grid ([#233](https://github.com/mn567250/ekte/issues/233))

Key-figure tiles changed their column count by tab (4, 5 or 2), wrapped
labels onto three lines and let the values of one row drift up to 22 px apart.

- Tiles take as many columns as fit (each at least 150 px) on every tab; no
  page sets a column count of its own.
- Label, value, change and caption sit on rows shared across a row of tiles,
  so the values of a row share one baseline at every width.
- Labels are shorter ("Rate-limited", "Timeouts", "Impaired") and take at most
  two lines.
- The impaired share is no longer a dashed tile: a small "All calls" tag names
  its other base.
- Tests keep the grid in `kpi.css`, measure baselines, label lines and
  change colours in the browser, and require a tag on every tile that starts
  a new group.

### Web UI: one Table, one Disclosure and one EmptyState ([#227](https://github.com/mn567250/ekte/issues/227))

Tables, expanders and empty states each came in four or five versions, with
their own padding, headers, chevrons, borders and elements.

- **Table:** every data table (Analytics, the report's check details, the
  performance data, the Accessibility steps) is `ekte.css`'s `.tbl`: a
  label-style header, even cell padding (denser in wide analysis tables),
  numbers right-aligned in tabular figures with their sample size muted
  below. History's column header lines up with its rows without the
  negative-margin hack.
- **Disclosure:** always a button and a region, never a native `<details>`
  (whose looks and screen-reader output differ between browsers): the
  Knowledge base's add forms, groups and prompt, the Accessibility steps and
  the performance data table moved over. The chevron sits on the right of a
  standalone block and first in a list; frames are solid, dashed only for an
  "add" affordance (the Audit page's "Compare against a trusted baseline" is
  no longer dashed).
- **EmptyState:** an icon, one sentence and an optional action, centred, on
  every page (no audits yet, nothing matching the filters, no data in the
  range, nothing running, no findings).

### Web UI: one Callout and one Note for messages ([#226](https://github.com/mn567250/ekte/issues/226))

Messages came in many boxes of their own (`.errbox`, `.infobox`, `.okbox`,
Analytics' grey `.note` boxes, the Monitors' amber "Finish setup" panel and
window warnings, History's delete confirmation, the master-key bar's own
tones), so a page warning, an inline hint and a call to action looked alike.

- **Callout:** the page notice's box, in two sizes (page, inline) and five
  tones (info, success, warning, critical, neutral), for messages that need
  attention or action. Load and form errors, the Audit form's hints, the
  Knowledge forms' outcomes, the Accessibility page's load error, History's
  delete confirmation, the Monitors' run-window warning and the master-key bar
  all use it (`EkteNotice.callout` in `notice.js` for inline ones).
- **Note:** an inline hint is one muted line with an info icon and no box
  (Analytics' chart notes, the run-window hint).
- **"Finish setup"** on Monitors is a warning Callout with the form below it,
  not an amber box around the form.
- **Key storage is said once on Monitors:** the steady-state page notice and
  the line under the monitor list repeated what the API key storage setting
  says; the notice now appears only when there is something to do.

### Web UI: tabs in two levels, selection in three looks ([#225](https://github.com/mn567250/ekte/issues/225))

Main tabs, sub-tabs and segmented controls all showed their selection as the
same solid green block, so navigation and filters looked alike, and in the
dark theme these blocks were the brightest thing on the page. Each tab bar
also had its own rules for icons, counts and widths.

- **Primary tabs** (Audit, Monitors, Knowledge, Analytics): a sunken rail
  with the selected tab as a raised card-coloured pill, like the current page
  in the header. Every primary tab has an icon (Analytics' five tabs gained
  theirs). Up to four tabs share the rail equally; five or more are as wide
  as their labels.
- **Secondary tabs** (Analytics' sections): text tabs on a hairline, the
  selected one underlined.
- **Choices inside a panel** (segmented controls, chips): a light green wash
  with a green border and text. A solid green fill is kept for a view's one
  main action.
- **One count badge** on tabs, tinted blue while work is under way; the
  "Running" tabs of Audit and Monitors behave alike (selectable, with an
  empty state).
- Analytics no longer repeats the selected tab's label as a heading above
  each panel (screen readers still get it).
- The Audit stepper (Configure, Scan, Report) is a plain progress line, so it
  no longer looks like another row of tabs.

### One verdict scale for scores, grades and badges ([#228](https://github.com/mn567250/ekte/issues/228))

A score, its grade and the verdict badge could show different colours for the
same run (score 60 amber next to grade B in green), info blue doubled as a
verdict colour, the report page coloured scores by thresholds of its own
(85 / 70), and the web UI, CLI, reports and alerts each named the risk levels
differently ("Mostly trustworthy", "LOW RISK", "Low risk"). There is now one
scale, `ekte/risk_scale.py`, and a test keeps every copy of it in line.

- **One ladder, one voice** everywhere (web UI, CLI, Markdown / HTML / PDF
  reports, alerts and the docs, in every language): Consistent · Mostly
  consistent · Deviations found · Likely substituted, plus Insufficient
  signal.
- **One colour and one icon per step:** the brand green (✓), a new olive
  `--fair` (≈), amber (▲) and red (✗). Info blue is no longer a verdict, and
  `--success` is the brand green itself, so two greens no longer compete in
  the dark theme.
- **Grades sit on the same steps** (A, B consistent; C mostly consistent; D
  deviations; E, F likely substituted) and a score wears its grade's colour,
  on History, Analytics, the report page, the Audit page's live checks and
  the KPI tiles. On History and in the report, the score takes the run's own
  grade, so the two never disagree.
- Monitors' last-result badges carry the step's icon, as on History.

### Web UI: one formatter for numbers, units and relay names ([#229](https://github.com/mn567250/ekte/issues/229))

History showed latency as "1300ms", Analytics as "1,900 ms"; the Analytics
trend legend named relays by their full URL while the chips above it used
the host. Every number, unit, count and relay name now goes through one
module, `fmt.js`, and a test keeps pages from formatting by hand again.

- **Numbers and units:** locale grouping and a space before the unit on every
  page ("1,300 ms", "p50 1,300 ms", "45%"), the same decimals per unit;
  counts in sentences are grouped too ("1,300 runs"). The audit performance
  chart's time ticks read "100 s" on the page and in the exported report.
- **Units written out** in chart axis captions ("milliseconds", "tokens per
  second"); dense tables keep the short form.
- **One relay name:** the Analytics series, legends, tables and notes use the
  name History, the filters and Monitors use (a saved name, else the host),
  never the raw URL; a long name is cut in the middle with "…" instead of
  breaking mid-word, the full name in its tooltip and for screen readers.

### Web UI: one set of design tokens, enforced ([#213](https://github.com/mn567250/ekte/issues/213))

Font sizes, letter-spacing, radii, control heights and motion were written
per page (22 font sizes, 85 hard-coded radii, 5 field and 6 button heights,
11 durations and 4 easing curves). They are now tokens in one block of
`ekte.css`, next to the colour tokens of `tokens.css`, and a test keeps them
there.

- **Tokens** ([#221](https://github.com/mn567250/ekte/issues/221)): a type
  scale of eight steps (11–26 px) plus the page title and the report grade,
  letter-spacing, spacing in 4 px steps, radius, control height, durations
  and easings. Every stylesheet, page and script under `ekte/web/static`
  uses them, including the self-contained styles of `perf.js` and
  `secretfield.js`; `chartmotion.js` reads its timings from the tokens.
- **Radius by role** ([#222](https://github.com/mn567250/ekte/issues/222)):
  chart keys, chips and code, controls, inner panels, page cards, pills and
  bars; `--r-card`, `--r-field` and `--r-btn` are gone.
- **Three control heights** ([#223](https://github.com/mn567250/ekte/issues/223)):
  every field, select and button is 32, 40 or 48 px tall (dense rows and
  inline edits, the default, the audit form). The segmented radio control of
  the audit and monitor pages is one shared component.
- **One label style** ([#224](https://github.com/mn567250/ekte/issues/224))
  for every uppercase label: form fields, table headers, key figures, card
  sections.
- **No drift**: `tests/test_web_design_tokens.py` fails on a literal font
  size, letter-spacing, radius, duration or easing outside the token block,
  on a label without the label tokens, on an unknown token and on a timing
  constant in a script; `tests/a11y/test_control_sizes.py` fails on a
  control of any other height.

### Web UI: visual bugs from the design audit ([#212](https://github.com/mn567250/ekte/issues/212))

- **Analytics tables fit the page** ([#220](https://github.com/mn567250/ekte/issues/220)).
  The leaderboard, call outcomes, model integrity and billing tables hid most
  of their columns off to the right (the leaderboard showed 6 of 13). Wide
  tables now show their main columns; **More columns** chips above the table
  add the others, and the choice is in the URL (`lb.cols`, `errt.cols`,
  `errg.cols`, `int.cols`, `bills.cols`), so **Copy link to this view** keeps
  it. At 1280 px every table fits without scrolling sideways; on narrow
  screens the row names stay in view while a table scrolls. Column headers
  wrap between words, and the scroll-edge shadow is softer.
- **Billing: the Metric select sits above the chart it drives**
  ([#217](https://github.com/mn567250/ekte/issues/217)), after the key figures
  (it does not change them) and with room above it.
- **Wording** ([#218](https://github.com/mn567250/ekte/issues/218)): legends
  and tooltips say "1 run" and "1 request" instead of "1 runs"; group and
  time-bucket names inside sentences are lower case ("Summary by relay",
  "Call outcomes per time bucket (by day)"), in every language.
- **History: no dangling "·"** ([#219](https://github.com/mn567250/ekte/issues/219)).
  A run's details no longer start or end a line with a separator; the
  **Monitor** badge leads the line.

### Web UI: one filter pattern, browser-cached answers and live updates on History, Analytics and Monitors ([#150](https://github.com/mn567250/ekte/issues/150))

History, Analytics and Monitors now work the same way: one filter panel that
shows only the fields that apply to the page, filters kept in the URL, every
part of a page loaded from one cached URL, and new data shown without a
reload. Steps [#151](https://github.com/mn567250/ekte/issues/151) to
[#161](https://github.com/mn567250/ekte/issues/161).

#### Breaking changes

- **History defaults to the last 30 days** (was: all time), as Analytics
  does; the default is defined once in `filters.js`. **All time** writes
  `range=` (empty) into the URL (#152).
- **Day ranges no longer end at now.** `range=7d` / `30d` / `90d` / `365d`
  are today plus the previous N − 1 calendar days from 00:00 in the viewer's
  time zone: answers have `"to": null`, `from` is a local midnight in `tz`,
  and the canonical `filters` of an answer hold `range` and `tz` (#152).
- **The widgets' own zone keys are gone.** `trend.tz`, `heat.tz` and
  `errors.tz` are now a 400 `unknown parameter`: the shared `tz` replaced
  them (#152, #161).
- **`GET /api/watches` answers differently** (#158). It takes the shared
  monitor filter keys and refuses every other key (`range` and `risk`
  included) with a 400; each row gains `state`, `alerting`, `relay_key` and
  `relay_label`; the live fields `running`, `queued` and `progress` are gone.
  They are in `GET /api/jobs` (job `monitor-<id>`, `watch_id`, `status`
  `queued` or `running`, `progress`).
- **`groups.focus` answers `{"id", "found", ...}`**: `{"id", "found": true,
  "key"}` for a run on the page (was `{"id", "key"}`), and
  `{"id", "found": false, ...}` instead of `null` for one that is not (#157).
- **Monitor links to History** use `runs.focus=<id>` and the default period
  instead of `range=` and `#r-<id>`; the old saved Monitors filters
  (`ekte.v2.monitors.filters`) are no longer read (#160).

#### Added

- **Change signal `GET /api/version`** (#151): `{"data", "live"}`, two opaque
  tokens with an `ETag` (`304` while unchanged), under 5 ms p95 and scanning
  no table. `data` changes with every history write from any process (a CLI
  audit included) and with a knowledge-base change; `live` when a job or
  monitor run is queued, starts or ends, when a monitor is created, edited or
  records a run, and when the master key is entered or locked. `watches.db`
  gains a `meta` table with a `data_version` counter (schema version 5).
- **Live updates** (#156, #160, #161). Every page asks `/api/version` every
  10 s while its tab is visible, never while it is hidden (`static/live.js`,
  `window.EkteLive`). **Analytics** then updates its panels in place,
  quietly, keeping focus, scroll position, open tables and sub-tabs;
  **History** keeps its list and shows "N new runs" with **Show** (or
  "History changed" with **Refresh**), announced once. **Monitors** reloads
  its list only when a filter, a run or a monitor changed, and follows a
  running monitor's progress through its event stream instead of polling
  every 2 s. The **Audit** page's Running list does the same instead of
  polling `/api/jobs` every 2–5 s.
- **Day ranges from local midnight and a viewer time zone** (#152). `30d` on
  Nov 10 is Oct 12 00:00 → now, labelled "Oct 12 – Nov 10"; the summary
  compares it with the 30 calendar days before. The cache key and `ETag`
  change once a day instead of every minute. `24h` stays an exact span. The
  new shared key `tz` (IANA name, default `UTC`; unknown: 400) is added to
  every widget request but never to a page URL, so a shared link resolves
  in each viewer's own zone.
- **Browser-held answers** (#153). The pages leave their answers to the
  browser's HTTP cache, so a reload or a change of page revalidates them
  (`304`) instead of loading them again. `GET /api/history/status` and the
  report detail `GET /api/history/{id}` (also `?trend=1`) are now cached with
  an `ETag` too.
- **Filters remembered across pages** (#154). Filters chosen on one page
  follow you to the others through the navigation when the link has no
  filters of its own; the URL always wins, each page updates only the filters
  it shows, and the search text stays with its page. **Keep filters across
  pages** in the filter panel's foot (on by default) switches to separate
  filters per page.
- **The runs of one monitor** (#155): the run filter **Monitor**
  (`watch=<id>`) on History, Analytics and every endpoint behind them;
  `GET /api/filters/options` lists each monitor with its run count, and the
  runs of a deleted monitor stay filterable as "Deleted monitor #<id>".
  History's database schema 16 copies each run's monitor onto its row.
- **A link to a run outside the filters shows it** (#157). The `focus`
  answer of `GET /api/history/groups` and `/runs` says when a run exists but
  is outside the filters (`outside`, `started_at`, `by_range_only`,
  `excluded_by`). When only the range leaves it out, History widens the
  range to the run's day and says so once; otherwise it offers **Show it**,
  which clears the filters that leave it out.
- **Monitors API** (#158). `GET /api/watches` is filtered on the server
  (`q`, `surface`, `relay`, `model`, `suite`, `api`, `stream` plus the
  Monitors-only `state` and `alerting`) and cached; the new
  `GET /api/watches/options` counts monitors per value under the other
  filters. Both answer `304` until a monitor is created, edited, deleted or
  runs, and stay under 50 ms p95 with 200 monitors. They accept `tz` (which
  every page request carries) and ignore it; an unknown zone is still a 400.
- **Links between the pages, filters filled in** (#159, #160).
  `EkteFilters.PAGES` lists the keys each page shows and
  `EkteFilters.href(page, state, extra)` builds the links, keeping only the
  target page's keys. Every History group has **Open in Analytics** and
  **Monitors for this relay and model**; every monitor has **Open in
  Analytics**, **Open in History** and **From run #n**, which open the exact
  run even when it is older than History's period; the Analytics filter
  panel offers **Monitors for these filters**.
- **The Monitors page joins the pattern** (#160): the shared filter panel
  with **Status** and **Alerting**, filters in the URL, "No monitors match
  these filters" with **Clear filters**.
- `scripts/bench_fixture.py` writes 200 monitors (`--monitors`; `--watches`
  still works), and the budget tests cover `/api/version`, the Monitors
  endpoints, History's status and report detail, `watch=` and the day
  ranges. Every case stays under its budget on the 20k-run fixture.

#### Fixed

- **A custom date range starts at local midnight** (#192). A bare date in
  `from` / `to` (`YYYY-MM-DD`, as the date picker writes it) is now 00:00 of
  that day in the viewer's time zone (`tz`), as the day presets are, instead
  of 00:00 UTC; times without an offset are still UTC and times with one are
  kept as given.
- **The "(unknown)" relay and model filter matches runs** (#191). `relay=-`
  and `model=-` now select the runs without a relay URL or without a claimed
  model (the stored `(unknown)`), on History, Analytics and
  `GET /api/watches`, as `-` already did for the other keys. `-` and
  `(unknown)` are one value with one cache key, and the filter panel shows and
  selects one "(unknown)" option for both.

### Monitors: run window per monitor ([#165](https://github.com/mn567250/ekte/issues/165))

A monitor can have a run window, for example Mon–Fri, 07:00–19:00,
Europe/Berlin; outside it the scheduler does not start the monitor, which
saves storage for evidence files. Set it on the Monitors page (**Run window**).
The editor shows how many hours a week are no longer checked. **Run now**
ignores the window; a scheduled run that waited past the end of the window is
skipped. `GET /api/watches` adds `run_window`, `in_window` and
`next_window_ts`; `POST` and `PATCH /api/watches` accept `run_window`
(`null` clears it). `watches.db` gains a nullable `run_window` column
(schema version 4). See the [monitoring guide](docs/guide/monitoring.md).

The run window editor follows the prototype's layout: presets, days, From /
To / Time zone, then the week drawn by the Analytics peak-hours heatmap in
4-hour blocks (each block shaded by the share of its hours the monitor runs),
then the coverage line with the real number of runs at the monitor's check
interval. An end hour on the next day reads "06:00 (+1)". "Next window" now
falls exactly on the hour (it could read 06:59 for a 07:00 window). On a
phone, the heatmap legend no longer breaks "100 %" into one character per
line (Analytics too).

### Web UI: the version in the header, linked to its changelog ([#202](https://github.com/mn567250/ekte/issues/202))

The header of every page shows the running ekte version, as a link to its
changelog. An installed package shows `v<version>` and links to
`CHANGELOG.md` on GitHub at the release tag. A source checkout (an editable
install such as `uv sync`, or ekte run from the source tree) shows
`v<version>+dev` and links to the new `GET /changelog`, which serves the
checkout's own `CHANGELOG.md` as plain text: unreleased and uncommitted
entries included, because that is the code that runs. Installed packages have
no `/changelog` route.

### Reports: every result that could not judge says why and what to change ([#204](https://github.com/mn567250/ekte/issues/204))

A check that is not counted because a request failed, too few samples were
left or its dimension did not run now carries a recommendation naming what
to change, in every UI language.

- **Performance consistency** (latency, time to first token, throughput; chat,
  embeddings and rerank) counts the probe requests it left out and why
  (`requests`, `failed`, `cached`, `missing` in the evidence) and recommends
  the fix for the main reason. A relay that ignores `stream: true` (no
  streamed content delta, so no TTFT and no decode speed) is now named as
  such, with `--performance-non-streaming` as the alternative. The standard
  suite's 5-request probe, below the 10 samples consistency needs, points to
  the deep, full and custom suites.
- **Raw requests under a finding** list only the requests that finding rests
  on: the consistency, load, cache, scaling and "no successful probe"
  findings now name them, instead of showing every request of the detector.
- **Failed probes across the detectors** (billing, capability, determinism,
  model identity, protocol, response attributes, security headers, vision,
  embeddings, rerank, prompt cache) get one shared recommendation per kind of
  failure: timeout, HTTP 429, 400/422, 401/403, 404, 5xx, network, ekte
  itself, or an empty answer (`ekte/detectors/advice.py`).
- **Vague inconclusive results** (injected prompt, integrity canaries, no
  identity evidence, the LLM judge, the context-window ladder, a skipped
  fingerprint) say what to change, or that nothing needs to change.
- **A dimension that did not run** says why and what would run it (the suite
  it needs, a baseline, a judge or a disabled check) instead of "Not run in
  this suite.", in the report and the Web UI.
- A test enforces a recommendation on every not-counted inconclusive outcome.

### Web UI: relay and model filters are dropdowns with checkboxes ([#205](https://github.com/mn567250/ekte/issues/205))

**Relay / provider** and **Claimed model** in the filter panel (History,
Analytics, Monitors) are now a button the size of the other filters. It
opens a list of checkboxes with the run counts, **Select all** and **Clear**,
and a search box once a list has six or more values (**Select shown** then
ticks only the matches). The open lists no longer take two grid columns, leave
empty space beside the shorter fields or cut off their last entry.

- The button reads **All**, the one chosen value, or e.g. **2 relays** with a
  count badge. Ticking every value keeps them all in the URL; only an empty
  selection means All, so a link never widens to relays or models that
  appear later.
- Keyboard: ArrowDown (or Enter / Space) opens the list and moves into it,
  the arrow keys move through it, Space or Enter ticks, Escape closes it and
  returns to the button; clicking or tabbing outside closes it too. The list
  stays open, with focus on the same value, while new counts load.
- The URL keys, `(unknown)` handling and `/api/filters/options` are
  unchanged.

### Web UI: every key figure looks and works the same ([#208](https://github.com/mn567250/ekte/issues/208))

The key figures of the web UI used five different styles. They are now one
tile everywhere: the label, the value, how it changed since the previous
period (better or worse), how many runs it rests on, and an info button that
explains how a rate is counted.

- **Analytics.** **Errors and reliability** shows its success, error,
  rate-limited and timeout rates as tiles with their change since the
  previous period; the impaired share stays apart after a divider (it counts
  all calls, not only the answered ones). **Relay overhead**, **Model
  integrity** and **Billing** open with tiles of their overall figures.
- **Audit.** The live performance panel and a report's performance figures
  use the same tiles; the report adds successes, timeouts and rate limits
  (429) as tiles. The live tiles update in place while an audit runs.
- **History and reports.** The group trends and a report's health score and
  verdict confidence use the compact form of the tiles.
- `GET /api/analytics/summary` takes `kpi.set` (`overview`, the default and
  the answer as before; `errors`, `overhead`, `integrity`, `billing`); every
  tile also carries `hint_key` and `group`. `GET /api/metrics` lists the sets
  as `kpi_sets`.

### Web UI: every Analytics table can be sorted by its columns ([#207](https://github.com/mn567250/ekte/issues/207))

Until now only the leaderboard on **Analytics** could be sorted. Every table
on the page now has sort buttons in its column headers: the leaderboard, the
**Show as table** tables under the trend, peak-hours, errors and billing
charts, call outcomes per group, relay overhead, model integrity and the
billing summary.

- The first click sorts largest first (names, times and weekdays: A–Z or
  earliest first), the second flips the direction, the third goes back to
  the table's own order (the leaderboard's: best median score first).
- Rows without a value stay last; ties keep their order. Weekdays, hours and
  time buckets sort by their place in time, not by their names. Forecast rows
  stay after the measured rows.
- **Model integrity** check columns sort by verdict: failed, warnings,
  passed, then not checked or inconclusive.
- The sort is in the URL, one key per table (`lb.sort`, `cmpt.sort`,
  `heatt.sort`, `errt.sort`, `errg.sort`, `ovh.sort`, `int.sort`,
  `billt.sort`, `bills.sort`; value `<column>.<asc|desc>`), so **Copy link to
  this view** keeps it; existing `lb.sort` links still work. A sort stays when
  the grouping or metric changes, as long as the column is still shown.
- Sorting redraws only that table without loading data again; the focus stays
  on the button, `aria-sort` marks the sorted column, and screen readers
  announce the new order.

### Metrics, filters and History/Analytics rework ([#117](https://github.com/mn567250/ekte/issues/117))

History and Analytics now show the same numbers, computed once on the
server. Every request of a run has exactly one outcome, so the success,
error and rate-limited (429) rates add up to 100% and agree between the
report, History and Analytics; over several runs they are pooled (Σ counts ÷
Σ base), values per run (score, latencies, speeds, billing ratios) are
medians, and a single run always shows its own stored value. Filtering,
grouping, sorting, aggregation and paging run in SQLite behind one URL schema
shared by both pages, History reaches every run instead of the newest 500,
the browser only draws, and answers are cached until any write — a CLI audit
in another process included. Every widget answers in under 50 ms p95 on a
20,000-run history.

Saved runs are carried over: the schema migrations fill every new per-run
column for the runs already saved, and the analytics backfill re-extracts
older runs once. The first start of the new version says so on stderr —
which database, from which schema version to which, where the backup is, and
how many saved runs it re-extracts.

#### Breaking changes

- **Rate definitions** (#118): the stored `success_rate`, `error_rate`,
  `timeout_rate` and `rate_limited_rate` use the outcome model below: their
  base is every target request of the run except repeated attempts and
  network / ekte failures, so success + error + 429 rates add up to 100%. The
  reliability check's own rate (used for scoring only) is labelled
  "Reliability check success rate". Old runs are re-extracted
  (`EXTRACT_VERSION` 4).
- **HTTP API (internal `/api/`)**:
  - `/api/analytics/options` is replaced by `GET /api/filters/options` (#123).
  - Analytics parameters follow the query core: `stream`, `exec`,
    `trend.metric`, `trend.key`, `trend.tz` instead of `stream_mode`,
    `source`, `metric`, `keys`, `tz`; there is no `tz_offset`; the leaderboard
    takes `board.by`, breakdown `breakdown.metric`; an unknown key is a 400
    (#121, #123).
  - `GET /api/analytics/summary` answers `tiles` (the 12 KPI tiles) instead of
    `kpis` (#123).
  - The error classes are `success`, `rate_limited`, `relay_timeout`,
    `relay_5xx`, `relay_4xx`, `relay_other`, `network` and `local` (was
    `client_4xx`, `server_5xx`, `timeout`, `other`), with `*_rate` keys
    instead of `*_share` (#123).
  - `GET /api/history` (the newest 500 runs, `limit` / `perf` / `relay`) is
    removed: the History page reads `/api/history/groups` and
    `/api/history/runs`; scripts use the public `GET /api/v1/history` (#127).
  - History's time order and time filter use the run's start time instead of
    its save time; ties go to the most recently saved run (#121, #124).
- **URLs**:
  - Both pages keep their whole view in the query string: Analytics moves from
    the `#fragment` (`?tab=trends&range=30d&trend.metric=…`), History's sort
    and trends move from localStorage (`groups.sort`, `trend.metrics`,
    `runs.focus`); old fragment links open the defaults (#125, #126, #127).
  - Filter keys are those of the query core: `stream_mode` → `stream`,
    `source` → `exec`, History's `days` / `min` → `range` / `min_score`; old
    `base_url=` / `host=` / `days=` / `min=` links open the defaults (#121,
    #127).
  - The monitors' "Open in history" links use `relay=` (the relay key)
    instead of `base_url=` (#125).
- **Python API**:
  - `history.write_mark()` is removed; use `history.data_version()` (#120).
  - The Python Analytics path is removed (#128): `ekte.web.analytics` keeps
    only the shared constants, `AnalyticsError`, `metric()`,
    `metrics_for()`, `percentile()`, `RelayResolver` and the bucket helpers;
    `options`, `summary`, `series`, `leaderboard`, `breakdown`, `errors`,
    `integrity`, `parse_filters`, `run_value`, `aggregate` and their helpers
    are gone (use `ekte.web.query` and `ekte.web.analytics_widgets`), as are
    `history.analytics_runs`, `analytics_dimensions`, `analytics_requests`,
    `analytics_request_classes`, `REQUEST_CLASSES` and `surface_counts`.
- **Database**: `history.db` schema version 13 drops the duplicate
  `history` columns `latency_p50_ms`, `ttft_p50_ms`, `decode_tps_p50` and
  `perf_done` (on SQLite 3.35 or newer; an older SQLite keeps them unused).
  An older ekte cannot open a database after the upgrade (as with every
  schema step) (#128).

#### Added

- **Outcome model** (#118): every request gets exactly one outcome
  (`ekte.errorclass.outcome()`, `OUTCOMES`: success, network, local,
  rate_limited, relay_timeout, relay_5xx, relay_4xx, relay_other; repeated
  attempts excluded), and `ekte.perf.outcomes.run_outcomes()` counts them
  over all target requests of a run. Reports carry a new `outcomes` section
  (report schema 1.3); `history.db` schema version 9 adds `history_outcomes`
  (counts per run, op and outcome) plus `impaired_rate`, `requests_total` and
  `requests_judged` in `history_metrics`.
- **Relay map** (#119): `history.db` schema version 7 adds `relay_map`, which
  maps every distinct run URL to its knowledge-base relay so SQL can group and
  filter runs by relay; `ekte.web.relay_map.ensure_relay_map()` keeps it in
  step with `ekte.knowledge.relays.kb_version()`.
- **Data version and response cache** (#120): `history.db` schema version 8
  adds a `meta` table whose `data_version` is bumped by every write from any
  process; widget endpoints use `ekte.web.cache.cached_endpoint` (LRU with
  single-flight, no time slot) and answer with `ETag` /
  `Cache-Control: no-cache` and `304 Not Modified` instead of `no-store`;
  reads share one read-only connection per thread
  (`datadir.read_connection`).
- **Query core** (#121): `ekte.web.query` is one filter parser and URL schema
  for History and Analytics (`parse_query`, `Query.canonical()`; widget keys
  are namespaced with a dot), one SQL `WHERE` for every filter
  (`select_runs`), and `aggregate` (median, pooled rates, shares), `series`
  (time-zone buckets in SQL) and keyset `page_runs` computed in SQLite, with a
  Python fallback for `median()` / `percentile()`. Schema version 10 adds the
  covering index `idx_history_query`; `scripts/bench_fixture.py` builds the
  20k-run benchmark history.
- **Metric registry** (#122): `ekte/web/metrics.py` is the one metric
  catalogue (ids, units, display `format`, `agg`, surfaces, direction, i18n
  label keys `metric.<id>`, `.short`, `.kpi`, `.agg_hint` in every language),
  with `grade` as a metric, the lists `KPI_GRID` (12 tiles) and
  `HISTORY_TRENDS`, and `present()` computing colour family, grade, delta
  direction and trend key on the server from `ekte.scoring`'s now public
  `GRADE_THRESHOLDS` / `rating()`; `GET /api/metrics` serves the catalogue.
- **Analytics API** (#123): one GET per widget, computed in SQLite by
  `ekte/web/analytics_widgets.py` — `/api/analytics/summary` (the 12 tiles,
  with Error rate and Latency p50 added; chat-only tiles `applies: false` on
  other surfaces), `series`, `heatmap` (new), `leaderboard`, `breakdown`,
  `errors` (outcome classes, `relay_error_rate`, `impaired_rate`, a
  per-minute `errors.run` timeline) and `integrity`, plus
  `GET /api/filters/options` (every filter key's values with run counts
  under the other filters).
- **History API** (#124): `GET /api/history/groups` (groups ordered and
  keyset-paged on the server, with relay label, base URLs, run count, newest
  run and one or two `trend.metrics`) and `GET /api/history/runs` (one
  group's rows, keyset-paged; `runs.focus` returns the page holding a run) in
  `ekte/web/history_api.py`; `GET /api/history/{id}?trend=1` adds
  `history_trends`.
- **Shared filter component** (#125): `ekte/web/static/v2/filters.js`
  (`EkteFilters`) owns the filter fields of the URL schema, keeps the view in
  the query string (localStorage only as a fallback), fetches widgets in
  parallel with ETag / 304 reuse, aborts superseded requests and carries
  "Copy link to this view"; `/api/watches` rows gain `relay_key`.
- **Analytics page draws from the server** (#126): the KPI grid is the
  server's 12 tiles in a fixed 4 × 3 grid (2 columns on phones), chat-only
  tiles keep their slot as "n/a", deltas are coloured by the server's
  direction, success and error rate explain their pooled base; the
  Reliability tab shows the outcome classes and keeps network and ekte
  failures apart, greyed out; filters are the shared fields with a page-wide
  "Group by", and the leaderboard ranks relays, models or relay × model
  pairs.
- **History page draws from the server** (#127): groups, rows, order, grades,
  colour families and trend text come from the server, so every run is
  reachable through filters and "Show more" (rows and, new, groups); the trend
  picker offers Score, Grade, Latency p50, TTFT p50, Decode speed p50 and
  Error rate, one or two at once (the others disabled, with a "2 / 2" hint).
- **Within budget** (#117): schema version 11 gives every run an integer relay
  id (`history_metrics.relay_id`, `relay_group`), schema version 12 keeps its
  outcome counts (`history_metrics.outcome_<outcome>`) and its combination of
  few-valued filter values (`facet_id`, `facet_combo`) on its metrics row,
  all kept by triggers; `filters/options` names a relay as History does.
- **Every widget under 50 ms p95** (#145): schema version 14 gives every run a numeric run row on `history_metrics` (`ekte/web/run_row.py`, which replaces `facets.py`: start time in exact Unix microseconds `started_us`, score, grade and risk as numbers, `model_group` and other lookup ids, one set of triggers, filled by the migration) and a covering index of it in relay × model order (`idx_run_row`), so no aggregation reads `history` (joined only for text search and page rows) and relay / relay × model groups need no sort; answers are byte-identical on the benchmark parameter sets. `RunSelection` reads `m` only (`.text` instead of `.relay` / `with_relay()`); `query.Cell` is a named tuple.
- **End-to-end checks** (#128): `tests/test_metrics_e2e.py` checks that the
  rates agree between report, History and Analytics and add up to 100%, that
  one run's aggregates are its stored values, that a save from another
  process drops the cache, and that the pages hold no metric maths, grading
  or classification; the upgrade tests open every page and widget on each
  released fixture.

#### Changed

- `GET /api/v1/history?perf=1` reads the performance headline from the run's
  extracted metrics (one store per value); a boolean in a report's p50 field
  is no longer read as 1 (#128).
- Locale strings only the old History and Analytics pages used are removed
  from every language (#128).
- Docs: `docs/dev/architecture.md` "Metrics and filters", the endpoint list in
  `docs/dev/web-server.md` and `ekte/web/server.py`, the "no business logic in
  pages" rule in `docs/dev/ui.md`, and the rates explained for users in
  `docs/guide/web-ui.md` (#128).

### Added

- **Forecast in Analytics › Trends
  ([#148](https://github.com/mn567250/ekte/issues/148)).** *Comparison over
  time* has a **Forecast** select (off by default; the next 12 / 24 hours, 3 /
  7 days or 2 / 4 weeks, by bucket size). Each median series then continues as
  a dashed line with its p25–p75 band, widening the further ahead it reaches:
  a straight line through the bucket medians, weighted by runs, fitted only
  since the series' last ekte-version or knowledge-base mark and since a
  detected step in the data (a backend or model change), with odd buckets left
  out. A note says per series whether it is rising or falling and by how much,
  or why there is no forecast (fewer than 6 buckets with 3 or more runs, or a
  pooled rate without a band). The data table lists the forecast buckets as
  estimates. The server computes it from the buckets it already returns
  (`trend.ahead` on `GET /api/analytics/series`, the `forecast` object per
  series; `ekte/web/forecast.py`), with no extra query.
- **Upgrade fixture for 0.34.0.** `tests/fixtures/upgrade/v0.34.0/` is a data
  directory written by the released 0.34.0 from PyPI (history, monitors with
  stored and unstored keys, your own knowledge-base entries); the upgrade tests
  open it with the current code and check that nothing is lost.
- **Performance budget in CI (internal,
  [#162](https://github.com/mn567250/ekte/issues/162)).** A new CI job,
  "performance budget", runs the budget tests of the query core, the Analytics
  widgets and the History API (`EKTE_BENCH=1 pytest -m slow`) serially on
  every pull request into `main` and `*/integration`. It skips pull requests
  that change only documentation or locale fragments. The 20,000-run fixture is
  built once per run, every case's p50 / p95 goes to the job summary
  (`scripts/bench_report.py`), and the JSON goes to the `bench-report`
  artifact. Every budget test times its cases the same way (40 calls
  after a warm-up, the garbage collector frozen before each case, p95 by
  nearest rank). Budgets are calibrated for CI runners; the local 50 ms budget is
  unchanged. With `EKTE_BENCH_REPORT=<path>` the tests also write that JSON
  locally (`tests/bench_report.py`).

### Changed

- **Faster cold Analytics widgets (internal,
  [#164](https://github.com/mn567250/ekte/issues/164)).** Widgets called
  without `surface` share one count of the selection's surfaces per selection
  and data version (`analytics_widgets.SURFACE_CACHE`, keyed like the cached
  answers) instead of counting the surfaces in every call. The leaderboard and
  breakdown build their cells as dicts directly from the fetched rows
  (`query.aggregate_rows`), and each metric's judgement is prepared once
  (`metrics.judge_of`), not per cell. Where SQLite has no `median()` /
  `percentile()` (as on the CI runners), the Python median aggregate adds each
  row through a bound `list.append` and filters once at the end, which makes the
  median-heavy widgets about 20 % faster there. The pooled-rate and share
  aggregates use shorter SQL that gives the same values. Answers are
  byte-identical. The CI performance budget drops from 180 ms to 120 ms
  (recalibrated with 5 runs: slowest p95 77.5 ms, before 124.9 ms).

### Fixed

- **The accessibility LLM review is current for the changed pages**
  ([#265](https://github.com/mn567250/ekte/issues/265)). All 54 requests (6
  pages × 8 languages, plus one translation comparison per page) were exported
  again and answered by Claude Code subagents without an API call. The review
  found nothing in any step. `a11y-llm-review.json` and the conformance report
  (`bitv-report.json`) carry the new review, and exporting again changes no
  request. The review also caught a German typo: the Monitors hint "… läuft sie
  höchstens alle 5 Min.." ended in two full stops. It now reads "… läuft sie
  alle 5 Min. höchstens einmal."

- **A page notice's role follows its importance**
  ([#193](https://github.com/mn567250/ekte/issues/193)). `EkteNotice.show`
  (`notice.js`) now takes the role from one pure choice, `EkteNotice.roleFor`:
  a critical notice (`error` is treated as `critical`) is `role="alert"`, so
  assistive technology announces it at once, and every other notice is
  `role="status"`, announced politely. A new `role: false` option sets no
  role. History's new-runs notice uses it in place of removing the role after
  drawing, because the page announces that notice once through its own live
  region (#156). The rule "announced once, never on every poll" stays: the
  role is part of the notice's signature, so a notice redrawn unchanged
  changes nothing. New a11y tests check every page with a notice (Audit,
  History, Analytics, Knowledge, Monitors): a critical notice is an alert, any
  other is a status, and neither changes when it is repainted.

- **History's new-runs check no longer computes a trend it never uses**
  ([#194](https://github.com/mn567250/ekte/issues/194)). When a run is saved
  elsewhere, History counts the new runs from `/api/history/groups` with
  `groups.limit=1`, reading only `total_runs`; the request carried the page's
  `trend.metrics`, so the server computed one group's trend on every data
  change in every open History tab. `/api/history/groups` now accepts a
  request without `trend.metrics` (absent or empty) and then computes no
  trend (`trend_metrics: []`, each group's `trends: {}`); the count request
  sends no `trend.*` key and stays a cached URL (ETag, 304). The list request
  computes its trends as before. New budget case: "groups new-runs count".

- **A proxy that refuses the tunnel to the relay is kept as evidence and named
  for what it says** ([#175](https://github.com/mn567250/ekte/issues/175)).
  Behind an HTTPS proxy, a `CONNECT` the proxy answered with an error left only
  `ProxyError` and its status text in the record: no headers, no body, and
  wording that blamed the proxy even when it only reported that it could not
  reach the relay host. ekte now keeps the proxy's answer — its status,
  reason, headers, error page (up to 64 KiB, read for at most a second as the
  connection closes) and how long it took to answer — under `proxy` in the
  evidence exchange (evidence schema 1.1), and `proxy_status` /
  `proxy_wait_ms` on the request record (report schema 1.4; history column
  migration 15). The data table, the impaired-run warning and the reliability
  advice say what the answer means: 502/503/504 "relay host unreachable via
  the proxy" (check the host's reachability from the proxy: DNS and addresses,
  IPv6, a firewall or WAF dropping the proxy's address, load-balancer nodes),
  4xx "the proxy refused the tunnel" (its authentication or policy). Scoring
  is unchanged: these stay network failures, repeated and not counted against
  the relay. A re-scored run keeps the recorded answer. Runs saved before read
  as they did.
- **A background audit's live view no longer hangs as the audit finishes**
  ([#170](https://github.com/mn567250/ekte/issues/170)). A page that attached
  to an audit's event stream (`/api/jobs/{id}/events`) in the moment between
  the report being saved and the job's last event kept waiting forever,
  showing the audit as running. It now ends with the report.
- **Report warnings and failure classes in the web report and `--compact`**
  ([#166](https://github.com/mn567250/ekte/issues/166)). The web report view
  now shows `report.warnings` (the "run was impaired" warning, knowledge-base
  staleness, detector errors) in a Warnings section after the findings, as the
  Markdown/HTML/PDF exports do. Its performance block adds the network and ekte
  failure counts (not the relay's) and repeated attempts to each endpoint's
  summary line. The compact JSON carries `network_errors`, `local_errors` and
  `retried` per endpoint under `performance`, and `reliability.impaired`.
- **The performance charts no longer show failures that are not the relay's
  as relay failures** ([#172](https://github.com/mn567250/ekte/issues/172)).
  Since #94 only a relay failure counts against the relay, but the timeline
  charts (web report, live panel, HTML and PDF reports) still drew every
  failed request as the same red ×. A relay failure is still a red ×; a
  failure on the network path or inside ekte is now a grey ◇; an attempt that
  never counts (a repeated one, or ekte's `param_retry`) is a smaller, thinner
  grey mark of the same shape. Each has its own legend entry, the charts'
  accessible names count them apart ("1 failed at the relay; 2 failed on the
  network path or in ekte (not the relay's); 2 repeated attempts (not
  counted)"), and a note above the legend says how many requests failed on the
  network path or inside ekte and do not count against the relay. The marks
  keep at least 3:1 against the card (BITV 9.1.4.11). Translated into every
  UI language.
- **Typer 0.29.** The command line reference generator
  (`scripts/generate_cli_docs.py`, checked by `test_cli_reference_is_current`)
  crashed with `'TyperOption' object has no attribute 'type'`: Typer 0.29
  vendors Click and keeps only the Python annotation of an option. The type name
  now comes from that annotation, and `docs/reference/cli.md` is the same on
  Typer 0.27 and 0.29.

## [0.34.0] - 2026-11-07

Every saved run now keeps the raw requests and responses it rests on as
evidence (report schema 1.2, evidence schema 1.0). A finding shows the requests
behind it, evidence exports as HAR, a curl script or JSON, and `ekte rescore`
judges a recorded run again with a newer ekte without contacting the relay. The
knowledge base grows from 7 to 23 providers and from 130 to 244 models, with a
focus on open-weight models. Among the fixes: a monitor no longer runs twice in
a row (#108), and only the relay's own failures count against it. The new
dependency `zstandard` is installed with ekte.

### Added

- **The accessibility LLM review can be answered without an API**
  ([#109](https://github.com/mn567250/ekte/issues/109)).
  - `python -m tests.a11y.llm_review --export-requests DIR` writes the
    rubric, every request and a manifest.
  - Answers go in `DIR/answers/`, for example from one Claude Code subagent per
    page.
  - `--from-answers DIR [--update-report]` builds the same report as an API
    run and can apply it to the conformance report.
  - Exporting again keeps the answers of unchanged requests. The collected
    data does not depend on the time of the run: the seeded monitor is pinned
    at a fixed time and the report date is masked, as in the snapshots
    ([#112](https://github.com/mn567250/ekte/issues/112)).

  Developer tooling only.
- **Every raw request and response of a run is kept as evidence.** A run saved
  to history (web UI, monitors, `ekte watch`, `ekte embed`, `ekte rerank`) also
  writes every HTTP request it sent and every response it received to one file,
  `evidence/<run_id>.jsonl.zst` in the data directory: JSON Lines in one zstd
  stream, with when each chunk of a response arrived. Each line names the
  request's `seq` in `performance.requests`, so every request a report lists
  can be looked up; the report names the file with its SHA-256 (`evidence`,
  report schema 1.2), and the lines have a versioned schema of their own,
  `ekte/schemas/evidence.schema.json` (1.0). API keys, `--header` values,
  `Authorization`, cookies and the other sensitive headers are removed before
  anything is written. Measured on the test relay with full-length
  answers, a deep run's file is about 120–220 KB, less than its report. Switch it off per run (the audit
  form's **Raw requests/responses** setting, `"evidence": false` in
  `POST /api/v1/jobs`), per monitor (its **Raw requests/responses** setting),
  for `ekte watch` / `embed` / `rerank` (`--no-evidence`) or for the whole
  server (`ekte serve --no-evidence`, `EKTE_NO_EVIDENCE=1`). `ekte check`,
  `compare`, `image` and `audio` write it with `--evidence PATH`; the GitHub
  Action's `evidence: true` uploads it as a workflow artifact, also when the
  gate fails. Deleting a run deletes its file; files of runs that were never
  saved are removed after a day. ([#88](https://github.com/mn567250/ekte/issues/88))

- **The report shows the raw pairs behind a finding.** In the report of a saved
  run, **Show evidence** under a finding lists the requests of the check that
  produced it and opens each request as sent and response as received (with
  its chunk timing); **Raw evidence** → **Evidence file** downloads the whole
  file. The public API serves both: `GET /api/v1/history/{id}/evidence` (the
  file) and `GET /api/v1/history/{id}/evidence/exchanges` (a listing, the pairs
  of one `seq`, or one exchange), which also checks the file against the hash
  in the report. ([#88](https://github.com/mn567250/ekte/issues/88))

- **Findings name the requests they rest on, and evidence exports.** Each
  finding lists the `seq`s of the requests behind it (`evidence_seqs`; empty
  when it rests on none, such as the TLS check; absent where a detector judges
  all of its requests together), so **Show evidence** lists exactly those.
  `ekte evidence-export FILE|RUN_ID` and
  `GET /api/v1/history/{id}/evidence/export` turn the evidence into HAR (for a
  HAR viewer or browser dev tools), a curl script that sends the requests again
  (the key from `EKTE_API_KEY`; the file never holds it) or one JSON document,
  for all requests or those of `--seq`; the report view offers the same
  downloads per run and per request. ([#88](https://github.com/mn567250/ekte/issues/88))

- **Re-score a recorded run with a newer ekte.** `ekte rescore RUN_ID` (or a
  report file with `--evidence PATH`), **Re-score with this version** on a
  saved run in History, and `POST /api/v1/history/{id}/rescore` run the same
  audit again with the installed version, answering every request with the
  recorded response at the recorded timing instead of contacting the relay,
  so improved checks judge old runs. A check that now asks something the
  recorded run never asked reads inconclusive (`replay.missing`) instead of
  being scored on a guess. The result is saved as a new run (`rescored_from`)
  that shares the original's evidence file. Against the test relay, honest and
  dishonest deep runs replay with identical verdicts.
  ([#88](https://github.com/mn567250/ekte/issues/88))

- **Running median and p25–p75 band in the HTML and PDF reports.** The
  downloaded reports' performance timelines draw what the web UI's chart draws
  behind the dots: per endpoint the running median of its last 5 successful
  requests and their p25–p75, with a legend entry and (HTML) in the chart's
  accessible name. They also plot a non-chat audit's embedding and rerank
  calls, as the web UI does. ([#85](https://github.com/mn567250/ekte/issues/85))

- **Upgrade fixture for 0.33.1.** `tests/fixtures/upgrade/v0.33.1/` is a data
  directory written by the released 0.33.1 from PyPI (history, monitors with
  stored and unstored keys, your own knowledge-base entries); the upgrade tests
  open it with the current code and check that nothing is lost.
- **The knowledge base covers 23 providers and 244 models (was 7 and 130),
  with a focus on open-weight models that relays resell or swap in (#104).**
  New provider profiles: Mistral, Meta Llama, NVIDIA Nemotron, Cohere,
  Microsoft Phi, IBM Granite, xAI Grok, Ai2 (OLMo, Molmo), Nous Research
  (Hermes), Arcee, Deep Cogito and Liquid AI; the embedding providers Jina AI
  and Voyage AI; and the image providers Black Forest Labs (FLUX) and Stability
  AI. OpenAI gains its open-weight gpt-oss models, Google its Gemma models,
  Moonshot Kimi K3.1 Pro, and Qwen the open-weight Qwen3.8-27B and
  Qwen3.8-Flash-Next; DeepSeek V4 Pro and Flash know their GA release names
  (0813, 0731).
  Vendors without a public API of their own (Meta, Microsoft, Ai2, Deep Cogito,
  Liquid AI) are profiled because hosts serve their models; their profiles have
  no base URL. Values that no official page confirmed are left unknown (-1).
  This can change verdicts: a relay serving one of these models under another
  model's name is now recognised by name.
- **The identity check knows the brand words of these vendors and of Aleph
  Alpha, EuroLLM, OpenEuroLLM, Teuken and Velvet**, so a model naming one of
  them in place of the claimed model counts as a rival brand. Brand words that
  are also ordinary words ("phi", "granite", "hermes", "flux", "voyage" and
  others) count only when written as a name in the self-description. Fine-tunes
  of another vendor's model (Llama-Nemotron, Hermes, Molmo, Cogito) list the
  base model's brand as their own, so an honest answer naming it is no rival.

### Changed

- **History: trends line up across groups, and groups are named by relay.**
  Every trend tile in a group header now has a fixed size that depends only on
  its metric (and the language of its caption): the sparkline (96 × 36 px,
  also with more than two trends) spans both rows on the left, the caption
  sits above the latest value on the right. Every selected trend always gets
  its tile: a group with one run keeps the sparkline's space empty, a metric
  without data shows a dash. Too many tiles for the header wrap the same way in
  every group; on phones the tiles stack below the title. The "Tokens/s" trend
  is now "Decode speed p50", as in the performance report and Analytics.
  Groups are one claimed model on one relay as Analytics resolves it (a saved
  relay or provider, else the run's URL, shown as host and port), so runs
  against two base URLs of one saved relay share a group; the tooltip lists
  the URLs. Ports always tell relays apart: LM Studio and Ollama on one host
  are two relays, saved or not, and two unsaved URLs on one host and port
  are named by their paths. The **Relay / provider** filter lists these
  relays by name; a monitor's "Open in history" link passes its exact base
  URL (`base_url=`), and older `host=` links still select the relay when
  only one has that host and port. `GET /api/history?relay=1` adds each
  run's `relay` (`key`, `label`, `in_kb`, `kind`)
  ([#102](https://github.com/mn567250/ekte/issues/102)).

- **A failed request shows how long it took to fail.** On the performance
  chart's latency tab, the data table's latency cell of a failed request now
  holds its time to failure (`duration_ms`) instead of `—`, and the failure's
  tooltip shows it too, in the web UI and in the exported HTML report. The
  running median and its p25–p75 band still skip failed requests
  ([#93](https://github.com/mn567250/ekte/issues/93)).

- **New dependency `zstandard`** (for the evidence files). With it installed,
  httpx also offers `zstd` in `Accept-Encoding`; responses are decoded as
  before. `history.db` moves to schema version 5 and `watches.db` to 3 (a
  backup is made before the upgrade, as for every migration).

- **The performance timeline grows smoothly.** Its time axis ends where the
  last request ended instead of at the next rounded-up step (which left up to a
  quarter of the plot empty and grew in jumps), in the web UI and in the
  exported reports. While an audit runs, the live chart's time axis keeps up
  with the clock between requests; when an axis changes, the requests slide to
  their new place and the median line and band morph instead of jumping. None
  of this moves with reduced motion or the header's "Motion off".
  ([#85](https://github.com/mn567250/ekte/issues/85))
- **The performance chart sweeps in like the other line charts:** its p25–p75
  band grows out of its median line instead of fading in.
- **A hung test fails within minutes and names itself.** `pytest-timeout` is
  part of the `dev` extra and no test may take longer than 120 s
  (`[tool.pytest.ini_options] timeout`), a browser accessibility test no
  longer than 600 s; a test that does fails with its name, and in CI after a
  dump of every thread's stack (`faulthandler_timeout`). Before, a test that hung now and then
  kept a CI job silent until the job's 30-minute limit cancelled it, without
  saying which test it was. The CI test steps stop after 10 minutes, list
  the 20 slowest tests, and every child process a test starts (`node`, `git`,
  `python -m ekte`, `sh`) times out after 60 s (`tests._helpers.run_subprocess`)
  ([#97](https://github.com/mn567250/ekte/issues/97)).

### Fixed

- **A monitor no longer runs twice in a row.**
  ([#108](https://github.com/mn567250/ekte/issues/108))
  - **Cause:** the scheduler reads the due monitors in a background thread.
    When a run finished while that read was in flight, the scheduler started
    the monitor again from the stale row, so the same relay was audited twice
    and a webhook alert could be sent twice.
  - **Fix:** the scheduler now skips a row that was read before that
    monitor's last run ended.
- **Texts flagged by the LLM accessibility review** ([#106](https://github.com/mn567250/ekte/issues/106)).
  - The two pencil buttons on a monitor card are now named "Change check
    interval" and "Edit webhooks" in every language. In French and Italian
    they had both been called "Modifier" / "Modifica" (WCAG 2.4.6).
  - The German knowledge-base button "Check" is now "Prüfen", not "Prüfung",
    which is also the name of the Audit page.
  - The Italian knowledge-base hints name the "Verifica" page, as the
    navigation does.
  - The Chinese key-storage texts keep `env:VAR` untranslated.

  The review (`a11y-llm-review.json`, now including Norwegian) and
  `bitv-report.json` are updated; the six steps it covers pass.
- **An honest older OpenAI model no longer fails the knowledge-cutoff probe.**
  The probe asks who won the November 2024 US election and was inaugurated in
  January 2025, but it ran on every OpenAI model, including GPT-4o and o1
  (cutoff 2023-10), GPT-4.1, o3 and gpt-oss (2024-06) and GPT-5 and 5.1
  (2024-09-30), which cannot know the answer; a genuine model counted as
  diverging. It now runs only on the models whose published cutoff is 2025 or
  later (GPT-5.2 through 5.6, GPT-6 Astra, GPT-6.1 Sol), as the Gemini and
  Moonshot cutoff probes already do. This can change verdicts for the older
  models.
- **No Chinese in the web UI while another language is selected.** The pages
  were written in Chinese and translated by script once loaded, so the browser
  tab showed the Chinese title while a page loaded, and a page shown before its
  translation (a slow load, a script error) appeared in Chinese. The pages now
  ship in English and Chinese is a translation like the others, from
  `ekte/i18n/locales/`; the server also puts the language chosen in the UI into
  `<html lang>` and the page title, so the tab is right from the start
  ([#100](https://github.com/mn567250/ekte/issues/100)).
- **Only the relay's own failures count against it.** A failed request is now
  classified by where it failed: `relay` (an HTTP error status, a timeout while
  waiting for the relay, a broken or malformed answer), `network` (the proxy
  ekte goes through, DNS, connect or TLS, before the relay could answer) or
  `local` (a failure inside ekte, which is logged with its traceback and never
  crashes the run). Network and local failures used to count as relay errors,
  in the probe's error rate, the reliability burst and every check that saw no
  answer; now they are repeated, once by default (new environment variable
  `EKTE_NON_RELAY_RETRIES`, 0 to 10), and if they persist they are counted
  apart and left out of the error rates. A check whose requests all failed
  that way reads inconclusive instead of being scored, a reliability burst
  that never reached the relay is not scored, and the report warns that the
  run was impaired. Relay failures are still never repeated (apart from the
  existing parameter and reasoning repeats). Request records gain
  `error_class` and `retried`, the endpoint performance `network_errors`,
  `local_errors` and `retried`, the reliability summary `impaired` (optional
  fields of report schema 1.2); the data table and tooltips say
  `failed (ProxyError · network)` or `repeated (…)`. Runs saved before get
  their classes in the web UI from the stored error; `ekte rescore` replays a
  recorded failure with its original error and repeats exactly the attempts
  the recorded run repeated. `history.db` moves to schema version 6 (a backup
  is made before the upgrade)
  ([#94](https://github.com/mn567250/ekte/issues/94)).

- **Analytics charts stay inside their plot.** With weekly buckets, the first
  week's bar or point (its week starts on the Monday before the selected
  range) was drawn left of the y-axis, over its labels, and the current week's
  past the right edge. The time axis of the Errors, Comparison and Billing
  charts now spans every bucket with data; annotation lines outside it are
  left out. ([#84](https://github.com/mn567250/ekte/issues/84))

## [0.33.1] - 2026-11-01

A patch release with two fixes: exporting reports with performance data (#79)
and `ekte kb-import --check` on the packaged knowledge base (#69).

### Added

- **Upgrade fixture for 0.33.0.** `tests/fixtures/upgrade/v0.33.0/` is a data
  directory written by the released 0.33.0 from PyPI (history, monitors with
  stored and unstored keys, your own knowledge-base entries); the upgrade tests
  open it with the current code and check that nothing is lost.

### Fixed

- **Exporting a report with performance data as Markdown, HTML or PDF works
  again** ([#79](https://github.com/mn567250/ekte/issues/79)). The report view
  sent the performance chart's running medians (`trend`, `trend_band`) back with
  the report, and `POST /api/report/export` rejected them as unknown fields
  ("not a ekte report: … extra_forbidden"). The export now drops them before
  validating, and downloads (JSON included) no longer contain them.
- **`ekte kb-import --check` accepts the packaged knowledge base**
  ([#69](https://github.com/mn567250/ekte/issues/69)). The import check rejected
  5 of the 7 files in `ekte/knowledge/data/`. Fingerprint `max_tokens` may now be
  up to 2,097,152, twice the largest max output any model offers (Kimi K3,
  1,048,576), so the max-output probes (40,000–65,536 tokens) pass. `base_url_hints`
  may now hold bare hosts (`api.openai.com`), paths (`/v1/chat/completions`) and
  `{placeholder}` templates, not only full `https://` URLs; other schemes,
  whitespace and hints over 500 characters are still refused. A new test checks
  every packaged file, so the data and the validator cannot drift apart again.

## [0.33.0] - 2026-11-01

The last release before 1.0.0, covering the roadmap milestones 0.31
(foundations), 0.32 (contracts) and 0.33 (UI and platforms). It introduces the
[stability and compatibility policy](https://github.com/mn567250/ekte/blob/main/docs/reference/stability.md) that 1.0.0
will promise, and it is the release that warns about everything 1.0.0 removes:
the zing compatibility layer, the `/v2/…` and classic UI addresses, unknown keys
in the configuration file and the renamed CLI options. Each of them still works
here and names 1.0.0 in its warning (see **Deprecated** and **Changed** below), so update
scripts, bookmarks and configuration files before upgrading to 1.0.0.

Python 3.11 or newer is now required (3.10 reached end of life); Linux, macOS
and Windows are supported and tested.


### Added

- **Upgrade tests with data from released versions.** The 0.30.0 fixture (a data
  directory written by that release: history, monitors with stored and unstored
  keys, your own knowledge-base entries) is opened with the current code in CI;
  the test checks the migration, its backup and that nothing is lost.
  `scripts/make_upgrade_fixture.py <version>` creates the fixture of a new
  release, and the release checklist requires one per minor release.
- **Accessibility manual review checklist.** `docs/dev/accessibility.md` lists the
  eleven steps that still need a person, with exact screen-reader, zoom, greyscale
  and touch steps, a record table and the automated pre-checks (keyboard walk,
  accessibility tree, 320 px reflow, reduced motion, contrast in both themes) that
  found no issue. No step is recorded as manually reviewed yet. The release
  checklist asks to repeat the review for UI changes.
- **Machine-readable manual accessibility review (#30).** The questions a person
  answers for each partly automatic BITV / EN 301 549 step are data
  (`tests/a11y/manual-checks.json`: sessions, pages, tools, what to do and what
  to expect, only for the pages a question applies to).
  `python -m tests.a11y.manual_review --prepare` writes a worksheet,
  `a11y-manual-review.json`, for the steps the automated suite and the LLM
  review leave pending (94 checks for the eleven pending steps); the reviewer
  fills in `true`, `false` with a follow-up issue, or `null` with a reason.
  `--check` validates it against its JSON Schema
  (`tests/a11y/manual-review.schema.json`) and the questions, so an edited
  question is an error; `--prepare --merge` keeps answers when the questions or
  the report change. `python -m tests.a11y.conformance` applies the worksheet
  (`--manual`, `--no-manual`), the report keeps the result, checks, issues and
  sessions per step, and `docs/dev/accessibility.md` generates its tables from
  the questions and the worksheet.
- **Coverage floors.** The tests now cover every command's success path, main
  error paths, exit codes and machine-readable output, the judge's handling of
  malformed and failed responses, and the image and audio auditor's verdicts.
  CI measures coverage (pytest-cov, now in the `dev` extra) and fails when the
  package drops below 93% or the command line, the judge or the media auditor
  drop below 90%, 95% and 95% (`scripts/check_coverage.py`).

- **Knowledge-base freshness.** Every bundled provider profile now carries
  `last_verified` (the date its data was last checked). Reports carry the
  knowledge-base date (`knowledge.kb_date`, the oldest of those dates; report
  schema 1.1) and show it in the Markdown, HTML and PDF reports, the compact
  JSON and `ekte kb` / `ekte kb --json`. When the bundled data is more than 180
  days old, the report gets a warning that points to updating ekte or adding
  your own entries; the verdict does not change. The update process (sources,
  who, how often, review) is documented in the developer guide, and changes to
  the bundled data are listed in the changelog.
- **Command line review (#25).** `docs/CLI.md` is the command reference, generated
  from the `--help` declarations (`scripts/generate_cli_docs.py`; a test fails when it
  is stale), with the one exit-code table every command follows: 0 success, 1 gate or
  check failed, 2 usage or configuration error, 3 endpoint failure, 4 internal error.
  `--json` is now available on `data-dir`, `config migrate`, `secret status` and
  `watch` (one JSON object per cycle), so every command that reports a result can
  print JSON; with `--json` stdout carries only JSON. Tests run every command's
  `--help`, pin each exit code and check that JSON mode writes only JSON.

- **Versioned schema for the report JSON and webhook payloads.** Every report
  (`--json`, `--as json`, history, `--compact`) and every generic webhook
  payload now carries `schema_version` (`MAJOR.MINOR`, independent of the ekte
  version; both are 1.0). JSON Schemas are generated from the code and published as
  `ekte/schemas/report.schema.json` and `ekte/schemas/webhook.schema.json` (they
  ship in the wheel); `scripts/generate_schemas.py` regenerates them and a test
  fails when a schema changes without a version bump. Reports without the field
  read as 1.0. See docs/SCHEMAS.md and the stability policy (#23).
- **Versioned, validated configuration file (#24).** `ekte.yaml` has a format
  `version` (a file without one is format 1; `ekte init` writes it). Wrong
  types and invalid values are rejected with the file, line and key;
  deprecated keys warn and name the replacement. The schema is published as
  `docs/schemas/config.schema.json`. `ekte config migrate` rewrites an older
  file to the current format. Unknown keys (for example a typo), which ekte
  silently ignored before, now print a warning with the file, line and a
  "did you mean" hint; they are still ignored.

- **Automated dependency updates and vulnerability checks.** Dependabot proposes
  weekly, grouped updates for the Python dependencies (`uv.lock`) and GitHub
  Actions. The new `Security` workflow audits the locked dependencies with
  pip-audit on pull requests, pushes to `main` and nightly, and fails on known
  vulnerabilities; a reviewed advisory can be accepted with a reason and an
  expiry in `.github/vulnerability-ignores.yml` (see CONTRIBUTING.md).
- Issue forms (bug report, feature request, knowledge base update), a pull request
  template with a contribution checklist, and a Contributor Covenant 2.1 code of
  conduct whose reports go privately to the maintainer (#20).
- **Translation consistency check.** `scripts/check_translations.py` (run in CI
  by `.github/workflows/docs.yml` and by `tests/test_docs_translations.py`)
  fails when a translation of the README, developer guide or methodology drifts
  from the English source in headings, code blocks, links and anchors, CLI
  flags / endpoints / field names, placeholders or version numbers. Adding a
  language is one entry in `LANGUAGES`; a translation can be marked pending with
  `<!-- translation-pending: reason -->`. `CONTRIBUTING.md` documents both.
- **Release automation and checklist.** `release.yml` now verifies before publishing
  that the tag equals the package version, `CHANGELOG.md` has a section for it and CI
  is green for the tagged commit (`scripts/release_check.py`, with tests), and stops
  without publishing otherwise. It publishes to PyPI with provenance attestations and
  creates a GitHub Release with the changelog section as notes; release candidates
  (`vX.Y.ZrcN`) are PEP 440 pre-releases on PyPI and marked "Pre-release" on GitHub.
  New [release checklist](docs/dev/release-checklist.md); the developer guide (all
  languages) and `docs/PUBLISHING.md` describe the process, including what to do if a
  publish fails halfway.
- **Stability and compatibility policy.** [docs/STABILITY.md](docs/reference/stability.md)
  lists every surface as public or internal, defines what counts as breaking,
  the deprecation policy (a deprecated feature keeps working with a warning for
  at least one minor release; removal only in a major release), the supported
  Python versions (every CPython version that is not end-of-life; 3.10 is
  dropped in 0.31) and operating systems (Linux, macOS, Windows; the Docker
  image is Linux), the upgrade guarantee for the data directory and that
  downgrades are unsupported. It is linked from every README.
- **Versioned, safe migrations for every local database.** `history.db`,
  `watches.db` and `kb.db` now share one mechanism (`ekte/dbmigrate.py`): the
  schema version is recorded in `PRAGMA user_version` and checked on every open,
  and ordered migrations each run in their own transaction, so an interrupted
  one leaves the previous version. Before migrating, a non-empty database is
  copied next to the original as `<db>.v<version>.<UTC time>.bak` (the newest 3
  backups per database are kept). A database written by a newer ekte is not
  modified; ekte stops with a message naming both versions and what to do.
  Concurrent processes never run the same migration twice. Existing 0.30.0
  data directories, including the unversioned `watches.db` and `kb.db`, migrate
  without loss. The developer guide explains how to add a migration (#14).
- **Norwegian (Bokmål) in web UI v2.** **Norsk** is the eighth language in the
  language dropdown of every page (code `nb`, `lang="nb"`, dates and numbers
  formatted for `nb-NO`): every UI string, finding title and summary,
  scoring-scale label and backend sentence is translated
  (`ekte/i18n/locales/nb.json` and one `nb.json` per fragment). Reports
  downloaded from the UI in Norwegian are named `ekte-report.nb.json` (…`.md`,
  `.html`, `.pdf`), and monitors and `ekte watch --alert-lang nb` send their
  webhook alerts in Norwegian.
- **Norwegian documentation.** `README.nb.md`, `DEVELOPER_GUIDE.nb.md` and
  `docs/METHODOLOGY.nb.md`, linked from the language switcher of every
  README, developer guide and methodology; the scoring tables of the
  methodology use the wording the UI shows under **Scoreskala**.

### Changed

- **A knowledge base that fails to load no longer shows the exception text.**
  Creating a monitor (`POST /api/watches`), scheduling a history run
  (`POST /api/watches/from-history/{id}`) or re-pinning a monitor's profile
  (`PATCH /api/watches/{id}` with `repin`) while the knowledge base can't be read
  answers `knowledge base could not be loaded (<ExceptionType>); see the ekte
  serve log for details.`, and the full traceback is written to the `ekte serve`
  log (CodeQL `py/stack-trace-exposure`).
- **A failed monitor run no longer shows the exception text.** "Run now"
  (`POST /api/watches/{id}/run`) and the run's live job answer an unexpected
  failure with `Monitor run failed (<ExceptionType>); see the ekte serve log for
  details.`, and the full traceback is written to the `ekte serve` log, also for
  scheduled runs, whose failures were not recorded before (CodeQL
  `py/stack-trace-exposure`).
- **Failed background audits no longer show the exception text.** When an
  audit started from the web UI or `/api/jobs` fails unexpectedly, the job's
  `error` (and its live `error` event) reads `Audit failed (<ExceptionType>); see
  the ekte serve log for details.`, and the full traceback is written to the
  `ekte serve` log, where it was not recorded before (CodeQL
  `py/stack-trace-exposure`).
- **A failed PDF export no longer shows the renderer's exception text.**
  `POST /api/report/export?format=pdf` answers a rendering failure with
  `PDF rendering failed (<ExceptionType>); see the ekte serve log for details.`
  and writes the full traceback to the `ekte serve` log (CodeQL
  `py/stack-trace-exposure`).
- **API key fingerprints use scrypt.** `api_key_fingerprint` in reports is now
  derived with scrypt (a slow password hash, fixed salt) instead of a plain
  SHA-256 prefix, so a fingerprint in a shared report can't be brute-forced back
  to a short or guessable key. The value starts with `scrypt:` instead of
  `sha256:`; a run made with this version and one made before it show different
  fingerprints for the same key (CodeQL `py/weak-sensitive-data-hashing`).
- **Accessibility: no manual review in 1.0.0, stated as a known limitation
  (#30).** Nobody has made the manual review yet; ekte 1.0.0 is released without
  it, and reviews are welcome. The accessibility statement on `/accessibility`
  says so in every UI language, links how to contribute a review, and names the
  conformance level reached (none until a person's review is recorded). The
  report's `conformance.manual_review` now means a review by a person; a
  counted LLM review of the texts is `conformance.llm_review` and no longer
  makes the report "fully conformant" on its own. A step that fails a person's
  review is listed with its follow-up issues.
- **Documentation restructured (#64).** The README is a short landing page and
  also the PyPI description; everything else lives in `docs/`, one page per
  topic and a subfolder per audience:
  - `docs/guide/` — the user guide (install, quick start, web UI, suites and
    compare mode, performance, monitoring, other endpoints, knowledge base,
    reports, privacy, GitHub Action, Docker, coming from zing) and the
    methodology. With the README it is translated into every language, under
    `docs/i18n/<lang>/` (was `README.<lang>.md` and `docs/METHODOLOGY.<lang>.md`).
  - `docs/reference/` — command line, schemas, stability policy (English).
  - `docs/dev/` — developer guide, architecture, web server and HTTP API, web
    front end, accessibility, knowledge-base maintenance, translations, CI,
    releases (English). The translated developer guides are removed.
  - `docs/CONTRIBUTING.md`, `docs/SECURITY.md`, `docs/CODE_OF_CONDUCT.md` moved
    from the repository root; GitHub still finds them there.
  - Moved: `DEVELOPER_GUIDE.md` → `docs/dev/developer-guide.md`,
    `docs/METHODOLOGY.md` → `docs/guide/methodology.md`, `docs/CI.md` →
    `docs/guide/github-action.md`, `docs/DOCKER.md` → `docs/guide/docker.md`,
    `docs/CLI.md`, `docs/SCHEMAS.md`, `docs/STABILITY.md` → `docs/reference/`,
    `docs/ACCESSIBILITY.md`, `docs/PUBLISHING.md`, `docs/RELEASE_CHECKLIST.md`
    → `docs/dev/`. Links to the old paths no longer resolve.
- **PyPI description links work.** The build (`scripts/hatch_readme.py`)
  rewrites the README's relative links to GitHub links for the release tag;
  the `Distribution contents` workflow fails on a link PyPI cannot resolve and
  runs `twine check --strict`.
- `scripts/check_translations.py` covers the new layout (the README and every
  `docs/guide/` page) and takes `--lang` to check one language.

- **Portuguese web UI in European Portuguese.** The Portuguese interface now uses
  European Portuguese (ficheiro, guardar, registo, fornecedor, pedido, detetor, …),
  like the documentation; the bold UI labels quoted in the Portuguese docs follow.

- **Documentation reviewed in all eight languages (#34).** Every README,
  developer guide and methodology was read in full as a native speaker would:
  grammar, idiom, register (one form of address per language), one term per
  concept (matching the web UI's wording), typography (French non-breaking
  spaces, Chinese “” quotes and full-width punctuation), European Portuguese
  throughout, American English spelling in the English source. Content that had
  drifted from the English was restored (the core-dimension rules in the de, fr,
  it, es and pt methodology; the colour-token paragraph in six developer guides).

- **Documentation review (#34).** The stability policy is linked from the first
  screen of every README; the README and developer guide document lists name
  `docs/CLI.md`, `docs/SCHEMAS.md`, `docs/STABILITY.md` and the other reference
  pages; the CI row of the developer guide names the integration-branch pattern and
  the macOS and Windows test runs; `docs/ACCESSIBILITY.md` lists all eight UI
  languages and explains that a complete accessibility run executes 1,277 tests
  (a narrowed run, such as the recorded 258, executes fewer).
- **Exit codes 3 and 4.** `ekte models` exits 3 (was 1) when the endpoint is
  unreachable or answers with an error, so it can be told apart from a failed gate;
  an unexpected internal error exits 4 (was 1 with a traceback). Scripts that
  treated every non-zero code of `ekte models` as "failed" are unaffected.
- **`ekte audio --format` is now `--audio-format`**, so `--format` always means the
  report file format; `ekte image --save` and `ekte audio --save` are now
  `--save-to`, so `--save` only means "save to history" (`embed`, `rerank`). The
  old spellings still work (see Deprecated).

- **Supported operating systems: Linux, macOS and Windows.** The CI test job now
  also runs on macOS and Windows (oldest and newest supported Python); the
  Docker image stays Linux. `docs/STABILITY.md#os` lists the differences
  (owner-only modes have no effect on Windows). On Windows, ekte now says so on
  standard error when it creates the data directory. Tests that depend on POSIX
  file modes are skipped on Windows with a reason, and the home-directory tests
  also set `USERPROFILE`.
- **Hardened CI and release workflows.** Every third-party action is pinned to a
  full commit SHA with its version in a comment (Dependabot keeps the pins
  current, with a 7-day cooldown), on versions that run on the supported Node.js
  runtime. Workflows declare least-privilege `permissions` (only the PyPI publish
  job gets `id-token: write`), checkouts no longer persist credentials, jobs have
  timeouts, and CI/security/docs runs are grouped by concurrency (PR runs are
  cancelled when superseded; releases never are). The release publish and GitHub
  Release jobs are limited to this repository. CI now also runs on any
  `*/integration` branch, not only a fixed list. `action.yml` and the example
  workflow pass inputs and outputs through environment variables instead of
  splicing them into shell scripts. A new `workflow lint (zizmor)` CI job checks
  all workflows and `action.yml` for script injection and similar mistakes, and
  `tests/test_workflow_hardening.py` enforces the pinning and permission rules
  offline.
- **A small public HTTP API under `/api/v1/`:** `POST /api/v1/jobs`,
  `GET /api/v1/jobs/{id}`, `GET /api/v1/jobs/{id}/events` (SSE),
  `GET /api/v1/history` and `GET /api/v1/history/{id}`. Shapes, errors and
  status codes are in the developer guide and pinned by contract tests. Every
  other `/api/` path is internal; responses carry `X-Ekte-API: internal` (public
  ones `X-Ekte-API: v1`). The local-only protections apply to `/api/v1/` too
  ([#22](https://github.com/mn567250/ekte/issues/22)).
- **The web UI is served at the root, without the `/v2/` prefix.** The audit
  page is `/`, the others are `/watches`, `/history`, `/analytics`, `/kb` and
  `/accessibility`; scripts and stylesheets moved from `/v2/static/` to
  `/static/`. Every link ekte generates (pages, alerts, reports, docs in all
  languages) and the accessibility snapshots use the new addresses. The page
  addresses are public from now on ([stability policy](docs/reference/stability.md#surface-web-addresses)).
  Upgrade: update bookmarks and links; old `/v2/…` page addresses keep
  redirecting until 1.0.0 (see Deprecated). Old `/v2/static/…` asset addresses
  no longer work.
- **No vendored third-party files in the source distribution.** The sdist still
  contains `tests/`, but not `tests/a11y/vendor/axe.min.js` (axe-core, MPL-2.0);
  the accessibility tests that need it skip with a clear reason when it is
  absent. `NOTICE` states what is and is not distributed, and
  `scripts/check_dist_contents.py` (CI workflow `dist.yml`) fails if an excluded
  file ships.
- **Supported Python versions: 3.11 to 3.14.** Python 3.10 is dropped (end of
  life in October 2026) and Python 3.14 is added: `requires-python` is now
  `>=3.11`, the classifiers, the CI test matrix, the `ruff` and `mypy` targets
  and the documentation name 3.11, 3.12, 3.13 and 3.14. A test keeps them in
  agreement. See the stability policy (docs/STABILITY.md).

### Deprecated

- **The whole zing compatibility layer is removed in 1.0.0** (1.0.0rc1 is
  already without it): the `ZING_*` environment-variable fallback, the copy of
  an old `~/.zing` data directory, the carry-over of browser settings, cookies
  and the saved master key from their zing names, and the classic UI address
  redirects (`/tools`, `/console`). Until then every part keeps working, and its
  deprecation message (stderr, the browser console, a `Warning` header on the
  redirects) now names the removal version 1.0.0. ekte never deletes an old
  `~/.zing`, also not when the copy is removed. The timeline is in the
  [stability policy](docs/reference/stability.md#deprecation-zing) and under **Coming
  from zing** in the README (all languages).
- **`/v2/…` page addresses.** They redirect permanently (308) to the page at
  the root, keeping the query string, until 1.0.0, where the redirects are
  removed (`/v2/tools` goes to `/?surface=embedding`; the classic UI addresses
  redirect straight to the new addresses, without a second hop). Update
  bookmarks, links and scripts.
- `ekte audio --format`, and `--save` of `ekte image` and `ekte audio`: use
  `--audio-format` and `--save-to`. The old options keep working, print a warning on
  stderr that names the replacement, and are removed in 1.0.0.

### Removed

- **Four internal HTTP endpoints**, which the web UI no longer used:
  `POST /api/audit/stream` (queue an audit with `POST /api/v1/jobs` and follow
  it with `GET /api/v1/jobs/{id}/events`), `POST /api/embed` and
  `POST /api/rerank` (queue a job with `"surface": "embedding"` or `"rerank"`),
  and `GET /api/history/trend` with `history.trend()` ([#3](https://github.com/mn567250/ekte/issues/3),
  [#4](https://github.com/mn567250/ekte/issues/4),
  [#5](https://github.com/mn567250/ekte/issues/5)).

### Fixed

- **Slack webhooks detected by exact domain.** Auto-detection picks the Slack
  payload only for `slack.com` and its subdomains; hosts like
  `hooks.slack.com.example.net` or `evilslack.com` now get the generic payload
  (CodeQL `py/incomplete-url-substring-sanitization`).
- **No SHA-256 over stored API keys.** The monitors page's cache of whether a
  stored key can be decrypted is keyed by the encrypted value itself instead of
  its SHA-256 hash (CodeQL `py/weak-sensitive-data-hashing`).
- **Documentation checked against the code.** The README names the 130
  packaged model profiles (it said 98); the web UI guide lists the
  Accessibility page; the endpoint guide names the Gemini embedding and
  `gpt-image-2` profiles; the developer docs cover the modules, front-end
  scripts, internal API groups and CI jobs they had left out. `--format` no
  longer claims PDF needs the `[pdf]` extra (PDF is built in).

- **Report timestamps on Windows.** `generated_at` now comes from the same
  monotonic clock as the request offsets, so a report never ends before its
  last request (Windows' wall clock ticks only every ~16 ms).

- **Methodology: billing & usage is a core dimension.** The dimension table in
  every language left its role empty, while the text and the scoring code count
  it as core.

- **Windows: analytics time zones.** Windows ships no IANA time zone
  database, so the analytics views failed with "unknown time zone". ekte now
  depends on `tzdata` on Windows.

- The analytics backfill's backlog query now always uses the
  `idx_history_metrics_version` index. SQLite 3.53 planned a full scan of
  `history_metrics` without it.

- The README (report protocol fields `target.api`, `target.api_auto`,
  `stream_mode`) and methodology (`verdict.drivers`, `verdict.checked`) were
  missing a paragraph in the de, es, fr, it, pt and zh-CN translations.

## [0.30.0] — ekte: renamed from zing, own logo, only the v2 web UI

zing is now **ekte** (Norwegian for "genuine"). The first release under the new
name; moving from zing is described in the README under **Coming from zing**.

### Changed

- **New name everywhere.** PyPI package `ekte` (was `zing-audit`), command
  `ekte` (was `zing`), Python package `ekte`, repository
  [mn567250/ekte](https://github.com/mn567250/ekte). Extras keep their names
  (`pip install 'ekte[web]'`); `zing-audit` can stay installed next to ekte, as
  the two share no command or module.
- **Environment variables are `EKTE_*`** (`EKTE_DATA_DIR`, `EKTE_SECRET_KEY`,
  `EKTE_HOST`, `EKTE_PORT`, `EKTE_KB_DIR`, …). The Docker image sets
  `EKTE_CONTAINER`, `EKTE_HOST`, `EKTE_PORT` and `EKTE_DATA_DIR`.
- **Data directory `~/.ekte`.** On the first run, when `~/.ekte` does not exist
  yet and `~/.zing` does, `~/.zing` is copied to `~/.ekte` (history, monitors,
  knowledge base; the databases through SQLite's backup API, so a zing running
  at the same time cannot leave a torn copy). ekte then works from `~/.ekte`
  only. `~/.zing` is never changed or deleted: the notice says so, and deleting
  it is left to you. A directory set with `EKTE_DATA_DIR`, `ZING_DATA_DIR` or
  `--data-dir` is used as it is.
- **Reports, webhooks and files say `ekte`.** Report and webhook payloads carry
  `"tool": "ekte"`, downloads are named `ekte-report…`, requests send the
  `User-Agent` `ekte/0.1`, and the probes sent to relays use `ekte` (e.g.
  `EKTE_URL=…`, `pip install ekte==0.1.0`). Scripts that look
  for `zing` in any of these need updating. The accessibility report's version
  field is `ekte_version` (schema `ekte-bitv-report/1`).
- **New logo.** The standard check mark in an open hexagon replaces the
  lightning bolt as the brand in the navigation; the bolt stays for running an
  audit. New favicon, in the light and the dark theme.
- **The web UI is the v2 UI only.** Its pages stay under `/v2/`. The addresses
  of the classic UI (`/`, `/history`, `/watches`, `/tools`, `/console`) redirect
  (308) to the matching v2 page and keep the query string, so bookmarks and
  re-run links still work.
- **Releases are published only from `mn567250/ekte`** (PyPI Trusted
  Publishing; the publish job is skipped in any other repository).

### Deprecated

- **`ZING_*` environment variables.** Each is still read while its `EKTE_*`
  name is unset, with a one-time notice on stderr.

### Removed

- **The classic web UI (v1):** its pages (audit, console, history, monitors,
  tools), the model picker script `modelpicker.js`, the `?ui=v1|v2` switch and
  the UI-choice cookie. Everything they offered is on the v2 pages; embedding
  and rerank audits start on the audit page through the endpoint-type selector.
  The HTTP endpoints only the classic pages called stay for now:
  `/api/audit/stream`, `/api/embed`, `/api/rerank` and `/api/history/trend`
  ([#3](https://github.com/mn567250/ekte/issues/3),
  [#4](https://github.com/mn567250/ekte/issues/4),
  [#5](https://github.com/mn567250/ekte/issues/5)).

### Migration from zing

- Install `ekte` and run `ekte` instead of `zing`; rename `ZING_*` variables to
  `EKTE_*` (in a container you must, see `docs/DOCKER.md`).
- The web UI keeps your language, theme and filter settings and a master key
  saved in the browser's password manager; the server still honours the
  `zing_lang` cookie until the `ekte_lang` one exists.
- In GitHub workflows, use `mn567250/ekte@vX.Y.Z` and `version: ekte==X.Y.Z`.

## [0.21.0] — the fork era (mn567250/zing-audit), never published to PyPI

Everything the fork added to zing 0.11.0, before the rename to ekte, grouped by
topic, newest first. This text still uses the names of that time (`zing`,
`ZING_*`, `~/.zing`, the classic UI); see 0.30.0 for what they are now.

### Latest changes

#### Changed

- **API keys of monitors are no longer stored by default.** As upstream
  promised, a monitor's API key now stays in the memory of `zing serve` only
  and is never written to disk; after a restart the monitor waits (no failed
  run, no alert) until the key is entered again, and `env:`/`file:` references
  keep working. Storing keys encrypted in `watches.db` (with the master key) is
  an opt-in: **API key storage** on the v2 Monitors page offers **Don't store
  keys** and **Store encrypted on this machine**, and switching moves the keys
  along (to memory: erased from `watches.db` with the check value, free pages
  scrubbed). The page notice shows the mode in effect, asks before a switch,
  reports how many keys moved and names the monitors that need their key
  again; the master key bar appears only while keys are stored. The classic UI
  never stores a key. Installs that already store encrypted keys, or set
  `ZING_SECRET_KEY` / keep a legacy `secret.key`, keep storing them; plain-text
  keys of older versions move out of the database into memory. New:
  `POST /api/secret/storage`; `GET /api/secret` and `zing secret status` report
  the mode.

#### Added

- **Rerank audits as first-class audits.** `rerank` is a third endpoint type
  next to `chat` and `embedding`. `zing rerank` (with `--suite`,
  `--save/--no-save` and `--dry-run`), `/api/rerank` and the Tools page run the
  rerank checks through the runner, score them (model identity 30, capability
  claims 30, performance 20, reliability 10, connectivity 10) and save them to
  History. Checks: connectivity, a known-answer probe, the echoed model field,
  determinism, ranking drift against the previous run (largest score
  change below 0.01 stable, 0.01–0.1 shifted, a different ranking or more
  swapped) and the rerank performance probe (entry below). History, Analytics
  and Monitors show and filter the rerank surface; a rerank monitor checks
  drift against its previous run.
- **Editable claimed dimension of an embedding monitor.** The v2 Monitors card
  edits `embedding_dimensions` inline (empty or 0: from the knowledge base);
  before, only the API could change it.
- **Surfaces in every language.** The translated README, developer guide and
  methodology now describe the endpoint type, the embedding checks (drift
  thresholds 0.995 / 0.95, the embedding probe) and the rerank surface.
- **Rerank performance probe (`performance.rerank`).** On the rerank surface,
  latency, cold start, documents/s, consistency, errors, load stability and
  document-count scaling (4 vs 32 documents per query), with cache detection
  through nonce-varied queries and a baseline comparison; gated like the chat
  probe. Finding texts in all seven UI languages.

- **Embedding audits as first-class audits (endpoint type / surface).** Every
  audit, history row and monitor has a `surface`: `chat` (default) or
  `embedding`, independent of the suite (`NULL` and a missing field read as
  chat; no migration). `zing embed`, `/api/embed` and the Tools page run the
  embedding checks through the runner, score them on the shared 0–100 / A–F
  scale and save them to History. New checks: vector drift against the
  previous run (cosine ≥ 0.995 stable, 0.95–0.995 shifted, below 0.95
  swapped) and an embedding performance probe (`performance.embed`: latency,
  cold start, inputs/s, batch scaling; gated like the chat probe). History
  shows a surface badge and filter; Analytics has a mandatory endpoint-type
  filter and offers only the metrics that apply. Monitors take a surface and
  an embedding watch's claimed dimension (`embedding_dimensions`); an
  embedding monitor checks drift against its previous run and alerts like a
  chat monitor. The Tools result offers **Monitor this** and a link to the
  saved report; **Re-run** of an embedding run opens the Tools page
  prefilled. Chat audits are unchanged.

- **Decode speed p5 and p95 in analytics.** Every audit now stores the slow
  (p5) and fast (p95) end of its decode speed next to the p50, from the same
  requests (local token count, else the reported one; 20 requests at least,
  like the other p95 values), so decode speed has the tails latency and TTFT
  have. History schema 3 adds the two columns, and the analytics backfill
  re-extracts every older run from its stored request records
  (`EXTRACT_VERSION` 2). Both are new metrics of the comparison chart.
- **More Peak hours metrics.** The heatmap also offers TTFT p95, latency p95,
  decode speed p5 and p95, inter-token jitter, network round trip, relay
  processing time and cold start.
- **Peak hours: Aggregation (web UI v2).** A fourth option over the heatmap
  folds the filtered runs by weekday (as before, the default), over a 4-week
  cycle (weeks 1–4 side by side; counted from Monday 5 January 1970, so a week
  keeps its column whatever the filter) or by week of the month (days 1–7,
  8–14, 15–21, 22–28 and 29–31). The 4-week cycle needs runs spread over at
  least 90 days and the weeks of the month 180 days: until then the option is
  disabled with the reason, and a link asking for it shows the weekday grid
  with a note. `GET /api/analytics/series` takes `fold=week|4weeks|month_week`
  for `bucket=dow_hour` and answers with the fold used, `span_days` and
  `fold_min_days`; folded cells carry `week`. The URL keeps the choice (`ha`).
- **Probe focus in the performance chart.** While the performance probe runs,
  the chart's y-axis focuses on it: one fixed range per audit, taken from the
  first 5 probe requests (p75 + 3 × (p75 − p25), at least 1.5 × p75), so the
  ~100 probe requests no longer sit flat at zero under audit requests that take
  minutes. Requests above the range become triangles on the top edge (count
  next to the switch, exact value in the tooltip and data table); the x-axis
  still spans the whole audit. A "Full range / Probe focus" switch above the
  chart overrides the automatic choice until "Back to automatic"; reports start
  on the full range. Probe requests are drawn as small translucent dots with a
  hairline in the series colour (>= 3:1), the
  running median sits in its p25–p75 band (new `trend_band`, same window,
  `zing/perf/trend.py`; also a data-table column), and with chart motion on the
  requests slide to their new height when the range changes. Automatic
  switches are announced to screen readers.
- **Chart motion (web UI v2).** Charts move in when their data changes: lines
  draw left to right with their p25–p75 band growing out of the median,
  stacked bars fill bottom to top, the heat grid fills in a wave, and the live
  performance chart pops in each new request. Nothing moves on a resize or a
  language switch, under `prefers-reduced-motion`, or with the new header
  switch set to "Motion off". CSS animations only, no dependency; the chart
  markup at rest is unchanged.
- **Running median in the performance chart.** A thin line per endpoint
  (median of its last 5 successful, uncached requests) behind the request
  dots, in the live view and in saved reports; also a data-table column.
  Computed on the server (`zing/perf/trend.py`); stored reports and downloads
  are unchanged (`GET /api/history/{id}?trend=1` adds it for display).
- **Heat grid with time blocks (Analytics).** Peak hours and the errors grid
  show weekdays across and the day upward (00:00 at the bottom) in blocks of
  1, 2, 3, 4 or 6 hours (default 4), with square cells and a contribution-graph
  colour scale in both themes. The API takes `block` with `bucket=dow_hour`;
  each block's median comes from its raw runs.

- **One page notice on every page of the web UI v2** (Accessibility aside),
  right under the page introduction and coloured by importance: information,
  success, warning or critical (critical is announced at once, the others
  politely). Audit: the server cannot be reached / audits are running / the
  last finished audit / runs locally. History: the history cannot be read /
  monitor runs are paused because the master key is locked, or older runs are
  still being processed / how many runs since when. Analytics: the data cannot
  be loaded / older runs not yet in the charts or with an estimated start time /
  what the numbers are based on. Knowledge: load failure / skipped or ignored
  entries / switched-off packaged items / complete. The Monitors master-key bar
  has the same look and place. New endpoint `GET /api/history/status`.
- **Collapsible monitor cards and a filter panel on Monitors (web UI v2).** A
  click on a monitor's name collapses its card to name, status, URL and last
  run; **Collapse all** / **Expand all** above the list, remembered per
  browser. The filter panel of History and Analytics now also filters monitors
  by search, status, last risk, endpoint type, relay and suite; a link to one
  monitor clears filters that would hide it.

#### Changed

- **The v2 Audit page no longer pre-fills the API key with `env:ZING_API_KEY`.**
  The field starts empty and masked, so the key is entered per relay (or filled
  by the browser's password manager for that relay URL); `env:VAR` / `file:/path`
  references still work, and the eye button still shows the key.
- **Knowledge base refreshed to the lineups of 2026-10-25.** The packaged
  profiles add Claude Fable 5.1 / 5, Mythos 5.1 / 5, Opus 5.5 / 5, Sonnet 5.5 / 5
  and Haiku 5.5; GPT-6 Astra / Sol / Luna, GPT-6.1 Sol, GPT-5.6 Sol / Terra /
  Luna and GPT Image 2; Gemini 4 Argon, 3.8 / 3.6 Flash, 3.5 Flash-Lite and
  Embedding 2; DeepSeek V4.1 Flash (`deepseek-flash`); GLM-5.3, 5.3-Flash, 5.2
  and 5-Code; Kimi K3 and K2.7 Code; Qwen3.8-Max / Flash and Qwen3.7-Plus. The
  bare `opus`, `sonnet` and `haiku` aliases now resolve to the 5.5 models.
  Retired and deprecated models (o1, o4-mini, gpt-4.1-nano and gpt-image-1 shut
  down 2026-10-23; Claude Opus 4.1 / 4 and Sonnet 4; `deepseek-chat` /
  `deepseek-reasoner`; Gemini 3 Pro Preview) stay listed as decoys, with their
  status and dates in the notes, and the provider probes and relay red flags
  name the new models.
- **No Tools page in the web UI v2.** Embedding and rerank audits start on the
  audit page through its endpoint-type selector (`/v2/?surface=embedding` or
  `?surface=rerank`), so the v2 nav has no Tools entry. `/v2/tools` forwards
  old links and bookmarks there (`#rerank` opens the rerank surface, `?rerun=`
  is passed on), History's **Re-run audit** for an embedding or rerank run
  opens `/v2/?surface=<surface>&rerun=<id>`, and with the new UI chosen the
  classic `/tools` redirects to `/v2/?surface=embedding`. The classic Tools
  page is unchanged.
- **Accessibility report: a clearer Coverage card (web UI v2).** The overall
  result is a donut over all 50 test steps, with the pass rate of the
  applicable steps in the middle and a legend that lists Not applicable (of
  50) first and every result of the 44 applicable steps. Below it, who decides
  the steps: the test suite alone (Automatic), a person alone (Manual), and
  the test suite first and then a person (Partly automatic, with how many of
  them are reviewed and how many still pending, on the same scale). New
  colours tell the two sides apart: blue for the test suite, violet for a
  person, solid for the whole and light for the part, every fill at 3:1;
  the pills in the Test steps table use them too, so Partly automatic no
  longer shares the amber of Manual review pending. The filters follow the
  table's columns (Search, Level, Automation, Status) in one row, with a new
  Level filter. `ZingCharts.donut` and `ZingCharts.meter` draw the card, and
  `chartmotion.js` gives them the entrance motion of the other charts: the
  ring draws clockwise, the bars grow from the left and the pass rate counts
  up, once when the report loads, never under reduced motion or "Motion off".
- **Heatmap cells look like tiles (web UI v2).** Hours with no runs are a flat
  neutral tile instead of a dashed outline, the gap and corner radius grow with
  the cell so large blocks (4 or 6 hours) stay separate tiles, and the lightest
  step of the colour scale is a little stronger so it stays apart from an empty
  cell. The fill-in motion starts from the empty tiles. Under forced colours an
  empty cell keeps its dashed outline.
- **The header's motion switch stops all motion (web UI v2).** "Motion off"
  used to stop only chart animations; it now stops every animation and
  transition, as `prefers-reduced-motion` does: the running audit's radar and
  blinking check icon, the queued-audit bar and the spinners on Monitors and
  Tools included, also when switched while an audit runs. This gives the
  moving content an on-page stop control (BITV / EN 301 549 9.2.2.2, WCAG
  2.2.2 Pause, Stop, Hide). The switch is now labelled "Motion".
- **The verdict follows the dimensions that were checked.** The headline names
  the dimensions that set the risk (new `verdict.drivers`) and speaks of the
  claimed model only when model identity is among them: a context window cut
  below what is advertised, with model identity passing, now reads "It does not
  deliver what it advertises: Context window" instead of "It is not serving the
  model it claims". A `custom` run is judged on its selection (new
  `verdict.checked`) instead of being inconclusive without model identity,
  context window or capability claims; without model identity the headline and
  summary say that model identity was not verified. Billing & usage joins the
  core dimensions, so inflated usage alone is a high risk. The knowledge-base
  match only caps the confidence when a profile-backed dimension ran.
- **Analytics sections as sub-tabs (web UI v2).** Overview, Trends and
  Reliability show their two panels (Overview / Leaderboard, Comparison over
  time / Peak hours, Errors and reliability / Relay overhead) one at a time
  behind a smaller second row of tabs, so the page scrolls less and keeps its
  height while panels load. The selected section is part of the view link
  (`os=`, `ts=`, `rs=`), and only the shown panel loads.
- The Overview KPI figures count up to their new value when the data changes
  (not on a language switch, under `prefers-reduced-motion` or with motion off).
- Analytics API answers are cached in-process for up to 30 seconds and dropped
  on every saved, deleted or cleared run.
- **Navigation order (web UI v2):** Audit, Monitors, History, Analytics,
  Knowledge.
- **Status colours (web UI v2):** "No master key yet" is critical and an
  unlocked master key is success; switched-off knowledge-base items are
  information instead of an error.
- **Same space below the last card on every page (web UI v2):** pages without
  a footer (Audit, History, Analytics) no longer end flush with the bottom.

#### Removed

- The design prototypes (`prototypes/`) and the implementation plans
  (`docs/CHART_MOTION_PLAN.md`, `docs/TOOL_SURFACES_PLAN.md`); they described
  work that has shipped.

#### Fixed

- **Embedding and rerank performance charts.** The live panel of an
  embedding or rerank audit showed the chat metric tabs (TTFT, decode speed,
  inter-chunk latency), which have no data for these calls; it now shows
  latency only, as the report does. The running median and its p25–p75 band
  were missing for these audits, live and in the report, because the trend
  tagging only took completion calls; it now takes every call the chart plots.

- **Analytics chart tooltips (web UI v2)** show next to the pointer in every
  chart. In Peak hours, the tooltip used to stay at the top of the grid, far
  from a hovered cell lower down.
- **Analytics no longer jumps up when a panel option changes** (Metric, Relay,
  Time block, …). While a chart was redrawn the page was briefly shorter, and
  browsers without scroll anchoring (Safari) moved the view up to the panel's
  heading. Every panel now keeps its height until its chart is drawn.

### Correct verdicts for honest endpoints

#### Fixed

Verdict correctness: an audit of the dimensions and detectors found several ways an
honest endpoint was marked divergent. All of them are fixed.

- **Context window.** The window is judged against the probed ceiling
  (`--max-context-tokens`), so a window larger than the cap is *verified up to
  the cap* instead of "truncated" (every 1M-token model failed before). Every
  ladder rung stays at or below 90% of the window, leaving room for the output,
  and each prompt is built at size / 1.2 because the heuristic under-counts real
  tokens by 12–15%. Parameter rejections, server errors and empty answers end
  the ladder as inconclusive (`probe_error`), never as a failed recall. A missed
  middle needle is re-probed before lost-in-the-middle is reported. A 413 or
  "prompt is too long" counts as a size rejection.
- **Request parameters.** Clients follow the profile's `unsupported_params` (now
  filled in for o1/o3/o4-mini/gpt-5.x and claude-opus-4-7/4-8): reasoning models
  get `max_completion_tokens` and no rejected sampling parameters, and an
  unprofiled endpoint that rejects a parameter is adapted once, for the rest of
  the audit. The `protocol_request` probes still send their parameters verbatim.
  An endpoint behaving like OpenAI's o3 no longer gets a HIGH verdict.
- **Model identity.** No usable answer at all is inconclusive, not pass/100.
  Generic words that are also brand names (step, command, seed, spark, meta, yi,
  grok) count as a rival brand only when the self-identification answer names
  them, never in fingerprint answers.
- **Knowledge base.** A short model id no longer resolves to a longer, cheaper
  tier (`gpt-4` was audited as gpt-4o-mini); an ambiguous id gets no profile. A
  fuzzy match caps the verdict confidence at low. Gemini's cutoff and Pro-tier
  fingerprints, and Moonshot's cutoff probe, apply only to the models they fit.
- **Verdict.** Transport advisories (plain HTTP, reliability failures) lower their
  dimension but no longer raise the substitution risk; plain HTTP to this machine
  or a private network is a low-severity warning. Integrity tampering is CRITICAL
  only when the baseline actually returned the canary intact (a failing baseline
  corroborates nothing). The LLM judge reaches HIGH only with a stated high
  confidence and a baseline that answered every probe; it is told the claimed
  model.
- **Detectors.** Streaming: no late-first-token signal for reasoning models, and an
  empty stream is inconclusive. Determinism: the caching call needs at least 3
  usable identical samples. Protocol: the stop check is not applicable on the
  Responses API. Capability: unclaimed observations are no longer counted.
  Performance: "slower than the reference" is not counted. Reliability: one
  transient failure in a small burst is a warning. Connectivity, reliability and
  context-window statuses now match their findings.
- **Streamed reasoning.** All three clients record when the first streamed
  reasoning delta arrives (`CompletionOutcome.first_reasoning_ms`). When a model
  streams its reasoning, the streaming detector times the first token of either
  kind, so a relay that buffers a reasoning model and replays it at the end is
  flagged again; only hidden thinking excuses a late first visible token.
- **One parameter fallback.** The context-window and performance probes no
  longer carry their own `max_completion_tokens` retry; the client's adaptation
  covers them (the probe evidence reports the client's renaming).
- **Clients and reports.** The Responses client sends `response_format` as
  `text.format`. A host name that merely starts with "127." is no longer treated
  as loopback. HTML/PDF report groups show points in the detector's scoring method.
  Context-window summaries name the probed window (and the declared one beside
  it), so a capped probe no longer reads as measured against the full claim.

### LLM review of the texts in the accessibility report

#### Added

- **The LLM review of the texts runs locally and against any endpoint.**
  `python -m tests.a11y.llm_review` takes `--base-url`, `--api-key` (raw,
  `env:VAR` or `file:/path`), `--model` and `--api`; a missing field falls
  back to the zing configuration (`--config`, default `./zing.yaml`: its
  `judge`, else `baseline`, else `target` endpoint, as zing's own judge does),
  then to `ANTHROPIC_BASE_URL`/`ANTHROPIC_API_KEY`, then to the Anthropic API.
  Besides the Messages API it speaks OpenAI-compatible chat completions
  (relays, Ollama, LM Studio, vLLM), detected like an audit target. A local
  endpoint needs no key and costs nothing. A key is only sent to the host it
  was configured for.

#### Changed

- **The accessibility report uses the LLM review.** When
  `a11y-llm-review.json` is present (or given with `--llm`),
  `python -m tests.a11y.conformance` counts a completed review as the manual
  part of the steps it covers (9.1.1.1, 9.1.3.3, 9.2.4.4, 9.2.4.6, 9.3.3.2,
  9.3.3.3): a step whose automated part passed passes when the review found
  nothing and fails when it found an issue, and the report records a manual
  review. `/v2/accessibility` names the reviewing model. A skipped, failed,
  dry or incomplete review (fewer pages or languages than were tested)
  changes nothing; without the file the report is built as before
  (`--no-llm` forces that). CI runs the review before building the report.
- **Review and update the report in one command.**
  `python -m tests.a11y.llm_review --update-report [REPORT]` applies the
  finished review to `zing/web/static/v2/bitv-report.json` (the file
  `/v2/accessibility` shows), or builds the report afresh with
  `--results a11y-results.json`. `python -m tests.a11y.conformance --update
  REPORT` applies an existing review file without new results. Every step
  keeps its status from the tests alone (`status_tests`), so a newer review
  replaces the older one; long review notes are cut at a line and their
  finding count is kept.

#### Fixed

- **A check's elapsed time survives "Continue in background".** Reopening a
  running audit in UI v2 restarted the time of the check in progress at zero,
  so the check times no longer added up to the audit's total. The server now
  stamps each `detector_start` event with its start time (`at`), and the live
  view times the running check from it.

### Analytics page

#### Added

- **Reports record when the audit started (`started_at`).** An ISO UTC
  timestamp taken at the same instant the request records' `start_ms` offsets
  count from, so the time of every call can be reconstructed. Optional: older
  reports without it stay valid.
- **Per-run metrics in `history.db` (schema version 2).** Every saved run gets
  a row in `history_metrics` (start time, success/error/timeout rates,
  latency, TTFT and decode percentiles, billing ratios, reasoning and cached
  token shares, echoed-model mismatch, context window, finding counts, the zing
  version and knowledge-base profile it was scored with) and its dimension and
  detector scores in `history_dimensions`, groundwork for the analytics views.
  A value the run did not measure is NULL, never 0. Runs saved before the
  upgrade are processed once, in small batches, the first time the new
  version opens the database; for reports without `started_at` the start time
  is estimated from `generated_at` and the span of the request records, and
  marked as estimated.
- **Analytics API (`zing serve`).** Four read-only endpoints over the run
  history, the data behind the analytics page:
  `GET /api/analytics/options` (relays, models, suites, stream modes, APIs and
  the date range present in the history), `GET /api/analytics/summary` (KPIs
  of a range against the previous range of the same length: runs, relays,
  models, median score, high-risk share, success rate, TTFT, decode speed,
  billing ratios), `GET /api/analytics/series` (one metric per relay, model or
  relay + model in hour, day, week or weekday x hour buckets of the viewer's
  time zone, with median, quartiles and run counts) and
  `GET /api/analytics/leaderboard` (the relays of one model, or the models of
  one relay). Relays are grouped by their knowledge-base provider or saved
  relay entry when the query runs, so renaming or saving a relay re-groups the
  whole history. Every value carries how many runs measured it; a run that
  did not is left out, never counted as 0. Buckets with fewer than 3 runs are
  flagged, as are series that mix suites, stream modes or APIs, and the points
  where the zing version or the knowledge-base profile changed. Filters:
  `from`, `to`, `suite`, `stream_mode`, `api`, `source=all|manual|monitor`,
  `relay`, `model`; a bad parameter answers 400.
- **Analytics page (UI v2, `/v2/analytics`).** A new page in the main
  navigation compares relays and models over time from the local history:
  KPI tiles for the chosen period (runs, relays, models, median score,
  high-risk share, success rate, TTFT, decode speed, billing ratios) with the
  change against the period of the same length before and how many runs each
  value rests on; a chart of any metric (or dimension score) per relay, model
  or relay × model by hour, day or week, with the median line, the p25–p75
  band, gaps for empty buckets, faded markers and a hint for buckets with
  fewer than 3 runs, markers where the zing version or knowledge-base profile
  changed and a warning when a series mixes suites, probe modes or protocols;
  and a sortable leaderboard of the relays for a model or the models for a
  relay. Filters: period (7 / 30 / 90 days, all, custom), suite, probe mode,
  protocol, source (manual / monitor), relay, model; by default one suite and
  probe mode (the most common), and the whole view is kept in the URL.
  Hand-drawn SVG, no library, no outgoing requests; every chart is also a
  data table, in all seven languages, light and dark. `GET
  /api/analytics/options` also lists the relay × model pairs
  (`relay_models`).
- **Analytics page: peak hours, errors, model integrity, billing and relay
  overhead.** Five more panels, scoped by the same filters: a weekday × hour
  heatmap of a metric (TTFT by default; latency, speed, success, error,
  rate-limit and timeout rates, score) for all relays
  or one, in the viewer's time zone, cells with fewer than 3 runs hatched and
  empty cells outlined; failed calls by cause (rate limits / HTTP 429, 5xx,
  timeouts, 4xx, network and other errors) as stacked bars over time and a
  table per relay or model with counts and rate-limited / timeout shares,
  stating how many runs have request records; an integrity matrix per relay ×
  model with pass / warn / fail chips (icon and text) for the identity,
  capability, vision, streaming, protocol, integrity, injected-prompt and
  connectivity checks, the model-mismatch share and the measured share of the
  declared context window; billing ratios over time against a 100% reference
  line, reasoning and cached-input shares, and a per-relay summary; and the
  processing time a relay reports next to the network round trip. Every chart
  has its data table. New endpoints `GET /api/analytics/errors` (request
  outcomes counted in SQL by class, per relay or model and per time bucket,
  with coverage), `GET /api/analytics/integrity` and `GET
  /api/analytics/breakdown` (some metrics per group over the range);
  `/api/analytics/series` also takes `group=all`. Each panel loads on its own
  (`PANELS` registry in the page).
- **Analytics page: tabs and share links.** The panels sit in five tabs under
  the page header and one filter panel shared by all of them: Overview (KPIs,
  leaderboard), Trends (comparison over time, peak hours), Reliability
  (errors, relay overhead), Model integrity and Billing; only the shown tab's
  panels load, and a filter change reloads that tab while the others reload
  when shown. The URL fragment keeps the tab, every filter and every panel
  option (`#tab=reliability&range=30&source=monitor&eb=dow_hour&…`), and
  **Copy link to this view** copies it, announcing "Link copied" (where the
  browser offers no clipboard, the link appears selected in a read-only field
  to copy); opening the link restores exactly that view, older links without a
  tab open Overview. The filter panel is now collapsible like History's (the
  same component) and, closed, names the period and every active filter in one
  line. Also: the errors panel offers weekday × hour buckets (a grid of the
  failed share); the billing chart's axis is zoomed to the data around 100%
  instead of starting at 0%, with the 100% label at the left of the plot; each
  integrity cell has one accessible name ("All 7 passed", "Failed: 4 of 7
  passed · 2 failed"); the peak-hours hint speaks of hatched cells.

#### Changed

- **History's closed filter panel names the active filters.** Next to the
  count of active filters, a line under the toggle lists them (e.g. "Last 30
  days · Example Relay · Ad-hoc"), and the toggle is described by it. The
  panel is now a component shared with the Analytics page
  (`v2/filterpanel.js`, `v2/filterpanel.css`) and works as before; its toggle
  reads "Filters" (was "Filters & trends") on both pages, so the same control
  has the same name everywhere (BITV 9.3.2.4); the trend picker is still in it.
- **CI runs the accessibility suite only for the pages a change affects.** On
  pull requests a new `accessibility scope` job
  maps the changed files to web UI v2 pages (`python -m tests.a11y.affected`,
  one mapping in `tests/a11y/pages.py`) and the browser suite tests only those
  pages, in one to four jobs; a docs-only change skips it. Changes to the audit pipeline (detectors,
  runner, clients, scoring, reports) run the audit page, whose flow runs a
  real audit. Files every page
  uses, and any web UI file the mapping does not know, still run everything.
  Pushes to `main` and the integration branches, a new nightly run and
  manual runs test every page, and only those full runs build the BITV conformance report. Pip
  and Playwright's Chromium are cached. Locally, `ZING_A11Y_PAGES=history,kb`
  selects pages the same way (tests/a11y/README.md).
- **Smaller `history.db`: request records are stored once.** A report's
  `performance.requests` (target and baseline) move out of the stored report
  JSON into their own table, `history_requests`, and are put back when the
  report is read, so saved reports read back exactly as before. Existing rows
  are converted by the same one-time backfill; a row is either fully converted
  or left as it was, and rows that still hold their records inline keep
  working.

#### Fixed

- **Performance chart tooltips no longer track pointer movement.** They open
  when the pointer enters a mark (Audit and History pages), as the other
  charts do.
- **German analytics tile labels break with a hyphen.** "Abrechnungsverhältnis"
  broke mid-word without a hyphen in the overview tiles; it now carries a soft
  hyphen, and tile labels use `hyphens: auto` with the page language.
- **Report meta labels wrap on narrow screens (UI v2).** A long label in the
  report's meta strip, such as the French "Requêtes de la sonde de
  performance", could not shrink and was cut off at 320 px wide (Audit and
  History); it now wraps like its value.

### Fixes for local and reasoning models

#### Changed

- **Accessibility report link moved to the header (UI v2).** The link to the
  conformance report is no longer a text link at the bottom of every page but
  an accessibility icon next to the language switch, in the same place on
  every page. It is named "Accessibility" for screen readers (and as its
  tooltip), marked as the current page on the report itself, and the
  multiple-ways test (9.2.4.5) now counts links in the page header as
  site-wide navigation.

#### Fixed

- **Local servers no longer read as response caches.** Ollama, llama.cpp and
  LM Studio reuse the KV cache of the chat template (system prompt, role
  markers) and report those few tokens as cached on every unique prompt, so the
  performance probe flagged nearly every request as a cache hit, excluded all
  samples and showed no latency statistics. A request now counts as cached only
  when its cached input tokens cover at least half the prompt
  (`zing.perf.recorder.is_cache_hit`).
- **Reasoning models no longer fail short probes.** A probe with a small output
  limit (connectivity, determinism, stop sequence, multi-turn, self-identification,
  context-window needle, integrity canaries…) could end at the limit while a
  reasoning model was still thinking, returning an empty or cut-off answer that
  was scored as a failed completion, a missed needle or a value substitution.
  The client now repeats such a request once with a 4,096-token limit
  when the answer is empty, or cut off after reasoning took at least half the
  limit (`RequestSpec.reasoning_retry`, on by default); probes whose limit or
  timing is the measurement opt out. An integrity canary cut off at the output limit
  is inconclusive, never a substitution.
- **Own brand is never a rival.** Self-identification and the fingerprint
  brand check treat the provider key, the brand words of the provider's display
  name and the leading word of the model id or family (e.g. `glm` for
  `glm-4.6v-flash`) as the model's own brand. A profile with an empty
  `identity_keywords` list no longer reports "I am GLM … by Zhipu AI" as a
  rival brand (FAIL HIGH, identity capped at 20).
- **Knowledge-base import fills missing identity keywords.** `zing kb-import`
  and the web **Knowledge base** page fill an empty `identity_keywords` list
  with the provider and model-family words and show a warning so the result can
  be checked; the research prompt now requires the list. `zing kb-import` also
  prints bracketed text in its warnings and errors, which it used to swallow.
- **Fingerprints that cannot fit the identity output cap are skipped.** Probes
  needing more than the 512-token identity cap (e.g. GLM's `true-max-output`,
  which counts to 4,000) could never pass and always diverged. They are now
  skipped, reported as not run, and another probe takes the slot. Importing a
  profile with such a probe now warns that the identity check will skip it.
- **Context-window probe catches front truncation.** Each size is probed at the
  start of the prompt first; a start miss is confirmed after an end-of-prompt
  recall, so a server that silently keeps only the end of a long prompt (e.g.
  Ollama at its `num_ctx`) no longer reports the full probe cap as its window.
- **Reasoning models get room to think up front.** Once an endpoint is known to
  reason (profile `reasoning: true`, or after a repeated probe got its answer),
  short probes are sent with the 4,096-token limit from the start instead of
  twice, which halves the long context-window requests on slow local servers.

### History sorting and grouping

#### Added

- **History (UI v2): sort, collapse groups, fold the filters.** The column
  header (Time · Risk · Score · Grade) now sorts: rows within each relay group,
  and the groups by their first row; a second click reverses the order, risk
  sorts most severe first. Each group's heading collapses or expands its rows
  (trend tiles stay visible), with **Collapse all / Expand all** next to the
  sort buttons. The filter and trend settings sit in a panel that starts
  closed; its toggle counts the active filters, and the result count and
  **Reset filters** stay visible while it is closed. Sort order, collapsed
  groups and the panel state are remembered per browser. All three are native
  disclosure / toggle buttons that keep focus in place, and a status message
  announces each new sort order (`tests/a11y/test_history_controls.py`).

### Backend performance

**Upgrade note.** Token counting no longer uses tiktoken, and installs that had
the `tokenizers` extra are scored differently by the billing audit: prompt
inflation now fails above 2.5× the estimate (was 1.8×), and completion tokens
far above the estimate are only a warning (cap 70), never a failure. Reports of
the same relay before and after the upgrade can therefore differ in the
**Billing & usage** dimension. The `tokenizers` extra still installs (it is
empty), so `pip install 'zing-audit[tokenizers,web]'` keeps working; drop it
from new install commands.

#### Added

- **`history.latest_for(base_url, claimed_model)`** returns the newest saved
  report of one target and model with a single lookup on the existing
  `idx_history_target` index; the monitor's regression check uses it.
- **Precompressed responses.** `zing/web/caching.py` gains `encoded_response()`,
  `precompressed()`, `accepts_gzip()` and `gzip_etag()`, and `zing/i18n` gains
  `locales_encoded()`: a cached body is gzipped once, when it is built, and
  served with `Content-Encoding: gzip`, `Vary: Accept-Encoding` and its own
  ETag (`"…-gz"`).

#### Changed

- **Context-window filler is built in linear time, off the event loop.**
  `build_filler()` re-joined and re-counted the whole text every 50 lines, so
  its cost grew quadratically: 5.7 s at the default 200K-token probe cap and
  118 s at 900K. It now keeps a running per-line sum (about 0.09 s at 200K) with
  byte-identical output, and remembers the last four sizes it built. The
  context-window and prompt-cache detectors build their fillers and haystacks
  in a worker thread (`asyncio.to_thread`). On an instant mock relay a `full`
  audit drops from about 4.3 s to 0.4 s and the longest event-loop stall from
  about 3.9 s to about 130 ms. Audits running in parallel in `zing serve` no
  longer distort each other's timings: a 300 ms request of a second audit used
  to be recorded as 3,980 ms, now as 307 ms.
- **Token counts are always heuristic estimates; nothing is downloaded.**
  `zing/utils/tokenize.py` uses only its built-in, language-aware heuristic for
  every model family. Before, the optional `tokenizers` extra made tiktoken
  fetch a multi-megabyte BPE file over HTTPS on first use, synchronously on the
  event loop; zing now runs in restricted and offline environments that reach
  only the relays you audit. The `tokenizers` extra is empty and kept for
  compatibility. The report fields `tokens_exact` and the billing evidence's
  `exact_tokenizer` stay and are always `false`.
- **Billing scoring is the same for every install** (see the upgrade note):
  prompt inflation is a **Fail** above 2.5× the estimate and more than 50 tokens
  over it; for a non-reasoning model, completion tokens above 3× the estimate
  and more than 80 tokens over it are a **Warning** (`above_heuristic`, cap 70).
- **The performance section always notes that local token counts are
  estimates**, with new wording in every UI language: "Local token counts are
  estimates (about ±15-20%) from a built-in heuristic; zing never downloads a
  tokenizer."
- **Monitors run concurrently.** The `zing serve` scheduler starts every due
  monitor as its own task instead of running them one after another. The relay
  gate still allows one audit per relay host and at most
  `ZING_MAX_PARALLEL_AUDITS` in total; monitors can now fill those slots, so an
  audit started by hand may queue behind them. A run's webhooks are sent
  concurrently, so a dead one (10 s timeout) no longer holds up the others.
  **Run now** answers 409 for a monitor the scheduler has just started, a
  master-key reset cancels scheduled runs that have not started yet, and a
  server shutdown cancels the runs in flight.
- **`/locales.js` and the HTML pages are served precompressed.** They were
  gzipped again by the middleware on every response, on the event loop; now
  once, when built. The full `/locales.js` bundle answers in 1.3 ms instead of
  59 ms, `?lang=de` in 1.1 ms instead of 16 ms, `/v2/` in 1.0 ms instead of
  3.5 ms. A gzip client revalidates with either ETag; a client that refused
  gzip only with the identity one.
- **Read-only callers share the cached knowledge base.**
  `load_knowledge_base(copy=False)` returns the shared cached instance instead
  of a deep copy; the web UI's lists, the catalog, model resolution and the
  Monitors list use it (audits, the CLI and every caller that modifies the
  result keep their own copy). `/api/kb/profiles` drops from about 15 ms to
  7 ms, the catalog from 9.6 ms to 2.3 ms, `/api/kb` from 8 ms to 4.5 ms.
- **Faster CLI startup.** The HTTP clients, the knowledge loader, the runner,
  the report renderers (ReportLab) and asyncio are imported inside the commands
  that use them: `zing --help` starts in 369 ms instead of 467 ms, and every
  command about 100 ms faster.
- **CI** installs `.[dev,web]` (no `tokenizers`) and skips the slow browser
  accessibility suite and its report on pull requests into `perf/integration`;
  it still runs on that branch's pushes and on its pull request into `main`.

#### Removed

- **tiktoken support** and `is_exact_tokenizer()` in `zing/utils/tokenize.py`;
  the `tokenizers` extra no longer installs anything.
- **The completion-inflation Fail outcome** (`billing.usage-inflation-completion`
  `inflated`, "Reported completion tokens far exceed the estimate of an exact
  tokenizer.", cap 55) is gone from the billing scale; only the
  `above_heuristic` Warning remains.
- The `tokens_exact` parameter of `build_performance()`.

#### Fixed

- **Monitor regression alerts no longer stop after 50 other runs.** The
  previous run of a monitor's target was searched among the newest 50 history
  rows only, so once 50 runs of other targets had been saved in between, the
  regression check and the "since last run" delta silently had nothing to
  compare with. It now uses the most recent saved run of the same target and
  model, however old (`history.latest_for`), read after the audit so a run of
  the same target that queued ahead of it counts.
- **A monitor that waited for its relay no longer comes due again at once.**
  `last_run_ts` is the moment its audit starts (after the wait), not the moment
  it became due.
- **`Accept-Encoding: gzip;q=0` is honoured.** The compression middleware
  gzipped such responses anyway (it only looked for the substring `gzip`).
- **`/console` is served precompressed** with its `-gz` ETag and answers
  conditional requests with 304, like the other pages.

### Web UI v2: guided relay configuration

#### Added

- **Guided relay configuration on the v2 Audit and Tools pages.** The form now
  starts with **Relay / provider**: a provider of the knowledge base or a relay
  you saved. Picking one fills in its base URL (the provider's other known URLs
  are offered as suggestions; **Other** takes any URL). zing then lists the
  relay's models on its own (when a relay is picked and whenever the URL or API
  key changes; **Refresh models** asks again) and **Model to request** becomes a
  pick from that list; a relay without a model list falls back to typing the id.
  **Claimed model** lists the knowledge base's models (chat models on the audit,
  embedding models on the embedding check), preselects the profile the
  requested model resolves to and names the profile the audit will use. The
  trusted baseline and the rerank check are configured the same way, without a
  claimed model.
- **Saved relays.** **Save to knowledge base** keeps a relay that is not listed
  yet under a name you give it: a provider entry in `kb.db` with the name and the
  base URL, no models (no schema change, readable by older versions). It is
  offered in the relay list from then on and listed under **Knowledge → Relays**,
  where it can be switched off or deleted like any entry. API:
  `POST /api/kb/relays {name, base_url}` (400 for bad input, 409 when the name
  or the URL is already known).
- **Knowledge page (v2).** The **Models** page is now **Knowledge** (`/v2/kb`,
  same URL) with three tabs — **Models**, **Providers**, **Relays** — built from
  one pattern: each lists the complete set (packaged, `ZING_KB_DIR` and yours,
  marked **Yours**) with a filter, an on/off switch per item, **Delete** for your
  own items and an **Add …** form (the research-prompt wizard for models,
  provider YAML for providers, name + base URL for relays). Tabs follow the
  WAI-ARIA tabs pattern (arrow keys, Home/End) and can be linked
  (`#providers`, `#relays`, `#add-relays`, …). The model-id lookup names a
  closer profile that is switched off.
- **Switch packaged items off.** A packaged or `ZING_KB_DIR` model, provider or
  relay can be switched off; it is stored in `kb.db` (new table `kb_disabled`,
  ignored by older versions) and applies to the web UI and `zing check` alike:
  the model id no longer resolves, a provider takes its models and base URLs
  with it. `--no-user-kb` / `ZING_NO_USER_KB` ignore the switches. API:
  `GET /api/kb/profiles` now returns `models`, `providers` and `relays` (each
  item with `key`, `source`, `yours`, `enabled`, …); `PUT /api/kb/enabled
  {key, enabled}` switches one item.
- `GET /api/kb` lists each provider's usable `base_urls` (the `base_url_hints`
  without bare hosts, path fragments, URL templates and endpoint suffixes), a
  `relay` flag and its `entry_id`, and each model's `kind` (`chat` /
  `embedding`).

#### Changed

- **Declared provider is derived** in web UI v2 instead of typed: the claimed
  model's provider, else the provider the requested model resolves to (exact id
  or alias); a saved relay is never a declared provider. The audit request and
  the History re-run keep sending and restoring `declared_provider`.
- Web UI v2 no longer loads `modelpicker.js` (the classic UI keeps it with
  **Fetch models**); the relay configuration is `v2/relaycfg.js`. Model lists
  are fetched once per URL, key and protocol, a newer request cancels an older
  one, and a fetch never switches the model field while you type in it.
- A 401/403 from a relay's model list reads as "Enter the API key to list the
  models" instead of a connection failure.
- Accessibility: the audit and tools flows of the browser suite now cover the
  relay configuration (listing models, saving and re-picking a relay); the
  accessibility-tree snapshots and the conformance report are regenerated.
- Web UI v2 tabs (Tools, Knowledge) share `v2/tabs.js` and the tab styles in
  `zing.css`. The on/off switch is now the visible, focusable control itself
  (it was a transparent 1×1 checkbox with the focus ring drawn beside it), with
  forced-colours styles. The knowledge-page flow of the browser suite covers all
  three tabs; lists of switchable items are condensed in the accessibility-tree
  snapshots like table rows.

### Readable durations and numbers in reports

#### Fixed

- **Report numbers no longer use scientific notation.** Evidence durations
  (`*_ms`, `*_s`) read in mixed units with only the units they need (`6 s 97 ms`,
  `1 min 5 s`, `850 µs`) instead of `6.1e+03`; other large or tiny values are
  written out in full (`123457`, `0.0000123`). Reliability latencies use the same
  format, in the HTML, Markdown and PDF reports and the web UI report.

### Request timeouts that fit slow and local models

#### Changed

- **Timeouts scale with the request.** `timeout_sec` (`--timeout`, default 60 s) is
  now the base of each completion's timeout, which grows with the prompt size and
  the output budget at deliberately low throughputs (100 tokens/s prefill, 10
  tokens/s decode). Non-streaming calls get time for both, since no byte arrives
  before generation ends; streaming calls get time for prefill between chunks. A
  long context-window probe no longer fails with `ReadTimeout` after a minute.
- **More headroom for local models.** Relays on this machine or a private network
  (`localhost`, `127.x`, `::1`, RFC 1918 and link-local addresses, `*.local`,
  `host.docker.internal`, …) get at least 300 s and are budgeted at 30 tokens/s
  prefill and 3 tokens/s decode, for llama.cpp, Ollama or vLLM on modest hardware.
- **A hard cap per request.** `max_request_sec` (`--max-request-time`, default 900 s)
  bounds every completion, streams included: a relay that trickles a keep-alive
  byte now and then can no longer hold a request open forever. A request past its
  deadline fails as `DeadlineTimeout` and counts as a timeout in the performance
  section. Requests are still not retried.

#### Fixed

- **A slow endpoint is no longer reported as truncating its context.** A
  context-window probe that times out ends the ladder without counting as a recall
  failure (and without probing the other edge at the same size). The window above
  the last recalled size is reported as unverified, with the new inconclusive
  outcome `context_window.timed_out`, instead of "Real context window far below the
  declared one". A timed-out depth probe no longer reads as a lost-in-the-middle
  needle.

### Web UI v2 performance: faster pages and API, no outgoing requests ([#102](https://github.com/mn567250/zing-audit/pull/102))

#### Changed

- **One TLS context per process.** Relay clients and webhook alerts share one
  `ssl.SSLContext`, built once in a worker thread, instead of loading the CA bundle
  for every client (and again for a proxy): opening an audit's HTTP client on the
  event loop drops from ~38 ms to ~1 ms.
- **Unreadable typed YAML values are refused cleanly.** `!!int abc`, `!!bool maybe`,
  `!!timestamp 2026-99-99` and the like in an imported profile, a `--kb-dir` profile
  or `zing.yaml` are reported as "not valid YAML: cannot read 'abc' as int" with
  line and column, instead of a server error (500) or a traceback.
- **Faster test runs.** `pytest-xdist` is part of the `dev` extra and CI runs the unit
  tests with `-n auto`. The a11y harness no longer waits for Playwright's `networkidle`
  (500 ms without any request on every page load); it counts each context's requests and
  settles after 150 ms without one, and its longest tests are collected first. The full a11y
  suite went from about 55–65 min serially to 12 min with 4 workers (`-n 4 --dist worksteal`),
  the unit suite from 100 s to about 18 s. A timing-sensitive performance-probe test now gives
  its mock relay a steady response time. In CI the a11y suite runs as four parallel
  shards (`ZING_A11Y_SHARD=k/4`), each on its own runner; a report job merges their
  results (`python -m tests.a11y.conformance --results` takes several files).
- **The web UI downloads only the chosen language.** `/locales.js` sends one
  language (the `?lang=` parameter, else a `zing_lang` cookie the UI now sets
  next to its stored choice) instead of all seven: about 60 KB for English and
  at most 190 KB for any other language instead of 807 KB. It is built once
  per language instead of on every request and revalidated by `ETag`
  (`Cache-Control: no-cache`, 304 when unchanged). Switching languages loads
  the new one on demand; if that fails the current language stays. Without
  the cookie the full bundle is still served.
- **The web UI uses system fonts and makes no outgoing requests.** Every page
  (v2 and classic) used to load a render-blocking stylesheet from Google Fonts,
  so offline or firewalled machines waited on it and a request left the
  machine. The pages now use the operating system's sans-serif and monospace
  fonts (with Chinese fallbacks), and heading letter-spacing is relaxed to suit
  them; no page, script or stylesheet loads anything from another host.
- **Faster date and number formatting in web UI v2.** The History,
  Knowledge base, Monitors, Accessibility and report views build each
  `Intl.DateTimeFormat` / `Intl.NumberFormat` / `Intl.DisplayNames` once per
  language and options and reuse it, instead of creating one per row; the
  formatted text is unchanged.
- **One shared date and number formatter cache.** `lang.js` now offers
  `ZING_LANG.intl(Ctor, opts[, locale])` with the shorthands `numFmt(opts)` and
  `dateFmt(opts)`, keeping one `Intl` formatter per constructor, locale and
  options, shared by a page's scripts. The v2 pages, the report view and the
  performance panel use it instead of their own caches (`report.js` and
  `perf.js` keep a small one for when they run without `lang.js`); formatters
  follow a language switch, and the formatted text is unchanged.
- **Faster knowledge-base loading.** Profiles are parsed with libyaml's C
  loader when PyYAML has it, the packaged profiles are parsed once per process,
  and the merged knowledge base is cached, keyed on the `--kb-dir` /
  `ZING_KB_DIR` files, the data directory and the kb.db entries, so imports,
  edits and deletes still apply immediately. The Models page, `/api/kb/*` and
  the Monitors list (`/api/watches`) answer in a fraction of the time.
- **Faster profile import checks.** Checking and importing a profile YAML (the
  Models page, `/api/kb/scan` and `/api/kb/import`, `zing kb-import`) and
  reading a `zing.yaml` config use libyaml's C parser too: parsing a 27 KB
  profile takes about 5 ms instead of 80 ms. The checks are unchanged (size
  limit, no anchors/aliases, safe tags only) and rejected YAML is reported
  with the same detailed message as before; one new check refuses profiles
  nested more than 32 levels deep (valid ones nest about six; very deep input
  used to end in a server error). A tab after a value on a line, valid YAML that the
  pure-Python parser refused, is now accepted.
- **History loads faster.** `history.db` stores each run's performance headline
  (p50 latency, TTFT and decode speed) in its own columns, so the History list
  and trends no longer parse every saved report: `/api/history?limit=500&perf=1`
  drops from about 700 ms to under 100 ms for 500 runs. Existing databases are
  filled in once, on first use after the upgrade, and the schema check now runs
  once per database instead of on every connection.
- **Web API requests no longer stall the server.** The History, knowledge
  base, Monitors-list/edit and master-key endpoints and report downloads do
  their SQLite, YAML and rendering work in a worker thread instead of on the
  event loop, so other requests and live audits (which timestamp streamed
  chunks on that loop for TTFT and inter-token latency) are not held up while
  a large history list or the knowledge base loads.
- **Monitor runs, background audits and the audit start no longer stall the
  server either.** The scheduler's due-check, a monitor's pinned-profile and
  previous-run lookups, saving a finished audit to history, recording a
  monitor's run and loading the knowledge base when an audit starts now run in
  a worker thread. Cancel is refused (409) during the brief save of a finished
  audit, a server shutdown waits for that save, a monitor run whose report is
  stored is recorded with it, and a monitor stays "running" until its run is
  recorded.
- **Web UI responses are compressed and its assets cached.** `zing serve`
  gzips responses of 1 KiB and more (never the live audit event streams), and
  serves pages with their local scripts and stylesheets linked as
  `…?v=<content hash>`. Those versioned files are cached by the browser for a
  year, so moving between pages no longer re-fetches them; a changed file gets
  a new hash, and pages themselves are always revalidated. Cold page loads
  transfer about a third of what they did.
- **Web UI v2: no forced layout in the header, no polling in background
  tabs.** The shared header keeps the current section's link scrolled into
  view on phones by measuring the link row after the page is parsed (in an
  animation frame) instead of forcing a layout while it is still loading. The
  History page (`/api/jobs`) and the Monitors page (`/api/watches`) stop their
  2-second refresh while the tab is hidden and refresh at once when it is
  shown again.
- **Faster live performance panel.** While an audit streams, the panel now
  updates its tiles, probe bar, chart and legend in place instead of redrawing
  everything each frame, builds the data table only while "Show data table" is
  open (appending new rows), and reuses one number formatter per locale.
  A streamed re-render with 1,000 requests drops from about 500–700 ms to
  about 60 ms (4× CPU throttle). Keyboard focus, the table's scroll position and the tab, progress
  bar and chart semantics stay as before.
- **History renders long lists faster.** Web UI v2 History shows the first 20
  runs of each relay group and adds the rest 20 at a time with a **Show more
  (n remaining)** button (keyboard operable, announced in a status region);
  group trends still cover every matching run, and an open report or a focused
  row stays shown across re-renders. Off-screen groups skip rendering until
  scrolled near (`content-visibility`). With 500 saved runs the page builds
  about half the DOM and resetting a filter takes roughly a third of the time.

### Web UI v2 accessibility (BITV 2.0 / EN 301 549) ([#82](https://github.com/mn567250/zing-audit/pull/82))

#### Added

- **Accessibility of web UI v2 (BITV 2.0 / EN 301 549 / WCAG 2.1 AA).**
  A browser test suite (`tests/a11y/`, `pytest -m a11y`, Playwright with a
  vendored axe-core; extra `a11y`) checks every v2 page in all seven UI
  languages and both themes. It covers axe rules, keyboard and focus,
  reflow/zoom/text spacing, contrast of text, controls, focus rings and
  charts, motion and flashing, hover/focus content, shortcuts and pointer
  cancellation, reading and focus order, consistent navigation and names,
  language of page and parts, markup parsing, error identification, status
  messages in real task flows and accessibility-tree snapshots. 27 of the 44
  applicable test steps are decided automatically and the other 17 partly
  (docs/ACCESSIBILITY.md). CI runs it as an informational job.
- **Accessibility conformance report** at `/v2/accessibility` (linked in every
  v2 footer): per BITV test step how it is tested and its latest result, a
  coverage summary and an accessibility statement with a feedback link,
  generated by `python -m tests.a11y.conformance`.
- Optional advisory LLM review of link texts, headings, labels and error
  messages (`python -m tests.a11y.llm_review`, needs `ANTHROPIC_API_KEY`).

#### Fixed

- **Web UI v2 accessibility (BITV 2.0).** Skip link and landmarks on every page; 3:1
  borders for form controls; readable paused-monitor cards; no truncated text
  at 320 px or 200 % zoom; visible, linked, translated form errors; Chinese
  provider names marked `lang="zh"`; tab borders in forced colours; header
  and history rows in reading order; focus kept on busy buttons and after
  re-renders; announced result counts; chart points, legend keys and report
  statuses that do not rely on colour alone.

### Performance timeline axes fit the data ([#60](https://github.com/mn567250/zing-audit/pull/60))

#### Fixed

- **The performance timeline's axes fit the data.** Each axis maximum used to
  round up to 1/2/2.5/5/10 × 10ⁿ with four intervals, so an audit ending at
  about 510 s got an axis to 1000 s. The axis now picks a nice step first (at
  most six intervals) and rounds up to its next multiple (0–600 s by 100 s), in
  the live panel and the HTML and PDF reports.

### History v2: filter by execution (ad-hoc / monitor) ([#59](https://github.com/mn567250/zing-audit/pull/59))

#### Added

- **History v2: Execution filter** (ad-hoc / monitor), and a Monitor badge
  on the runs a monitor produced.

### V2 hero descriptions fill the page width ([#58](https://github.com/mn567250/zing-audit/pull/58))

#### Changed

- **v2 hero descriptions fill the page width.**

### V2 History: re-run an audit ([#57](https://github.com/mn567250/zing-audit/pull/57))

#### Added

- **Re-run an audit from History.** Every History run has a refresh button next
  to the monitor bell, and every expanded report ends with a **Re-run audit**
  button. Both open the audit form prefilled with that run's relay, model,
  claimed model, provider, protocol, suite, custom dimensions and probe request
  mode (`/v2/?rerun=<id>`). History never stores API keys, so the key field
  keeps its default or your browser's saved credential for that relay; a
  compare run's baseline is not restored.

### V2: live view for running monitors ([#56](https://github.com/mn567250/zing-audit/pull/56))

#### Added

- **Live view for running monitors (v2).** A running monitor keeps an event
  log, so `/v2/?job=monitor-<id>` follows it like an audit; History shows
  **Watch live** next to **Open monitor**.

### Fix live performance tiles without TTFT / decode speed ([#55](https://github.com/mn567250/zing-audit/pull/55))

#### Fixed

- **Live performance tiles showed no TTFT / decode speed** ("— ms" /
  "— tok/s") while only non-streamed calls had finished. They now fall back to
  end-to-end speed, as the final report does, and empty tiles drop the unit.

### Protocol, auto-detection and request mode in reports, history and monitors ([#54](https://github.com/mn567250/zing-audit/pull/54))

#### Added

- **Protocol and request mode in every report, history row and monitor.**
  A report now records the wire protocol each endpoint spoke
  (`target.api` / `baseline.api`: `openai`, `anthropic` or `responses`), whether
  it was auto-detected or set by hand (`api_auto`), and the performance probe's
  configured request mode (`stream_mode`: `stream`, `non_stream` or `both`).
  The Markdown, HTML, PDF and compact JSON reports and the v2 report view
  show them. The v2 history page lists them on each run and can filter on
  protocol, detection and request mode, with "(unknown)" for older runs.
  Monitors show their protocol (with what `auto` detects) and request mode,
  keep a non-streaming probe setting, and a monitor scheduled from a run keeps
  the run's protocol when it was set by hand.

### Fix the running check's clock in web UI v2 ([#53](https://github.com/mn567250/zing-audit/pull/53))

#### Fixed

- **Web UI v2: the running check's clock showed a huge time** (e.g.
  "1.791.104.830 s"). It subtracted a `performance.now()` start from
  `Date.now()`, i.e. it counted from 1970; both now use `Date.now()`.

### `--data-dir` option and `zing data-dir` ([#52](https://github.com/mn567250/zing-audit/pull/52))

#### Added

- **Choose and find the data directory.** A new `--data-dir PATH` option
  (global, and on `zing serve`) puts `history.db`, `watches.db` and `kb.db` in
  another folder for that run, e.g. `zing serve --data-dir .` for the current
  folder; it overrides `ZING_DATA_DIR`. `zing serve` prints the data directory
  at startup, and the new `zing data-dir` command prints it for scripts
  (`sqlite3 "$(zing data-dir)/history.db"`). The default stays `~/.zing`.

### Encrypted API keys and the master key documented in every language ([#51](https://github.com/mn567250/zing-audit/pull/51))

#### Documentation

- **Encrypted API keys and the master key in every language.** The master-key
  dialogs and the Monitors page's key texts are translated into every UI
  language, and the READMEs and developer guides in all languages describe the
  encrypted storage.

### Master key kept out of the data folder, managed on the Monitors page ([#50](https://github.com/mn567250/zing-audit/pull/50))

#### Added

- **The master key stays out of the data folder, managed on the Monitors
  page.** zing never writes the master key to disk. The first time a monitor
  gets an API key, the new UI shows a fresh master key once (copy, download,
  then paste it back to confirm, which also lets the browser's password
  manager save it). After each restart of `zing serve` the page asks for it
  (the password manager fills it in) and monitors that need it wait until
  then; keyless and `env:`/`file:` monitors keep running. The status bar on
  the Monitors page also offers **Lock**, **Rotate** (new key, every API key
  re-encrypted in one transaction, the old key stops working) and **Forgot
  the key?** (drops the encrypted API keys, monitors pause until they are
  entered again). `ZING_SECRET_KEY` still unlocks headless and Docker setups
  automatically. A `secret.key` written by an earlier build keeps working
  until you choose **Move it out**, which switches to a new key and deletes
  the file. A running server notices when `zing secret rotate` changes the
  key and locks itself. `zing secret status | export | rotate` follow the
  same rules (`rotate` also creates the first key and prints it once).

### Monitor API keys encrypted at rest ([#49](https://github.com/mn567250/zing-audit/pull/49))

#### Added

- **Monitor API keys are encrypted at rest.** `zing serve` now stores each
  watch's API key in `watches.db` as a Fernet token (`enc:v1:…`, AES with an
  HMAC check) instead of plain text; `env:VAR` / `file:/path` references stay
  as they are. Existing plain-text keys are encrypted (and scrubbed from the
  database file) the first time the server starts. The master key comes from
  `ZING_SECRET_KEY` (a key, or `env:`/`file:` reference; comma-separated to
  rotate) or is generated in `<data dir>/secret.key` (`0600`). New commands:
  `zing secret status | export | rotate`. A watch whose key no longer decrypts
  is shown as "Unreadable – re-enter" and skipped instead of run without a key.
  The `web` extra now depends on `cryptography`. Downgrading to an older zing
  leaves the stored keys unusable (re-enter them there).

### Background audits, one audit per relay at a time ([#48](https://github.com/mn567250/zing-audit/pull/48))

#### Added

- **Background audits in the new UI.** An audit is now a job owned by the
  `zing serve` process instead of the browser tab: switching pages, reloading
  or closing the tab no longer stops it, and **Continue in background** on the
  scan view detaches it on purpose. **History** shows an **In progress** panel
  with every queued and running audit (and running monitor), its progress and
  **Watch live** / **Cancel**; the live view re-attaches via `/v2/?job=<id>` and
  replays what already happened. New endpoints: `POST /api/jobs`,
  `GET /api/jobs`, `GET /api/jobs/{id}`, `GET /api/jobs/{id}/events` (SSE) and
  `POST /api/jobs/{id}/cancel`.
- **One audit per relay at a time.** Audits of the same relay (by host name;
  every loopback address is one host, so locally served models count once) are
  queued one after another so they cannot skew each other's latency,
  throughput or reliability results; audits of different relays run in
  parallel, at most `ZING_MAX_PARALLEL_AUDITS` (default 4) at once. Monitors and
  the classic UI's audits wait in the same queue; a waiting monitor shows as
  queued on the Monitors page.

### PDF reports typeset with ReportLab ([#47](https://github.com/mn567250/zing-audit/pull/47))

#### Changed

- **PDF reports no longer need a system library.** The PDF is typeset natively
  with ReportLab (pure Python, BSD-licensed) instead of converting the HTML
  report with WeasyPrint, which needed Pango. ReportLab is a core dependency, so
  `--format pdf`, `--format all` and the web UI's PDF download work on every
  install, Linux, macOS and Windows alike, and the CLI and the web UI produce
  the same document. It carries the HTML report's content (all dimension
  details expanded, findings with evidence, performance charts and tables) and
  writes Chinese with a standard PDF font the viewer supplies, so no fonts are
  shipped. The `pdf` extra is now empty and kept only so older install commands
  still work; the Docker image drops Pango and its fonts.

### READMEs split into user READMEs and developer guides ([#46](https://github.com/mn567250/zing-audit/pull/46))

#### Documentation

- **READMEs split into user and developer documentation, in all seven
  languages.** Each `README.<lang>.md` now covers only using zing (install,
  CLI, web UI pages of the classic and the new UI, checks, verdict, suites,
  performance, monitoring, non-chat audits, CI, knowledge base, reports,
  privacy) and opens with a table of contents; a new
  `DEVELOPER_GUIDE.<lang>.md` covers architecture, development setup,
  contributing, translations, tests, Docker, CI and releases.
  `CONTRIBUTING.md` now points to the developer guide. The texts were brought
  up to date (98 profiles, the new UI's pages, the `custom` suite, the user
  knowledge base) and use the web UI's and the Methodology's wording in each
  language. `docs/CI.md` pins `v0.11.0` and lists the `responses` protocol.

### METHODOLOGY rewritten, one file per language ([#45](https://github.com/mn567250/zing-audit/pull/45))

#### Documentation

- **METHODOLOGY rewritten for the current implementation, one file per
  language** (en, zh-CN, fr, es, pt, it, de, with the READMEs' language
  switcher). It documents what the detectors actually do: scoring methods,
  dimension status overrides, weights, rating, risk and confidence rules,
  suites and modes, each detector's probes and every detector's published scale.
  Unimplemented research ideas are marked as roadmap. Scale tables use the web
  UI's own labels in each language.

### READMEs: `pdf` extra in install commands ([#44](https://github.com/mn567250/zing-audit/pull/44))

#### Documentation

- **READMEs: the `pdf` extra in the install commands**, and the web UI
  section lists every download format.

### V2 UI: one relay config; Fetch models for every provider ([#43](https://github.com/mn567250/zing-audit/pull/43))

#### Changed

- **One relay configuration in the v2 UI, with "Fetch models" everywhere.**
  The audit, embedding and rerank forms (and the audit's trusted baseline) share
  the same relay URL / API key / model fields and the same model picker on
  "Model to request". "Fetch models" (the relay's own `/models`) is offered for
  every provider, not only "Custom (from relay)": a knowledge-base provider marks
  the models the relay lists (✓) and adds the relay's ids the knowledge base
  does not know yet ("Relay only"), so a model newer than the knowledge base can
  still be picked for an audit, embedding or rerank check.

### V2 UI: aligned buttons, fields and texts in every language ([#42](https://github.com/mn567250/zing-audit/pull/42))

#### Fixed

- **v2 UI: buttons, fields and texts line up in every language.** Checked on all
  v2 pages and their interactive states (tabs, disclosures, custom suite, scan,
  report, history rows, monitor editors) in all seven languages, desktop and phone:
  the header no longer overflows phones in German / French; audit suite and
  protocol buttons never clip their label (DE "benutzerdefiniert"); scan rows keep
  the check name readable on phones; report dimension bars share one length (a
  "Not run" label takes the empty bar's place) and their subtitles align with the
  name; history rows show mode / suite under the date so every date and risk label
  fits on one line; monitor card values stay in line when a label wraps and an open
  editor gets the full row; Tools tabs, protocol switch and intro tags align;
  Models table headers no longer break. Two monitor status texts were untranslated,
  and French text now keeps `? ! : ;` on the line of the word before them.

### Monitors: live progress, Cancel, run-time-aware intervals ([#41](https://github.com/mn567250/zing-audit/pull/41))

#### Added

- **Monitors: live progress and Cancel.** A running monitor reports a rough
  percent done in `/api/watches` and can be stopped with the new
  `POST /api/watches/{id}/cancel`; a cancelled run keeps the card's last result.
  The v2 page shows a progress bar and swaps Run now for Cancel run.

#### Changed

- **Monitor intervals are never shorter than one run.** Each monitor stores
  how long a full run takes (from the History run it was scheduled from, then
  from every completed run). The interval is picked from fixed steps (5, 10, 15,
  20, 30 min, 1–24 h), none shorter than that run time, and the server rejects
  shorter or over-24 h intervals.

### History: no "Schedule as monitor" for monitor runs ([#40](https://github.com/mn567250/zing-audit/pull/40))

#### Changed

- **History: no "Schedule as monitor" for runs a monitor produced.** Monitor
  runs are saved with the id of their watch (new `history.watch_id` column,
  added to existing databases on open); the v2 History page disables the bell
  for them and `POST /api/watches/from-history/{id}` refuses them with 409.

### V2 Monitors: edit button never renders empty ([#39](https://github.com/mn567250/zing-audit/pull/39))

#### Fixed

- **v2 Monitors: the edit button could render empty.** The pen glyph is now
  inlined.

### V2 Monitors: running state ([#38](https://github.com/mn567250/zing-audit/pull/38))

#### Added

- **v2 Monitors show when a monitor is running.** A Running badge and status
  line (Running / Waiting for next scheduled run); Run now and Delete are
  disabled while it runs. The server tracks in-flight runs (scheduler and Run
  now), adds `running` to `/api/watches`, rejects overlapping runs with 409, and
  the scheduler skips a monitor that is still running.

### Remove the v2 console page ([#37](https://github.com/mn567250/zing-audit/pull/37))

#### Removed

- **The v2 console page** (`/v2/console`) — it was one more view to maintain.
  `/console` stays the classic page and is no longer redirected by the v2 cookie.

### Monitor "Open in history" prefills the History filters ([#36](https://github.com/mn567250/zing-audit/pull/36))

#### Added

- **"Open in history" on a monitor prefills the History filters** (relay,
  model, suite) for that monitor; filters from the link replace the remembered
  ones so stale filters cannot hide its runs.

### V2 Monitors: pen icon edit buttons ([#34](https://github.com/mn567250/zing-audit/pull/34))

#### Changed

- **v2 Monitors: pen icon buttons for editing** instead of the Change /
  Replace / Edit text buttons.

### Report: every dimension listed and expandable ([#35](https://github.com/mn567250/zing-audit/pull/35))

#### Changed

- **Every dimension is listed and expandable in the audit report; performance
  is one of them.** The v2 report view and the Markdown/HTML/PDF reports list
  all ten dimensions, those that did not run (or were not selected in a custom
  run) included, muted and with the reason; each row expands. The performance
  measurements (charts, stats, baseline comparison) no longer form a separate
  section: they sit in the Performance dimension's details, next to the
  probe's scored checks. A dimension gains such extra content by registering
  a renderer (`DIM_EXTRAS` in `v2/report.js`, `_EXTRAS` in
  `zing/report/dimensions.py`).

### History v2: filled Latency p50 and Tokens/s trends ([#32](https://github.com/mn567250/zing-audit/pull/32))

#### Changed

- **History v2: the Latency p50 and Tokens/s trends fill the area under their
  line.**

### Lint fix in the watch update handler ([#33](https://github.com/mn567250/zing-audit/pull/33))

#### Fixed

- **Lint:** ruff SIM102 in the watch update handler.

### V2 monitors: optional API key ([#31](https://github.com/mn567250/zing-audit/pull/31))

#### Changed

- **v2 monitors: the API key is optional**, as on the audit page. A monitor
  scheduled from History can be activated and run without one, so local and
  self-hosted models (Ollama, LM Studio) work; the setup box labels the key
  field optional.

### V2: live performance colours match the audit progress accent ([#30](https://github.com/mn567250/zing-audit/pull/30))

#### Changed

- **v2: live performance colours match the audit progress accent** on the
  audit and console pages.

### V2 audit page: declared provider, live per-check timing, execution log ([#29](https://github.com/mn567250/zing-audit/pull/29))

#### Added

- **Declared provider on the v2 audit page.** The audit form takes an optional
  `declared_provider` (as the console already did), sends it with the audit and
  fills it in when a model is chosen from the model picker; the report's meta
  strip shows it.
- **Per-check timing and evidence while an audit runs (v2 audit page).** The
  live checks list shows every check's score and wall-clock time, a running
  clock on the check in progress and the audit's elapsed time; a check with
  findings expands to show all of them with their evidence and recommendation.
- **Execution log in the v2 report.** A collapsed section lists every detector
  in run order with its outcome, score, time and error, the total time and the
  slowest check. It appears wherever the v2 report is shown (audit, console,
  history), including reports saved before this change.

### PDF reports; every format downloadable from the v2 UI ([#28](https://github.com/mn567250/zing-audit/pull/28))

#### Added

- **PDF reports.** `--format pdf` writes the HTML report typeset as PDF, and
  `--format all` (the default) adds it next to JSON, Markdown and HTML. PDF
  rendering uses WeasyPrint, the new optional `pdf` extra
  (`pip install 'zing-audit[pdf]'`); without it `--format pdf` fails before any
  request is sent and `all` skips the PDF. Rendering never fetches external
  resources. The Docker image includes it.
- **Download every report format from the v2 UI.** The report on the audit,
  console and History pages has a **Download report** row with JSON, Markdown,
  HTML and PDF. Text is exported in the UI language as before; Markdown, HTML
  and PDF are rendered by the new `POST /api/report/export?format=…` endpoint.

### Monitors v2: schedule monitors from History ([#27](https://github.com/mn567250/zing-audit/pull/27))

#### Added

- **Schedule a History run as a monitor (v2 UI).** Every run in v2 History has
  a **Schedule as monitor** action (a bell button on the row and a button in the
  report). It copies that run's configuration (relay, model, claimed model,
  provider, suite, custom dimensions) into a paused monitor that has no interval
  yet. The v2 monitors page now lists only the configured monitors; the
  duplicate audit form is gone. A newly scheduled monitor shows a setup box for
  the interval and the API key (History never stores keys). Interval, key,
  alert threshold and webhooks can now be edited in place on each card.
  API: `POST /api/watches/from-history/{id}`; `PATCH /api/watches/{id}` also
  takes `interval_sec`, `api_key`, `alert_on` and `webhooks`. The scheduler
  skips a monitor that has no interval yet, and such a monitor can't be
  switched on until its interval is set.

### Custom suite; performance as a scored dimension ([#26](https://github.com/mn567250/zing-audit/pull/26))

#### Added

- **Custom suite: run only the dimensions you pick.** `--suite custom` with
  `--dimension/-D` (repeatable or comma-separated; `-D` alone implies custom, and
  `run.dimensions` works in a config file) runs every detector of the selected
  dimensions at deep depth, which saves time and tokens. The overall score is the weighted mean of the
  selected dimensions only; the rest are reported as "Not selected in this custom
  run.", and without a core dimension the risk is inconclusive. The web start
  page, console and monitors have a `custom` suite button with a dimension
  picker; monitors store their selection. Reports carry `dimensions_selected`,
  and `--dry-run` lists the selection.
- **Performance is its own scored dimension** (weight 6). The probe now scores
  consistency: latency, TTFT and throughput tail ratios, the failure rate, the
  slowdown under concurrent load, and cache hits. A slow but steady endpoint (e.g.
  a local model) scores well. Speed counts only in the `performance.reference`
  check, against the baseline or, new, a knowledge-base `performance.decode_tps`
  range. A slower target is informational there, and only a ≥ 2x faster one
  counts against it. Findings stay at most low severity, so they never move the
  risk verdict.

#### Changed

- **Dimension weights rebalanced for performance** (still 100): model_identity
  22→21, context_window 20→19, capability 14→13, reliability 8→6, connectivity
  8→7, performance 6. The `performance.throughput_mismatch` finding became the
  `faster` outcome of `performance.reference`.

### History v2: filters and configurable trends; v2 theme switch ([#25](https://github.com/mn567250/zing-audit/pull/25))

#### Added

- **History (v2): filters and a latency trend.** A filter bar (search, relay,
  claimed model, suite, mode, risk, minimum score, period) narrows the history;
  groups and their trends are rebuilt from the matching runs only, and the
  filters are remembered in the browser. The group trends are configurable
  (any mix of score, grade, latency p50 and tokens/s; score + latency by
  default), each KPI number in its sparkline's colour; the duplicate "Latest
  score" block is gone. `GET /api/history?perf=1` adds each run's p50
  latency / TTFT / decode speed.
- **Theme switch (v2).** The v2 header has an Auto / Light / Dark picker,
  remembered per browser and applied before first paint on every v2 page.

### Scoring scales for every remaining detector ([#24](https://github.com/mn567250/zing-audit/pull/24))

#### Added

- **Every remaining detector publishes its scoring scale** (capability,
  vision, context window, streaming, reliability, performance, security,
  injected prompt, integrity, prompt cache, LLM judge).

#### Changed

- **`capability`: inconclusive checks no longer count** (a probe that failed
  to complete scored 50), as in `protocol`.
- **`security`: the lowest cap wins.** Plain http plus a verbatim API-key echo
  now scores 30 (the key-echo cap), not 40.

### Deduction scales for model_identity and billing ([#23](https://github.com/mn567250/zing-audit/pull/23))

#### Added

- **Deduction scales for `model_identity` and `billing`.** They start at 100,
  and each finding deducts points and/or caps the score (`Finding.deduction` /
  `Finding.cap`).

### Scoring scales for connectivity and determinism ([#22](https://github.com/mn567250/zing-audit/pull/22))

#### Added

- **Scoring scales for `connectivity` and `determinism`.** Both detectors
  publish their scale of outcomes and points, like `protocol`.

### Performance: error rate counts every request ([#21](https://github.com/mn567250/zing-audit/pull/21))

#### Fixed

- **Performance: the error rate ignored failed audit requests** when the
  dedicated probe ran. It was computed over the probe requests only, so the report
  showed 0.0% and "100/100 succeeded" while the chart showed failed requests. Error,
  timeout and 429 rates (and the succeeded count) now cover every call to the
  endpoint: the audit's own, warm-up, burst and probe. Latency and speed stats still
  come from the probe alone.

### Protocol: request- and response-attribute detectors ([#20](https://github.com/mn567250/zing-audit/pull/20))

#### Added

- **Protocol: request- and response-attribute detectors.** Two new detectors in
  the protocol dimension check the wire contract attribute by attribute, for
  OpenAI Chat Completions, Anthropic Messages and OpenAI Responses:
  `protocol_response` judges every attribute of a response (a missing `usage`,
  `completion_tokens: 0` or a `total_tokens` that is not the sum of its parts no
  longer passes), and `protocol_request` checks that every request parameter is
  accepted — and honored where the effect is visible (`system`, output limit,
  `n`, `logprobs`). Accept-only parameters share one call; a 4xx the model itself
  would give (reasoning models, `unsupported_params` in the knowledge base, or a
  baseline that rejects it too) is not counted. The coarser `protocol.shape`
  check is retired (its question is now answered attribute by attribute).
- **Parametrized checks in reports.** A check applied to many subjects (here:
  attributes) publishes its scale once and shows as one row — problems named
  inline, every subject with its observed value and points behind a disclosure —
  in the v2 UI and the Markdown/HTML reports; passed subjects fold into one line
  in the findings list, and several failing subjects take one key finding.
  New optional fields: `Finding.check` / `Finding.subject`,
  `DetectorScoring.titles`; `RequestSpec.capture_raw` /
  `CompletionOutcome.raw_body` (redacted raw response body, on request).

### V2 report: scoring scale in an info tip per check ([#19](https://github.com/mn567250/zing-audit/pull/19))

#### Changed

- **v2 report: scoring scale in an info tip per check.** Each check's points
  carry an info toggletip listing every outcome that check could have had, with
  its points and this run's outcome marked, instead of the detector's full scale
  below its checks and a repeated outcome line under every check title. It opens
  on hover or keyboard focus, stays open on click (touch) and closes on Escape.

### Transparent dimension scoring, piloted on protocol ([#18](https://github.com/mn567250/zing-audit/pull/18))

#### Added

- **Transparent dimension scoring.** Every report now explains each dimension:
  how its score was computed (equal-weight mean of its detectors), where its
  status came from (and which findings overrode it), and every check behind it,
  passed and failed alike. Markdown/HTML reports gain a **Dimension details**
  section; in the v2 web UI each dimension row expands into the same details.
  New report fields: `DimensionScore.breakdown`, `DetectorResult.scoring` (a
  detector's published scale of outcomes and points), and `Finding.outcome` /
  `Finding.score`; the compact JSON carries each finding's `points`. The
  `protocol` detector is the first with a published scale.

#### Changed

- **`protocol`: inconclusive checks no longer count.** A check without a usable
  response used to score 50 and pull the detector down; it is now left out of
  the mean (the detector has no score when no check counted).

### Local-only `zing serve`, your own knowledge-base profiles (`kb.db`) ([#17](https://github.com/mn567250/zing-audit/pull/17))

#### Added

- **Docker image for the web UI** (`Dockerfile`, [docs/DOCKER.md](docs/guide/docker.md)).
  Inside a container the server may listen on the container's interfaces when
  `ZING_CONTAINER=1` is set *and* a container runtime is detected; publish it
  to the host's loopback (`-p 127.0.0.1:8000:8000`). `zing serve` also reads
  `ZING_HOST` / `ZING_PORT`, and opens no browser in a container.
- **Your own knowledge-base profiles (`kb.db`).** A new **Models** page in the
  v2 UI (`/v2/kb`) lists every profile with its source (packaged,
  `ZING_KB_DIR`, yours) and adds models without YAML files or an editable
  install: copy a research prompt for an external AI assistant, upload its YAML
  answer, and zing checks it before storing it — schema and limits, YAML
  anchors, nested-quantifier regular expressions, every fingerprint prompt it
  would send, and model ids that would resolve to a different profile. CLI:
  `zing kb-prompt`, `zing kb-import [--check]`, `zing kb-export`; `zing kb`
  shows a source column. Entries are merged per model and per fingerprint id
  and win over packaged models (reported as shadowing them); a packaged
  provider's own settings are never overridden; invalid entries are skipped
  with a warning. `zing check` and `zing serve` load the same profiles;
  `--no-user-kb` / `ZING_NO_USER_KB=1` leaves them out. `ZING_KB_DIR` behaves
  as before.
  The v2 header now puts its section links on their own row, so all six fit
  in every language.
- **Reports record the knowledge-base profile they used** (`knowledge`):
  provider and model, how the requested id matched, the source file or `kb.db`
  entry, the user entries involved, and a full snapshot with its content hash.
  Shown in the Markdown/HTML reports, the compact JSON and the v2 report.
  `history.db` stores each distinct snapshot once and links it from the run;
  snapshots nothing points to are deleted with the runs.
- **Monitors pin their profile.** A watch snapshots the profile its model
  resolves to when it is created (`watches.db`) and every run audits against
  it, so a knowledge-base edit cannot silently change what a monitor measures.
  The Monitors page shows the pinned profile, flags when the knowledge base has
  changed since, and re-pins on request.

#### Security

- **`zing serve` is local-only by construction.** It refuses any bind address
  other than loopback (`127.0.0.1`, `::1`, `localhost`); `--host 0.0.0.0` is no
  longer accepted. It answers only to `Host: localhost`, `127.0.0.1` or `[::1]`
  (DNS-rebinding protection; `ZING_ALLOWED_HOSTS` adds names), refuses
  state-changing requests from another origin or site (CSRF), requires
  `application/json` request bodies, and sends anti-framing / no-sniff /
  no-referrer headers.
- **Owner-only data directory.** `~/.zing` (or `$ZING_DATA_DIR`, when zing
  creates it) is `0700`, and `history.db` / `watches.db` (which holds monitor
  API keys) are `0600`.

### Web UI v2 side by side with the classic UI ([#16](https://github.com/mn567250/zing-audit/pull/16))

#### Added

- **Web UI v2, served side by side with the classic UI for A/B comparison.**
  `/v2/`, `/v2/history`, `/v2/watches`, `/v2/tools` and `/v2/console` rebuild
  every page in the same design language on one shared stylesheet and header.
  Colours meet WCAG AA contrast, the pages have a dark theme, respect reduced
  motion and have no horizontal scroll on phones. Accessibility covers
  segmented controls, disclosures, tabs, meters and the live log. Every page
  uses the same vocabulary ("Model to request" / "Claimed model", which the
  classic audit page had reversed), risk labels and localized dates. All pages
  offer the Responses protocol and the `full` suite, except the tools page,
  which has no embedding/rerank support for them. `?ui=v2` or `?ui=v1` on any
  page picks a UI and a cookie remembers it. Classic pages have a "Try the new
  UI" link and v2 pages a "Classic UI" link back.
- **Locale fragments**: `zing/i18n/locales/fragments/<feature>/<code>.json` add
  UI strings to a language without editing the main locale files.

#### Changed

- **Web UI language menu shows language names** (English, 中文, Français, …)
  instead of flags, and the Chinese UI now translates backend text (verdict
  summaries, recommendations, detector names) like the other languages.
- **Performance panel**: every colour is themeable, tabs are keyboard- and
  screen-reader-accessible, charts have a text summary and a data table, and
  numbers use the UI language's format.

#### Fixed

- **Web UI: a page no longer stays blank if a script fails** while loading.
- **"Error response schema" finding when the relay sends no HTTP response** read
  "unexpected outcome (HTTP None)" and stayed in English in every other language.
  It now names the error type (e.g. `ProxyError`) and is translated.
- **Classic audit page: the "Insufficient signal" badge had no background**
  (an invalid colour token).
- **`zing serve --help` dropped `[web]`** from the install hint (Rich markup).

### Web UI: masked API key fields ([#6](https://github.com/mn567250/zing-audit/pull/6))

#### Added

- **Masked API key fields in the web UI.** Every key input is now a password
  field with a show/hide eye toggle, so keys stay hidden on screen shares.
  `env:`/`file:` references start revealed, and a literal key is re-masked when a
  run starts. The relay `base_url` acts as the username, so the browser's password
  manager can save and fill one key per relay.

### README translations (FR, ES, PT, IT, DE) ([#5](https://github.com/mn567250/zing-audit/pull/5))

#### Added

- **README translations** in French (`README.fr.md`), Spanish (`README.es.md`),
  Portuguese (`README.pt.md`), Italian (`README.it.md`) and German
  (`README.de.md`), linked from a language switcher at the top of every README.
  The English `README.md` no longer contains Chinese text, and `README.zh-CN.md`
  is brought up to date with it.

### README: uv install instructions ([#4](https://github.com/mn567250/zing-audit/pull/4))

#### Documentation

- **README: install with uv**, from PyPI and from source.

### Performance section and probe in every report ([#3](https://github.com/mn567250/zing-audit/pull/3))

#### Added

- **Performance section in every report.** Latency, time to first token, decode
  and end-to-end tokens/s (from the relay's `usage` and from a local token count),
  inter-chunk latency and jitter, error/timeout/429 rates, a network breakdown
  (TCP connect, TLS, `GET /models` round trip, server time) and cold start, as
  count/min/mean/p50/p75/p90/p95/p99/max/stdev. Percentiles are shown only with
  enough samples. Informational: it never changes the score or the verdict. The
  JSON report adds `performance` with every request's timings (numbers only).
- **Performance probe** (`performance` detector, deep/full, and standard in compare
  mode): uncacheable streaming requests (default 100 × 128 tokens, a random
  request id opens each prompt, no cache or reasoning parameters), `GET /models`
  pings, a warm-up reported as cold start, and a concurrency burst. Compare mode
  alternates target and baseline requests and adds a target-vs-baseline table,
  with each difference marked green ✓ (target better) or red ✗ (target worse).
  The probe streams by default; `--performance-non-streaming` (a switch in the web
  UI) measures relays that cannot stream, and the full suite measures both modes.
  New flags `--performance-requests` / `--performance-max-tokens` /
  `--performance-streaming`; `--dry-run` counts the probe's calls. The web UI's
  suite picker gains `full`.
- **Charts.** The HTML report draws the chosen metric per request over the audit's
  timeline (inline SVG, no scripts). The web UI shows the same chart live while an
  audit runs, the full section in the report and in `/history`, and a latency
  trend per target.

### Web UI: custom provider that fetches the relay's model list ([#2](https://github.com/mn567250/zing-audit/pull/2))

#### Added

- **Web UI: custom provider with live model fetch.** The model picker's provider
  list gains **Custom (from relay)**. With a base_url filled in, **Fetch models**
  calls the new `POST /api/models`, which lists the relay's own `/models`. You
  see right away whether the connection works (model count, or the HTTP error)
  and can pick an id the relay really accepts instead of typing it. The pick goes
  into the requested `model` field. The API key is optional, so keyless
  self-hosted endpoints such as Ollama or LM Studio work too.

### Web UI in seven languages, translated alerts, prompt library ([#1](https://github.com/mn567250/zing-audit/pull/1))

#### Added

- **Web UI: language switch.** Every page (`/`, `/console`, `/history`, `/tools`,
  `/watches`) gets a **🇬🇧 EN · 🇨🇳 CN · 🇫🇷 FR · 🇪🇸 ES · 🇵🇹 PT · 🇮🇹 IT · 🇩🇪 DE**
  dropdown in its header; English is the default. Every user-facing string is translated (labels,
  placeholders, tooltips, dialogs, verdicts, finding titles/summaries, detector names,
  recommendations, status codes, the model picker); CN keeps the original Chinese UI
  unchanged. Switching is live (no reload) and remembered in `localStorage`. Backed
  by new shared `/lang.js` and `/locales.js`. The dropdown is generated from a single
  language registry, a new language is one registry entry plus one translation block,
  and `tests/test_web_locales.py` enforces that every language is complete.
- **Web UI: downloaded reports follow the UI language.** "Download report (JSON)" (on
  `/` and in `/history`) translates every human-readable value — verdict headline and
  summary, key findings, finding titles/summaries/recommendations, detector names,
  dimension reasons, notes — into the selected language (CN included), keeping the
  JSON keys, enums, ids and evidence unchanged so the file still validates as a zing
  `AuditReport`; the file name carries the language (`zing-report.<lang>.json`).
- **Webhook alerts in the monitor's language.** Alerts from `zing watch` and the
  `/watches` monitors were always Chinese (with the verdict headline and key findings in
  English). They are now written entirely in the alert language — English by default,
  or any supported language: `zing watch --alert-lang <code>`, and a per-monitor
  **Alert language** in the web UI (stored in `~/.zing`; existing monitors are migrated
  and send English). The generic JSON payload gains a `language` field; its other keys
  and machine values are unchanged.
- **Translations are shared data.** All translations now live in
  `zing/i18n/locales/<code>.json`, used by the web UI (served as `/locales.js`) and by
  Python (`zing.i18n`, for alerts). Adding a language is adding one file.
- **Prompt library.** Every text sent to an LLM API (chat probes, the judge prompt,
  tool schemas, embedding / rerank / image / audio inputs — 53 entries) moved out of the
  code into `zing/prompts/en.json`, loaded via `zing.prompts`. Probes are English and
  independent of the UI/alert language, so verdicts don't depend on who reads them; a
  capture of every request of a full audit is byte-identical before and after the move
  except the vision probe (below). Knowledge-base fingerprints gained `prompt_lang` and
  `language_bound`: the 7 Chinese probes of China-native models (fluency, tokenizer
  echo, native self-id, cultural recall) stay Chinese because the language is the
  measurement, and must say so. Reports gain `prompt_languages`, shown in the web UI.

#### Changed

- **Vision probe asks in English only.** It was bilingual
  ("仅用一个词回答：图片是什么颜色？/ In one word, what color is this image?"); Chinese
  answers are still accepted.

#### Fixed

- **Web UI: finding summaries that fell back to English.** Findings emitted by several
  detector branches (pass / warn / inconclusive, request failures) had no matching
  translation template, so their summary appeared in English even in the Chinese UI;
  `embed.dimension` without a known claimed dimension read "should produce 0-d".
  Branch-specific and generic "request failed" templates now cover them.

## [0.11.0] — web UI: claimed-model picker + all-SVG icons

### Added

- **Web UI: claimed-model picker.** The “claimed model” field is now a provider → model
  picker driven by the bundled knowledge base (pick e.g. *DeepSeek* then
  *deepseek-v4-flash*) instead of free typing, with a **自定义输入** toggle that falls back
  to a plain text box for unlisted ids. Wired into the audit form, the advanced console,
  the watch form, and the embeddings tool. Backed by a new `GET /api/kb` endpoint
  (public model metadata only — no secrets).

### Changed

- **Web UI: all emoji replaced with SVG icons.** A single canonical inline-SVG icon set
  (`/icons.js`, `window.zingIcon`) renders every glyph — logo, nav (tools/history/watch),
  lock, status check/cross/info, arrows, carets, run/delete/etc. — as crisp,
  `currentColor` line icons across all pages, replacing the previous emoji.

## [0.10.0] — image/audio generation audits, embeddings/rerank in the web UI

### Added

- **Image & audio (TTS) generation audits (`zing image` / `zing audio`).** Two more
  non-chat surfaces. `image` (POST `/v1/images/generations`) checks the returned bytes
  are a valid, decodable image and that the **decoded dimensions match the requested
  size and the claimed model's native sizes** (a downscale/wrong-size is the headline
  货不对板 signal), plus distinctness (two prompts → different images, catching a fixed
  placeholder), count, and the echoed model. `audio` (POST `/v1/audio/speech`) checks
  the bytes are valid audio of the requested container, non-trivial (WAV duration > 0
  and scales with input length), format-honored, and distinct. All decoding is pure
  stdlib (PNG/JPEG/GIF/WebP header parsing; the `wave` module) — no Pillow/numpy. KB
  gained `image_sizes` / `audio_voices` and profiles for OpenAI DALL·E 2/3, gpt-image-1,
  tts-1/tts-1-hd/gpt-4o-mini-tts, plus Qwen image/TTS.
- **Embeddings & rerank in the web UI (`/tools`).** `zing serve` gains a 工具箱 / Tools
  page (linked from the nav) wrapping the existing embedding/rerank auditors: `POST
  /api/embed` and `POST /api/rerank`. Enter a relay + model and get a localized risk
  badge, score, and findings table; the dimension mismatch is surfaced as the headline
  signal (the expected dimension is resolved from the KB when left blank). Rerank uses a
  built-in known-answer probe by default, with an advanced panel for a custom query/docs.
  Keys stay local and are never echoed back to the browser. Verified live against Aliyun
  text-embedding-v4.

### Fixed

- **Flaky embedding test.** `tests/test_embed.py`'s mock seeded vectors with the builtin
  `hash()` (salted by `PYTHONHASHSEED`), so two distinct inputs could collide mod 1000
  and collapse the distinctness check, failing intermittently in CI. The mock now derives
  a process-stable key via `hashlib` and uses a per-input spike vector, so distinct
  inputs are reliably near-orthogonal — deterministic across all hash seeds.

## [0.9.0] — embedding/rerank audits, web-UI monitoring, CI Action

### Added

- **Embedding & rerank audits (`zing embed` / `zing rerank`).** A focused auditor for
  the non-chat surface, separate from the 9-dimension chat pipeline. `embed` checks
  connectivity, **dimension match** (returned vector length vs the claimed model's
  native dimension — the headline 货不对板 signal; e.g. a relay claiming 3072-d
  `text-embedding-3-large` but returning 1024-d is flagged HIGH), determinism (same
  input → cosine ≈ 1), distinctness (unrelated inputs → cosine well below 1), and the
  echoed `model` field. `rerank` runs a known-answer probe (the obviously-relevant
  document must rank first). Both support `--json` and `--fail-on-risk`. KB gained an
  `embedding_dimensions` field and profiles for OpenAI `text-embedding-3-small`/`-large`/
  `ada-002` and Qwen `text-embedding-v3`/`-v4`. Verified live against Aliyun
  text-embedding-v4 (honest → 100/100; sold as `-3-large` → HIGH dimension mismatch).
- **Monitoring in the web UI (`/watches`).** `zing serve` now has a built-in monitor:
  add a watch (target + suite + interval + alert threshold + webhook URLs) and an
  in-process background scheduler re-runs each enabled watch on its interval, persists
  every run to history, and POSTs a Chinese alert to your webhooks when risk crosses
  the threshold or regresses. Run-now / pause / delete from the page. API keys are
  stored only in `~/.zing` and never returned to the browser or shown in the listing.
  Vision findings are now localized to Chinese in the report.
- **GitHub CI Action.** A bundled composite action (`uses: cenbonew/zing@vX.Y.Z`) gates
  any workflow on a relay audit: runs `zing check --compact --fail-on-risk`, exposes
  `risk`/`score`/`rating` outputs, writes a run summary, and fails the job when the gate
  trips. The relay key is passed via a secret and never echoed. See `docs/CI.md` and the
  example workflow.

## [0.8.0] — Responses API, vision audit, monitoring

### Added

- **OpenAI Responses API (`/v1/responses`).** A third wire protocol behind the same
  detector interface: `--api responses` (auto-detected when the base_url path ends in
  `/responses`). Translates to/from `input`/`instructions`/`output` + `input_tokens`/
  `output_tokens` usage; handles streaming and tool calls.
- **Multimodal (vision) detector.** When a model claims vision, zing sends a
  known-answer generated image (a solid-color PNG built with the stdlib) and checks
  the model actually "sees" it — catching a relay that claims vision but routes to a
  text-only substitute. Builds the image part per protocol (OpenAI / Anthropic /
  Responses). Verified live against `qwen3-vl-plus`.
- **Monitoring: `zing watch` + webhook alerts.** Re-audits a relay on a schedule
  (`--interval`, or `--once` for cron), persists each run to history, compares against
  the previous run, and POSTs a concise alert to `--webhook` when risk crosses
  `--alert-on` or regresses. `zing/notify.py` formats alerts for Slack, Feishu (飞书),
  DingTalk (钉钉), or a generic JSON webhook (auto-detected from the URL).
- Web console now supports **compare against a baseline** (the form sends a baseline
  endpoint; the server runs `compare` mode for a corroborated verdict).

## [0.7.0] — web: Chinese findings, history/trends, advanced console

### Added

- **Findings localized to Chinese (web UI).** A new `zing/web/static/i18n.js` catalog
  maps every finding `id` (~65) to a zh title + a zh summary template filled from the
  finding's evidence (falling back to the English summary when a key is absent). The
  report and the live feed now show findings in Chinese.
- **Audit history & trends.** `zing serve` persists every audit to a local SQLite DB
  (`$ZING_DATA_DIR` or `~/.zing/history.db`, stdlib only — no new dep). New endpoints
  (`/api/history`, `/api/history/{id}`, `/api/history/trend`, DELETE) and a `/history`
  page that lists past audits grouped by target+model with a score sparkline; click a
  row to view that saved report. History never leaves your machine.
- **Advanced console view (`/console`).** A dark, power-user UI (ported from the
  console prototype) wired to the same live SSE: terminal-style detector log with
  click-to-expand evidence, dimension bars, and a verdict ring. Linked from the
  default report view; the report view links to history.

## [0.6.0] — web compare + live evidence

### Added

- **Web UI: `compare` against a trusted baseline.** The form has an optional baseline
  section (base_url / key / model / protocol); when filled, the audit runs in
  **compare** mode so the verdict gets baseline corroboration (quality_judge and
  integrity can escalate). The report shows the baseline and `mode: compare`.
- **Web UI: live evidence feed.** The scan now streams each detector's findings and
  evidence as it completes (the `detector_done` SSE event carries a compact, bounded
  findings list), so notable findings appear in real time — e.g. *"Self-identifies as
  a rival brand — self-id said: I'm Doubao, by ByteDance"* — instead of just status
  dots. `run_audit`'s `on_event` callback now includes per-detector findings.

## [0.5.0] — local web UI (`zing serve`)

### Added

- **`zing serve` — a local web UI.** A point-and-click front end for `zing check`:
  enter a relay + the model it claims, watch the audit stream **live** (a radar scan
  with per-detector progress over SSE), then get a shareable verdict report (grade,
  per-dimension breakdown, plain-language findings, downloadable JSON). Runs entirely
  on your machine — keys typed in the browser reach only your local server and the
  target relay, never a third party. New optional extra: `pip install 'zing-audit[web]'`
  (fastapi + uvicorn). `run_audit` gained an `on_event` progress callback that powers
  the live stream.

## [0.4.0] — agent/LLM ergonomics

Make zing pleasant to drive from another program or model.

### Added

- **`--compact`** (`check`/`compare`) — a lean, agent-facing JSON verdict on stdout:
  verdict + per-dimension status + a flat findings list, *without* the bulky
  per-finding evidence. ~66% smaller than `--json` (a standard report drops from
  ~5.2k to ~1.8k tokens).
- **`--dry-run`** (`check`/`compare`) — print the detectors that would run and an
  estimated API-call count (honoring `--reliability-requests`) **without making any
  requests**, so an agent can budget cost first. Each detector now carries a
  `cost_hint`.
- **`kb --json`** and **`models --json`** — machine-readable discovery of the bundled
  knowledge base and of an endpoint's advertised model list.
- **Structured errors in machine mode.** In `--json`/`--compact` mode a config/usage
  error now prints `{"error": {...}}` to stdout (exit 2) instead of a human message,
  so a pipeline can parse failures uniformly.
- Top-level `--help` now documents the agent flags.

## [0.3.0] — accuracy pass on real relays (DeepSeek / Doubao)

Validated against live endpoints (DeepSeek official + Aliyun, Volcengine, …): honest
DeepSeek relays now read CLEAN, and Doubao models passed off as DeepSeek are caught HIGH.

### Added

- **`--claimed-model`** — audit an endpoint's *real* model id against a *different*
  claimed model's profile (e.g. request `doubao-seed-...` but verify it against the
  `deepseek-v4-flash` profile). Lets you confirm a suspected substitution end-to-end.

### Fixed

- **Billing false positives on reasoning models / non-OpenAI tokenizers.** A reasoning
  model's `completion_tokens` legitimately includes hidden reasoning tokens the
  visible-text estimate can't see, and heuristic (non-tiktoken) estimates are
  imprecise — these no longer produce a "token inflation" HIGH. Prompt-token thresholds
  widen for heuristic tokenizers, and prompt-padding is still checked when a reasoning
  model returns empty visible content. (DeepSeek official went MEDIUM → CLEAN.)
- **Substitution false negatives.** Model-identity now flags ANY known vendor brand
  that isn't the model's own — including Doubao/ByteDance, Kimi, GLM, Hunyuan, Ernie,
  MiniMax (with Chinese names) — so a substitute the per-model KB list never enumerated
  is still caught. (A "I'm Doubao, by ByteDance" relay sold as DeepSeek now reads HIGH.)
- KB: added DeepSeek's native brand name (深度求索) to the deepseek profiles so a
  genuine model using it isn't mis-flagged.

## [0.2.1]

### Fixed

- `zing --version` now reports the actual installed version. It was hardcoded in
  `zing/__init__.py` and reported `0.1.0` for the 0.2.0 release; the version is now
  single-sourced from package metadata (`importlib.metadata`) so it can never drift
  from `pyproject.toml`.

## [0.2.0] — Anthropic support & roadmap security detectors

### Added

- **Anthropic Messages API support.** zing now audits Anthropic-native relays
  (`/v1/messages`) as well as OpenAI Chat Completions, behind one detector
  interface. The protocol is auto-detected from the base_url/model or forced with
  `--api openai|anthropic` (and `--target-api` / `--baseline-api` for `compare`).
- **Three new `deep`-suite security detectors** (formerly roadmap):
  - `injected_prompt` — detects a hidden, silently-prepended system prompt from a
    large *fixed* input-token overhead (measured across two message sizes) plus a
    leak probe; needs both signals to warn.
  - `integrity` — known-answer URL/package canaries catch in-flight response/tool-call
    tampering (value substituted, structure preserved). CRITICAL only when a trusted
    baseline returns the canary intact; otherwise MEDIUM.
  - `prompt_cache` — flags prompt-prefix caching by TTFT timing (informational; states
    that cross-user cache sharing is not provable from a single key).
- Automated PyPI publishing via GitHub Actions + Trusted Publishing
  (`.github/workflows/release.yml`); see `docs/PUBLISHING.md`.

## [0.1.0] — first public alpha

First public release. A local-first CLI that audits whether an OpenAI-compatible
API relay (中转站 / reseller / proxy) actually serves the model it claims to —
or quietly substitutes a cheaper one, truncates the context window, fakes
streaming, or inflates token billing (货不对板检测).

### Added

- `zing check` — audit one relay endpoint against what it claims (model id +
  optional provider hint).
- `zing compare` — audit a relay against a trusted baseline of the same declared
  model (the strongest downgrade evidence).
- `zing models` — probe an endpoint's `GET /v1/models` list.
- `zing kb` — inspect the bundled knowledge base.
- `zing init` — write a starter `zing.yaml` config.
- Eleven detectors across nine scored dimensions: model identity & downgrade
  fingerprinting, real context window & truncation, capability claims, token/usage
  billing, streaming authenticity, OpenAI-protocol conformance, determinism/cache
  correctness, concurrent reliability, transport/secret-handling security, plus
  connectivity and an optional LLM-judged quality assessment (`--judge`).
- Bundled knowledge base of **85 native model profiles across 7 platforms**
  (OpenAI, Anthropic, Google Gemini, DeepSeek, Qwen, GLM, Moonshot), editable as
  YAML and overridable via `--kb-dir` / `ZING_KB_DIR`.
- Two detection modes: pure-code deterministic probes (default) and a code+LLM
  hybrid that consults a separate trusted judge model.
- JSON, Markdown, and HTML reports; `--json` for machine/agent consumption.
- Evidence-first verdicts (CLEAN / LOW / MEDIUM / HIGH / INCONCLUSIVE) with
  confidence, designed to avoid false accusations of honest relays.
- Secret hygiene: API keys are fingerprinted (never stored) and relay-controlled
  text is redacted before it reaches any report (JSON/Markdown/HTML).
- `--fail-under` / `--fail-on-risk` exit-code gates for CI use.

[Unreleased]: https://github.com/mn567250/ekte/compare/v0.33.1...HEAD
[0.33.1]: https://github.com/mn567250/ekte/compare/v0.33.0...v0.33.1
[0.33.0]: https://github.com/mn567250/ekte/compare/v0.30.0...v0.33.0
[0.30.0]: https://github.com/mn567250/ekte/compare/v0.21.0...v0.30.0
[0.21.0]: https://github.com/mn567250/ekte/compare/v0.11.0...v0.21.0
[0.11.0]: https://github.com/cenbonew/zing/compare/v0.10.0...v0.11.0
[0.10.0]: https://github.com/cenbonew/zing/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/cenbonew/zing/compare/v0.8.0...v0.9.0
[0.8.0]: https://github.com/cenbonew/zing/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/cenbonew/zing/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/cenbonew/zing/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/cenbonew/zing/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/cenbonew/zing/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/cenbonew/zing/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/cenbonew/zing/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/cenbonew/zing/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/cenbonew/zing/releases/tag/v0.1.0
