"""Tests for knowledge-base loading and model-id resolution."""

from __future__ import annotations

import re

from ekte.knowledge import KnowledgeBase, load_knowledge_base
from ekte.knowledge.schema import (
    FingerprintProbe,
    ModelProfile,
    ProviderProfile,
    ResolvedProfile,
    _normalize,
)


# --------------------------------------------------------------------------- #
# loading
# --------------------------------------------------------------------------- #
def test_c_yaml_loader_matches_pure_python_for_packaged_profiles():
    # The loader prefers libyaml's CSafeLoader; it must yield exactly the data
    # the pure-Python SafeLoader does for every shipped profile.
    from importlib import resources

    import pytest
    import yaml

    from ekte.utils import yamlio

    if not hasattr(yaml, "CSafeLoader"):
        pytest.skip("PyYAML built without libyaml")
    assert yamlio.SAFE_LOADER is yaml.CSafeLoader
    files = [e for e in resources.files("ekte.knowledge.data").iterdir()
             if e.name.endswith((".yaml", ".yml"))]
    assert files
    for entry in files:
        text = entry.read_text(encoding="utf-8")
        assert yaml.load(text, Loader=yaml.CSafeLoader) == yaml.load(text, Loader=yaml.SafeLoader), entry.name


def test_a11y_knowledge_fixture_matches_the_profile_format():
    # The a11y test server reads this frozen knowledge base instead of the
    # bundled one (tests/a11y/ekte_proc.py, #381); a format change must show
    # here, not as an a11y server that does not start.
    from pathlib import Path

    from ekte.knowledge.loader import _load_dir

    fixture = Path(__file__).parent / "a11y" / "kb"
    try:
        providers = _load_dir(fixture)
    except ValueError as exc:
        raise AssertionError(f"update tests/a11y/kb/ by hand (tests/a11y/README.md): {exc}") from exc
    assert sorted(providers) == ["anthropic", "openai", "voyage"]


def test_cohere_embed_v3_resolves_cohere_and_bedrock_ids():
    kb = load_knowledge_base()
    for name in ("english", "multilingual"):
        canonical = f"embed-{name}-v3.0"
        for model_id in (canonical, f"cohere.embed-{name}-v3"):
            profile = kb.resolve(model_id)
            assert profile is not None
            assert profile.model.id == canonical
            assert profile.model.embedding_dimensions == 1024
            assert profile.model.context_window_tokens == 512


def test_cohere_embed_v5_resolves_both_tiers_but_not_the_bare_name():
    kb = load_knowledge_base(None, include_user=False)
    for model_id in ("embed-v5.0-pro", "embed-v5.0-fast"):
        profile = kb.resolve(model_id)
        assert profile is not None
        assert profile.model.id == model_id
        assert profile.provider.provider == "cohere"
        assert profile.model.embedding_dimensions == 2048
        assert profile.model.context_window_tokens == 128000
        assert profile.model.modalities == ["text", "image"]
    # A bare embed-v5.0 names no tier; resolving it would guess one.
    assert kb.resolve("embed-v5.0") is None
    assert kb.resolve("embed-v5.0", provider_hint="cohere") is None


def test_cached_knowledge_base_is_a_private_copy():
    first = load_knowledge_base()
    first.providers["openai"].models.clear()
    first.providers["openai"].fingerprints.clear()
    first.warnings.append("mutated")
    del first.providers["anthropic"]
    second = load_knowledge_base()
    assert second is not first
    assert second.providers["openai"].models and "anthropic" in second.providers
    assert "mutated" not in second.warnings


def test_kb_dir_edit_invalidates_cache(tmp_path, monkeypatch):
    monkeypatch.delenv("EKTE_KB_DIR", raising=False)
    path = tmp_path / "acme.yaml"
    path.write_text("provider: acmeai\nmodels:\n- id: acme-one\n", encoding="utf-8")
    kb = load_knowledge_base([tmp_path])
    assert kb.resolve("acme-one") is not None
    path.write_text("provider: acmeai\nmodels:\n- id: acme-two-longer\n", encoding="utf-8")
    kb = load_knowledge_base([tmp_path])
    assert kb.resolve("acme-two-longer") is not None
    assert [m.id for m in kb.providers["acmeai"].models] == ["acme-two-longer"]
    path.unlink()
    assert "acmeai" not in load_knowledge_base([tmp_path]).providers
    monkeypatch.setenv("EKTE_KB_DIR", str(tmp_path))
    (tmp_path / "beta.yaml").write_text("provider: betaai\nmodels: []\n", encoding="utf-8")
    assert "betaai" in load_knowledge_base().providers


