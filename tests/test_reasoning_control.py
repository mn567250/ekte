"""The knowledge base's ``reasoning_control`` block (#340): schema rules, the
snapshot hash it must not disturb, the research prompt and the importer."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

from ekte import cli
from ekte.knowledge import importer, load_knowledge_base, research
from ekte.knowledge.importer import import_yaml, scan
from ekte.knowledge.research import research_prompt
from ekte.knowledge.schema import (
    DEFAULT_EFFORT_PARAMS,
    KNOWN_EFFORTS,
    ModelProfile,
    ProviderProfile,
    ReasoningControl,
    ResolvedProfile,
)
from ekte.knowledge.snapshot import content_hash, resolved_from_snapshot, snapshot

VALID = {
    "efforts": ["low", "medium", "high"],
    "default": "medium",
    "visible": "summary",
    "params": {"anthropic": "output_config.effort"},
    "extra": {"thinking": {"type": "enabled"}},
    "source": "https://docs.example.test/reasoning",
    "verified": "2026-11",
}


def _rc(**overrides):
    return ReasoningControl(**{**VALID, **overrides})


def _model(rc, reasoning=True):
    return ModelProfile(id="example-reasoner", reasoning=reasoning, reasoning_control=rc)


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("EKTE_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("EKTE_NO_USER_KB", raising=False)
    monkeypatch.delenv("EKTE_KB_DIR", raising=False)
    return tmp_path


# ----- schema rules --------------------------------------------------------- #
def test_valid_block():
    m = _model(VALID)
    rc = m.reasoning_control
    assert rc is not None and rc.efforts == ["low", "medium", "high"] and rc.visible == "summary"
    assert rc.effort_param("anthropic") == "output_config.effort"
    assert rc.effort_param("openai") == DEFAULT_EFFORT_PARAMS["openai"] == "reasoning_effort"
    assert rc.effort_param("responses") == "reasoning.effort"
    # Only efforts and visible are required.
    minimal = ReasoningControl(efforts=["high"], visible="none")
    assert minimal.default is None and minimal.params == {} and minimal.extra == {} and minimal.source == ""


def test_anthropic_default_path():
    assert DEFAULT_EFFORT_PARAMS["anthropic"] == "output_config.effort"


def _error_locs(exc: ValidationError) -> list[tuple]:
    return [tuple(e["loc"]) for e in exc.errors()]


@pytest.mark.parametrize(("overrides", "loc"), [
    ({"default": "max"}, ("default",)),
    ({"efforts": ["low", "high", "low"]}, ("efforts",)),
    ({"efforts": []}, ("efforts",)),
    ({"efforts": ["Low"]}, ("efforts",)),
    ({"visible": "full"}, ("visible",)),
    ({"params": {"gemini": "effort"}}, ("params", "gemini", "[key]")),
    ({"params": {"openai": "reasoning effort"}}, ("params",)),
    ({"params": {"openai": "reasoning..effort"}}, ("params",)),
    ({"extra": {"output_config": {"effort": "high"}}}, ("extra",)),
    ({"extra": {"reasoning_effort": "high"}}, ("extra",)),
    ({"params": {"openai": "effort_level"}, "extra": {"effort_level": "x"}}, ("extra",)),
    ({"verified": "2026-13"}, ("verified",)),
    ({"verified": "2026-11-01"}, ("verified",)),
    ({"source": "docs.example.test"}, ("source",)),
    ({"unknown": 1}, ("unknown",)),
])
def test_rules(overrides, loc):
    with pytest.raises(ValidationError) as exc:
        _rc(**overrides)
    assert loc in _error_locs(exc.value)


def test_missing_visible_is_an_error():
    with pytest.raises(ValidationError):
        ReasoningControl(efforts=["low"])


def test_extra_may_carry_other_reasoning_fields():
    rc = _rc(extra={"reasoning": {"summary": "auto"}, "thinking": {"type": "enabled"}})
    assert rc.extra["reasoning"] == {"summary": "auto"}


def test_block_needs_a_reasoning_model():
    with pytest.raises(ValidationError) as exc:
        _model(VALID, reasoning=False)
    assert ("reasoning_control",) in _error_locs(exc.value)


def test_unknown_effort_names_are_allowed_by_the_schema():
    assert _rc(efforts=["low", "turbo"], default="turbo").efforts == ["low", "turbo"]


# ----- packaged data -------------------------------------------------------- #
# Where a reasoning profile's notes say why it has no block (#347).
NO_BLOCK_REASON = "No reasoning_control block: "
# Hosts that are never a vendor's documentation: relay listings, aggregators, blogs.
NOT_VENDOR_DOCS = ("openrouter.ai", "litellm", "github.com/BerriAI", "llm-stats.com", "medium.com",
                   "substack.com", "vercel.com", "wikipedia.org", "simonwillison.net")


# Effort names outside KNOWN_EFFORTS that a vendor documents (each one makes
# the importer warn): DeepSeek's thinking-mode guide accepts "ultra" (mapped to max).
JUSTIFIED_EFFORTS = {"deepseek": {"ultra"}}


def _packaged_reasoning_models():
    kb = load_knowledge_base(include_user=False)
    return [(p, m) for p in kb.providers.values() for m in p.models if m.reasoning]


def test_every_packaged_reasoning_profile_has_a_block_or_says_why_not():
    """#347: a future reasoning profile without either fails here."""
    missing = [f"{p.provider}/{m.id}" for p, m in _packaged_reasoning_models()
               if m.reasoning_control is None and NO_BLOCK_REASON not in m.notes]
    assert missing == []


