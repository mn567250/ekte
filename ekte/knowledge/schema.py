"""Knowledge-base data contracts.

A ``ProviderProfile`` describes one platform (OpenAI, Anthropic, DeepSeek, ...).
Each holds ``ModelProfile`` entries with the native specs and a set of
``FingerprintProbe`` behaviors that distinguish the genuine model from a cheaper
substitute. Detectors resolve the claimed model id to a ``ResolvedProfile`` and
audit against it.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator


class FingerprintProbe(BaseModel):
    """A runnable behavioral probe that separates genuine from substituted models."""

    model_config = ConfigDict(extra="forbid")

    id: str
    signal: str
    prompt: str
    native_expected: str = ""
    downgrade_signal: str = ""
    pure_code_checkable: bool = False
    # Deterministic checks (used when pure_code_checkable). All are optional.
    expect_contains: list[str] = Field(default_factory=list)
    expect_contains_any: list[str] = Field(default_factory=list)
    expect_not_contains: list[str] = Field(default_factory=list)
    expect_regex: str | None = None
    # Sampling overrides for this probe.
    max_tokens: int = 256
    temperature: float = 0.0
    weight: float = 1.0
    # Language of the prompt. Probes are English (like ekte/prompts/en.json)
    # unless the language IS the measurement (e.g. Chinese fluency of a
    # China-native model); then ``language_bound`` says why, and the probe is
    # sent as written regardless of any UI or alert language.
    prompt_lang: str = "en"
    language_bound: str | None = None
    # Why the prompt or an expect_* value names a calendar year or month. The
    # knowledge cutoff is checked from ``knowledge_cutoff`` with months
    # computed at run time (#362), so a probe pins a date only when the date
    # IS the measurement (a dated public fact), and says so here.
    date_bound: str | None = None
    # Provenance of a model-level fingerprint that tells this model apart from
    # its siblings (docs/dev/knowledge-base.md): the ids of the same-provider
    # models a measurement showed failing the expectation the genuine model
    # meets, and the ISO date (YYYY-MM-DD) of that measurement. Recorded in the
    # report's evidence; ``separates_from`` needs ``verified``.
    separates_from: list[str] = Field(default_factory=list)
    verified: str | None = None

    @model_validator(mode="after")
    def _non_english_probes_say_why(self) -> FingerprintProbe:
        if self.prompt_lang != "en" and not self.language_bound:
            raise ValueError(
                f"fingerprint {self.id!r}: prompt_lang={self.prompt_lang!r} needs a "
                "language_bound reason (why this probe must not be in English)"
            )
        return self

    @model_validator(mode="after")
    def _separation_is_verified(self) -> FingerprintProbe:
        if self.verified is not None and not _ISO_DATE.match(self.verified):
            raise ValueError(f"fingerprint {self.id!r}: verified must be an ISO date (YYYY-MM-DD)")
        if self.separates_from and self.verified is None:
            raise ValueError(
                f"fingerprint {self.id!r}: separates_from needs verified, the date the "
                "probe was measured against the genuine model and those siblings"
            )
        return self


_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class PerformanceReference(BaseModel):
    """Typical speed of the model on its native (data-centre) API, as published
    measurements. Deliberately wide ranges: the performance detector only flags a
    target far faster than them; a slower one is noted but not scored (it may be
    served locally or on smaller hardware)."""

    model_config = ConfigDict(extra="forbid")

    # Output tokens per second after the first token, [low, high].
    decode_tps: tuple[float, float] | None = None
    # Time to first token for a short prompt, milliseconds, [low, high].
    ttft_ms: tuple[float, float] | None = None
    source: str = ""
    measured: str | None = None  # when the figures were taken, e.g. "2026-09"

    @model_validator(mode="after")
    def _ranges(self) -> PerformanceReference:
        for name in ("decode_tps", "ttft_ms"):
            rng = getattr(self, name)
            if rng is not None and not 0 < rng[0] <= rng[1]:
                raise ValueError(f"performance.{name} must be [low, high] with 0 < low <= high")
        return self


# Reasoning-effort control ------------------------------------------------- #

# The ordered vocabulary of effort names ekte knows, lowest to highest. A
# profile's ``reasoning_control.efforts`` may name others (a vendor can add a
# level); the importer warns about them. ``reasoning_support`` probes the names
# here that a model's ``efforts`` lack, to see that it refuses them.
KNOWN_EFFORTS: tuple[str, ...] = ("none", "minimal", "low", "medium", "high", "xhigh", "max")

# Native protocols a ``reasoning_control.params`` entry can override.
EffortProtocol = Literal["openai", "responses", "anthropic"]

# Where each native protocol takes the effort level, as a dotted path into the
# request body. Used when a profile's ``reasoning_control.params`` has no entry
# for the protocol.
DEFAULT_EFFORT_PARAMS: dict[str, str] = {
    # Chat Completions: top-level ``reasoning_effort``.
    "openai": "reasoning_effort",
    # Responses API: ``reasoning: {effort: ...}``.
    "responses": "reasoning.effort",
    # Anthropic Messages: ``output_config: {effort: ...}`` (GA, values low |
    # medium | high | xhigh | max), per
    # https://platform.claude.com/docs/en/build-with-claude/effort and the
    # Messages API reference (OutputConfig.effort), both checked 2026-12.
    "anthropic": "output_config.effort",
}

_EFFORT_NAME = re.compile(r"^[a-z][a-z0-9_-]*$")
_DOTTED_PATH = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$")
_YEAR_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _has_path(body: Any, path: str) -> bool:
    node = body
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


class ReasoningControl(BaseModel):
    """How a reasoning model's effort is controlled on its native API, and what
    reasoning it returns. Read by the reasoning detectors; absent = no
    reference (they report that and send no probes)."""

    model_config = ConfigDict(extra="forbid")

    # Accepted effort values, lowest to highest.
    efforts: list[str]
    # Level used when the request names none; None = unknown. Informational:
    # no detector reads it (they always name a level), it documents the
    # vendor behaviour for readers of the profile (#371).
    default: str | None = None
    # Reasoning text the native API returns by default.
    visible: Literal["raw", "summary", "none"]
    # Dotted body path per protocol, only where DEFAULT_EFFORT_PARAMS does not fit.
    params: dict[EffortProtocol, str] = Field(default_factory=dict)
    # Body fields sent with every effort probe, e.g. {"thinking": {"type": "enabled"}},
    # only on the vendor's own protocol (ResolvedProfile.native_protocols):
    # another protocol is a translation layer that may reject them (#369).
    extra: dict[str, Any] = Field(default_factory=dict)
    # Whether the native API rejects an effort value outside ``efforts`` with a
    # 4xx. False when the vendor documents (or was seen) accepting any value:
    # then ``reasoning_support`` does not count an accepted invalid value.
    # Left out of the profile snapshot while True (the hash stays the same).
    validates: bool = True
    # Whether the lowest level ``none`` switches reasoning off (#398): True only
    # where the vendor documents it, False where it documents the opposite
    # (Inkling: none only conditions the model toward no reasoning), None = not
    # asserted. ``reasoning_effort`` judges the ``none`` samples of its sweep
    # only when True. Left out of the profile snapshot while None.
    none_disables: bool | None = None
    source: str = ""
    verified: str | None = None  # YYYY-MM the entry was checked against ``source``

    @field_validator("efforts")
    @classmethod
    def _efforts(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("must list at least one effort level")
        for name in v:
            if not _EFFORT_NAME.match(name):
                raise ValueError(f"{name!r} is not a lower-case effort name")
        dupes = sorted({n for n in v if v.count(n) > 1})
        if dupes:
            raise ValueError(f"duplicate effort levels: {', '.join(dupes)}")
        # The checks take the list as lowest to highest (vendor-specific names
        # where the vendor ranks them, #371): the vocabulary names in it must
        # keep their KNOWN_EFFORTS order.
        known = [n for n in v if n in KNOWN_EFFORTS]
        if known != sorted(known, key=KNOWN_EFFORTS.index):
            raise ValueError(f"efforts must be listed lowest to highest: {', '.join(v)}")
        return v

    @field_validator("default")
    @classmethod
    def _default(cls, v: str | None, info: ValidationInfo) -> str | None:
        efforts = info.data.get("efforts")
        if v is not None and efforts is not None and v not in efforts:
            raise ValueError(f"{v!r} is not one of efforts {efforts}")
        return v

    @field_validator("none_disables")
    @classmethod
    def _none_disables(cls, v: bool | None, info: ValidationInfo) -> bool | None:
        efforts = info.data.get("efforts")
        if v is not None and efforts is not None and "none" not in efforts:
            raise ValueError("is only meaningful when efforts lists none")
        return v

    @field_validator("params")
    @classmethod
    def _params(cls, v: dict[str, str]) -> dict[str, str]:
        for proto, path in v.items():
            if not _DOTTED_PATH.match(path):
                raise ValueError(f"{proto}: {path!r} is not a dotted path of plain identifiers")
        return v

    @field_validator("extra")
    @classmethod
    def _extra(cls, v: dict[str, Any], info: ValidationInfo) -> dict[str, Any]:
        params = info.data.get("params") or {}
        for proto, path in {**DEFAULT_EFFORT_PARAMS, **params}.items():
            if _has_path(v, path):
                raise ValueError(f"must not contain the effort path {path!r} ({proto}); it is set per probe")
        return v

    @field_validator("source")
    @classmethod
    def _source(cls, v: str) -> str:
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("must be an http(s) URL or empty")
        return v

    @field_validator("verified")
    @classmethod
    def _verified(cls, v: str | None) -> str | None:
        if v is not None and not _YEAR_MONTH.match(v):
            raise ValueError("must be YYYY-MM")
        return v

    def effort_param(self, protocol: EffortProtocol) -> str:
        """The dotted body path the level is written to for ``protocol``."""
        return self.params.get(protocol) or DEFAULT_EFFORT_PARAMS[protocol]


class ModelProfile(BaseModel):
    """Native specifications for one model id."""

    model_config = ConfigDict(extra="forbid")

    id: str
    aliases: list[str] = Field(default_factory=list)
    family: str | None = None
    context_window_tokens: int = -1
    max_output_tokens: int = -1
    knowledge_cutoff: str | None = None
    tokenizer: str | None = None
    modalities: list[str] = Field(default_factory=lambda: ["text"])
    reasoning: bool = False
    # Native output dimensionality of an embedding model's vectors. 0 means the
    # model is not an embedding model (or the dimension is unknown). The embedding
    # auditor compares a relay's returned vector length against this.
    embedding_dimensions: int = 0
    # Native output sizes an image-generation model supports, as "WxH" strings
    # (e.g. ["1024x1024", "1792x1024"]). Empty = not an image model / unknown. The
    # image auditor decodes the returned bytes and checks the dimensions against
    # the requested size and this list.
    image_sizes: list[str] = Field(default_factory=list)
    # Voice ids a TTS/audio model supports (e.g. ["alloy", "nova"]). Empty = not
    # an audio model / unknown.
    audio_voices: list[str] = Field(default_factory=list)
    # Capability claims to verify.
    tool_format: str | None = None        # openai_function | anthropic_tool_use | ...
    supports_tools: bool = True
    supports_json_mode: bool = False
    supports_json_schema: bool = False
    usage_in_stream: bool = True
    # Request parameters the model itself refuses (e.g. "temperature" on some
    # reasoning models), so a relay's 4xx for them is not held against the relay.
    unsupported_params: list[str] = Field(default_factory=list)
    # Identity expectations: words a genuine model uses to identify itself, and
    # words that would betray a different model behind the curtain.
    identity_keywords: list[str] = Field(default_factory=list)
    identity_forbidden: list[str] = Field(default_factory=list)
    # Model-specific fingerprints (added to the provider-level ones).
    fingerprints: list[FingerprintProbe] = Field(default_factory=list)
    # Published native-API speed, for the performance detector's reference check.
    performance: PerformanceReference | None = None
    # How the reasoning effort is controlled (reasoning models only).
    reasoning_control: ReasoningControl | None = None
    notes: str = ""

    @field_validator("reasoning_control")
    @classmethod
    def _reasoning_control(cls, v: ReasoningControl | None, info: ValidationInfo) -> ReasoningControl | None:
        if v is not None and not info.data.get("reasoning", False):
            raise ValueError("only allowed when reasoning is true")
        return v

    def cutoff_month(self) -> tuple[int, int] | None:
        """``knowledge_cutoff`` as (year, month) when it names a month
        (``YYYY-MM`` or ``YYYY-MM-DD``); None for a year alone, an estimate
        ("~2025 (undisclosed)") or no value, which the identity cutoff probe
        cannot compare with."""
        m = _CUTOFF_MONTH.match((self.knowledge_cutoff or "").strip())
        if not m or not 1 <= int(m[2]) <= 12:
            return None
        return int(m[1]), int(m[2])


_CUTOFF_MONTH = re.compile(r"^(\d{4})-(\d{2})(?:-\d{2})?$")


class ProviderProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    display_name: str = ""
    # ISO date (YYYY-MM-DD) the profile's data was last checked against the
    # provider's documentation. Required for packaged profiles (tested).
    last_verified: str | None = None
    openai_compatible: bool = True
    base_url_hints: list[str] = Field(default_factory=list)
    default_tool_format: str = "openai_function"
    models: list[ModelProfile] = Field(default_factory=list)
    # Fingerprints shared across all models of this provider.
    fingerprints: list[FingerprintProbe] = Field(default_factory=list)
    relay_red_flags: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class ResolvedProfile(BaseModel):
    """The KB match for a claimed model id."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderProfile
    model: ModelProfile
    match_confidence: str = "exact"  # exact | alias | fuzzy | family | none

    def native_protocols(self) -> frozenset[str]:
        """The wire protocols (``detect_api`` names) the vendor's own API speaks.

        The knowledge base has no explicit field for it, so it is derived from
        the tool format and ``openai_compatible``: an ``anthropic_tool_use``
        model speaks Anthropic Messages only (its OpenAI-compatible endpoint is
        a translation layer); an ``openai_function`` provider with
        ``openai_compatible`` speaks Chat Completions, and OpenAI itself also
        the Responses API; any other format (e.g. Gemini's own API) is none of
        ekte's protocols, so the set is empty.
        """
        fmt = self.model.tool_format or self.provider.default_tool_format
        if fmt == "anthropic_tool_use":
            return frozenset({"anthropic"})
        if fmt == "openai_function" and self.provider.openai_compatible:
            if self.provider.provider == "openai":
                return frozenset({"openai", "responses"})
            return frozenset({"openai"})
        return frozenset()

    def all_fingerprints(self) -> list[FingerprintProbe]:
        return [*self.provider.fingerprints, *self.model.fingerprints]

    def model_specific_fingerprints(self, max_tokens: int) -> list[FingerprintProbe]:
        """The model's own pure-code fingerprints that fit ``max_tokens``: the
        only probes that can tell this model from a sibling of the same vendor
        (provider-level probes hold for every model of the provider)."""
        return [
            fp for fp in self.model.fingerprints
            if fp.pure_code_checkable and fp.max_tokens <= max_tokens
        ]