def test_load_knowledge_base_has_providers(knowledge_base):
    assert isinstance(knowledge_base, KnowledgeBase)
    assert knowledge_base.providers, "expected packaged provider profiles"
    # Spot-check a couple of well-known providers ship with the package.
    assert "openai" in knowledge_base.providers
    assert "anthropic" in knowledge_base.providers


def test_load_knowledge_base_is_callable_fresh():
    kb = load_knowledge_base()
    assert kb.providers
    # all_models flattens (provider, model) pairs.
    pairs = kb.all_models()
    assert pairs
    assert all(isinstance(p, ProviderProfile) and isinstance(m, ModelProfile) for p, m in pairs)


# --------------------------------------------------------------------------- #
# _normalize
# --------------------------------------------------------------------------- #
def test_normalize_strips_separators_and_lowercases():
    assert _normalize("GPT-4o") == "gpt4o"
    assert _normalize("Claude 3.5 Sonnet") == "claude35sonnet"
    assert _normalize("deepseek_chat") == "deepseekchat"
    assert _normalize("") == ""


# --------------------------------------------------------------------------- #
# resolve — against a small synthetic KB (deterministic, independent of data) #
# --------------------------------------------------------------------------- #
def _synthetic_kb() -> KnowledgeBase:
    model = ModelProfile(
        id="acme-large",
        aliases=["acme-l", "acme-large-2024-01-01"],
        family="acme",
        context_window_tokens=128000,
        max_output_tokens=4096,
    )
    other = ModelProfile(id="acme-small", aliases=["acme-s"])
    provider = ProviderProfile(provider="acme", models=[model, other])
    return KnowledgeBase(providers={"acme": provider})


def test_resolve_exact_id():
    kb = _synthetic_kb()
    r = kb.resolve("acme-large")
    assert isinstance(r, ResolvedProfile)
    assert r.model.id == "acme-large"
    assert r.match_confidence == "exact"


def test_resolve_alias():
    kb = _synthetic_kb()
    r = kb.resolve("acme-l")
    assert r is not None
    assert r.model.id == "acme-large"
    assert r.match_confidence == "alias"


def test_resolve_normalized_exact_treated_as_alias():
    kb = _synthetic_kb()
    # Different casing/separators of an exact id resolve via the normalized path.
    r = kb.resolve("ACME_LARGE")
    assert r is not None
    assert r.model.id == "acme-large"
    assert r.match_confidence == "alias"


def test_resolve_fuzzy_substring():
    kb = _synthetic_kb()
    # A relay-decorated id that is a superset of the real id -> fuzzy match.
    r = kb.resolve("relay-acme-large-turbo")
    assert r is not None
    assert r.model.id == "acme-large"
    assert r.match_confidence == "fuzzy"


def test_resolve_unknown_returns_none():
    kb = _synthetic_kb()
    assert kb.resolve("totally-unrelated-xyz") is None


def test_resolve_empty_returns_none():
    kb = _synthetic_kb()
    assert kb.resolve("") is None


def test_resolve_provider_hint_narrows():
    other = ProviderProfile(
        provider="globex", models=[ModelProfile(id="acme-large", aliases=[])]
    )
    base = _synthetic_kb()
    base.providers["globex"] = other
    r = base.resolve("acme-large", provider_hint="globex")
    assert r is not None
    assert r.provider.provider == "globex"


# --------------------------------------------------------------------------- #
# resolve — against the real packaged KB
# --------------------------------------------------------------------------- #
def test_resolve_real_known_model(knowledge_base):
    r = knowledge_base.resolve("gpt-4o")
    assert r is not None
    assert r.model.id == "gpt-4o"
    assert r.provider.provider == "openai"
    assert r.match_confidence == "exact"
    # Native specs are populated for a known model.
    assert r.model.context_window_tokens > 0


def _tier_kb() -> KnowledgeBase:
    models = [
        ModelProfile(id="acme-4o"),
        ModelProfile(id="acme-4o-mini"),
        ModelProfile(id="acme-4.1"),
        ModelProfile(id="acme-3-pro-20250101", aliases=["acme-3-pro-latest"]),
        ModelProfile(id="o3"),
    ]
    return KnowledgeBase(providers={"acme": ProviderProfile(provider="acme", models=models)})


