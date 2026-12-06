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
- `tinker-docs.thinkingmachines.ai` is not reachable from the cloud session.
- The Inkling-2-Mini profile is NOT in the bundled KB (`ekte/knowledge/data/*.yaml`); the user imported it into a local kb.db.

## Status / lessons learned
(append one section per issue: what changed, files, gotchas for the next agent)