def test_a_packaged_block_and_a_no_block_reason_never_meet():
    both = [m.id for _, m in _packaged_reasoning_models()
            if m.reasoning_control is not None and NO_BLOCK_REASON in m.notes]
    assert both == []


def test_packaged_blocks_cite_a_vendor_source_and_a_date():
    blocks = [(p, m) for p, m in _packaged_reasoning_models() if m.reasoning_control is not None]
    assert blocks
    for p, m in blocks:
        rc = m.reasoning_control
        assert rc.verified, m.id
        assert rc.source.startswith("https://"), m.id
        # the URL the research recorded for the provider, never a relay listing
        assert rc.source in p.sources, m.id
        assert not any(host in rc.source for host in NOT_VENDOR_DOCS), m.id
        # no importer warning for an unknown effort name, except the justified ones
        assert set(rc.efforts) <= set(KNOWN_EFFORTS) | JUSTIFIED_EFFORTS.get(p.provider, set()), m.id


# ----- snapshot ------------------------------------------------------------- #
# content_hash of the packaged gpt-4o-mini profile as main's code (before the
# block existed) computes it. If an edit to openai.yaml changes it, re-pin from
# main with the current openai.yaml minus its reasoning_control blocks: the
# point is that adding the field to the schema left the hash alone. Re-pinned
# for #347 (the provider's last_verified, sources and a red flag changed).
GPT_4O_MINI_HASH = "sha256:8894793b6e4f4a23ff49191f5657641c1dc79dfeba8a10a02de01f3552963486"


def test_snapshot_without_the_block_keeps_its_hash():
    r = load_knowledge_base(include_user=False).resolve("gpt-4o-mini")
    assert r is not None and r.model.reasoning_control is None
    snap = snapshot(r)
    assert "reasoning_control" not in snap["model"]
    assert content_hash(snap) == GPT_4O_MINI_HASH


def _without_unset_date_bound(snap: dict) -> dict:
    # date_bound (#362) is left out of the snapshot while unset, like the
    # fields under test here.
    for part in snap.values():
        for fp in part.get("fingerprints") or []:
            if fp.get("date_bound") is None:
                fp.pop("date_bound", None)
    return snap