def test_resolve_fuzzy_contained_name_prefers_longest():
    kb = _tier_kb()
    # A suffixed/snapshot claim keeps the longest KB name it contains.
    r = kb.resolve("acme-4o-mini-2099-01-01-custom")
    assert r is not None and r.model.id == "acme-4o-mini" and r.match_confidence == "fuzzy"
    r = kb.resolve("vendor/acme-4o-2099-01-01")
    assert r is not None and r.model.id == "acme-4o" and r.match_confidence == "fuzzy"


def test_resolve_fuzzy_short_claim_does_not_pick_a_longer_tier():
    kb = _tier_kb()
    # "acme-4" is contained in acme-4o, acme-4o-mini and acme-4.1: ambiguous,
    # so no profile rather than a guessed (often cheaper) tier.
    assert kb.resolve("acme-4") is None
    assert kb.resolve("acme") is None
    # A shorter claim that only one model extends still resolves (fuzzy).
    r = kb.resolve("acme-3-pro")
    assert r is not None and r.model.id == "acme-3-pro-20250101" and r.match_confidence == "fuzzy"


def test_resolve_fuzzy_needs_a_token_boundary():
    kb = _tier_kb()
    # "o3" occurs inside "pro3" but not where a token of the claim starts.
    assert kb.resolve("acme-pro3") is None
    r = kb.resolve("o3-2099-01-01")
    assert r is not None and r.model.id == "o3"
    # A longer name may sit inside a glued prefix (chatgpt-4o-latest style).
    r = kb.resolve("chatacme-4o-latest")
    assert r is not None and r.model.id == "acme-4o"


def test_resolve_fuzzy_rejects_an_extra_tier_word():
    kb = _tier_kb()
    # The claim names another tier/variant of a KB model: not that model.
    for claim in ["acme-4.1-mini", "acme-4o-lite", "acme-4o-image", "acme-4o-8b", "acme-4.1-1.5b"]:
        assert kb.resolve(claim) is None, claim
    # Other suffixes (snapshot, effort, preview) are still decoration.
    for claim in ["acme-4o-high", "acme-4o-preview-0101"]:
        r = kb.resolve(claim)
        assert r is not None and r.model.id == "acme-4o", claim


def test_resolve_fuzzy_truncated_claim_must_be_a_prefix():
    kb = _tier_kb()
    # "pro" is inside acme-3-pro-20250101 but is not a truncation of it.
    assert kb.resolve("pro") is None


def test_resolve_fuzzy_tie_between_models_is_ambiguous():
    models = [ModelProfile(id="acme-x1"), ModelProfile(id="acme-y1")]
    kb = KnowledgeBase(providers={"acme": ProviderProfile(provider="acme", models=models)})
    # Both names are contained, equally long: refuse to guess.
    assert kb.resolve("acme-x1-acme-y1") is None


def test_resolve_real_short_claims_are_not_assigned_a_tier(knowledge_base):
    for claim in [
        "gpt-4", "gpt", "claude", "gemini", "gemini-2.5", "deepseek", "qwen", "qwen3", "glm-4", "kimi",
        # another tier/variant than the KB model the claim contains
        "gpt-5-mini", "gemini-2.0-flash-lite", "gemini-3-pro-image-preview",
    ]:
        assert knowledge_base.resolve(claim) is None, claim


def test_resolve_real_decorated_ids_still_match(knowledge_base):
    cases = {
        "gpt-4o-2024-11-20-custom": "gpt-4o",
        "openai/gpt-4o": "gpt-4o",
        "models/gemini-2.5-pro": "gemini-2.5-pro",
        "gemini-2.5-flash-preview-05-20": "gemini-2.5-flash",
        "gemini-2.0-flash-001": "gemini-2.0-flash",
        "deepseek-chat-v3": "deepseek-chat",
        "chatgpt-4o-latest": "gpt-4o",
    }
    for claim, expected in cases.items():
        r = knowledge_base.resolve(claim)
        assert r is not None and r.model.id == expected and r.match_confidence == "fuzzy", claim


# --------------------------------------------------------------------------- #
# ResolvedProfile.all_fingerprints
# --------------------------------------------------------------------------- #
def test_all_fingerprints_merges_provider_and_model():
    provider = ProviderProfile(
        provider="acme",
        fingerprints=[FingerprintProbe(id="p1", signal="s", prompt="q")],
        models=[
            ModelProfile(
                id="acme-large",
                fingerprints=[FingerprintProbe(id="m1", signal="s", prompt="q")],
            )
        ],
    )
    resolved = ResolvedProfile(provider=provider, model=provider.models[0])
    ids = [fp.id for fp in resolved.all_fingerprints()]
    assert ids == ["p1", "m1"]


