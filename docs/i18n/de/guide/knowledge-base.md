# Wissensbasis

> [🇬🇧 English](../../../guide/knowledge-base.md) · [🇨🇳 中文](../../zh-CN/guide/knowledge-base.md) · [🇫🇷 Français](../../fr/guide/knowledge-base.md) · [🇪🇸 Español](../../es/guide/knowledge-base.md) · [🇵🇹 Português](../../pt/guide/knowledge-base.md) · [🇮🇹 Italiano](../../it/guide/knowledge-base.md) · **🇩🇪 Deutsch** · [🇳🇴 Norsk](../../nb/guide/knowledge-base.md)

ekte beurteilt ein Relay anhand des **Profils** des angegebenen Modells: natives
Kontextfenster, maximale Ausgabe, Wissensstichtag, Tokenizer, Fähigkeitsflags,
Identitätsschlüsselwörter und Verhaltens-Fingerabdrücke. Die mitgelieferten
Profile decken OpenAI, Anthropic, Google Gemini, DeepSeek, Qwen, GLM und Moonshot
ab (`ekte kb` listet sie). Es gibt drei Ebenen; spätere haben Vorrang:

1. **Mitgelieferte** Profile, eine YAML-Datei pro Anbieter in
   [`ekte/knowledge/data/`](../../../../ekte/knowledge/data).
2. **Ein Verzeichnis eigener YAML-Dateien**: `--kb-dir ./my-profiles`
   (wiederholbar) oder `EKTE_KB_DIR`.
3. **Ihre Einträge** (`kb.db` im Datenverzeichnis), hinzugefügt ohne YAML-Dateien
   oder editierbare Installation:
   - auf der Seite **Wissen** der Weboberfläche (`/kb`), mit je einem Tab für
     **Modelle**, **Anbieter** und **Relays**. Jeder Tab listet den vollständigen
     Bestand — mitgeliefert, `EKTE_KB_DIR` und eigene (markiert mit **Eigener**) —
     mit Filter, einem Ein-/Aus-Schalter pro Element und einem Formular
     **… hinzufügen**: **Modell hinzufügen** → **Recherche-Prompt kopieren** und in
     den KI-Assistenten Ihrer Wahl einfügen, das YAML seiner Antwort hochladen oder
     einfügen, dann **Prüfen und speichern**; **Anbieter hinzufügen** nimmt
     Anbieter-YAML auf dieselbe Weise; **Relay hinzufügen** nimmt Namen und
     Basis-URL. **Welches Profil verwendet eine Modell-ID?** zeigt, wie eine ID
     aufgelöst wird; Ihre Einträge lassen sich als YAML exportieren;
   - auf der Seite **Prüfung** der Weboberfläche: **In der
     Wissensbasis speichern** behält Namen und Basis-URL eines Relays (ein
     Anbieter-Eintrag ohne Modelle), aufgeführt unter **Wissen → Relays**;
   - auf der Kommandozeile: `ekte kb-prompt <model>`, `ekte kb-import <file>`
     (mit `--check` nur prüfen) und `ekte kb-export`.

Vor dem Speichern prüft ekte einen Eintrag: Schema und Grenzen, unsichere
reguläre Ausdrücke, jeden Prompt, den er senden würde, und Modell-IDs, die zu
einem anderen Profil aufgelöst würden. Ein eigenes Modell mit der ID eines
mitgelieferten ersetzt dieses (als *Überschattung* ausgewiesen), ändert aber nie
die Einstellungen eines mitgelieferten Anbieters; Fingerabdrücke werden anhand
ihrer ID zusammengeführt. Das Ausschalten eines mitgelieferten Modells, Anbieters
oder Relays auf der Seite **Wissen** wird ebenfalls in `kb.db` gespeichert: eine
ausgeschaltete Modell-ID wird nicht mehr aufgelöst, ein ausgeschalteter Anbieter
nimmt seine Modelle und Basis-URLs mit. `ekte check` und `ekte serve` nutzen genau
dieselben Profile; `--no-user-kb` (oder `EKTE_NO_USER_KB=1`) lässt Ihre Einträge
und Schalter weg.