def test_every_packaged_snapshot_without_the_block_matches_the_dump_without_the_field():
    kb = load_knowledge_base(include_user=False)
    for p in kb.providers.values():
        for m in p.models:
            r = kb.resolve(m.id, p.provider)
            if r is None or r.model.id != m.id or m.reasoning_control is not None:
                continue
            legacy = {
                "provider": r.provider.model_dump(mode="json", exclude={"models"}),
                "model": r.model.model_dump(mode="json", exclude={"reasoning_control"}),
            }
            assert json.dumps(snapshot(r), sort_keys=True) == json.dumps(_without_unset_date_bound(legacy), sort_keys=True)


def test_snapshot_with_the_block_round_trips():
    base = load_knowledge_base(include_user=False).resolve("o3")
    assert base is not None and base.model.reasoning
    model = base.model.model_copy(update={"reasoning_control": ReasoningControl(**VALID)})
    resolved = base.model_copy(update={"model": model})
    snap = snapshot(resolved)
    assert snap["model"]["reasoning_control"]["efforts"] == VALID["efforts"]
    back = resolved_from_snapshot(json.loads(json.dumps(snap)))
    assert back.model.reasoning_control == model.reasoning_control
    assert content_hash(snapshot(back)) == content_hash(snap)
    assert content_hash(snap) != content_hash(snapshot(base))


def test_validates_defaults_to_true_and_keeps_the_hash():
    # #368: the new field is left out of the snapshot at its default, so every
    # profile that does not set it keeps its profile hash
    kb = load_knowledge_base(include_user=False)
    for p in kb.providers.values():
        for m in p.models:
            rc = m.reasoning_control
            if rc is None:
                continue
            assert rc.validates is True
            r = kb.resolve(m.id, p.provider)
            if r is None or r.model.id != m.id:
                continue
            # none_disables (#398) is left out too while unset.
            rc_new = {"validates"} | ({"none_disables"} if rc.none_disables is None else set())
            legacy = {
                "provider": r.provider.model_dump(mode="json", exclude={"models"}),
                "model": r.model.model_dump(mode="json",
                                            exclude={"reasoning_control": rc_new}),
            }
            assert json.dumps(snapshot(r), sort_keys=True) == json.dumps(_without_unset_date_bound(legacy), sort_keys=True)


def test_validates_false_is_part_of_the_snapshot():
    base = load_knowledge_base(include_user=False).resolve("o3")
    assert base is not None
    snaps = []
    for validates in (True, False):
        rc = ReasoningControl(**VALID, validates=validates)
        model = base.model.model_copy(update={"reasoning_control": rc})
        snaps.append(snapshot(base.model_copy(update={"model": model})))
    assert "validates" not in snaps[0]["model"]["reasoning_control"]
    assert snaps[1]["model"]["reasoning_control"]["validates"] is False
    assert content_hash(snaps[0]) != content_hash(snaps[1])
    back = resolved_from_snapshot(json.loads(json.dumps(snaps[1])))
    assert back.model.reasoning_control is not None
    assert back.model.reasoning_control.validates is False


@pytest.mark.parametrize(
    ("provider", "fmt", "compatible", "native"),
    [
        ("anthropic", "anthropic_tool_use", True, {"anthropic"}),
        ("openai", "openai_function", True, {"openai", "responses"}),
        ("deepseek", "openai_function", True, {"openai"}),
        ("gemini", "gemini_function", True, set()),
        ("acme", "openai_function", False, set()),
    ],
)
def test_native_protocols_derive_from_tool_format(provider, fmt, compatible, native):
    model = ModelProfile(id="m", reasoning=True)
    prof = ProviderProfile(provider=provider, default_tool_format=fmt,
                           openai_compatible=compatible, models=[model])
    assert ResolvedProfile(provider=prof, model=model).native_protocols() == native


def test_native_protocols_of_packaged_reasoning_vendors():
    kb = load_knowledge_base(include_user=False)
    for model_id, native in (("claude-opus-4-5", {"anthropic"}), ("o3", {"openai", "responses"})):
        r = kb.resolve(model_id)
        assert r is not None and r.native_protocols() == native, model_id