def test_no_fingerprint_contradicts_the_models_own_cutoff(knowledge_base):
    # A probe applied to a model must not reject that model's own documented
    # knowledge cutoff (a YYYY-MM or, for vaguer cutoffs, a year), nor demand
    # a different YYYY-MM.
    import re

    for provider, model in knowledge_base.all_models():
        own = re.findall(r"\d{4}-\d{2}|\d{4}", model.knowledge_cutoff or "")
        if not own:
            continue
        for fp in ResolvedProfile(provider=provider, model=model).all_fingerprints():
            where = f"{provider.provider}/{model.id}: {fp.id}"
            for s in fp.expect_not_contains:
                assert not any(o.startswith(s) or s.startswith(o) for o in own), where
            for s in fp.expect_contains:
                if re.fullmatch(r"\d{4}-\d{2}", s):
                    assert s in own, where


def test_gemini_tier_probes_are_scoped_to_their_models(knowledge_base):
    def probes(model_id: str) -> set[str]:
        r = knowledge_base.resolve(model_id)
        assert r is not None and r.match_confidence == "exact"
        return {fp.id for fp in r.all_fingerprints()}

    # gemini-2.0-flash is not a reasoning model. The knowledge cutoff is no
    # fingerprint any more: the identity detector derives it from the profile.
    assert {"factual-recall-pro-size", "reasoning-trap-bat-ball"}.isdisjoint(probes("gemini-2.0-flash"))
    for flash in ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]:
        # Pro-tier recall, and a reasoning trap where thinking can be off.
        assert {"factual-recall-pro-size", "reasoning-trap-bat-ball"}.isdisjoint(probes(flash)), flash
    for pro in ["gemini-2.5-pro", "gemini-3-pro-preview", "gemini-3.1-pro-preview"]:
        assert {"factual-recall-pro-size", "reasoning-trap-bat-ball"} <= probes(pro), pro
    for model_id in ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-3.5-flash"]:
        assert "knowledge-cutoff" not in probes(model_id), model_id


_DATE = re.compile(
    # A year, also inside a regex such as 202[45], or an English month name.
    r"\b(?:19|20)(?:\d{2}\b|\d?\[)|\b(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\b",
    re.IGNORECASE,
)


def test_no_packaged_fingerprint_pins_a_date_without_a_reason(knowledge_base):
    # #362: a dated probe goes stale with the next model or a corrected cutoff;
    # the cutoff is checked from knowledge_cutoff with months computed at run
    # time. A probe whose date IS the measurement says why in date_bound.
    pinned = []
    for provider in knowledge_base.providers.values():
        owned = [(provider.provider, fp) for fp in provider.fingerprints]
        owned += [(m.id, fp) for m in provider.models for fp in m.fingerprints]
        for owner, fp in owned:
            texts = [fp.prompt, fp.expect_regex or "", *fp.expect_contains,
                     *fp.expect_contains_any, *fp.expect_not_contains]
            if not fp.date_bound and any(_DATE.search(t) for t in texts):
                pinned.append(f"{provider.provider}/{owner}/{fp.id}")
    assert not pinned, f"date-pinned fingerprints without date_bound: {pinned}"


def test_date_guard_catches_a_year_and_a_month():
    assert _DATE.search("events in December 2025") and _DATE.search("202[45]-01")
    assert _DATE.search("expect 2024-07") and not _DATE.search("count to 4000")


def test_moonshot_cutoff_probe_skips_legacy_v1_models(knowledge_base):
    legacy = knowledge_base.resolve("moonshot-v1-8k")
    assert legacy is not None
    assert "knowledge-cutoff" not in {fp.id for fp in legacy.all_fingerprints()}
    k2 = knowledge_base.resolve("kimi-k2.6")
    assert k2 is not None
    assert "knowledge-cutoff" in {fp.id for fp in k2.all_fingerprints()}


def test_openai_cutoff_probe_runs_only_on_models_trained_after_the_2024_election(knowledge_base):
    # The probe asks for the November 2024 election and the January 2025
    # inauguration; a genuine model with an earlier cutoff cannot answer it.
    for model_id in ["gpt-5.2", "gpt-5.5", "gpt-5.6-sol", "gpt-6-astra"]:
        r = knowledge_base.resolve(model_id)
        assert r is not None
        assert "knowledge-cutoff" in {fp.id for fp in r.all_fingerprints()}, model_id
    for model_id in ["gpt-5.1", "gpt-5", "gpt-4.1", "o3", "gpt-4o", "o1", "gpt-oss-120b"]:
        r = knowledge_base.resolve(model_id)
        assert r is not None
        assert "knowledge-cutoff" not in {fp.id for fp in r.all_fingerprints()}, model_id


