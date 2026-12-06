# Privacy and local data

> **🇬🇧 English** · [🇨🇳 中文](../i18n/zh-CN/guide/privacy.md) · [🇫🇷 Français](../i18n/fr/guide/privacy.md) · [🇪🇸 Español](../i18n/es/guide/privacy.md) · [🇵🇹 Português](../i18n/pt/guide/privacy.md) · [🇮🇹 Italiano](../i18n/it/guide/privacy.md) · [🇩🇪 Deutsch](../i18n/de/guide/privacy.md) · [🇳🇴 Norsk](../i18n/nb/guide/privacy.md)

- **Local only.** `ekte serve` listens on loopback only (`127.0.0.1`, `::1`,
  `localhost`), answers only to those host names and refuses cross-site
  requests; it has no login because nothing outside your machine can reach it.
  ekte contacts only the endpoints you configure (target, baseline, judge,
  webhooks); it downloads nothing at runtime, not even tokenizer files.
- **Keys.** Reports and history keep only a fingerprint of an API key. The
  monitors' keys are not stored by default (they stay in the server's memory).
  If you opt in to storing them, they are encrypted in `watches.db` and the
  master key that decrypts them is never written to the data directory (you
  keep it, see [Monitoring](monitoring.md)). Either way a copy of the directory
  reveals no API key. The directory is owner-only all the same.
- **Redaction.** Everything ekte stores from a run (reports, history, evidence
  files) goes through one scrubber first. It removes your API keys, other
  secret-looking keys (`sk-…`, `AIza…`, `Bearer …`) and the sensitive headers,
  and it shortens home-directory paths that name a user (`/Users/<name>/`,
  `/home/<name>/`, `/var/home/<name>/`, `C:\Users\<name>\`, also JSON-escaped) to `~/`, so an
  upstream error with a traceback from a local server does not reveal your user
  name. This applies to error messages, raw error bodies and the evidence
  file's request and response bodies and errors alike.
- **Data directory.** `~/.ekte` (or `EKTE_DATA_DIR`), created `0700` with `0600`
  files: `history.db` (audit history), `watches.db` (monitors; their keys only
  if you chose to store them, encrypted) and `kb.db` (your knowledge-base entries). Delete the directory to
  remove everything. `ekte data-dir` prints where it is; `--data-dir PATH`
  picks another one for a single run, e.g. `ekte serve --data-dir .` keeps the
  databases in the current folder. They are plain SQLite files, so you can open
  them (read-only is safest while ekte runs) for your own analysis:
  `history_metrics` holds one row of measured values per run and
  `history_requests` every request record (stored there once, not inside each
  saved report). Don't
  commit `watches.db` if that folder is a repository.
- **Evidence files.** A run saved to history (web UI, monitors, `ekte watch`,
  `ekte embed`, `ekte rerank`) also keeps every raw request and response it
  exchanged, in `evidence/<run_id>.jsonl.zst` in the data directory, so each
  finding can be checked against exactly what was sent and received. Your API
  keys, `--header` values, `Authorization`, cookies and the other sensitive
  headers are removed before anything is written; prompts and answers are kept
  as they were, except that API keys and the user names in home-directory
  paths are removed (see Redaction above). Deleting a run deletes its file. Switch it off per run (the
  audit form's **Raw requests/responses** setting, or `"evidence": false` in
  `POST /api/v1/jobs`), per monitor, or for the whole server
  (`ekte serve --no-evidence`, `EKTE_NO_EVIDENCE=1`). `ekte check`, `compare`,
  `image` and `audio` keep none unless asked with `--evidence PATH` (see
  [Reports](reports.md)).

## Responsible use

ekte is a black-box auditing aid. It **cannot prove**:

- that a provider stores or trains on your prompts,
- that it always routes to one exact model (relays can route probabilistically),
- billing fraud beyond what independent token estimation can suggest.

Use reports for your own due diligence. **Do not publicly accuse a vendor** based
on a single run without reviewing sample size, cost settings and local law. Run
`ekte compare` against a trusted baseline before drawing strong conclusions.