# ----- research prompt ------------------------------------------------------ #
def test_research_prompt_lists_the_block():
    text = research_prompt("acme-think-1", "acmeai", load_knowledge_base(include_user=False))
    assert "- reasoning_control (ReasoningControl | None, default None): reasoning models only" in text
    section = text[text.index("Reasoning control fields"):text.index("Fingerprint fields")]
    for name in ReasoningControl.model_fields:
        assert f"  - {name} (" in section
        assert research._RC_HELP[name] in section
    assert "output_config.effort" in section and "xhigh" in section
    # The fingerprint's own `verified` keeps its (empty) help.
    fp = text[text.index("Fingerprint fields"):]
    assert "YYYY-MM the entry was checked" not in fp


# ----- importer ------------------------------------------------------------- #
def _yaml(block: str, reasoning: str = "true") -> str:
    return f"""
provider: acmeai
display_name: Acme AI
base_url_hints: [https://api.acme.test/v1]
models:
- id: acme-think-1
  identity_keywords: [acme]
  reasoning: {reasoning}
  reasoning_control:
{block}
"""


GOOD_BLOCK = """    efforts: [low, medium, high]
    default: medium
    visible: summary
    params: {openai: reasoning_effort}
    extra: {thinking: {type: enabled}}
    source: https://docs.acme.test/reasoning
    verified: 2026-11"""


def test_import_stores_a_valid_block(data_dir):
    result, ids = import_yaml(_yaml(GOOD_BLOCK), origin="import:acme.yaml")
    assert result.ok, result.errors
    assert not result.warnings
    r = load_knowledge_base().resolve("acme-think-1")
    assert r is not None and r.model.reasoning_control is not None
    assert r.model.reasoning_control.default == "medium"
    assert r.model.reasoning_control.extra == {"thinking": {"type": "enabled"}}


@pytest.mark.parametrize(("block", "reasoning", "path"), [
    (GOOD_BLOCK.replace("default: medium", "default: max"), "true", "models[0].reasoning_control.default"),
    (GOOD_BLOCK.replace("visible: summary", "visible: full"), "true", "models[0].reasoning_control.visible"),
    (GOOD_BLOCK.replace("[low, medium, high]", "[low, low, medium]"), "true",
     "models[0].reasoning_control.efforts"),
    (GOOD_BLOCK.replace("verified: 2026-11", "verified: nov 2026"), "true",
     "models[0].reasoning_control.verified"),
    (GOOD_BLOCK, "false", "models[0].reasoning_control"),
])
def test_import_rejects_an_invalid_block_with_its_path(data_dir, block, reasoning, path):
    result = scan(_yaml(block, reasoning))
    assert not result.ok
    assert path in [e["path"] for e in result.errors], result.errors


def test_unknown_effort_name_is_a_warning(data_dir):
    block = GOOD_BLOCK.replace("[low, medium, high]", "[low, medium, turbo]")
    result = scan(_yaml(block))
    assert result.ok, result.errors
    paths = [w["path"] for w in result.warnings]
    assert "models[0].reasoning_control.efforts[2]" in paths


def test_cli_kb_import(data_dir, tmp_path):
    runner = CliRunner()
    good = tmp_path / "good.yaml"
    good.write_text(_yaml(GOOD_BLOCK.replace("[low, medium, high]", "[low, medium, turbo]")), encoding="utf-8")
    out = json.loads(runner.invoke(cli.app, ["kb-import", str(good), "--json"]).stdout)
    assert out["ok"] and out["entry_ids"]
    assert any(w["path"] == "models[0].reasoning_control.efforts[2]" for w in out["warnings"])
    rc = load_knowledge_base().resolve("acme-think-1").model.reasoning_control
    assert rc is not None and rc.efforts == ["low", "medium", "turbo"]

    bad = tmp_path / "bad.yaml"
    bad.write_text(_yaml(GOOD_BLOCK.replace("default: medium", "default: max")), encoding="utf-8")
    res = runner.invoke(cli.app, ["kb-import", str(bad), "--json"])
    assert res.exit_code == 1
    assert any(e["path"] == "models[0].reasoning_control.default" for e in json.loads(res.stdout)["errors"])