Ein Modell mit leeren `identity_keywords` wird so nicht gespeichert: ekte
ergänzt seine eigenen Markenwörter aus den Namen von Anbieter und Modell (etwa
`glm` und `z.ai`) und zeigt eine Warnung,
sie zu prüfen, denn ohne sie könnte die Identitätsprüfung den eigenen Hersteller
des Modells für eine Konkurrenzmarke halten. Der Recherche-Prompt verlangt sie
ausdrücklich vom KI-Assistenten.

Ein Reasoning-Modell kann einen optionalen Block `reasoning_control` tragen: die
Effort-Stufen, die seine native API annimmt (`efforts`, von niedrig nach hoch),
die Stufe, die gilt, wenn eine Anfrage keine nennt (`default`), den
Reasoning-Text, den die native API zurückgibt (`visible`: `raw`, `summary` oder
`none`), die Dokumentation, gegen die er geprüft wurde (`source`, und `verified`
als `YYYY-MM`) und, nur wo der übliche Effort-Parameter des Protokolls nicht
passt, `params` und `extra`. `params` nennt einen Pfad je Protokoll; `extra` (etwa Anthropics `thinking`) wird nur auf dem nativen Protokoll des Anbieters gesendet, nie über eine Übersetzungsschicht auf einem anderen. Der Block ist nur mit `reasoning: true` erlaubt;
ein Effort-Name, den ekte nicht kennt, wird mit einer Warnung angenommen. Die
Reasoning-Prüfungen nutzen ihn als Referenz, also übernehmen Sie ihn aus der
offiziellen Dokumentation des Anbieters.
Die Reasoning-Prüfungen (`reasoning_support`, `reasoning_channel`,
`reasoning_effort`) laufen nur für ein Profil mit diesem Block: Ein
Reasoning-Modell ohne ihn erhält einen informativen Befund „keine Referenz“,
keine Probe und keine Bewertung.
Das optionale `validates` (Standard `true`) gibt an, ob die native API
einen Aufwandswert außerhalb von `efforts` mit 4xx ablehnt; setzen Sie es nur
auf `false`, wenn der Anbieter dokumentiert (oder beobachtet wurde), dass er
jeden Wert akzeptiert; `reasoning_support` meldet einen akzeptierten
ungültigen Wert dann nur informativ. Ein Profil ohne das Feld behält seinen
Profil-Hash.
Das optionale `none_disables` (Standard `null`: nicht angegeben) gibt an, ob
die Stufe `none` das Reasoning abschaltet; es setzt `none` in `efforts` voraus.
Setzen Sie es nur auf `true`, wenn der Anbieter das dokumentiert, und auf
`false`, wenn er dokumentiert, dass bei `none` weiter nachgedacht wird (wie
Thinking Machines für Inkling): `reasoning_effort` beurteilt das Reasoning bei
`none` nur bei `true`. Ein Profil ohne das Feld behält seinen Profil-Hash.
`reasoning_support` meldet seinen HIGH-Befund nur auf dem nativen Protokoll des
Anbieters, das ekte aus dem Profil ableitet statt es zu speichern: Ein Modell
mit dem Tool-Format `anthropic_tool_use` spricht Anthropic Messages; ein
Anbieter mit `openai_function` und `openai_compatible: true` spricht Chat
Completions, OpenAI zusätzlich die Responses API; jedes andere Tool-Format (etwa
`gemini_function`) ist keines der Protokolle von ekte.

Jeder Bericht hält fest, gegen welches Profil er geprüft hat (`knowledge`:
Anbieter, Modell, wie die ID zugeordnet wurde, ihre Quelle und ein vollständiger
Schnappschuss mit Inhalts-Hash), sodass ein Bericht auch nach Änderungen an der
Wissensbasis überprüfbar bleibt.