class KnowledgeBase(BaseModel):
    """All loaded provider profiles plus model-id resolution.

    Besides the merged profiles it records where each one came from, so a
    report can name exactly what it audited against: ``provider_sources`` /
    ``model_sources`` (keyed ``provider`` / ``provider/model_id``) hold
    ``packaged:<file>``, ``kb_dir:<path>`` or ``kb.db:entry/<id>``;
    ``entries`` the user's kb.db entries that were applied (same keys, prefixed
    ``provider:`` / ``model:``); ``shadowed`` the source a user model replaced.
    """

    model_config = ConfigDict(extra="forbid")

    providers: dict[str, ProviderProfile] = Field(default_factory=dict)
    provider_sources: dict[str, str] = Field(default_factory=dict)
    model_sources: dict[str, str] = Field(default_factory=dict)
    entries: dict[str, dict[str, Any]] = Field(default_factory=dict)
    shadowed: dict[str, str] = Field(default_factory=dict)
    # False when the user's kb.db entries were deliberately left out
    # (--no-user-kb / EKTE_NO_USER_KB).
    user_kb: bool = True
    # kb.db entries that were skipped (invalid, unknown provider, ...).
    warnings: list[str] = Field(default_factory=list)
    # packaged / EKTE_KB_DIR items switched off in kb.db ("provider:<p>" or
    # "model:<p>/<id>"), left out of ``providers``.
    disabled: list[str] = Field(default_factory=list)

    def all_models(self) -> list[tuple[ProviderProfile, ModelProfile]]:
        pairs: list[tuple[ProviderProfile, ModelProfile]] = []
        for provider in self.providers.values():
            for model in provider.models:
                pairs.append((provider, model))
        return pairs

    def resolve(
        self, model_id: str, provider_hint: str | None = None
    ) -> ResolvedProfile | None:
        """Resolve a claimed model id to a profile.

        Resolution order: exact id, alias, normalized id/alias, then a fuzzy
        match on normalized names: first the longest KB name the claim contains
        (a decorated or snapshot id), else - for a claim that is a truncated
        KB name - the one model whose name starts with it. A fuzzy match that
        would have to choose between several models, or whose claim carries an
        extra tier/variant word (``-mini``, ``-lite``, ``-image``, ...), returns
        ``None`` rather than guess a tier. A ``provider_hint`` narrows the
        candidates to that provider when it has any.
        """
        if not model_id:
            return None
        norm = _normalize(model_id)
        candidates = self.all_models()
        if provider_hint:
            hint = provider_hint.lower()
            narrowed = [
                (p, m) for p, m in candidates if p.provider.lower() == hint
            ]
            if narrowed:
                candidates = narrowed

        # 1) exact id
        for provider, model in candidates:
            if model.id == model_id:
                return ResolvedProfile(provider=provider, model=model, match_confidence="exact")
        # 2) alias (exact)
        for provider, model in candidates:
            if model_id in model.aliases:
                return ResolvedProfile(provider=provider, model=model, match_confidence="alias")
        # 3) normalized exact (id or alias)
        names_by_model = [
            (provider, model, {_normalize(n) for n in (model.id, *model.aliases)} - {""})
            for provider, model in candidates
        ]
        if not norm:
            return None
        for provider, model, model_names in names_by_model:
            if norm in model_names:
                return ResolvedProfile(provider=provider, model=model, match_confidence="alias")
        # 4a) the claim *contains* a KB name (a relay-decorated, snapshot or
        # suffixed id such as ``gpt-4o-2024-11-20-custom``, ``openai/gpt-4o``
        # or ``chatgpt-4o-latest``). The longest contained name wins, so
        # ``gpt-4o-mini-x`` lands on gpt-4o-mini rather than gpt-4o. A name
        # is skipped when the rest of the claim names another tier or variant
        # (``gpt-5-mini`` is not gpt-5), and a very short name such as ``o3``
        # must start a token of the claim (it is not inside ``gemini-pro3``).
        tokens = _tokens(model_id)
        # Keyed by model id: the same id listed under two providers is one model
        # (the first listed wins), two different ids are ambiguous.
        contained: dict[str, tuple[ProviderProfile, ModelProfile]] = {}
        best_len = 0
        for provider, model, model_names in names_by_model:
            for nn in model_names:
                if len(nn) < best_len or not _contains_cleanly(norm, nn, tokens):
                    continue
                if len(nn) > best_len:
                    contained = {}
                    best_len = len(nn)
                contained.setdefault(model.id, (provider, model))
        if contained:
            if len(contained) == 1:
                provider, model = next(iter(contained.values()))
                return ResolvedProfile(provider=provider, model=model, match_confidence="fuzzy")
            # Two different models with equally long contained names: ambiguous.
            return None
        # 4b) the claim is a truncated KB name (``claude-3-5-sonnet`` for
        # ``claude-3-5-sonnet-20241022``). A short claim such as ``gpt-4``,
        # ``claude`` or ``gemini-2.5`` starts the names of several models;
        # picking the longest - or any - of them would silently assign a
        # specific, often cheaper tier, so this resolves only when exactly one
        # model has a name starting with the claim.
        extending: dict[str, tuple[ProviderProfile, ModelProfile]] = {}
        for provider, model, model_names in names_by_model:
            if any(nn.startswith(norm) for nn in model_names):
                extending.setdefault(model.id, (provider, model))
        if len(extending) == 1:
            provider, model = next(iter(extending.values()))
            return ResolvedProfile(provider=provider, model=model, match_confidence="fuzzy")
        return None