# ----- one definition ------------------------------------------------------- #
def test_constants_are_defined_once():
    assert importer.KNOWN_EFFORTS is KNOWN_EFFORTS
    assert research.KNOWN_EFFORTS is KNOWN_EFFORTS
    assert research.DEFAULT_EFFORT_PARAMS is DEFAULT_EFFORT_PARAMS
    assert KNOWN_EFFORTS == ("none", "minimal", "low", "medium", "high", "xhigh", "max")


def test_efforts_must_keep_the_vocabulary_order():
    """#371: the checks take ``efforts`` as lowest to highest; vendor names sit
    anywhere, the vocabulary names keep their order."""

    from ekte.knowledge.schema import ReasoningControl

    assert ReasoningControl(efforts=["low", "turbo", "high"], visible="none").efforts == [
        "low", "turbo", "high"]
    with pytest.raises(ValidationError, match="lowest to highest"):
        ReasoningControl(efforts=["high", "low"], visible="none")


def test_gemini_2_5_pro_cannot_turn_thinking_off():
    """#371: 2.5 Pro refuses a thinking budget of 0 (minimum 128), which the
    compatibility layer sends for reasoning_effort none; the Flash tiers take it."""
    kb = load_knowledge_base(include_user=False)
    efforts = {m: kb.resolve(m, "google").model.reasoning_control.efforts
               for m in ("gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite")}
    assert "none" not in efforts["gemini-2.5-pro"]
    assert efforts["gemini-2.5-pro"] == ["minimal", "low", "medium", "high"]
    assert efforts["gemini-2.5-flash"][0] == efforts["gemini-2.5-flash-lite"][0] == "none"


# none_disables (#398) ---------------------------------------------------- #

def test_none_disables_defaults_to_not_asserted_and_stays_out_of_the_snapshot():
    base = load_knowledge_base(include_user=False).resolve("o3")
    assert base is not None
    snaps = []
    for value in (None, True, False):
        rc = ReasoningControl(**{**VALID, "efforts": ["none", "low", "high"], "default": "low"},
                              none_disables=value)
        model = base.model.model_copy(update={"reasoning_control": rc})
        snaps.append(snapshot(base.model_copy(update={"model": model})))
    assert _rc().none_disables is None
    assert "none_disables" not in snaps[0]["model"]["reasoning_control"]
    assert snaps[1]["model"]["reasoning_control"]["none_disables"] is True
    assert snaps[2]["model"]["reasoning_control"]["none_disables"] is False
    assert len({content_hash(s) for s in snaps}) == 3
    back = resolved_from_snapshot(json.loads(json.dumps(snaps[1])))
    assert back.model.reasoning_control is not None
    assert back.model.reasoning_control.none_disables is True


def test_none_disables_needs_none_in_efforts():
    with pytest.raises(ValidationError, match="none_disables"):
        _rc(none_disables=True)
    with pytest.raises(ValidationError, match="none_disables"):
        _rc(none_disables=False)
    assert _rc(efforts=["none", "medium"], none_disables=True).none_disables is True


def test_packaged_none_disables():
    # Asserted only from the vendor's own documentation: Inkling says none does
    # not hard-disable reasoning; GLM-5.2 and Gemini 2.5 Flash/Flash-Lite say it
    # switches thinking off.
    kb = load_knowledge_base(include_user=False)
    expected = {
        ("thinkingmachines", "thinkingmachines/Inkling-2-Mini"): False,
        ("glm", "glm-5.2"): True,
        ("gemini", "gemini-2.5-flash"): True,
        ("gemini", "gemini-2.5-flash-lite"): True,
    }
    seen = {}
    for p in kb.providers.values():
        for m in p.models:
            rc = m.reasoning_control
            if rc is not None and rc.none_disables is not None:
                seen[(p.provider, m.id)] = rc.none_disables
    assert seen == expected