def test_performance_reference_ranges():
    import pytest
    from pydantic import ValidationError

    from ekte.knowledge.schema import ModelProfile, PerformanceReference

    ref = PerformanceReference(decode_tps=[40, 120], ttft_ms=[300, 1500], source="x")
    assert ref.decode_tps == (40.0, 120.0)
    assert ModelProfile(id="m", performance={"decode_tps": [10, 20]}).performance is not None
    assert ModelProfile(id="m").performance is None  # optional: old entries stay valid
    for bad in ([120, 40], [0, 10]):
        with pytest.raises(ValidationError):
            PerformanceReference(decode_tps=bad)


def test_bundled_performance_references_load():
    from ekte.knowledge import load_knowledge_base

    kb = load_knowledge_base(None, include_user=False)
    refs = [m.performance for _, m in kb.all_models() if m.performance]
    assert refs and all(r.decode_tps and r.source for r in refs)


# --------------------------------------------------------------------------- #
# model-specific fingerprints (issue #251)
# --------------------------------------------------------------------------- #
# Chat profiles per provider that have NO model-specific fingerprint: no pure-
# code probe of their own within the identity output cap, so the identity check
# cannot tell them from a sibling of the same vendor. Lower a number when you
# add a verified fingerprint (docs/dev/knowledge-base.md); it must never rise.
# Gemini rose once, from 12 to 17 (#362): its date-pinned knowledge-cutoff
# fingerprints were removed, and with the same 2025-01 on every Gemini model
# they never told a sibling apart; the cutoff and recency probes derived from
# knowledge_cutoff replace them.
_WITHOUT_MODEL_SPECIFIC = {
    "ai2": 6, "anthropic": 23, "arcee": 3, "cohere": 8, "deepcogito": 1, "deepseek": 5,
    "gemini": 17, "glm": 19, "ibm": 3, "liquid": 4, "meta": 8, "microsoft": 8, "mistral": 11,
    "moonshot": 12, "nous": 4, "nvidia": 3, "openai": 29, "qwen": 20, "thinkingmachines": 1, "xai": 7,
}


def _is_chat(model: ModelProfile) -> bool:
    return (
        "text" in model.modalities
        and model.embedding_dimensions == 0
        and "rerank" not in f"{model.id} {model.family or ''}".lower()
    )


def test_chat_profiles_without_a_model_specific_fingerprint_do_not_grow():
    from ekte.detectors.model_identity import ModelIdentityDetector

    kb = load_knowledge_base(None, include_user=False)
    cap = ModelIdentityDetector.MAX_FINGERPRINT_OUTPUT
    without: dict[str, int] = {}
    for provider, model in kb.all_models():
        if not _is_chat(model):
            continue
        resolved = ResolvedProfile(provider=provider, model=model)
        if not resolved.model_specific_fingerprints(cap):
            without[provider.provider] = without.get(provider.provider, 0) + 1
    report = {p: without.get(p, 0) for p in sorted({*without, *_WITHOUT_MODEL_SPECIFIC})}
    print("chat profiles without a model-specific fingerprint:", report)
    risen = {p: n for p, n in report.items() if n > _WITHOUT_MODEL_SPECIFIC.get(p, 0)}
    assert risen == {}, f"more chat profiles without a model-specific fingerprint: {risen}"


def test_separates_from_names_siblings_of_the_same_provider():
    kb = load_knowledge_base(None, include_user=False)
    for provider in kb.providers.values():
        ids = {m.id for m in provider.models}
        for fp in provider.fingerprints:
            assert not fp.separates_from, f"{provider.provider}/{fp.id}: separates_from is model-level only"
        for model in provider.models:
            for fp in model.fingerprints:
                unknown = set(fp.separates_from) - ids
                assert not unknown, f"{provider.provider}/{model.id}/{fp.id}: {unknown}"
                assert model.id not in fp.separates_from


def test_readme_kb_counts_are_current():
    # every README states how many models and providers ship (#385)
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "update_kb_counts", Path(__file__).resolve().parent.parent / "scripts" / "update_kb_counts.py"
    )
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    has = script.counts()
    stale = []
    for path in script.READMES:
        says = script.stated(path.read_text("utf-8"), path)
        if says != has:
            stale.append(script.stale_message(path, says, has))
    assert not stale, "\n".join(stale)