def _normalize(name: str) -> str:
    """Lowercase and strip separators/date suffixes for tolerant matching."""
    return "".join(ch for ch in name.lower() if ch.isalnum())


# Words that, left over in a claim after the KB name it contains, name a
# different tier or variant of that model rather than a snapshot/decoration.
_VARIANT_WORDS = frozenset({
    "mini", "nano", "micro", "tiny", "small", "lite", "flash", "flashx",
    "image", "vision", "audio", "tts", "realtime", "embedding",
})
# A fuzzy KB name shorter than this must start where a token of the claim starts.
_MIN_FREE_NAME = 4


def _tokens(name: str) -> list[tuple[int, int, str]]:
    """Separator-delimited tokens of ``name`` as (start, end, text), with
    offsets in ``_normalize(name)``."""
    out: list[tuple[int, int, str]] = []
    pos = 0
    for part in "".join(ch if ch.isalnum() else " " for ch in name.lower()).split():
        out.append((pos, pos + len(part), part))
        pos += len(part)
    return out


def _is_variant(token: str) -> bool:
    if token in _VARIANT_WORDS:
        return True
    # a parameter size such as 8b / 70b / 1.5b (the dot is a separator)
    return len(token) > 1 and token[-1] == "b" and token[:-1].isdigit()


def _contains_cleanly(norm: str, needle: str, tokens: list[tuple[int, int, str]]) -> bool:
    """True when ``needle`` occurs in ``norm`` and the claim's tokens outside
    that occurrence name no other tier/variant (see :data:`_VARIANT_WORDS`);
    a short ``needle`` must also start at a token start."""
    starts = {start for start, _, _ in tokens}
    i = norm.find(needle)
    while i != -1:
        end = i + len(needle)
        if len(needle) >= _MIN_FREE_NAME or i in starts:
            rest = [t for s, e, t in tokens if e <= i or s >= end]
            if not any(_is_variant(t) for t in rest):
                return True
        i = norm.find(needle, i + 1)
    return False
