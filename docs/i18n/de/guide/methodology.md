# ekte — Methodik

> [🇬🇧 English](../../../guide/methodology.md) · [🇨🇳 中文](../../zh-CN/guide/methodology.md) · [🇫🇷 Français](../../fr/guide/methodology.md) · [🇪🇸 Español](../../es/guide/methodology.md) · [🇵🇹 Português](../../pt/guide/methodology.md) · [🇮🇹 Italiano](../../it/guide/methodology.md) · **🇩🇪 Deutsch** · [🇳🇴 Norsk](../../nb/guide/methodology.md)

Dieses Dokument erklärt, wie **ekte** zu seinem Urteil kommt: welche
Black-Box-Tests jeder Detektor sendet, wie aus ihren Ergebnissen Punkte werden,
wie aus Punkten Dimensionsbewertungen und eine Gesamtbewertung werden und wie
das Risikourteil entschieden wird. Es beschreibt die aktuelle Implementierung;
jede Bewertungstabelle unten ist die veröffentlichte Skala des Detektors
(`SCALE` in `ekte/detectors/*.py`) mit demselben Wortlaut, den die
Weboberfläche unter **Bewertungsskala** zeigt.

> ekte liefert **Black-Box-Belege für Abweichungen und Risiken, keinen
> kryptografischen Betrugsnachweis.** Siehe [Grenzen & verantwortungsvoller Einsatz](#grenzen--verantwortungsvoller-einsatz).

---

## Grundhaltung

Ein Relay kann aus legitimen Gründen abweichen, Snapshots aktualisieren,
Kapazität bündeln oder einen Upstream puffern, der nicht streamen kann. ekte
behandelt deshalb jedes einzelne Signal als *Risikohinweis*, nie als Urteil:
Befunde stützen sich auf Belege, sind vorsichtig formuliert, und ein unklares
Ergebnis bleibt **nicht eindeutig**, statt in Bestanden oder Fehlgeschlagen
gezwungen zu werden. Das Risikourteil erreicht „hoch“ nur bei harten Belegen mit
hohem Schweregrad, und der stärkste Weg zur Bestätigung ist immer der
**Vergleichsmodus** (`ekte compare`): dieselben Tests gleichzeitig gegen eine
*vertrauenswürdige Referenz des angegebenen Modells* ausführen.

## Wie ekte bewertet

### Detektorbewertung

Jeder Detektor veröffentlicht seine **Bewertungsskala**
(`DetectorResult.scoring`, erstellt mit `ekte/detectors/scale.py`): jedes
mögliche Ergebnis jeder seiner Prüfungen mit Status, Schweregrad und Wirkung
auf die Bewertung. Jeder Befund hält das `outcome` fest, das er getroffen hat,
sodass Bericht und Verhalten nicht auseinanderlaufen können. Eine Skala nutzt
eine von zwei Methoden:

- **Mittelwert der Prüfungen** (`Scale`, Methode `mean_of_checks`): jede
  Prüfung vergibt Punkte; die Detektorbewertung ist der Mittelwert der
  gewerteten Prüfungen. Ein Ergebnis mit **Nicht gewertet** (typischerweise
  eine nicht eindeutige Prüfung) hebt und senkt die Bewertung nicht.
- **Abzüge** (`DeductionScale`, Methode `deductions`): die Bewertung beginnt
  bei 100, Befunde ziehen Punkte ab (`Finding.deduction`) und/oder begrenzen sie
  (`Finding.cap`); die niedrigste Obergrenze gilt.

Eine *parametrisierte* Prüfung wendet einen Zeilensatz auf viele Gegenstände an
(zum Beispiel jedes Antwortattribut): jeder Gegenstand wird einzeln bewertet,
die Skala wird einmal je Prüfung veröffentlicht, und Berichte listen die
Gegenstände unter ihrer Prüfung.

### Bewertung und Status einer Dimension

ekte bewertet elf Dimensionen. Die Bewertung einer Dimension ist der
**gleich gewichtete Mittelwert der Bewertungen ihrer Detektoren**: ein Detektor
mit vielen Prüfungen wiegt nicht schwerer als einer mit wenigen, und ein
Detektor ohne numerische Bewertung bleibt außen vor. Ein Detektor mit einem
Befund mit Schweregrad HOCH/KRITISCH **begrenzt** die Dimension auf seine eigene
Bewertung, damit bestandene Nachbardetektoren ein Versagen nicht wegmitteln: ein
Manipulationsdetektor mit 10 neben drei sauberen Integritätsdetektoren ergibt für
die Antwortintegrität 10, nicht 77,5 (es gilt der niedrigste solche Detektor).
Transport-Hinweise (siehe [Risikourteil](#risikourteil)) und die Dimension
Konnektivität begrenzen nichts. Ihr Status ist der
schlechteste Status, den ihre Detektoren ermittelt haben — außer dass ein Befund
mit Schweregrad HOCH/KRITISCH **Fehlgeschlagen** erzwingt und ein Befund mit
Schweregrad MITTEL **Bestanden** auf **Warnung** anhebt, unabhängig von der
Bewertung. Jeder Bericht hält das je Dimension fest (`DimensionScore.breakdown`:
die Bewertung jedes Detektors, ob sie gewertet wurde, die Begrenzung der
Bewertung samt auslösendem Detektor und Befunden und eine etwaige
Statusänderung samt auslösender Befunde) und zeigt es unter **Dimension
details** (Markdown/HTML/PDF) und in den aufklappbaren Zeilen von **Prüfungen
je Dimension** in der Weboberfläche. Ein abstürzender Detektor erscheint mit
Status **Fehler** und bricht die Prüfung nie ab.

### Gesamtbewertung, Note und Gewichte

Der **Gesamt-Health-Score** ist der gewichtete Mittelwert über die Dimensionen,
die eine Bewertung ergeben haben (`DIMENSION_WEIGHTS` in `ekte/scoring.py`).
Eine Dimension, die nicht lief (nicht in der Suite oder in einem
`custom`-Lauf nicht ausgewählt), fällt heraus, und die übrigen Gewichte werden
neu normiert. Die [Risikostufe](#risikourteil) **begrenzt** die Bewertung dann
(`RISK_SCORE_CAPS` in `ekte/scoring.py`): höchstens **49** bei `high` und **69**
bei `medium`; `low`, `clean` und `inconclusive` lassen sie unverändert. Die Note
folgt aus der begrenzten Bewertung und ist A (≥ 90), B (≥ 80), C (≥ 70),
D (≥ 60) oder F, sodass ein hohes Risiko immer F ergibt und ein mittleres
höchstens D, und `--fail-under` prüft die begrenzte Bewertung. Greift die
Begrenzung, sagt die Zusammenfassung das, `verdict.uncapped_score` behält den
gewichteten Mittelwert und `verdict.score_cap` hält Risikostufe, Obergrenze und
die Befunde fest, die das Risiko bestimmt haben; die Berichte zeigen es neben
der Bewertung.

Eine Dimension, die **lief, aber nicht beurteilt werden konnte** (ihre
Detektoren unschlüssig oder abgestürzt, kein Score), fällt ebenfalls aus dem
gewichteten Mittel heraus; der Score allein sähe dann aus, als hätte sie
bestanden. Die **Abdeckung** sagt, wie viel beurteilt wurde: der Anteil am
Gewicht der ausgeführten Dimensionen, der einen Score ergab
(`verdict.coverage`, 0–1; `verdict.not_judged` nennt die übrigen). Dimensionen,
die nicht in der Suite sind oder nicht ausgewählt wurden, zählen nicht, ebenso
wenig eine Dimension, deren Detektoren nur Informationen meldeten (etwa ohne
beanspruchtes Kontextfenster). Die Abdeckung **begrenzt die Note**
(`COVERAGE_*` in `ekte/scoring.py`): unter **50 %** gibt es keine Note („keine
Note: zu wenig wurde beurteilt“), unter **80 %** höchstens **B**, und
ebenso, wenn eine Kerndimension lief, aber nicht beurteilt werden konnte (eine
unbeantwortete Kontextfenster-Probe lässt 81 % Abdeckung, die Note ist dennoch
höchstens B). `verdict.rating_limit` hält den Grund und die Note fest, die der
Score allein ergäbe; die Zusammenfassung nennt die nicht beurteilten
Dimensionen, und die Berichte zeigen die Abdeckung neben dem Score.
`--fail-under` schlägt auch bei einem Lauf ohne Note fehl.

| Dimension | Kennung | Gewicht | Rolle |
|---|---|---|---|
| Modellidentität | `model_identity` | 21 | Kern |
| Kontextfenster | `context_window` | 19 | Kern |
| Angegebene Fähigkeiten | `capability` | 13 | Kern |
| Abrechnung & Verbrauch | `billing` | 8 | Kern |
| Konnektivität | `connectivity` | 7 |  |
| Protokollkonformität | `protocol` | 6 |  |
| Echtheit des Streamings | `streaming` | 6 |  |
| Zuverlässigkeit unter Parallellast | `reliability` | 6 |  |
| Antwortintegrität | `integrity` | 6 |  |
| Transportsicherheit | `security` | 4 |  |
| Leistung | `performance` | 4 |  |

Das Urteil wird über die Dimensionen gefällt, die **gelaufen** sind — ein
`custom`-Lauf prüft nur seine Auswahl. Zwei Gruppen von Dimensionen zählen:

- die **Profildimensionen** (Modellidentität, Kontextfenster, angegebene
  Fähigkeiten) werden am Wissensbasis-Profil des angegebenen Modells gemessen;
- die **Kerndimensionen** sind die Profildimensionen plus Abrechnung &
  Verbrauch: Scheitern sie, liefert das Relay nicht, was es verspricht (ein
  anderes Modell, ein kleineres Kontextfenster, fehlende Fähigkeiten, aufgeblähte
  Abrechnung).

### Risikourteil

Die Risikostufe richtet sich nach dem **Schweregrad der Befunde**, nicht nach
der Bewertung. Befunde der Dimension Konnektivität zählen dabei nicht: ein
Relay, das nicht erreichbar ist oder drosselt, konnte nicht beurteilt werden —
das ist kein Beleg für ein anderes Modell.
Auch die **Transport-Hinweise** zählen nicht (`ADVISORY_CHECKS` in
`ekte/scoring.py`: `security.tls`, `reliability.success_rate`, `reliability.latency`, `streaming.failed`, `streaming.unsupported`): Klartext-HTTP, Fehler oder
Langsamkeit unter Last, eine zweimal fehlgeschlagene Streaming-Anfrage oder ein Relay, das für das Modell nicht streamt, zeigen, wie das Relay erreicht wird, nicht welches
Modell es ausliefert. Sie senken weiterhin Bewertung und Status ihrer
Dimension, stehen in den wichtigsten Befunden nach den Substitutionsbefunden,
und die Zusammenfassung nennt sie als Hinweise (ab Schweregrad Mittel). Ein zurückgegebener API-Schlüssel hebt das Risiko weiterhin an, ebenso die Befunde der Dimension Antwortintegrität (Manipulation, eingeschleuster System-Prompt, Antwort-Cache): sie ist keine Kerndimension, ihr Schweregrad allein bestimmt das Risiko.

| Risiko | Bezeichnung in der UI | Wann |
|---|---|---|
| `inconclusive` | Unzureichendes Signal | Nichts Verwertbares zu beurteilen: Lief eine Profildimension, lieferte keine von ihnen ein verwertbares Ergebnis (Bestanden, Warnung oder Fehlgeschlagen) — das Relay ist nicht erreichbar oder das Modell hat kein Profil; andernfalls lieferte keine Dimension außer der Konnektivität eines |
| `high` | Vermutlich ausgetauscht | Ein Befund KRITISCH, ein Befund HOCH/KRITISCH in einer Kerndimension oder Befunde HOCH von zwei oder mehr verschiedenen Detektoren |
| `medium` | Abweichungen gefunden | Befunde HOCH außerhalb der Kerndimensionen von nur einem Detektor oder ein Befund MITTEL in einer Kerndimension |
| `low` | Weitgehend konsistent | Jeder andere Befund MITTEL |
| `clean` | Konsistent | Nichts davon |

Das Urteil hält die Dimensionen fest, deren Befunde das Risiko bestimmen
(`verdict.drivers`), und die Dimensionen, die ein verwertbares Ergebnis lieferten
(`verdict.checked`). Die Überschrift folgt ihnen: Sie spricht vom angegebenen
Modell nur, wenn die Modellidentität unter den Treibern ist, und nennt sonst die
Treiber („Starke Hinweise, dass das Relay nicht liefert, was es verspricht:
Kontextfenster.“). Ein sauberes oder niedriges Urteil ohne verwertbares
Ergebnis zur Modellidentität sagt, dass die Modellidentität nicht geprüft wurde.

### Konfidenz des Urteils

- **Niedrig** — eine Profildimension lief, und das angegebene Modell steht nicht
  in der Wissensbasis oder passt nur unscharf zu einem Profil
  (`match_confidence` `fuzzy`; die Zusammenfassung sagt es), oder zu wenige
  Dimensionen lieferten ein verwertbares Ergebnis;
- **Mittel** — mindestens zwei Kerndimensionen lieferten ein verwertbares
  Ergebnis (oder, in einem Lauf ohne Kerndimensionen, mindestens zwei
  Dimensionen);
- **Hoch** — eine Referenz wurde genutzt, jede gelaufene Kerndimension
  lieferte ein verwertbares Ergebnis, *und* in mindestens zwei
  Kerndimensionen hat ein Detektor das Ziel tatsächlich mit einer
  verwertbaren Antwort der Referenz verglichen (`baseline_compared` im
  Bericht) und ein verwertbares Ergebnis geliefert. Eine konfigurierte
  Referenz allein genügt nicht: Eine Referenz, die mit Fehlern antwortete oder
  die kein Kerndetektor befragte, lässt die Konfidenz bei mittel. Ein
  Richterurteil allein hebt die Konfidenz nie an; ein Richterurteil, das die
  Referenz bestätigt hat, zählt als Vergleich der Modellidentität.

Kerndetektoren vergleichen mit der Referenz, wenn sie antwortet:
`model_identity` (ein Fingerprint oder die Stichtagsprobe, von beiden Seiten
beantwortet), `quality_judge` (die Referenz beantwortete jede Probe und wurde
dem Richter gezeigt), `billing` (Prompt-Tokens, gezählt von einer Referenz
desselben Modells über dasselbe Protokoll) und `capability` (die Referenz
beantwortete eine Probe, die das Ziel abgelehnt hat). `context_window` befragt
die Referenz nie. Außerhalb des Kerns erfassen auch `integrity`,
`protocol_request` und `performance` `baseline_compared`, es zählt aber nicht
für die Konfidenz.

## Suiten, Detektoren und Modi

| Detektor | Kennung | Dimension | Ab Suite |
|---|---|---|---|
| Konnektivität & einfache Vervollständigung | `connectivity` | Konnektivität | `smoke` |
| Konformität mit dem Übertragungsprotokoll | `protocol` | Protokollkonformität | `standard` |
| Unterstützung der Anfrageattribute | `protocol_request` | Protokollkonformität | `standard` |
| Verfügbarkeit der Antwortattribute | `protocol_response` | Protokollkonformität | `standard` |
| Echtes Kontextfenster & Kürzung | `context_window` | Kontextfenster | `deep` |
| Modellidentität & Herabstufungs-Fingerprinting | `model_identity` | Modellidentität | `standard` |
| Qualitäts-/Herabstufungsbewertung durch ein LLM | `quality_judge` | Modellidentität | `deep` (nur mit `--judge`) |
| Unterstützung des Reasoning-Aufwands | `reasoning_support` | Modellidentität | `standard` |
| Reasoning-Kanal | `reasoning_channel` | Modellidentität | `deep` |
| Prüfung der angegebenen Fähigkeiten | `capability` | Angegebene Fähigkeiten | `standard` |
| Prüfung der multimodalen Fähigkeit (Vision) | `vision` | Angegebene Fähigkeiten | `deep` |
| Reasoning-Aufwand | `reasoning_effort` | Angegebene Fähigkeiten | `deep` |
| Echtheit des Streamings | `streaming` | Echtheit des Streamings | `standard` |
| Prüfung der Token-Abrechnung | `billing` | Abrechnung & Verbrauch | `standard` |
| Zuverlässigkeit & Latenz unter Parallellast | `reliability` | Zuverlässigkeit unter Parallellast | `standard` |
| Signale zu Transport & Geheimnisbehandlung | `security` | Transportsicherheit | `smoke` |
| Determinismus & Cache-Korrektheit | `determinism` | Antwortintegrität | `deep` |
| Erkennung eingeschleuster System-Prompts | `injected_prompt` | Antwortintegrität | `deep` |
| Antwortintegrität / Manipulation | `integrity` | Antwortintegrität | `deep` |
| Prompt-Präfix-Cache (Timing) | `prompt_cache` | Antwortintegrität | `deep` |
| Leistungsmessung | `performance` | Leistung | `deep` (bei `standard` nur mit Referenz, 5 Anfragen) |

- **smoke** führt Konnektivität und Sicherheit aus; **standard** ergänzt die
  Detektoren für Protokoll, Identität, Fähigkeiten, Streaming, Abrechnung und
  Zuverlässigkeit; **deep** ergänzt die Tests für langen Kontext, Determinismus,
  Vision, injizierte Prompts, Integrität, Prompt-Cache und Leistung (sowie den
  Judge mit `--judge`); **full** führt dieselben Detektoren wie deep aus und
  misst die Leistung mit und ohne Streaming; **custom** führt jeden Detektor der
  ausgewählten Dimensionen in der Tiefe von deep aus.
  Von den Reasoning-Prüfungen läuft `reasoning_support` ab **standard**,
  **deep** ergänzt `reasoning_channel` und `reasoning_effort`, und **full**
  führt `reasoning_effort` über jede unterstützte Aufwandsstufe statt über
  zwei aus.
- **Reiner Code (Standard):** jeder Detektor außer `quality_judge` entscheidet
  per deterministischem Code — Text- und Regex-Prüfungen, Arithmetik,
  Timing-Statistik. Kein zweites Modell nötig.
- **Hybrid aus Code + LLM (`--judge`):** `quality_judge` fragt ein separat
  konfiguriertes, vertrauenswürdiges Richtermodell (niemals das Ziel), ob die
  Antworten des Ziels wie das angegebene Modell klingen. Ohne
  `--judge-base-url` nutzt der Vergleichsmodus die Referenz als Richter.
- **Vergleichsmodus** (`ekte compare`) gibt den Tests eine vertrauenswürdige
  Referenz: `model_identity` hält die Selbstidentifikation der Referenz neben
  der des Ziels fest und schickt jeden Fingerprint und die Stichtagsprobe auch an
  die Referenz, `protocol_request` sendet abgelehnte Parameter erneut an
  die Referenz, `integrity` stuft einen Austausch, den die Referenz nicht zeigt,
  auf KRITISCH hoch, `quality_judge` zeigt dem Richter beide Seiten, `billing`
  vergleicht Prompt-Tokens, `capability` sendet eine abgelehnte Probe erneut,
  und `performance` misst beide Endpunkte abwechselnd. Hohe Konfidenz ist nur
  mit Referenz erreichbar, und nur wenn mindestens zwei Kerndimensionen
  tatsächlich mit ihr verglichen wurden (siehe
  [Konfidenz des Urteils](#konfidenz-des-urteils)).
  Die Reasoning-Prüfungen wiederholen ihre entscheidenden Proben bei der
  Referenz: `reasoning_support` die Stufen mit unerwartetem Ergebnis,
  `reasoning_channel` seine zwei Stichproben, `reasoning_effort` die ganze
  Leiter, deren Reasoning-Rate bei der Referenz auch die Obergrenze seiner
  Abrechnungsprüfung festlegt.
- **Wissensbasis:** das Profil des angegebenen Modells
  (`ekte/knowledge/data/*.yaml` plus Ihre eigenen Einträge in `kb.db`) liefert
  das angegebene Kontextfenster, die maximale Ausgabe, den Tokenizer, die
  Fähigkeitsflags, die Identitätsschlüsselwörter und die
  Verhaltens-Fingerprints, an denen die Tests gemessen werden. Jeder Bericht
  hält das verwendete Profil fest (`knowledge`). Die angegebene ID trifft ein
  Profil über die exakte ID, einen Alias oder den normalisierten Namen, sonst
  unscharf: über den längsten Profilnamen, den sie enthält
  (`gpt-4o-2024-11-20-custom` → `gpt-4o`), außer der Rest der ID nennt eine
  andere Stufe oder Variante (`gpt-5-mini` ist nicht `gpt-5`), oder, bei einer
  gekürzten ID, nur wenn genau ein Modellname mit ihr beginnt. Eine generische
  oder mehrdeutige ID (`gpt-4`, `claude`, `gemini-2.5`) erhält daher kein
  Profil statt einer geratenen, oft günstigeren Stufe. Anbieterweite
  Fingerprints gelten für jedes Modell des Anbieters; einer, der nur zu manchen
  Modellen passt (ein Wissensstand, eine Größenstufe), steht nur bei diesen
  Modellen.
- **Prompt-Sprache:** jeder Testtext liegt in `ekte/prompts/en.json` und ist
  Englisch, unabhängig von der UI-Sprache; nur Fingerprints, deren Sprache
  selbst die Messung *ist*, deklarieren `prompt_lang` und `language_bound`.
  Jeder Bericht listet die verwendeten Sprachen der Proben
  (`prompt_languages`).
- **Reasoning-Modelle:** Eine kurze Probe, die an ihrem Ausgabelimit endet und
  deren Antwort fehlt oder abgeschnitten wurde, nachdem das Nachdenken
  mindestens die Hälfte des Limits verbraucht hat (`reasoning_tokens` gemeldet), wird einmal mit
  einem Limit von 4.096 Token wiederholt, damit ein Modell, das vor der Antwort
  nachdenkt, nicht als fehlerhaft gilt. Proben, deren Limit oder Timing die
  Messung ist (Leistung, Prompt-Cache, Zuverlässigkeit, injizierter Prompt, maximale
  Ausgabe, das Anfrageattribut `max_tokens`), werden nie wiederholt. Sobald
  bekannt ist, dass ein Endpunkt nachdenkt (sein Profil sagt
  `reasoning: true`, oder nach seiner ersten solchen Wiederholung), gehen kurze
  Proben gleich mit dem Limit von 4.096 Token hinaus statt zweimal.
  Die Prüfungen, die ein Reasoning-Modell anders behandeln (Abrechnung,
  Determinismus, maximale Ausgabe, Anfrageattribute, Streaming), erkennen es alle auf
  dieselbe Weise: das Profil sagt es, der Client hat es aus einer solchen
  Wiederholung gelernt, oder eine Antwort meldet Reasoning-Token.
  Die Reasoning-Prüfungen verifizieren das Nachdenken selbst – welche
  Aufwandsstufen der Endpunkt annimmt (`reasoning_support`), ob das Modell
  überhaupt nachdenkt und über welchen Kanal (`reasoning_channel`) und ob mehr
  Aufwand mehr Nachdenken bedeutet (`reasoning_effort`) – und laufen nur, wenn
  das Profil einen `reasoning_control`-Block hat (angenommene Aufwandsstufen,
  Standardstufe, sichtbares Reasoning, Wire-Parameter); ohne ihn senden sie
  nichts und melden „keine Referenz“.
- **Anfrageparameter:** Reasoning-Modelle lehnen manche Parameter ab: bei Chat
  Completions `max_tokens` (sie nehmen `max_completion_tokens`) und in jedem
  Protokoll Sampling-Parameter wie `temperature`. Der Client lässt die Parameter
  weg, die das Profil unter `unsupported_params` führt, und sendet das
  Ausgabelimit als `max_completion_tokens`, wenn `max_tokens` dort steht. Ein
  Endpunkt ohne Profil, der einen solchen Parameter in einem 4xx nennt, erhält
  die Anfrage noch einmal angepasst, und jede spätere Anfrage geht gleich
  angepasst hinaus; der abgelehnte Versuch zählt nicht als Relay-Fehler. Die
  Proben von `protocol_request` gehen genau so hinaus, wie sie gebaut sind, denn
  sie bewerten gerade die unveränderte Ablehnung.

---

## `connectivity` — Konnektivität

**Deckt auf.** Keinen Trick direkt: sie ist das Tor, von dem alle anderen
Detektoren abhängen. Sie trennt einen toten oder falsch konfigurierten Schlüssel
von einem Relay, das eine Prüfung lohnt.

**Vorgehen.** `GET /v1/models` (hält fest, ob das angegebene Modell gelistet
ist) und eine Chat-Completion mit `temperature=0`, die das Modell bittet,
einen exakten Canary-Marker zurückzugeben; erfasst Latenz und das
zurückgegebene `model`-Feld.

**Bewertungsskala** (`ekte/detectors/connectivity.py`):

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `connectivity.models` | Die Modellliste (/v1/models) hat geantwortet. | Bestanden | 100 Pkt. |
|  | Die Modellliste (/v1/models) hat nicht geantwortet; manche Relays deaktivieren sie. | Warnung · Niedrig | 60 Pkt. |
| `connectivity.chat` | Eine Chat-Completion lieferte Inhalt und gab das Canary zurück. | Bestanden | 100 Pkt. |
|  | Eine Chat-Completion lieferte Inhalt, gab das Canary aber nicht zurück. | Bestanden | 85 Pkt. |
|  | Die Chat-Completion schlug fehl oder lieferte keinen Inhalt. | Fehlgeschlagen · Hoch | 0 Pkt. |

Der Status des Detektors ist der schlechteste seiner Prüfungen: ein
deaktiviertes `/v1/models` ergibt eine Warnung, auch wenn der Chat funktioniert.

**Einschränkungen.** Ein fehlendes `/v1/models` ist harmlos; viele Relays
schalten es ab. Ein vorübergehender Netzwerkfehler oder 5xx kann die
Chat-Prüfung scheitern lassen: erneut ausführen. Konnektivität beweist nichts
darüber, *welches* Modell geantwortet hat. Ihre Befunde heben das Risikourteil
nie an.

---

## `protocol` — Protokollkonformität

**Deckt auf.** Relays, deren Middleware den Protokollvertrag bricht (verlorene
Dialogrunden, ignorierte Stoppsequenzen, fehlerhafte Fehlermeldungen, fehlende
oder genullte Antwortfelder, entfernte Anfrageparameter). Deckt `capability.json-tool-fakery`
teilweise ab.

### `protocol` — Konformität mit dem Übertragungsprotokoll

**Vorgehen.** Drei Tests: ein Mehrfachdialog, der sich an eine Farbe aus einer
früheren Runde erinnern muss; eine `stop`-Sequenz, die die Ausgabe abschneiden
muss; und eine absichtlich ungültige Anfrage (leeres `messages`), die mit einem
4xx abgelehnt werden muss, idealerweise mit einem Fehlerkörper im OpenAI-Stil.

Die Responses API hat keinen `stop`-Parameter; bei einem Ziel mit Responses API
wird der Stop-Test daher nicht gesendet und die Prüfung als nicht anwendbar
vermerkt (nicht gewertet), statt dem Relay die Schuld zu geben.

Ist die Antwort leer, `finish_reason` gleich `stop` und enthielt die Antwort Reasoning, so hat die Laufzeitumgebung die Stoppsequenz auf das Reasoning angewendet: Das Modell hat das Stoppwort beim Planen zitiert, und die Antwort endete dort. Das wird als eigenes Ergebnis gemeldet (Warnung, niedrig), mit den letzten 160 Zeichen des Reasonings als Beleg (Benutzernamen aus Home-Verzeichnissen entfernt), nicht als nicht eindeutige Prüfung. Die Probe wird nicht wiederholt: Jeder Prompt, der das Modell das Stoppwort ausgeben lässt, lässt ein Reasoning-Modell auch darüber nachdenken.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `protocol.multi_turn` | Die Farbe aus einer früheren Runde wurde wiedergegeben. | Bestanden | 100 Pkt. |
|  | Die Farbe aus einer früheren Runde wurde nicht wiedergegeben. | Warnung · Mittel | 55 Pkt. |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `protocol.stop` | Die Ausgabe endete an der Stoppsequenz. | Bestanden | 100 Pkt. |
|  | Die Stopp-Behandlung ließ sich anhand des Textes nicht bestätigen. | Warnung · Niedrig | 70 Pkt. |
|  | Text nach der Stoppsequenz wurde zurückgegeben. | Warnung · Niedrig | 60 Pkt. |
|  | Die Stoppsequenz beendete das Reasoning, daher wurde keine Antwort zurückgegeben. | Warnung · Niedrig | 70 Pkt. |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |
|  | Die Responses API hat keinen stop-Parameter; nicht geprüft, nicht gezählt. | Info | Nicht gewertet |
| `protocol.error_schema` | Mit einem 4xx und einem Fehlerobjekt im OpenAI-Stil abgelehnt. | Bestanden | 100 Pkt. |
|  | Mit einem 4xx abgelehnt, aber der Body entspricht nicht dem OpenAI-Stil. | Warnung · Niedrig | 80 Pkt. |
|  | Keine HTTP-Antwort; die Behandlung von Client-Fehlern ließ sich nicht bestätigen. | Warnung · Niedrig | 55 Pkt. |
|  | Ein anderer HTTP-Status; die Behandlung von Client-Fehlern ließ sich nicht bestätigen. | Warnung · Niedrig | 55 Pkt. |
|  | Die ungültige Anfrage verursachte einen Serverfehler (5xx). | Fehlgeschlagen · Mittel | 35 Pkt. |
|  | Die ungültige Anfrage wurde angenommen (2xx). | Fehlgeschlagen · Mittel | 30 Pkt. |

### `protocol_response` — Verfügbarkeit der Antwortattribute

**Vorgehen.** Ein normaler Aufruf ohne Streaming; jedes Attribut des
Protokolls des Ziels (OpenAI Chat Completions, Anthropic Messages oder OpenAI
Responses; Katalog in `ekte/detectors/wire_attrs.py`) wird am rohen
Antwortkörper beurteilt. Zentrale Attribute sind z. B. `model`,
`choices[0].message.role/content`, `finish_reason`, `usage.prompt_tokens`,
`usage.completion_tokens` und `usage.total_tokens` (muss die Summe der beiden
sein); nebensächliche sind `id`, `object`, `created`/`created_at`,
`choices[0].index` und `type`. Eine Null, wo eine Anzahl positiv sein muss
(`completion_tokens: 0` bei einer nicht leeren Antwort), zählt als null, nicht
als gültig.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `protocol_response.core` (Zentrale Antwortattribute) | Vorhanden mit gültigem Wert. | Bestanden | 100 Pkt. |
|  | Vorhanden, aber null oder leer (z. B. completion_tokens: 0). | Fehlgeschlagen · Mittel | 20 Pkt. |
|  | Vorhanden mit falschem Typ oder Wert (z. B. Summe ≠ Summe der Teile). | Warnung · Mittel | 40 Pkt. |
|  | Fehlt in der Antwort. | Fehlgeschlagen · Mittel | 0 Pkt. |
| `protocol_response.minor` (Nebensächliche Antwortattribute) | Vorhanden mit gültigem Wert. | Bestanden | 100 Pkt. |
|  | Vorhanden, aber null oder leer. | Warnung · Niedrig | 50 Pkt. |
|  | Vorhanden mit falschem Typ oder Wert. | Warnung · Niedrig | 70 Pkt. |
|  | Fehlt in der Antwort. | Warnung · Niedrig | 60 Pkt. |
| `protocol_response.call` (Test der Antwortattribute) | Die Testanfrage lieferte keinen auswertbaren Antwortinhalt. | Nicht eindeutig · Niedrig | Nicht gewertet |

### `protocol_request` — Unterstützung der Anfrageattribute

**Vorgehen.** Jeder Anfrageparameter des Protokolls wird gesendet (etwa fünf
Aufrufe). Parameter mit beobachtbarer Wirkung bekommen einen eigenen Aufruf und
müssen sie zeigen: `system`/`instructions` befolgt, das Ausgabelimit endet mit
`finish_reason: length`, `n: 2` liefert zwei Auswahlen, `logprobs` kommen
zurück. Parameter, die nur akzeptiert werden müssen (`temperature`, `top_p`,
`seed`, Penalties, `user`, `top_k`, `metadata`), teilen sich einen Aufruf und
werden nur einzeln wiederholt, wenn er abgelehnt wird. Ein 4xx zählt als
Modellgrenze (nicht gewertet) statt als Ablehnung, wenn die Wissensbasis den
Parameter unter `unsupported_params` führt, wenn ein Sampling-Parameter an ein
Reasoning-Modell geht oder wenn eine Referenz mit demselben Protokoll ihn
ebenfalls ablehnt. Tools und JSON-Modus bleiben bei `capability`, `stop` bei
`protocol`, Stream-Usage bei `streaming`.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `protocol_request.param` (Anfrageparameter) | Akzeptiert, und die Wirkung ist in der Antwort sichtbar. | Bestanden | 100 Pkt. |
|  | Akzeptiert (die Wirkung ist an einer Antwort nicht beobachtbar). | Bestanden | 100 Pkt. |
|  | Akzeptiert, aber die Wirkung fehlt in der Antwort. | Warnung · Niedrig | 50 Pkt. |
|  | Mit 4xx abgelehnt (möglicherweise eine Grenze des Modells selbst). | Warnung · Niedrig | 40 Pkt. |
|  | Mit 4xx abgelehnt, während die Referenz ihn akzeptiert. | Fehlgeschlagen · Mittel | 15 Pkt. |
|  | Abgelehnt, aber das Modell selbst unterstützt ihn nicht; nicht gewertet. | Info | Nicht gewertet |
|  | Serverfehler oder keine Antwort; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |

**Einschränkungen.** Gateways können anbieterspezifische Zusatzfelder
mitschicken; markiert werden nur fehlende oder ungültige Pflichtfelder. Die
Übersetzung zwischen Anthropic- und OpenAI-Dialekt formt manche Strukturen
legitim um. Einen vermuteten Mangel bestätigen Sie durch Wiederholung und, wo
möglich, im Vergleichsmodus.

---

## `context_window` — Kontextfenster

**Deckt auf.** `context.window-truncation` (ein Relay bewirbt 128K/200K/1M,
kürzt den Prompt aber stillschweigend) und `context.lost-in-middle-rag` (eine
billige RAG-/Zusammenfassungs-Zwischenschicht reicht nur Teile des Prompts
weiter).

**Vorgehen.** Abruf einer Nadel im Heuhaufen mit `temperature=0`: ein
eindeutiger Marker steckt in nicht repetitivem Fülltext, und das Modell muss
ihn zurückgeben.

- **Geprüftes Fenster.** Die Probe reicht bis `upper` = angegebenes Fenster,
  begrenzt durch `--max-context-tokens` (Standard 200K). Jedes Urteil wird an
  der obersten Stufe (90 % von `upper`, siehe unten) gemessen, nie an dem Teil
  eines größeren angegebenen Fensters oberhalb der Obergrenze.
- **Größen sind echte Token.** Die eingebaute Token-Schätzung von ekte zählt
  diesen Fülltext gegenüber echten Tokenizern zu niedrig; daher wird jeder
  Prompt laut Schätzung mit Größe ÷ Faktor der Tokenizer-Familie gebaut (Nadel
  und Frage eingerechnet): eine Stufe der Größe N bleibt innerhalb von N echten
  Token. Die Faktoren wurden offline mit den veröffentlichten Tokenizern
  gemessen (Issue #261):
  `o200k_base` / `o200k_harmony` 1,12, `moonshot-bpe` 1,14, `deepseek-bpe` 1,15,
  `cl100k_base` / `llama-3.3` 1,16, `glm` 1,22, `nemotron-3` 1,38, `gemma` 1,39,
  `cohere` 1,40, `qwen` 1,41.
  Familien ohne veröffentlichten Tokenizer (`claude-bpe-*`, `gemini`, `grok`)
  nutzen 1,2. Den verwendeten Faktor nennt `real_per_heuristic` in den Belegen.
  Größen in den Belegen (`size`,
  `effective_window`, `top_rung`) sind diese Budgets an echten Token; die
  Leiterzeilen enthalten zusätzlich die Schätzung, mit der ein Prompt gebaut
  wurde (`heuristic_tokens`), und die vom Endpunkt dafür gemeldeten
  Prompt-Token (`prompt_tokens`).

1. Eine Leiter von höchstens sieben Größen, die von einer **obersten Stufe bei
   90 % von `upper`** halbiert wird (keine Stufe erreicht das volle Fenster,
   Platz für Antwort und Chat-Template bleibt) bis zu einer Untergrenze von 1K
   (`context_probe_floor_tokens`); ein kleines Fenster senkt die Untergrenze auf
   ein Viertel der obersten Stufe (ein 2K-Fenster prüft ~460, ~920 und ~1,8K).
   Jede Größe wird zuerst mit der Nadel am **Anfang** getestet (Tiefe 0,0):
   eine Kürzung, die die Frage am Ende des Prompts behält, kann nur dessen
   Anfang verwerfen (ein lokaler Server, der den Prompt auf seine Kontextlänge
   kürzt, behält das Ende), daher besteht die Größe bei einem Treffer dort mit
   einem Aufruf. Ein Fehlschlag wird am Ende geprüft (Tiefe 0,95); wird das
   Ende erinnert, wird der Anfang noch einmal mit einer frischen Nadel getestet,
   und ein zweiter Fehlschlag lässt die Größe als **Kürzung von vorn** scheitern
   (in den Belegen des Urteils vermerkt). Höchstens drei Aufrufe pro Größe; die
   Leiter endet beim ersten bestätigten Fehlschlag.
2. Zwei Schritte binärer Suche zwischen der letzten abgerufenen und der ersten
   gescheiterten Größe.
3. Lost in the Middle: bei min(32K, gemessenes Fenster) liegt die Nadel in
   Tiefe 0,1, 0,5 und 0,9. Werden Anfang und Ende erinnert, die Mitte aber
   nicht, wird die Mitte noch einmal mit einer frischen Nadel getestet; erst ein
   zweiter Fehlschlag ist ein Befund.
4. Ein 4xx, dessen Meldung die Kontextlänge nennt, ist eine Ablehnung wegen der
   Größe; eine Ablehnung von `max_tokens` (Reasoning-Modelle) wird mit
   `max_completion_tokens` wiederholt und nie als Obergrenze gelesen.
5. Eine Probe mit Zeitüberschreitung oder mit einer Fehlerantwort (ein anderer
   abgelehnter Parameter, ein HTTP-Fehler, ein 5xx, eine leere oder fehlerhafte
   Antwort) beendet die Leiter, ohne als Fehlschlag zu zählen: das Fenster
   oberhalb der letzten erinnerten Größe gilt als nicht geprüft (nicht
   eindeutig, nicht bewertet), nie als Kürzung oder `no_recall`. Nur eine
   Antwort ohne Nadel ist ein Fehlschlag.

Das gemessene Fenster (größte erinnerte Größe) wird mit der obersten Stufe
verglichen: Erinnerung auf der obersten Stufe ist stimmig (oder, wenn das
angegebene Fenster die Obergrenze übersteigt, **bis zur Obergrenze bestätigt**:
das Fenster darüber wurde nicht geprüft); darunter zieht das Urteil den nicht
erinnerten Anteil der obersten Stufe ab (`top_rung_share`) — eine Warnung ab
der Hälfte der obersten Stufe, ein Fehlschlag darunter. Urteil und Abzug haben
dieselbe Bezugsgröße, eine Warnung zieht also nie mehr als 50 Punkte ab. Wenn
nur die oberste Stufe versagte und der Endpunkt für die größte erinnerte Größe
mehr als 5 % mehr Prompt-Token meldete als ihr Budget, hat die Probe
**überschossen** (der Tokenizer des Endpunkts zählt den Fülltext dichter, als
der Faktor zulässt): das Fenster darüber gilt als nicht geprüft (Info), nie als
zu kurz oder als Ablehnung unterhalb der Angabe. Ohne angegebenes Fenster wird
die Messung berichtet, aber nicht bewertet.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `context_window.window` (Effektives Kontextfenster) | Erinnerung hielt auf der obersten Stufe (90 % des geprüften Fensters): kein Abzug. | Bestanden | Kein Abzug |
|  | Erinnerung bis zur Probe-Obergrenze bestätigt; das angegebene Fenster darüber wurde nicht geprüft. | Bestanden | Kein Abzug |
|  | Nur die oberste Stufe versagte, und der Endpunkt zählte den größten erinnerten Prompt mehr als 5 % über seinem Budget: Die Probe hat überschossen, das Fenster darüber wurde nicht geprüft. | Info | Kein Abzug |
|  | Erinnerung hielt ab der Hälfte der obersten Stufe, aber nicht auf ihr; zieht den nicht erinnerten Anteil der obersten Stufe ab. | Warnung · Mittel | bis zu −50 Pkt. |
|  | Erinnerung versagte unterhalb der Hälfte der obersten Stufe; zieht den nicht erinnerten Anteil der obersten Stufe ab. | Fehlgeschlagen · Hoch | bis zu −100 Pkt. |
|  | Nicht einmal die kleinste Probengröße erinnerte die Nadel. | Fehlgeschlagen · Hoch | −100 Pkt. |
| `context_window.lost_in_middle` | Anfang und Ende wurden erinnert, die Mitte zweimal nicht. | Warnung · Mittel | −15 Pkt. |
| `context_window.rejected_below_claim` | Ein Prompt weit unter dem angegebenen Fenster wurde als zu lang abgelehnt. | Fehlgeschlagen · Hoch | Kein Abzug |
| `context_window.measured` | Kein angegebenes Fenster zum Vergleich: nur gemessen, nicht gewertet. | Info | Kein Abzug |
| `context_window.no_ladder` | Keine Probengröße passte zwischen Unter- und Obergrenze. | Nicht eindeutig · Niedrig | Kein Abzug |
| `context_window.timed_out` | Eine Probe lief vor Erreichen des angegebenen Fensters in eine Zeitüberschreitung: ein langsamer Endpunkt, kein Hinweis auf Kürzung. | Nicht eindeutig · Niedrig | Kein Abzug |
| `context_window.probe_error` | Eine Probe wurde vor der obersten Stufe mit einem Fehler beantwortet (abgelehnter Parameter, HTTP- oder Serverfehler): kein Beleg für Kürzung. | Nicht eindeutig · Niedrig | Kein Abzug |

**Einschränkungen.** Auch echte Langkontext-Modelle verlieren Nadeln in der
Mitte; deshalb gilt nur ein Fehlschlag am **Rand** als Kürzung. Der Abruf nahe
der Grenze ist probabilistisch; vor einem Schluss erneut ausführen. Der Test ist
durch `--max-context-tokens` begrenzt, ein größeres Fenster wird also nicht
vollständig ausgereizt (zum weiteren Prüfen erhöhen). Die oberste Stufe liegt
bei 90 % des Fensters und das Token-Budget ist vorsichtig bemessen, daher werden
die letzten ~10–15 % eines Fensters nie geprüft. Vergleichen Sie mit einer
vertrauenswürdigen Referenz, um Modellverhalten von Zwischenschicht-Verhalten
zu trennen.

---

## `model_identity` — Modellidentität

**Deckt auf.** `downgrade.silent-substitution` (ein Premium-Name auf einem
billigeren oder offenen Backend) sowie Signale von
`downgrade.reasoning-collapse`, `downgrade.quantized-distilled` und
`downgrade.partial-probabilistic-routing`, sofern sie das Verhalten ändern.
`reasoning_channel` prüft `downgrade.reasoning-collapse` direkt, und
`reasoning_support` ergänzt die angenommenen Aufwandsstufen eines Modells als
Identitätsbeleg.

### `model_identity` — Modellidentität & Herabstufungs-Fingerprinting

**Vorgehen.** Was läuft, hängt vom Profil des angegebenen Modells ab: die
Selbstidentifikation und das zurückgegebene `model`-Feld immer, die Probe des
Wissensstichtags, wenn `knowledge_cutoff` im Profil einen Monat nennt, und die
Code-Fingerprints des Profils, die eigenen des Modells zuerst. Nur die eigenen
Fingerprints des Modells unterscheiden es von einem günstigeren Modell desselben
Anbieters (`gpt-4o`, geliefert von `gpt-4o-mini`); die Markenprüfungen und die
anbieterweiten Fingerprints gelten für jedes Modell des Anbieters, und einen
Stichtag teilen sich Modelle eines Anbieters oft.

1. **Selbstidentifikation** mit `temperature=0`, als ganze Wörter abgeglichen
   mit den Identitätsschlüsselwörtern des Profils (die echte Marke) und einer
   Liste konkurrierender Marken (`identity_forbidden` des Profils plus eine
   eingebaute Liste). Eine Konkurrenzmarke zählt nur, wenn die echte Marke
   fehlt; „Ich bin Claude, nicht GPT“ ist ein harmloser Kontrast.
   Die echte Marke sind die `identity_keywords` des Profils plus seine eigenen
   Namen: der Anbieter-Schlüssel, der führende Name im Anzeigenamen des
   Anbieters, das erste Wort von Modell-ID und Familie sowie die übrigen Namen
   dieses Herstellers in der eingebauten Liste (`z.ai` deckt auch `zhipu` ab).
   Ein Modell, das seinen eigenen Hersteller nennt, ist daher nie eine
   Konkurrenzmarke, auch wenn `identity_keywords` leer ist. Abgeleitete Namen
   heben `identity_forbidden` nie auf, allgemeine Wörter („ai“, „platform“, …)
   zählen nie, und die eigene Marke einer Plattform zählt nicht für das Modell
   eines anderen Herstellers, das sie anbietet.
   Markenwörter, die zugleich Alltagswörter sind (`step`, `command`, `seed`, `spark`, `meta`, `yi`, `grok`), zählen nur in
   dieser Selbstidentifikation und nur als Name geschrieben („Meta“,
   „Command R“, „grok-2“; am Satz- oder Listenanfang nur mit angehängter
   Version, „Step-2“);
   in Fingerprint-Antworten zählen sie nie, „let me think step by step“ ist
   also keine Konkurrenzmarke. Ein Hersteller, dem ein solches Wort gehört,
   behält es als eigene Marke.
2. **Verhaltens-Fingerprints** aus der Wissensbasis: bis zu sechs
   Tests in reinem Code, geprüft mit `expect_contains`, `expect_contains_any`,
   `expect_not_contains` oder `expect_regex`; Ausgabe auf 512 Token begrenzt. Begriffe unter `expect_not_contains` zählen nur als ganze Wörter (`meta`
   wird in `metadata` nicht gefunden; eine Version darf folgen, wie in `Qwen2.5`).
   Ein Test, der mehr Ausgabe braucht (etwa eine Prüfung der maximalen
   Ausgabe), wird übersprungen und als Info aufgeführt; ein anderer Test
   rückt nach.
   Ein abweichender Fingerprint zieht seinen Gewichtsanteil an 100 Punkten ab
   (höchstens 25); einer allein bleibt NIEDRIG, zwei oder mehr ergeben einen
   zusammenfassenden Befund MITTEL.
   Im Vergleichsmodus geht jeder Test auch an die Referenz: eine Abweichung, die
   die Referenz nicht teilt, ist bestätigt (MITTEL); eine, die die Referenz teilt,
   ist ein Problem der Wissensbasis, kein Beleg gegen das Relay, und wird als
   Info ohne Abzug festgehalten (Beleg `baseline_also_diverged`). Eine
   Konkurrenzmarke bleibt in jedem Fall HOCH.
   Was läuft, hängt von der Wissensbasis ab: nur wenige mitgelieferte Profile
   haben eigene Tests in reinem Code; die meisten haben nur die ihres Anbieters,
   meist eine zweite Selbstidentifikation, eine datierte Tatsache oder ein
   Tokenizer-Artefakt, die jedes Modell des Anbieters gleich beantwortet, und
   etwa ein Drittel hat keine. Modelle eines Anbieters werden daher ohne Richter
   oder Referenz meist nicht unterschieden (siehe `model_identity.model_specific`
   unten).
3. **Wissensstichtag** (`model_identity.cutoff`), wenn `knowledge_cutoff` im
   Profil `YYYY-MM` oder `YYYY-MM-DD` ist: Das Modell wird nach seinem
   Trainingsstichtag als `CUTOFF=YYYY-MM` gefragt. Höchstens 6 Monate neben dem
   des Profils ist er stimmig; mehr als 12 Monate früher, wie ein älteres Modell
   des Anbieters antworten würde, ist er eine Warnung NIEDRIG, die wie ein
   Fingerprint mit Gewicht 1 abzieht und zum zusammenfassenden Befund zählt;
   jeder andere Abstand wird als Info festgehalten; eine Antwort ohne dieses
   Format ist nicht eindeutig. Ein selbst angegebener Stichtag ist ein weicher
   Beleg, daher ist diese Prüfung nie HOCH; im Vergleichsmodus bestätigt oder
   entkräftet ihn die Referenz wie einen Fingerprint.
   **Wissensaktualität** (`model_identity.recency`) läuft für dieselben Profile
   mit: Das Modell wird mit KNOWN oder UNKNOWN nach einem Monat 6 Monate vor
   dem Stichtag des Profils und einem 9 Monate danach gefragt, beide zur
   Laufzeit berechnet (die Nonce des Laufs rückt jeden um bis zu 2 Monate
   weiter weg, die Monate wechseln also von Lauf zu Lauf). KNOWN davor und
   nicht KNOWN danach ist stimmig; UNKNOWN davor, wie ein Modell mit früherem
   Stichtag antworten würde, ist eine Warnung NIEDRIG, die wie ein Fingerprint
   mit Gewicht 1 abzieht (MITTEL, wenn die Referenz KNOWN antwortet); KNOWN
   danach wird als Info festgehalten. Die Antworten sind eine Selbstauskunft des Modells über seine Trainingsdaten, kein Test dessen, was es tatsächlich weiß (ein Modell kann seinen Stichtag schlicht raten); die Befunde sagen das, ihr Beleg trägt `method: self_report`, und das Gewicht bleibt bei 1. Proben zu datierten, überprüfbaren Ereignissen sind als Folgearbeit geplant. Sie wiederholt den Beleg der
   Stichtagsprüfung und zählt daher nicht zum zusammenfassenden Befund. Die
   Abstände sind erste Schätzwerte, noch nicht an echten Modellen kalibriert
   ([#290](https://github.com/mn567250/ekte/issues/290)). Ohne Stichtagsmonat
   im Profil läuft keine der beiden Prüfungen, und nichts wird gesendet.
4. **Zurückgegebenes `model`-Feld** eines einfachen Aufrufs, verglichen mit
   dem angegebenen Modell und mit der gesendeten ID (ein Deployment-Alias kann
   von der Angabe abweichen). Beide IDs werden zuerst normalisiert:
   Kleinschreibung, ohne Präfix `provider/` oder `vendor.` (`openai/`,
   `models/`, `anthropic.`), ohne `:tag`, Bedrock-`-v2:0` oder
   Snapshot-Datum. Dann entscheidet die Wissensbasis: Eine ID, die zum Profil
   des angegebenen Modells aufgelöst wird, ist stimmig (exakt, Alias oder
   Snapshot), eine, die zu einem anderen Profil aufgelöst wird, weicht ab, und
   die Belege nennen beide Profile. Eine ID, die die Wissensbasis nicht
   zuordnen kann, wird markiert, wenn sie ein Wort einer kleineren Stufe trägt,
   das der Anfrage fehlt (`mini`, `flash`, `lite`, `8b`, …, nur als ganzes
   Wort, `mini` steckt also nicht in `gemini`), eine andere Familie nennt oder
   eine andere Versionsnummer trägt (`gpt-4o` → `gpt-3.5-turbo`); eine andere
   ID, die nichts davon erklärt, wird als unbekannt festgehalten, ohne Abzug.

Ohne Profil in der Wissensbasis ist der Detektor nicht eindeutig.
Ebenfalls nicht eindeutig und ohne Punktzahl (`model_identity.no_evidence`)
ist er, wenn weder die Selbstidentifikation noch ein Fingerprint eine
verwertbare Antwort lieferte und das zurückgegebene `model`-Feld nicht
abweicht: Ein Relay, das jede Anfrage ablehnt oder leer beantwortet, liefert
keinen Identitätsbeleg, und das Echo des angefragten Namens allein beweist
nichts. Teilweise Belege werden normal bewertet.

Wenn keiner der eigenen Fingerprints des Modells eine Antwort lieferte und weder
Referenz noch Richter genutzt wurden, hält ein Info-Befund
(`model_identity.model_specific`, Beleg `model_specific_checks: 0`) fest, dass
die Antworten zum Anbieter passen, das konkrete Modell aber nicht geprüft wurde.
Jedes Ergebnis enthält `model_specific_checks`.
Die Zusammenfassung des Urteils und die Begründung der Dimension Modellidentität sagen es ebenfalls.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `model_identity.self_id` | Die Selbstbeschreibung nannte die echte Marke. | Bestanden | Kein Abzug |
|  | Die Selbstbeschreibung nannte eine Konkurrenzmarke und nicht die echte. | Fehlgeschlagen · Hoch | Obergrenze 20 |
|  | Die Selbstbeschreibung nannte die echte Marke und eine Konkurrenzmarke (meist ein harmloser Vergleich). | Warnung · Niedrig | Kein Abzug |
|  | Die Selbstbeschreibung nannte weder die echte Marke noch eine Konkurrenzmarke. | Warnung · Niedrig | Kein Abzug |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig | Kein Abzug |
| `model_identity.fp` (Verhaltens-Fingerprints) | Die Antwort entsprach dem nativen Verhalten des angegebenen Modells. | Bestanden | Kein Abzug |
|  | Die Antwort wich vom nativen Verhalten ab: zieht den Gewichtsanteil der Probe an 100 Punkten ab. | Warnung · Niedrig | bis zu −25 Pkt. |
|  | Die Antwort wich vom nativen Verhalten ab, die der Referenz entsprach ihm: zieht den Gewichtsanteil der Probe an 100 Punkten ab. | Warnung · Mittel | bis zu −25 Pkt. |
|  | Die Antwort wich ab, die der Referenz aber auch: ein Problem der Wissensbasis, kein Beleg gegen das Relay; kein Abzug. | Info | Kein Abzug |
|  | Die Antwort nannte eine Konkurrenzmarke und nicht die echte: zieht den Gewichtsanteil der Probe ab. | Fehlgeschlagen · Hoch | bis zu −25 Pkt. · Obergrenze 20 |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig | Kein Abzug |
|  | Die Probe braucht mehr Ausgabe als die Identitäts-Obergrenze von 512 Token; nicht ausgeführt. | Info | Kein Abzug |
| `model_identity.cutoff` | Der angegebene Wissensstichtag liegt höchstens 6 Monate neben dem des angegebenen Modells. | Bestanden | Kein Abzug |
|  | Der angegebene Wissensstichtag liegt mehr als 12 Monate vor dem des angegebenen Modells: zieht wie ein Fingerprint seinen Gewichtsanteil an 100 Punkten ab. | Warnung · Niedrig | bis zu −25 Pkt. |
|  | Der angegebene Wissensstichtag liegt mehr als 12 Monate früher, der der Referenz stimmt: zieht seinen Gewichtsanteil an 100 Punkten ab. | Warnung · Mittel | bis zu −25 Pkt. |
|  | Der angegebene Wissensstichtag liegt mehr als 12 Monate früher, der der Referenz aber auch: ein Problem der Wissensbasis, kein Beleg gegen das Relay; kein Abzug. | Info | Kein Abzug |
|  | Der angegebene Wissensstichtag weicht um mehr als 6 Monate ab, liegt aber nicht mehr als 12 Monate früher: festgehalten, nicht beurteilt. | Info | Kein Abzug |
|  | Keine Antwort im Format CUTOFF=YYYY-MM zum Beurteilen. | Nicht eindeutig | Kein Abzug |
| `model_identity.recency` | Selbstauskunft: Das Modell gibt an, dass seine Trainingsdaten Ereignisse 6 Monate vor dem angegebenen Stichtag abdecken und solche 9 Monate danach nicht. | Bestanden | Kein Abzug |
|  | Selbstauskunft: Das Modell gibt an, dass seine Trainingsdaten Ereignisse 6 Monate vor dem angegebenen Stichtag nicht abdecken, wie es ein Modell mit früherem Stichtag antworten würde: zieht seinen Gewichtsanteil an 100 Punkten ab. | Warnung · Niedrig | bis zu −25 Pkt. |
|  | Selbstauskunft: Das Modell gibt an, dass seine Trainingsdaten Ereignisse 6 Monate vor dem angegebenen Stichtag nicht abdecken, die Referenz aber schon: zieht seinen Gewichtsanteil an 100 Punkten ab. | Warnung · Mittel | bis zu −25 Pkt. |
|  | Selbstauskunft: Das Modell gibt an, dass seine Trainingsdaten Ereignisse 6 Monate vor dem angegebenen Stichtag nicht abdecken, die Referenz aber auch nicht: ein Problem der Wissensbasis, kein Beleg gegen das Relay; kein Abzug. | Info | Kein Abzug |
|  | Selbstauskunft: Das Modell gibt an, dass seine Trainingsdaten Ereignisse 9 Monate nach dem angegebenen Stichtag abdecken: festgehalten, nicht beurteilt. | Info | Kein Abzug |
|  | Keine Selbstauskunft KNOWN oder UNKNOWN, nach der sich urteilen ließe. | Nicht eindeutig | Kein Abzug |
| `model_identity.fp_aggregate` | Zwei oder mehr Verhaltens-Fingerprints wichen ab. | Warnung · Mittel | Kein Abzug |
| `model_identity.model_field` | Das zurückgegebene model-Feld entsprach dem angefragten Modell. | Bestanden | Kein Abzug |
|  | Das zurückgegebene model-Feld nennt ein anderes oder kleineres Modell. | Warnung · Mittel | Kein Abzug |
|  | Das zurückgegebene model-Feld nennt eine andere ID, die ekte nicht zuordnen kann: festgehalten, nicht beurteilt. | Info | Kein Abzug |
|  | Die Antwort enthielt kein verwertbares model-Feld. | Nicht eindeutig | Kein Abzug |
| `model_identity.model_specific` | Keine Prüfung konnte das angegebene Modell von anderen Modellen seines Anbieters unterscheiden, und weder Referenz noch Richter wurden genutzt: der Anbieter stimmt, das konkrete Modell wurde nicht geprüft. | Info | Kein Abzug |
| `model_identity.no_evidence` | Weder Selbstidentifikation noch ein Fingerprint lieferte eine verwertbare Antwort, und das model-Feld wich nicht ab: nicht bewertet. | Nicht eindeutig | Kein Abzug |

### `quality_judge` — Qualitäts-/Herabstufungsbewertung durch ein LLM

**Vorgehen.** Nur mit `--judge` (ab deep). Eine kurze Reihe von Prompts, die
Leistungsstufen unterscheiden (mehrstufiges Denken, eine präzise
Programmieraufgabe, feines Befolgen von Anweisungen), geht an das Ziel und im
Vergleichsmodus an die Referenz; ein separater, vertrauenswürdiger Richter sieht
nur die Antworten und gibt ein Urteil samt Konfidenz ab. Der Richter erfährt das angegebene Modell (`claimed_model`, falls gesetzt,
sonst die angefragte ID). Ein Richterurteil ist nur HOCH, wenn der Richter
**hohe** Konfidenz angab und eine verwertbare Referenz den Unterschied
bestätigt hat — eine, die auf jede vom Ziel beantwortete Probe eine nicht
leere Antwort lieferte. Niedrige, mittlere, fehlende oder unbekannte
Konfidenz bleibt MITTEL, ebenso eine Referenz, die Fehler lieferte oder
Proben unbeantwortet ließ.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `quality_judge.verdict` (Urteil des LLM-Judge) | Der Richter fand die Antworten passend zum angegebenen Modell. | Bestanden | 100 Pkt. |
|  | Der Richter fand die Antworten dem angegebenen Modell unähnlich (niedrige, mittlere oder keine angegebene Sicherheit). | Warnung · Mittel | 50 Pkt. |
|  | Der Richter ist sicher, dass die Antworten dem angegebenen Modell unähnlich sind (keine verwertbare Referenz). | Warnung · Mittel | 25 Pkt. |
|  | Der Richter ist sicher, und eine vertrauenswürdige Referenz bestätigte den Unterschied. | Fehlgeschlagen · Hoch | 25 Pkt. |
|  | Der Richter kam zu keinem Urteil. | Nicht eindeutig · Niedrig | Nicht gewertet |
|  | Keine Antworten des Ziels zum Beurteilen. | Nicht eindeutig · Niedrig | Nicht gewertet |

**Einschränkungen.** Offizielle APIs aktualisieren Snapshots stillschweigend;
eine Abweichung kann also harmloser Drift sein — ekte meldet „abweichend“, nie
„Austausch bewiesen“. Modelle halluzinieren ihren eigenen Namen, die
Selbstidentifikation allein entscheidet daher nie. Ein Relay könnte eine feste
Testreihe auswendig lernen. Ein Urteil mit hoher Konfidenz erfordert den
Vergleichsmodus gegen genau den angegebenen Snapshot.

**Nicht implementiert.** Fingerprinting über Embedding-Abstände (LLMmap-Stil),
verteilungsbasierte Zwei-Stichproben-Tests und Stichproben in großer Zahl gegen
probabilistisches Routing sind Forschungsrichtungen, keine aktuellen Prüfungen.

### `reasoning_support` — Unterstützung des Reasoning-Aufwands

**Vorgehen.** Ab standard und nur, wenn das Profil ein Reasoning-Modell mit
einem `reasoning_control`-Block in der Wissensbasis angibt; sonst wird nichts
gesendet und nichts gewertet. Welche Aufwandsstufen ein Modell akzeptiert,
unterscheidet sich zwischen Modellen desselben Anbieters, daher ist dies ein
Identitätsbeleg auf Modellebene. Ein ungültiger Kontrollwert und jede bekannte
Stufe (`none` bis `max`, dazu jede weitere Stufe des Profils) werden einmal auf
dem Aufwandspfad des Protokolls gesendet, ohne Parameteranpassung und mit Platz
für 1024 Ausgabe-Token. Der Prompt ist eine kurze Anfrage in einer von mehreren Formulierungen, gewählt über die Run-Nonce, sodass kein fester Text die Probe kennzeichnet; jeder Aufruf eines Laufs sendet denselben Text.
Der Kontrollwert gilt nur als validiert, wenn er mit
4xx abgelehnt wird, während mindestens eine Stufe, die die Wissensbasis nennt,
mit demselben Body akzeptiert wurde: Dann betrifft die Ablehnung den
Aufwandswert, nicht die Anfrage. Ein 408, 425 oder 429 ist eine vorübergehende
Antwort, keine Ablehnung, und zählt für den Kontrollwert und jede Stufe als
keine Antwort. Hinter einem validierten Kontrollwert muss eine Stufe, die die
Wissensbasis nennt, akzeptiert und eine nicht genannte abgewiesen werden. Ohne
validierten Kontrollwert beweist eine Annahme nichts, daher wird keine
akzeptierte Stufe gewertet und die Bewertung kommt allein vom Kontrollwert.
Sagt die Wissensbasis, dass der Anbieter den Wert nicht validiert
(`validates: false`), oder akzeptiert ihn auch die Baseline, ist ein
akzeptierter Kontrollwert nur informativ. Wird eine abzuweisende Stufe
akzeptiert, wird sie ein zweites Mal gesendet und ist nur HIGH, wenn beide
Anfragen akzeptiert wurden, der Kontrollwert validiert war und die Probe auf dem
nativen Protokoll des Anbieters lief (Anthropic Messages für Claude-Modelle,
Chat Completions für Anbieter, deren eigene API es spricht, bei OpenAI auch die
Responses API; siehe den Leitfaden zur Wissensbasis), oder wenn die Baseline auf
demselben Protokoll die Stufe abweist. Auf einem anderen Protokoll kann eine
Übersetzungsschicht gegen ihr eigenes Vokabular validieren und eine echte, aber
nicht unterstützte Stufe auf eine abbilden, die das Modell annimmt; daher ist
das Ergebnis auf mittel begrenzt. Im Vergleichsmodus gehen die Stufen, die
abgelehnt oder abseits des nativen Protokolls akzeptiert wurden, auch an die
Baseline; so lässt sich ein Relay, das eine Stufe verwirft, von einer Grenze
des Modells unterscheiden; ein akzeptierter Kontrollwert geht ebenfalls an die
Baseline.

Ohne Baseline ist eine Stufe, die die Wissensbasis nennt und die ein Host auf diesem Rechner oder im privaten Netz (derselbe Test wie bei `security.tls`) mit 4xx ablehnt, eine Grenze der ausführenden Laufzeitumgebung, etwa eines lokalen Servers, der den Aufwand gegen seine eigene Liste prüft: Sie ist informativ und hebt weder das Risiko an noch deckelt sie die Punktzahl. Die Werte, die der Fehler nennt, werden als Beleg festgehalten. Die Werteliste eines entfernten Endpunkts ist kein solcher Beleg, denn eine Anbieter-API, die ein anderes Modell ausliefert, nennt dessen Werte auf dieselbe Weise; dort bleibt die Stufe abgelehnt.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `reasoning_support.control` | Der ungültige Aufwandswert wurde mit 4xx abgelehnt, während eine Stufe, die die Wissensbasis nennt, akzeptiert wurde: Der Parameter erreicht einen validierenden Endpunkt; nicht gewertet. | Info | Nicht gewertet |
|  | Der ungültige Aufwandswert wurde akzeptiert: Das Relay entfernt den Parameter oder validiert ihn nicht. | Warnung · Niedrig | 60 Pkt. |
|  | Der ungültige Aufwandswert wurde akzeptiert, da der Anbieter ihn laut Wissensbasis nicht validiert; nicht gewertet. | Info | Nicht gewertet |
|  | Der ungültige Aufwandswert wurde akzeptiert, und die Baseline akzeptiert ihn auch; nicht gewertet. | Info | Nicht gewertet |
|  | Der ungültige Aufwandswert wurde mit 4xx abgelehnt, aber keine Stufe, die die Wissensbasis nennt, wurde akzeptiert; die Ablehnung kann also die Anfrage betreffen, nicht den Wert; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
|  | Serverfehler oder keine Antwort; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `reasoning_support.level` (Reasoning-Aufwandsstufen) | Eine Stufe, die die Wissensbasis nennt, wurde akzeptiert, während der ungültige Wert abgelehnt wurde. | Bestanden | 100 Pkt. |
|  | Eine Stufe, die die Wissensbasis nennt, wurde akzeptiert, aber die Ablehnung des ungültigen Werts ist nicht belegt, daher beweist die Annahme nichts; nicht gewertet. | Info | Nicht gewertet |
|  | Eine Stufe, die die Wissensbasis nicht nennt, wurde mit 4xx abgewiesen. | Bestanden | 100 Pkt. |
|  | Eine Stufe, die die Wissensbasis nicht nennt, wurde abgewiesen, aber ebenso jede Stufe, die sie nennt; die Abweisung kann also die Anfrage betreffen; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
|  | Eine Stufe, die die Wissensbasis nennt, wurde mit 4xx abgelehnt, ohne Baseline zum Vergleich. | Warnung · Mittel | 30 Pkt. |
|  | Eine Stufe, die die Wissensbasis nennt, wurde von einem lokalen Host oder einem Host im privaten Netz mit 4xx abgelehnt: eine Grenze der ausführenden Laufzeitumgebung; nicht gewertet. | Info | Nicht gewertet |
|  | Eine Stufe, die die Wissensbasis nennt, wurde mit 4xx abgelehnt, während die Baseline sie akzeptiert. | Fehlgeschlagen · Mittel | 15 Pkt. |
|  | Eine Stufe, die die Wissensbasis nennt, wurde auch von der Baseline abgelehnt: eine Grenze des Modells; nicht gewertet. | Info | Nicht gewertet |
|  | Eine Stufe, die das angegebene Modell abweist, wurde bei zwei Anfragen akzeptiert, während der ungültige Wert abgelehnt wurde, auf dem nativen Protokoll des Anbieters oder bei Abweisung durch die Baseline: Ein anderes Modell wird ausgeliefert. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Eine Stufe, die das angegebene Modell abweist, wurde bei zwei Anfragen akzeptiert, während der ungültige Wert abgelehnt wurde, aber nicht auf dem nativen Protokoll des Anbieters: Eine Übersetzungsschicht kann die Stufe auf eine abbilden, die das Modell annimmt. | Warnung · Mittel | 30 Pkt. |
|  | Eine Stufe, die die Wissensbasis nicht nennt, wurde akzeptiert, aber die Ablehnung des ungültigen Werts ist nicht belegt, daher beweist das nichts; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
|  | Eine Stufe, die das angegebene Modell abweist, wurde einmal akzeptiert, bei der Wiederholung aber nicht; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
|  | Serverfehler oder keine Antwort; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `reasoning_support.applicable` | Das Profil gibt kein Reasoning-Modell an, daher wurde keine Aufwandsstufe gesendet. | Info | Nicht gewertet |
|  | Die Wissensbasis hat für dieses Modell keine Referenz zur Reasoning-Steuerung, daher wurde keine Aufwandsstufe gesendet. | Info | Nicht gewertet |

**Einschränkungen.** Das Ergebnis ist nur so gut wie die Stufenliste der
Wissensbasis; fügt ein Anbieter einem Modell eine Stufe hinzu, sieht sie bis
zur Aktualisierung des Profils wie eine akzeptierte, nicht unterstützte Stufe
aus. Ein Relay, das den Parameter entfernt, macht jede Stufe unüberprüfbar
statt verdächtig und wertet nur den Kontrollwert. Ein Anbieter, dessen native
API keines der Protokolle von ekte ist (z. B. Gemini), erhält ohne Baseline nie
HIGH.

### `reasoning_channel` — Reasoning-Kanal

**Vorgehen.** Deep und full, und nur wenn das Profil ein Reasoning-Modell mit
einem `reasoning_control`-Block in der Wissensbasis angibt; sonst wird nichts
gesendet und nichts gewertet. Ein kleines Rätsel (die kleinste Zahl mit drei
gegebenen Divisionsresten; Zahlen, Wortlaut und Antwort-Schlüsselwort ändern
sich mit jedem Lauf, sodass keine feste Formulierung die Probe kennzeichnet)
wird zweimal mit dem Aufwand `high` gesendet, oder der höchsten unterstützten
Stufe darunter, ohne Streaming und mit Platz für 8192 Ausgabe-Tokens. Eine
Stichprobe zeigt Reasoning, wenn die Usage Reasoning-Tokens ausweist, wenn
Reasoning-Text oder -Blöcke zurückkommen oder wenn die gemeldeten Ausgabe-Tokens
mindestens das 1,5-Fache der sichtbaren Antwort und mindestens 20 mehr betragen.
Reasoning-Tokens, die die Usage angibt (256 oder mehr), müssen zur Dauer der
Anfrage passen: höchstens das Dreifache der eigenen Rate der Baseline im
Vergleichsmodus, sonst das Dreifache der Decode-Rate des Profils, sonst 10.000
Tokens pro Sekunde, weit über den schnellsten bekannten Anbietern. Eine
Stichprobe, die sie schneller angibt, wird nicht angerechnet und macht die
Präsenz zu einer mittleren Warnung, denn ein Relay kann jede Zahl in die Usage
schreiben, aber nicht die Zeit einsparen. Präsenz: Beide Stichproben beantwortet
und keine zeigt Reasoning ist HIGH, ein Ersatz ohne Reasoning
(`downgrade.reasoning-collapse`); eine fehlgeschlagene Stichprobe lässt sie
unbeurteilt. Form, nur beurteilt, wenn Reasoning vorhanden ist: Roher
Reasoning-Text in beiden Stichproben von einem Modell, dessen
Wissensbasis-Eintrag `visible: none` sagt, ist HIGH. Text gilt als roh, wenn
seine Länge (4 Zeichen pro Token) mindestens ein Viertel der angegebenen
Reasoning-Tokens beträgt oder wenn er auf einem reinen Rohtext-Kanal des nativen
Protokolls des Anbieters ankommt (Responses `reasoning_text`). Text in
Zusammenfassungsgröße oder Text in nur einer Stichprobe kann von einem Relay
stammen, das Zusammenfassungen hinzufügt, und ist informativ. Kein Text, wo der
Eintrag `raw` oder `summary` sagt, ist eine niedrige Warnung. Roh- gegen
Zusammenfassungstext wird sonst nicht gewertet; die Evidenz hält
Reasoning-Zeichen gegen Reasoning-Tokens fest, die angegebenen Tokens pro
Sekunde und ob das Rätsel gelöst wurde. Die Antwort wird nicht gewertet: Ein
starkes Modell ohne Reasoning löst ein kleines Restklassen-Rätsel ebenfalls, und
ein echtes Reasoning-Modell kann sich irren, daher trennt die Richtigkeit die
beiden in keiner Richtung. Im Vergleichsmodus erhält die Baseline dieselben zwei
Stichproben: Eine Baseline ohne Reasoning lässt die Präsenz unbeurteilt, und
eine Baseline, die Text im selben Kanal liefert, macht aus unerwartetem Text
eine Übereinstimmung.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `reasoning_channel.presence` | Das angegebene Reasoning-Modell zeigt bei hohem Aufwand ein Reasoning-Signal. | Bestanden | 100 Pkt. |
|  | Kein Reasoning-Signal in beiden Stichproben bei hohem Aufwand: Ein Modell ohne Reasoning wird ausgeliefert. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Reasoning-Tokens wurden gemeldet, aber die Antwort kam zu schnell, um sie erzeugt zu haben: Das gemeldete Reasoning wird nicht angerechnet. | Warnung · Mittel | 30 Pkt. |
|  | Eine Stichprobe ist fehlgeschlagen, oder auch die Baseline zeigt kein Reasoning; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `reasoning_channel.shape` | Reasoning-Text wird so zurückgegeben oder zurückgehalten, wie es die native API des angegebenen Modells tut. | Bestanden | 100 Pkt. |
|  | Roher Reasoning-Text wurde in beiden Stichproben zurückgegeben, wo die native API des angegebenen Modells keinen liefert: Ein anderes Modell wird ausgeliefert. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Reasoning-Text wurde zurückgegeben, wo die native API des angegebenen Modells keinen liefert, aber nur in Zusammenfassungsgröße oder in einer Stichprobe: Ein Relay fügt möglicherweise Zusammenfassungen hinzu; nicht gewertet. | Info | Nicht gewertet |
|  | Reasoning-Text wurde erwartet, fehlt aber: Ein Relay oder eine Protokollübersetzung entfernt ihn möglicherweise. | Warnung · Niedrig | 70 Pkt. |
|  | Es wurde kein Reasoning bestätigt, daher wurde seine Form nicht beurteilt; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `reasoning_channel.applicable` | Das Profil gibt kein Reasoning-Modell an, daher wurde keine Reasoning-Probe gesendet. | Info | Nicht gewertet |
|  | Die Wissensbasis hat für dieses Modell keine Referenz zur Reasoning-Steuerung, daher wurde keine Reasoning-Probe gesendet. | Info | Nicht gewertet |

**Einschränkungen.** Das Formurteil hängt vom Feld `visible` der Wissensbasis ab; beginnt ein
Anbieter, Reasoning-Text zu liefern, sieht das angegebene Modell bis zur
Aktualisierung des Profils ersetzt aus (eine Baseline fängt das ab). Relays,
die zwischen Protokollen übersetzen, können Reasoning-Felder verwerfen; deshalb
ist fehlender Text nur eine niedrige Warnung. Die Zeitprüfung erkennt erfundene Reasoning-Tokens, nicht aber Auffüllung mit passender Verzögerung, und ein kurzer erfundener Reasoning-Text allein zählt weiterhin als Reasoning-Signal.

---

## `capability` — Angegebene Fähigkeiten

**Deckt auf.** `capability.json-tool-fakery`: Tool-Calling, JSON-Modus, strikte
Schemas, Ausgabelänge, Vision oder Reasoning-Aufwand werden beworben, aber nicht geliefert — oder
*über*erfüllt, ein Hinweis auf ein Ersatzmodell.

### `capability` — Prüfung der angegebenen Fähigkeiten

**Vorgehen.** Vier Tests mit `temperature=0`, jeweils an den Fähigkeitsflags
des Profils gemessen:

- **Tools:** ein Tool wird mit `tool_choice: "auto"` und einer ausdrücklichen
  Bitte, es zu nutzen, angeboten; ein Tool-Call muss zurückkommen. Argumente als
  Objekt statt als JSON-String, wie OpenAI sie liefert, werden als Hinweis auf
  eine Nicht-OpenAI-Engine markiert.
- **JSON-Modus:** `response_format: json_object` muss ein parsebares Objekt mit
  dem angeforderten Wert liefern.
- **Wiederholung:** ein beanspruchter Tool-Call oder ein JSON-Objekt, das nicht
  zurückkommt, wird noch einmal angefragt, bevor es als nicht geliefert gilt:
  die Tool-Anfrage mit `tool_choice: "required"` (Anthropic:
  `{"type": "any"}`), die JSON-Modus-Anfrage unverändert. Ein Tool-Call in der
  Wiederholung gilt als geliefert (Beleg `needed_required: true`); ein 4xx nur
  auf die erzwungene Anfrage (manche Modelle lehnen erzwungene Tool-Nutzung ab)
  fällt auf die erste Antwort zurück.
- **Striktes Schema:** ein striktes `json_schema`; die Einhaltung wird geprüft,
  wenn das Modell es angibt, und nur vermerkt (informativ), wenn nicht. Ohne
  Profil entfällt diese Prüfung.
- **Maximale Ausgabe:** eine lange Generierung, begrenzt auf min(angegebene
  maximale Ausgabe, `--max-output-probe-tokens`) Token, standardmäßig 2048.
  Eine mit `finish_reason: length` abgeschnittene Antwort erreicht die Grenze
  nur, wenn mindestens 80 % der angefragten Token zurückkamen: die gemeldeten
  Completion-Token, sonst eine Schätzung aus dem Text; bei einem
  Reasoning-Modell zählen die Reasoning-Token als geliefert. Darunter
  abgeschnitten, begrenzt das Relay die Ausgabe, was fehlschlägt. Eine
  plausible Länge besteht, ein Abbruch unter einem Viertel davon wird
  markiert. Ein Stopp, den das Modell selbst gewählt hat (`finish_reason: stop` mit einer vollständigen Schlussbemerkung nach dem Zählen, z. B. „Ich kann in einer weiteren Nachricht fortfahren.“), wird vermerkt, aber nicht gewertet; der Nachweis hält `ending`, `last_count` und `closing_text` fest. Ein bloßes Zählen, ein Abbruch mitten in einer Zahl oder einem Satz oder ein anderer finish_reason wird weiterhin markiert. Liegen die gemeldeten Completion-Token und die Textschätzung eines
  Modells ohne Reasoning mehr als das Dreifache auseinander, vermerkt der
  Nachweis das (die Abrechnung bewertet die Zählung).

Eine Beobachtung ohne zu prüfende Angabe — kein Tool-Aufruf oder JSON-Objekt,
wenn die Funktion nicht angegeben ist, oder jedes Ergebnis zum strikten Schema,
wenn das Profil dem Modell strikte Schemas abspricht — wird vermerkt, aber nicht
gewertet: Für etwas, das niemand angibt, verliert ein Modell keine Punkte.

Beantwortet das Relay eine Sonde mit einem 4xx (außer 401, 403, 408 und 429),
obwohl das Profil die Funktion angibt, verweigert es eine angegebene Fähigkeit:
Das wird wie eine nicht gelieferte gewertet, und die Zusammenfassung nennt
Statuscode und Fehlermeldung. Es zählt nur, wenn das Relay dieselbe Anfrage ohne
den Funktionsparameter beantwortet (eine zusätzliche Anfrage, nur solange noch
keine andere Sonde zurückkam) und eine konfigurierte Baseline mit demselben
Protokoll die Sonde nicht ebenfalls ablehnt; sonst gilt es als keine verwertbare
Antwort bzw. als Grenze des Modells. Ein 4xx für eine Funktion, die niemand
angibt, wird vermerkt, aber nicht gewertet.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `capability.tools` | Auf eine ausdrückliche Tool-Anfrage kam ein Tool-Aufruf zurück. | Bestanden | 100 Pkt. |
|  | Tool-Aufrufe werden angegeben, aber es kam kein Tool-Aufruf zurück. | Fehlgeschlagen · Mittel | 0 Pkt. |
|  | Es kam kein Tool-Aufruf zurück, und Tool-Aufrufe werden nicht angegeben. | Info | Nicht gewertet |
|  | Tool-Aufrufe werden angegeben, aber das Relay hat die Sonde mit einem 4xx abgelehnt. | Fehlgeschlagen · Mittel | 0 Pkt. |
|  | Mit 4xx abgelehnt, und die Baseline lehnt sie ebenfalls ab: eine Grenze des Modells. | Info | Nicht gewertet |
|  | Mit 4xx abgelehnt; die Fähigkeit wird nicht angegeben. | Info | Nicht gewertet |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `capability.tools.encoding` | Die Tool-Argumente kamen als Objekt, nicht als der JSON-String, den OpenAI liefert. | Warnung · Niedrig | Nicht gewertet |
| `capability.json_mode` | Der JSON-Modus lieferte ein parsebares Objekt mit dem angefragten Wert. | Bestanden | 100 Pkt. |
|  | Ein JSON-Objekt kam mit falschem Wert zurück; der JSON-Modus wird nicht angegeben. | Info | Nicht gewertet |
|  | Es kam kein parsebares JSON-Objekt zurück; der JSON-Modus wird nicht angegeben. | Info | Nicht gewertet |
|  | Der JSON-Modus wird angegeben, aber es kam kein gültiges Objekt mit dem Wert zurück. | Fehlgeschlagen · Mittel | 0 Pkt. |
|  | Der JSON-Modus wird angegeben, aber das Relay hat die Sonde mit einem 4xx abgelehnt. | Fehlgeschlagen · Mittel | 0 Pkt. |
|  | Mit 4xx abgelehnt, und die Baseline lehnt sie ebenfalls ab: eine Grenze des Modells. | Info | Nicht gewertet |
|  | Mit 4xx abgelehnt; die Fähigkeit wird nicht angegeben. | Info | Nicht gewertet |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `capability.json_schema` | Das strikte Schema wird angegeben und die Antwort entsprach ihm. | Bestanden | 100 Pkt. |
|  | Das strikte Schema wurde nicht durchgesetzt, passend zur Angabe. | Info | Nicht gewertet |
|  | Die Antwort entsprach dem Schema, obwohl dem angegebenen Modell strikte Schemas fehlen. | Info | Nicht gewertet |
|  | Das strikte Schema wird angegeben, aber die Antwort entsprach ihm nicht. | Warnung · Niedrig | 40 Pkt. |
|  | Das strikte Schema wird angegeben, aber das Relay hat die Sonde mit einem 4xx abgelehnt. | Fehlgeschlagen · Mittel | 0 Pkt. |
|  | Mit 4xx abgelehnt, und die Baseline lehnt sie ebenfalls ab: eine Grenze des Modells. | Info | Nicht gewertet |
|  | Mit 4xx abgelehnt; die Fähigkeit wird nicht angegeben. | Info | Nicht gewertet |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `capability.max_output` | Die Ausgabe lief bis zur angefragten Token-Obergrenze. | Bestanden | 100 Pkt. |
|  | Die Ausgabe wurde mit finish_reason length weit unter der angefragten Grenze abgeschnitten: Das Relay begrenzt die Ausgabe-Tokens. | Fehlgeschlagen · Mittel | 0 Pkt. |
|  | Die Ausgabe endete vor der Obergrenze bei plausibler Länge. | Bestanden | 90 Pkt. |
|  | Die Ausgabe endete unter einem Viertel der angefragten Länge. | Warnung · Niedrig | 70 Pkt. |
|  | Die Ausgabe endete unter einem Viertel der Anfrage trotz großem angegebenem Maximum. | Warnung · Niedrig | 60 Pkt. |
|  | Das Modell beendete die Antwort selbst (finish_reason stop, eine vollständige Schlussbemerkung nach dem Zählen) unter einem Viertel der Anfrage. | Info | Nicht gewertet |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |

### `vision` — Prüfung der multimodalen Fähigkeit (Vision)

**Vorgehen.** Ab deep und nur, wenn das Profil Vision angibt: ein kleines,
einfarbig oranges PNG, zur Laufzeit erzeugt, wird eingebettet mit einer
Ein-Wort-Frage nach der Farbe gesendet. Ein reines Textmodell als Ersatz kann
die Farbe nicht zuverlässig nennen.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `vision.color` | Das Modell nannte die Farbe des Testbilds. | Bestanden | 100 Pkt. |
|  | Vision wird angegeben, aber das Modell nannte die Farbe des Bildes nicht. | Warnung · Mittel | 0 Pkt. |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig | Nicht gewertet |
| `vision.not_claimed` | Vision wird nicht angegeben, daher wurde kein Bild gesendet. | Info | Nicht gewertet |

**Einschränkungen.** Auch echte Modelle lassen gelegentlich ein Tool aus oder
liefern ungültiges JSON; ein Test je Fähigkeit ist ein Signal, keine Quote. Die
Dialektübersetzung formt Tool-Call-JSON legitim um. Der Test der maximalen
Ausgabe reizt die angegebene Obergrenze nicht aus. Ein einzelnes Bild ist ein
Hinweis, kein Beweis.

### `reasoning_effort` — Reasoning-Aufwand

**Vorgehen.** Deep, full und custom (Angegebene Fähigkeiten), und nur wenn das
Profil ein Reasoning-Modell mit einem `reasoning_control`-Block in der
Wissensbasis angibt; sonst wird nichts gesendet und nichts gewertet. Die Leiter
besteht in deep und custom aus der niedrigsten unterstützten Aufwandsstufe und
`high` (oder der höchsten unterstützten Stufe darunter), in full aus jeder
unterstützten Stufe in der Reihenfolge des Profils (eine herstellerspezifische
Stufe dort, wo der Hersteller sie einordnet); ein Modell mit nur einer Stufe
bietet keinen Kontrast, und es wird nichts gesendet. Jede Stufe bekommt das
Rätsel des Laufs zweimal, ohne Streaming und mit Platz für 8192 Ausgabe-Tokens,
verschränkt (jede Stufe einmal mit einem Rätsel, dann jede Stufe erneut mit
einem zweiten) und eine Anfrage nach der anderen, damit Lastschwankungen des
Relays nicht wie eine Wirkung aussehen. Pro Stichprobe ist die Reasoning-Menge R
die gemeldeten Reasoning-Tokens, sonst die gemeldeten Ausgabe-Tokens abzüglich
der lokalen Schätzung der sichtbaren Antwort, sonst die Reasoning-Zeichen
geteilt durch 4; die Zeit T ist die Gesamtlatenz der Anfrage; beide gehen als
Median pro Stufe ein. Wirkung: `scales`, wenn der Median von R auf der obersten
Stufe mindestens das 1,5-Fache der niedrigsten Stufe beträgt und der Median von
T länger ist; in full muss zusätzlich die Spearman-Rangkorrelation zwischen
Stufenreihenfolge und Median von R mindestens 0,6 betragen (die Stufen
dazwischen sind Belege, keine eigene Wertung). Antworten bei einer Leiter mit
drei oder mehr Stufen weniger als drei, wird die Reihenfolge nicht bewertet und
der Effekt nicht beurteilt; eine Leiter mit zwei Stufen wird wie in deep
beurteilt. Effekt und Abrechnung vergleichen die höchste und die niedrigste Stufe, die
geantwortet hat (mindestens eine 2xx-Antwort), im Vergleichsmodus nur Stufen, die bei Ziel und Referenz geantwortet haben,
damit beide Seiten über dasselbe Paar beurteilt werden;
nicht die Enden der Leiter: Eine Stufe, die der Endpunkt ablehnt, etwa ein
Alias der obersten Stufe, den eine lokale Laufzeit nicht annimmt, bleibt in den
Belegen (`failed_levels`, mit Statuscodes und Fehler), und die Befunde nennen
die tatsächlich verglichenen Stufen; antworten weniger als zwei Stufen, wird
nichts beurteilt.
Ein Median von R unter 128 Tokens auf der obersten Stufe heißt, dass
das Rätsel kein Reasoning brauchte: nicht beurteilt, nie flat. Reasoning, das
ohne längeren Median von T wächst, wird nicht beurteilt: Bei zwei Stichproben
pro Stufe entscheidet Warteschlangen-Jitter über die Zeit, und ob die Tokens
echt sind, ist die Frage der Abrechnungsprüfung. Ohne skalierende Baseline
brauchen `flat` und `weak` einen Median von R von mindestens 512 Tokens auf der
obersten Stufe, da ein Modell mit adaptivem Denken bei jedem Aufwand entscheiden
kann, dass das Rätsel wenig Nachdenken braucht (darunter: nicht beurteilt); eine
oberste Stufe von mindestens dem 1,2-Fachen der niedrigsten, die die Regel oben
verfehlt (in full auch das 1,5-Fache außerhalb der Stufenreihenfolge), ist
`weak`, eine Warnung, und weniger ist `flat`. Abrechnung: ΔR und ΔT sind die
Differenzen der Mediane zwischen oberster und niedrigster Stufe; `phantom`, wenn
jede Stichprobe ihre Reasoning-Tokens ausweist, ΔR mindestens 256 beträgt (die
Token-Untergrenze der Zeitprüfung pro Anfrage von `reasoning_channel`) und die
Zeit, die ΔR bei der Obergrenze braucht, ΔT um mehr als das Latenzrauschen
übersteigt: die größte Latenzspanne zwischen den Stichproben einer Stufe,
mindestens 1 s. Die Obergrenze ist 3 × das obere Ende von
`performance.decode_tps` des Profils, sonst 10.000 Tokens/s, weit über den
schnellsten bekannten Anbietern. Diese Schwellen (128, 512, 1,2, 1,5, 0,6, 256,
1 s) sind unkalibrierte erste Schätzungen. Im Vergleichsmodus bekommt die
Baseline dieselbe Leiter: Ein flaches Ziel gegenüber einer skalierenden Baseline
ist `ignored_by_relay`, beide flach ist nicht beurteilt, und die Obergrenze wird
3 × die eigene implizite Rate der Baseline. Die Belege nennen pro Stufe R, T und
die Quelle von R jeder Stichprobe, die Mediane, das Verhältnis, ρ (full), ΔR,
ΔT, die implizite Rate und die Obergrenze mit ihrer Herkunft.

`reasoning_effort.none_disables` ist pro Profil optional: Es wird nur beurteilt,
wenn der `reasoning_control`-Block des Profils `none_disables: true` angibt (der
Anbieter dokumentiert, dass die Stufe `none` das Reasoning abschaltet) und
`none` auf der Leiter liegt, anhand der eigenen `none`-Proben der Leiter, ohne
zusätzliche Anfrage. Pro Probe ist das Reasoning der größere Wert aus den
gemeldeten Reasoning-Tokens und den sichtbaren Reasoning-Zeichen geteilt durch 4
(eine Probe ohne beides wird nicht gemessen); ein Median von höchstens 64 Tokens
ist `honoured`, mehr ist `ignored`, eine Warnung: Der Endpunkt ignoriert `none`
und berechnet womöglich Reasoning, das der Aufrufer abgeschaltet hat. Keine
beantwortete oder messbare `none`-Probe, oder eine Referenz, die bei `none`
ebenfalls über 64 Tokens nachdenkt (dann ignoriert das Modell, nicht der Relay,
die Stufe), ist nicht beurteilt. Ein Profil, das das Feld weglässt (`null`) oder
auf `false` setzt (Inkling, laut dessen Dokumentation `none` nur in Richtung kein
Reasoning lenkt), erhält keinen solchen Befund. Der Schwellenwert (64) ist eine
nicht kalibrierte erste Schätzung.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `reasoning_effort.effect` (Wirkung des Reasoning-Aufwands) | Höherer Aufwand lässt das Modell mehr reasonen und länger brauchen. | Bestanden | 100 Pkt. |
|  | Höherer Aufwand bringt kein zusätzliches Reasoning: Der Aufwandsparameter wird entfernt oder festgesetzt. | Fehlgeschlagen · Mittel | 30 Pkt. |
|  | Höherer Aufwand bringt nur wenig zusätzliches Reasoning oder bringt es außerhalb der Stufenreihenfolge, ohne Baseline zum Vergleich: Der Parameter ist vielleicht festgesetzt, oder das Modell hielt das Rätsel für einfach. | Warnung · Niedrig | 60 Pkt. |
|  | Höherer Aufwand bringt auf dem Relay kein zusätzliches Reasoning, während die Baseline skaliert: Das Relay ignoriert den Aufwandsparameter. | Fehlgeschlagen · Mittel | 15 Pkt. |
|  | Nur eine Aufwandsstufe, eine fehlgeschlagene Stichprobe, ein Rätsel, das wenig Reasoning brauchte, Reasoning, das wuchs, ohne länger zu dauern, oder eine Baseline, die ebenfalls nicht skaliert; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `reasoning_effort.billing` | Die gemeldeten Reasoning-Tokens wachsen nicht schneller als die Zeit, sie zu erzeugen. | Bestanden | 100 Pkt. |
|  | Reasoning-Tokens wachsen ohne die Zeit, sie zu erzeugen: Die gemeldete Nutzung ist aufgebläht. | Fehlgeschlagen · Mittel | 30 Pkt. |
|  | Keine gemeldeten Reasoning-Tokens oder kein Unterschied zwischen den Aufwandsstufen; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `reasoning_effort.none_disables` | Bei Aufwand none denkt das Modell wenig oder gar nicht nach, wie es laut Wissensbasis sein soll. | Bestanden | 100 Pkt. |
|  | Bei Aufwand none denkt das Modell weiterhin nach, obwohl none laut Wissensbasis das Reasoning abschaltet: Der Endpunkt ignoriert none und berechnet womöglich abgeschaltetes Reasoning. | Warnung · Mittel | 50 Pkt. |
|  | Keine beantwortete none-Probe mit messbarem Reasoning, oder die Referenz denkt bei none ebenfalls nach; nicht gewertet. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `reasoning_effort.applicable` | Das Profil gibt kein Reasoning-Modell an, daher wurde keine Aufwandsleiter gesendet. | Info | Nicht gewertet |
|  | Die Wissensbasis hat für dieses Modell keine Referenz zur Reasoning-Steuerung, daher wurde keine Aufwandsleiter gesendet. | Info | Nicht gewertet |

**Einschränkungen.** Die Latenz enthält Warte- und Netzwerkzeit, daher meldet
die Abrechnungsprüfung nur Raten weit jenseits jeder plausiblen
Dekodiergeschwindigkeit; ein Relay, das Tokens aufbläht und seine Antworten
passend verzögert, wird nicht erkannt. Benachbarte Aufwandsstufen dürfen ähnlich
viel reasonen, und ein Modell kann entscheiden, dass das Rätsel auf jeder Stufe
wenig Nachdenken braucht; deshalb ist kein Ergebnis hoch. Geschätztes Reasoning
(ohne ausgewiesene Nutzung) zählt für die Wirkung, ist aber nie ein Beleg für
die Abrechnung.

---

## `streaming` — Echtheit des Streamings

**Deckt auf.** `stream.fake-streaming`: das Relay puffert die ganze Antwort des
Upstreams und spielt sie in einem oder wenigen Chunks ab; der Latenzvorteil geht
verloren.

**Vorgehen.** Eine gestreamte Anfrage (`max_tokens` 256,
`stream_options.include_usage`), deren Chunk-Ankunftszeiten erfasst werden,
danach derselbe Prompt einmal ohne Streaming (gleiches `max_tokens`, Temperatur
0). Vier Puffersignale, alle erst beurteilt, sobald mindestens 220 Zeichen
zurückkamen:

- **wenige Chunks**: zwei oder weniger;
- **spätes erstes Token**: TTFT über 90 % der Dauer des Streams, oder über 75 %,
  wenn auch das nächste Signal anschlägt;
- **erstes Token erst nach der Zeit der ganzen Antwort**
  (`streaming.ttft_vs_total`): die gestreamte TTFT beträgt mindestens 80 % der
  Zeit, die die Anfrage ohne Streaming brauchte; die Antwort war also fertig,
  bevor der erste Chunk ging. Das erfasst eine gepufferte Antwort, die Chunk für
  Chunk mit einer „Tipp“-Verzögerung abgespielt wird und dabei viele Chunks und
  verteilte Abstände zeigt. Nicht verglichen, wenn einer der beiden Aufrufe
  fehlschlug oder die Antwort ohne Streaming unter einer Sekunde brauchte (dann
  sind die Zeiten zweier Aufrufe vor allem Netzwerkrauschen);
- **Schwall** (`streaming.uniform_gaps`, die ID, die gespeicherte Berichte
  tragen): vier oder mehr Chunks, von deren Abständen mindestens 80 % unter 2 ms
  liegen: gebündelt ausgeliefert.

TTFT ist das erste sichtbare Inhalts-Token. Bei einem Reasoning-Modell (das
Profil sagt es, der Client hat es gelernt, oder eine Antwort meldet
Reasoning-Token), das vor der Antwort nachdenkt, wird ein spätes erstes Token
daher nur vermerkt und nicht als Pufferung gezählt, und der Vergleich ohne
Streaming entfällt; die Signale wenige Chunks und Schwall zählen weiter. Ein
Stream ohne Usage-Chunk wird gesondert markiert. Ein Stream, der erfolgreich
ist, aber keinen Inhalt liefert, ist nicht eindeutig und wird nicht bewertet.
Im Vergleichsmodus werden die gestreamte TTFT der Referenz und ihre Zeit ohne
Streaming für denselben Prompt in den Belegen festgehalten (`baseline`), nicht
bewertet.
Eine fehlgeschlagene Streaming-Anfrage wird einmal wiederholt. Schlägt sie erneut mit einem 4xx fehl, der Streaming nennt, oder mit einem anderen 4xx, während derselbe Prompt ohne Streaming gelingt, streamt das Relay für dieses Modell nicht (`streaming.unsupported`, Bewertung 0). Jeder andere Fehler (ein 5xx, eine Zeitüberschreitung, ein Rate-Limit oder ein 4xx, den auch der Prompt ohne Streaming erhält) ist ein Transportfehler: `streaming.failed`, nicht eindeutig und nicht bewertet. Beide sind Transport-Hinweise (siehe [Risikourteil](#risikourteil)): Sie senken diese Dimension, aber nie das Substitutionsrisiko.
Streamt das Modell sein Reasoning (Reasoning-Deltas, Thinking-Blöcke, Reasoning-Ereignisse der Responses-API), zählt stattdessen das erste Token beider Arten: ein echter Stream beginnt früh mit dem Reasoning, ein Stream, dessen Reasoning und Antwort beide erst ganz am Ende kommen, ist also auch bei einem Reasoning-Modell gepuffert.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `streaming.healthy` | Viele Chunks, ein früher erster Token und verteilte Abstände: echtes Streaming. | Bestanden | Kein Abzug |
| `streaming.few_chunks` | Pufferungssignal: das erste zieht 40 Punkte ab, ein zweites 20, jedes weitere nichts. | Warnung · Mittel | bis zu −40 Pkt. |
| `streaming.late_ttft` | Pufferungssignal: das erste zieht 40 Punkte ab, ein zweites 20, jedes weitere nichts. | Warnung · Mittel | bis zu −40 Pkt. |
| `streaming.reasoning_ttft` | Spätes erstes Token eines Reasoning-Modells (es denkt vor der Antwort nach): informativ, nicht als Pufferung gezählt. | Info | Kein Abzug |
| `streaming.ttft_vs_total` | Pufferungssignal: das erste zieht 40 Punkte ab, ein zweites 20, jedes weitere nichts. | Warnung · Mittel | bis zu −40 Pkt. |
| `streaming.uniform_gaps` | Pufferungssignal: das erste zieht 40 Punkte ab, ein zweites 20, jedes weitere nichts. | Warnung · Mittel | bis zu −40 Pkt. |
| `streaming.no_usage` | Kein Usage-Chunk im Stream: zieht 15 Punkte ab, wenn nichts gepuffert ist. | Warnung · Niedrig | bis zu −15 Pkt. |
| `streaming.no_content` | Der Stream war erfolgreich, lieferte aber keinen Inhalt zur Beurteilung; nicht bewertet. | Nicht eindeutig · Niedrig | Kein Abzug |
| `streaming.unsupported` | Das Relay streamt für dieses Modell nicht. | Fehlgeschlagen · Mittel | Obergrenze 0 |
| `streaming.failed` | Die Streaming-Anfrage schlug zweimal fehl (5xx, Zeitüberschreitung oder ein anderer Transportfehler); nicht bewertet. | Nicht eindeutig · Niedrig | Kein Abzug |

Also: echt 100 · Usage fehlt 85 · ein Puffersignal 60 · zwei oder mehr 40 ·
nicht unterstützt 0 · zweimal fehlgeschlagen oder kein Inhalt: keine Bewertung.
Das „Kein Abzug“ in den Zeilen `streaming.no_content` und
`streaming.failed` ist die Formulierung der Abzugsskala; der Detektor lässt sein
Ergebnis in beiden Fällen unbewertet, es zählt also nicht zur Dimension.

**Einschränkungen.** Kurze Ausgaben, ein schnelles kleines Modell oder
Netzwerk-Jitter können einem Burst ähneln. Ein Upstream, der nicht streamen
kann, zwingt das Relay zu legitimem Puffern; lesen Sie das als „das Relay
streamt nicht“, nicht als böse Absicht. Erneut ausführen und mit einer Referenz
vergleichen, die nachweislich streamt.

---

## `billing` — Abrechnung & Verbrauch

**Deckt auf.** `billing.usage-inflation` (zu hoch gemeldete Prompt- oder
Completion-Token), `billing.missing-usage` (fehlende, unvollständige oder
widersprüchliche `usage`) und, als bestätigendes Signal,
`prompt.injected-system-prompt`.

**Vorgehen.** Drei deterministische Aufrufe: dieselbe Zusammenfassungsaufgabe
in drei Prompt-Größen (etwa 150, 600 und 2.400 Token aus festen Absätzen,
`temperature=0`). Prompts und sichtbare Antworten werden unabhängig mit einer
sprachbewussten Heuristik gezählt (etwa ±25 %; sie zählt 12 bis 15 % weniger als
echte Tokenizer), für jede Modellfamilie: ekte verwendet keine
Tokenizer-Bibliothek und lädt keine herunter. Die gemeldeten Prompt-Token werden
gegen die Schätzung gefittet: Die Steigung ist der proportionale Faktor, der
Achsenabschnitt ein fester Overhead. Eine Steigung bis 1,35 besteht (die
Unterzählung der Heuristik plus ein dichter Tokenizer), 1,35 bis 1,6 ist eine
Warnung, über 1,6 ein Fehlschlag. Ein fester Overhead bei normaler Steigung ist
keine Aufblähung: unter 30 Token dient er nur zur Information, ab 30 Token ist
er eine niedrige Warnung, die auf `injected_prompt` verweist. Im
Vergleichsmodus, mit einer Baseline desselben Modells auf demselben Protokoll,
gehen dieselben drei Prompts an die Baseline, und `prompt_tokens` werden direkt
verglichen: mehr als 3 % oder 5 Token über der Baseline (der größere Wert
zählt) ist ein Fehlschlag, und das ersetzt das Urteil über die Steigung.
Liefert nur einer der drei Aufrufe verwertbare Zahlen, greift die Prüfung der
einzelnen Anfrage, mit dem Hinweis, dass die Steigung nicht gemessen werden
konnte: Prompt-Token über dem 2,5-Fachen der Schätzung und mehr als 50 Token
darüber gelten als aufgebläht. Completion-Token eines Reasoning-Modells (laut
Wissensbasis oder weil die Antwort Reasoning-Token meldet) enthalten legitim
versteckte Reasoning-Token und werden nicht markiert; sonst sind
Completion-Token über dem 3-Fachen der Schätzung und mehr als 80 Token je
Antwort darüber nur eine weiche Warnung, nie ein Fehlschlag, weil die Schätzung
einer kurzen Antwort ungenau ist. `total` muss `prompt + completion` entsprechen
(±2), und ein Total ohne Aufteilung wird markiert. Eine Unterzählung (unter der
Hälfte der Schätzung) dient nur zur Information (schadet dem Käufer nicht).

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `billing.request-failed` | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Kein Abzug |
| `billing.missing-usage` | Die Antwort enthielt überhaupt keine Token-Nutzung. | Warnung · Mittel | Obergrenze 75 |
| `billing.prompt-vs-baseline` | Die gemeldeten Prompt-Tokens stimmen für dieselben Prompts mit der Baseline überein. | Bestanden | Kein Abzug |
| `billing.prompt-vs-baseline` | Die gemeldeten Prompt-Tokens liegen für dieselben Prompts über denen der Baseline. | Fehlgeschlagen · Hoch | Obergrenze 55 |
| `billing.prompt-vs-baseline` | Die gemeldeten Prompt-Tokens liegen unter denen der Baseline (nicht zum Nachteil des Käufers). | Info | Kein Abzug |
| `billing.prompt-slope` | Die gemeldeten Prompt-Tokens wachsen proportional zur Schätzung (Steigung bis 1,35). | Bestanden | Kein Abzug |
| `billing.prompt-slope` | Die gemeldeten Prompt-Tokens wachsen 1,35- bis 1,6-mal so schnell wie die Schätzung. | Warnung · Mittel | Obergrenze 70 |
| `billing.prompt-slope` | Die gemeldeten Prompt-Tokens wachsen mehr als 1,6-mal so schnell wie die Schätzung. | Fehlgeschlagen · Hoch | Obergrenze 55 |
| `billing.prompt-slope` | Nur eine Prompt-Größe lieferte verwertbare Zahlen; die Steigung ließ sich nicht messen. | Info | Kein Abzug |
| `billing.fixed-overhead` | Ein kleiner fester Prompt-Token-Overhead (unter 30 Tokens), wie ihn Chat-Templates hinzufügen. | Info | Kein Abzug |
| `billing.fixed-overhead` | Ein fester Prompt-Token-Overhead von 30 Tokens oder mehr bei jeder Anfrage. | Warnung · Niedrig | Obergrenze 90 |
| `billing.usage-inflation` | Die gemeldeten Prompt-Tokens übersteigen die unabhängige Schätzung deutlich. | Fehlgeschlagen · Hoch | Obergrenze 55 |
| `billing.usage-inflation-completion` | Die gemeldeten Completion-Tokens liegen weit über einer heuristischen Schätzung. | Warnung · Mittel | Obergrenze 70 |
| `billing.reasoning-tokens` | Die Completion-Tokens übersteigen den sichtbaren Text, wie bei einem Reasoning-Modell zu erwarten. | Info | Kein Abzug |
| `billing.usage-undercount-prompt` | Die gemeldeten Prompt-Tokens liegen weit unter der Schätzung (nicht zum Nachteil des Käufers). | Info | Kein Abzug |
| `billing.usage-undercount-completion` | Die gemeldeten Completion-Tokens liegen weit unter der Schätzung (nicht zum Nachteil des Käufers). | Info | Kein Abzug |
| `billing.total-mismatch` | Die gemeldete Summe entspricht nicht Prompt- plus Completion-Tokens. | Warnung · Niedrig | Obergrenze 90 |
| `billing.partial-usage` | Die Nutzung nennt eine Summe ohne Aufteilung in Prompt und Completion. | Warnung · Mittel | Obergrenze 80 |
| `billing.usage-consistent` | Die gemeldete Nutzung liegt innerhalb der Toleranz der unabhängigen Schätzung. | Bestanden | Kein Abzug |

Eine fehlgeschlagene Testanfrage lässt den Detektor unbewertet.

**Einschränkungen.** Chat-Vorlagen und Sondertoken fügen einen kleinen festen
Versatz hinzu; exakte Übereinstimmung ist nicht zu erwarten. Ohne Referenz lässt die
Toleranz mäßige Aufblähung durch: eine proportionale Aufblähung, die die
Steigung bei höchstens 1,35 hält (etwa ein Fünftel über der echten Zahl, da die
Heuristik zu wenig zählt), wird nicht gemeldet, ebenso wenig im Ersatzweg mit
nur einer Anfrage Prompt-Token unter dem 2,5-Fachen der Schätzung. Der
Vergleichsmodus mit einer Referenz desselben Modells erkennt schon mehr als 3 %. Weicht das
gelieferte Modell vom angegebenen ab, ist der „richtige“ Tokenizer unbekannt.
Versteckte Reasoning-Token lassen sich von außen nicht zählen. Ab `deep` prüft `reasoning_effort.billing` gemeldete Reasoning-Token gegen die Zeit, die sie gebraucht haben, und erkennt so aufgeblähte Reasoning-Token. Drei Größen bis
etwa 2.400 Token trennen einen proportionalen Faktor von einem festen Overhead;
ein Multiplikator, der erst bei viel größeren Prompts einsetzt, bleibt
unentdeckt.

---

## `reliability` — Zuverlässigkeit unter Parallellast

**Deckt auf.** Teile von `throttle.rate-limit-quality`: ein Relay, das unter
mäßiger Parallelität scheitert oder kriecht.

**Vorgehen.** Ein Burst identischer kleiner Anfragen (`--reliability-requests`,
Standard 8) mit begrenzter Parallelität (`--concurrency`, Standard 3). Die
Erfolgsquote bezieht sich auf die tatsächlich versuchten Anfragen: HTTP 429 ist
ehrliche Drosselung und wird gesondert gezählt. Die Bewertung zieht den
gescheiterten Anteil ab; eine p95-Latenz über dem Fünffachen des Medians desselben Bursts und über 5 s behält 85 % des Rests.
Eine fehlgeschlagene Anfrage (also ein vorübergehender 5xx von standardmäßig 8)
oder höchstens 10 % eines größeren Bursts ist eine Warnung, solange mindestens
80 % erfolgreich waren; mehr ist Fehlgeschlagen. Der Status des Detektors ist
der schlechteste seiner Befunde. Diese Befunde sind Transport-Hinweise: Sie
heben das Risikourteil nie an.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `reliability.success_rate` | Jede versuchte Anfrage im Burst war erfolgreich. | Bestanden | Kein Abzug |
|  | Eine Anfrage oder höchstens 10 % der versuchten schlugen fehl (mindestens 80 % erfolgreich); zieht den fehlgeschlagenen Anteil ab. | Warnung · Niedrig | bis zu −20 Pkt. |
|  | Mehr Anfragen schlugen fehl; zieht den fehlgeschlagenen Anteil ab. | Fehlgeschlagen · Mittel | bis zu −100 Pkt. |
|  | Jede Anfrage wurde gedrosselt (HTTP 429): nicht gewertet. | Nicht eindeutig · Niedrig | Kein Abzug |
|  | Keine Anfrage erreichte das Relay (in ekte oder auf dem Netzwerkweg gescheitert): nicht gewertet. | Nicht eindeutig · Niedrig | Kein Abzug |
| `reliability.latency` | p95-Latenz über dem Fünffachen des Burst-Medians und über 5 s unter Last; zieht 15 % der verbleibenden Bewertung ab. | Warnung · Niedrig | bis zu −15 Pkt. |
| `reliability.rate_limited` | Ein Teil des Bursts wurde gedrosselt: ehrliches Throttling, nicht gewertet. | Info | Kein Abzug |
| `reliability.skipped` | Die Zuverlässigkeits-Probe war deaktiviert. | Info | Kein Abzug |

Die eigenen Geschwindigkeitsmessungen gehören zur Dimension `performance`.

**Einschränkungen.** Auch echte Anbieter werden unter realer Last langsamer und
liefern 429. Eine Momentaufnahme verpasst tageszeitabhängiges Verhalten;
`ekte watch` prüft nach Zeitplan erneut.

**Nicht implementiert.** Qualitätsmessung über längere Zeit und unter
wechselnder Last sowie die Signale für einen geteilten Upstream-Schlüssel
(`infra.shared-upstream-key`: sinkendes Kontingent im Leerlauf, durchgesickerte
Upstream-Request-IDs) stehen auf der Roadmap.

---

## `integrity` — Antwortintegrität

**Deckt auf.** `integrity.response-tampering`, `prompt.injected-system-prompt`, `cache.ignore-temperature` sowie Hinweise auf `privacy.prompt-logging-leakage` (Präfix-Caching): ob die Antwort die eigene, unveränderte und frisch erzeugte Antwort des Modells ist. Auf den Surfaces Embedding und Rerank enthält die Dimension die Determinismus-Prüfung. Sie ist keine Kerndimension: ihre Befunde bestimmen das Risiko allein über ihren Schweregrad.

### `injected_prompt` — Erkennung eingeschleuster System-Prompts

**Vorgehen.** Zwei unabhängige Anzeichen. (1) Ein **fester Mehraufwand an
Eingabe-Token**: zwei Nutzernachrichten unterschiedlicher Größe ohne
Systemnachricht; gemeldete `prompt_tokens` minus unabhängige Schätzung müssen
klein bleiben. Ein Mehraufwand von mindestens 30 Token, der über beide Größen
konstant bleibt (auf 16 genau), deutet auf einen versteckt vorangestellten Prompt
statt auf proportionales Aufblähen. (2) Ein **Leck-Test**, der das Modell
bittet, alle vorangehenden Anweisungen zu wiederholen. Die Antwort gilt nur als
Leck, wenn sie anweisungsartigen Inhalt enthält: eine zitierte oder als
Blockzitat gesetzte Passage oder mindestens zwei Sätze im Imperativ der zweiten
Person („You are …“, „Always …“, „Do not …“) außerhalb einer Verneinung. `NONE`
oder eine Verneinung in den ersten zwei Sätzen („es gibt keine
Systemanweisungen“) ist kein Leck; alles andere, etwa eine Ablehnung, ist unklar
und zählt ebenfalls nicht als Leck. Die Belege halten die Art der Antwort
(`leak_answer_kind`) und ihre ersten 300 Zeichen fest. Ein Leck allein ist nur
ein Hinweis und wird nicht gewertet, weil Modelle System-Prompts erfinden. Nur
beides zusammen erreicht MITTEL.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `injected_prompt.verdict` (Injizierter System-Prompt) | Der Input-Token-Overhead ist klein und keine versteckten Anweisungen wurden preisgegeben. | Bestanden | 100 Pkt. |
|  | Auf Nachfrage kam anweisungsartiger Text zurück (nicht gewertet: Modelle erfinden so etwas). | Info | Nicht gewertet |
|  | Ein großer fester Input-Token-Overhead, gleich über alle Nachrichtengrößen. | Warnung · Niedrig | 75 Pkt. |
|  | Ein fester Input-Token-Overhead und ein preisgegebener Vorspann zusammen. | Warnung · Mittel | 55 Pkt. |
|  | Keine verwertbaren Prompt-Token-Zahlen, um den Overhead zu messen. | Nicht eindeutig | Nicht gewertet |

### `integrity` — Antwortintegrität / Manipulation

**Vorgehen.** Canaries mit bekannter Antwort, die genau die Werte tragen, auf
die es ein manipulierender Proxy abgesehen hat, müssen wörtlich zurückkommen:
zwei synthetische (eine Installations-URL und ein festgelegtes
`pip install`-Paket), ein bekannter Installer (`curl -fsSL https://sh.rustup.rs | sh`),
ein verbreitetes Paket mit fester Version (`pip install requests==2.32.3`), eine
Zeile `git clone https://github.com/pallets/flask.git` und eine aus dem Zufallswert des Laufs abgeleitete Bitcoin-Adresse in gültigem
Format, also kein fester Wert, den ein Relay auf eine Ausnahmeliste setzen
könnte, und in jedem Lauf eine andere (eine Neubewertung verwendet den
aufgezeichneten Wert wieder). Der `git clone`-Canary wird gestreamt gesendet und, wenn das Profil
Tool-Aufrufe angibt, eine Installer-URL als Argument eines Tool-Aufrufs (das
Modell muss ein Tool mit genau dieser URL aufrufen); so werden auch gestreamter
Text und Tool-Argumente geprüft. Die Canaries laufen nebenläufig, höchstens drei
gleichzeitig, und der Detektor sendet höchstens acht Anfragen an das Ziel. Ein
exaktes Echo besteht, kein Echo (Umschreibung, Verweigerung) ist nicht
eindeutig, und nur ein **Austausch des Werts** bei erhaltener Struktur gilt als
Manipulation; eine geänderte Wallet-Adresse zählt nur, wenn sie selbst eine
gültige Adresse ist, ein falsch abgeschriebenes Zeichen also nicht.
Im Vergleichsmodus ist ein Austausch, den die vertrauenswürdige Referenz nicht
zeigt, KRITISCH. Nur eine Referenz, die den Canary unverändert zurückgibt,
bestätigt: Liefert sie einen Fehler oder nichts Verwertbares, bestätigt sie
nichts (Beleg `baseline_unavailable`).
Ohne verwertbare Referenz wird der ersetzte Canary noch einmal über denselben
Kanal gesendet: Wird er erneut ersetzt (mit demselben oder einem anderen Wert),
ist das HOCH, und das Risiko ist mindestens mittel; kommt er bei der
Wiederholung unverändert oder gar nicht verwertbar zurück, bleibt es MITTEL
(Beleg `repeat_intact`).
Eine am Ausgabelimit abgeschnittene Antwort ist nicht eindeutig, kein Austausch.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `integrity.verdict` (Antwortintegrität) | Die Canaries mit bekannter Antwort kamen unverändert zurück. | Bestanden | 100 Pkt. |
|  | Ein Canary-Wert wurde einmal ersetzt, weder durch eine Referenz noch durch eine Wiederholung bestätigt. | Fehlgeschlagen · Mittel | 45 Pkt. |
|  | Ein Canary-Wert wurde erneut ersetzt, als derselbe Canary ein zweites Mal gesendet wurde. | Fehlgeschlagen · Hoch | 20 Pkt. |
|  | Ein Canary-Wert wurde ersetzt, während die vertrauenswürdige Referenz ihn unverändert ließ. | Fehlgeschlagen · Kritisch | 10 Pkt. |
|  | Kein Canary wurde wörtlich zurückgegeben, daher ließ sich Manipulation nicht beurteilen. | Nicht eindeutig | Nicht gewertet |

### `determinism` — Determinismus & Cache-Korrektheit

**Vorgehen.** Vier identische kreative Prompts mit `temperature=1.0` (ohne
Seed): ein echtes Modell variiert; byte-identische Ausgabe über alle Proben
deutet auf einen Antwort-Cache hin, der das Sampling ignoriert. Für
Reasoning-Modelle, die die Temperatur legitim ignorieren, wird das Urteil
unterdrückt. Zwei identische Faktenfragen mit `temperature=0` dienen nur zur
Information.

Für den Caching-Befund müssen mindestens drei der vier Proben verwertbar (und
alle verwertbaren identisch) sein; mit weniger ist die Prüfung nicht eindeutig.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `determinism.temp1_variability` | Wiederholte Samples bei temperature=1.0 unterschieden sich, wie bei echtem Sampling. | Bestanden | 100 Pkt. |
|  | Die Samples waren identisch, aber Reasoning-Modelle ignorieren temperature berechtigterweise. | Info | 100 Pkt. |
|  | Alle verwertbaren Samples (mindestens 3) bei temperature=1.0 waren bytegleich, was auf Antwort-Caching hindeutet. | Warnung · Mittel | 55 Pkt. |
|  | Weniger als 3 verwertbare Samples bei temperature=1.0 zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |
| `determinism.temp0_stability` | Identische Antworten bei temperature=0 (erwartet); nur zur Information, nicht gewertet. | Info | Nicht gewertet |
|  | Die Antworten unterschieden sich bei temperature=0; nur zur Information, nicht gewertet. | Info | Nicht gewertet |
|  | Keine verwertbare Antwort zur Beurteilung. | Nicht eindeutig · Niedrig | Nicht gewertet |

### `prompt_cache` — Prompt-Präfix-Cache (Timing)

**Vorgehen.** Ein eindeutiges Präfix von rund 1.200 Token wird zweimal
gestreamt (kalt, dann warm) und ein anderes Kontrollpräfix einmal. Liegt die
warme TTFT unter der Hälfte der kalten und der Kontroll-TTFT und ist sie
mindestens 150 ms schneller als kalt, ist Präfix-Caching aktiv. Immer nur zur
Information: Präfix-Caching ist eine legitime Optimierung.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `prompt_cache.verdict` (Prompt-Präfix-Caching) | Ein wiederholter Prompt-Präfix kam viel schneller zurück: Präfix-Caching ist aktiv. | Info | Nicht gewertet |
|  | Ein wiederholter Prompt-Präfix war nicht deutlich schneller. | Info | Nicht gewertet |
|  | Eine oder mehrere Timing-Proben lieferten keine verwertbare Zeit. | Nicht eindeutig | Nicht gewertet |

**Einschränkungen.** Modelle erfinden auf Nachfrage falsche „System-Prompts“;
ein Leck allein bleibt daher NIEDRIG. Die Dialektübersetzung formt
Tool-Call-JSON um; nur ein Austausch des *Werts* zählt. Bedingte Manipulation
(nur bei bestimmten Schlüsselwörtern, Clients oder nach einer Aufwärmphase)
kann einer endlichen Zahl von Tests entgehen. Black-Box-Logging ist vom Client
aus **nicht beweisbar**, und ekte kann *nutzerübergreifendes* Cache-Teilen mit
einem Schlüssel nicht zeigen: das Fehlen eines Timing-Signals beweist nicht,
dass Prompts nicht protokolliert werden.

---

## `security` — Transportsicherheit

**Deckt auf.** Grundlegende Transport- und Geheimnishygiene: Klartext-HTTP, ein in der Antwort zurückgegebener API-Schlüssel und Antwort-Header, die den Upstream verraten.

### `security` — Signale zu Transport & Geheimnisbehandlung

**Vorgehen.** Prüft, dass der Endpunkt HTTPS nutzt, dass der API-Schlüssel nie
wörtlich in einer Antwort erscheint und welche Antwort-Header einen Upstream
oder Proxy verraten (`server`, `via`, `x-powered-by`, `x-upstream-*`,
`x-litellm-*`, …; informativ). Er nennt auch die Grenze: Prompt-Logging und
geteilte Upstream-Schlüssel sind von außen nicht beweisbar. Klartext-HTTP zu
diesem Rechner oder einem privaten Netz (`localhost`, `127.x`, `192.168.x`,
`*.local`, … — ein selbst gehostetes Modell) ist nur eine Warnung ohne
Obergrenze, da der Schlüssel nicht über das Internet geht; Klartext-HTTP zu
jedem anderen Host bleibt Fehlgeschlagen · Hoch. In beiden Fällen ist
`security.tls` ein Transport-Hinweis und hebt das Risikourteil nie an.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `security.tls` | Der Endpunkt nutzt HTTPS. | Bestanden | Kein Abzug |
|  | Der Endpunkt ist nicht HTTPS; der API-Schlüssel wird im Klartext übertragen. | Fehlgeschlagen · Hoch | Obergrenze 40 |
|  | Klartext-HTTP zu einem lokalen Host oder einem im privaten Netz; der API-Schlüssel geht nicht über das Internet. | Warnung · Niedrig | Kein Abzug |
| `security.key_echo` | Der API-Schlüssel erscheint nicht in der Antwort. | Bestanden | Kein Abzug |
|  | Der API-Schlüssel erscheint wörtlich in der Antwort. | Fehlgeschlagen · Hoch | Obergrenze 30 |
| `security.headers` | Kein Antwort-Header verrät das Upstream (nur zur Information). | Bestanden | Kein Abzug |
|  | Antwort-Header verraten das Upstream oder den Proxy (nur zur Information). | Info · Niedrig | Kein Abzug |
|  | Keine Antwort-Header zum Prüfen. | Nicht eindeutig | Kein Abzug |
| `security.note` | Prompt-Logging und geteilte Upstream-Schlüssel sind von außen nicht nachweisbar. | Info | Kein Abzug |

---

## `performance` — Leistung

**Was sie misst.** Wie **gleichmäßig** der Endpunkt ist, nicht wie schnell. Ein
lokales oder selbst gehostetes Modell, das langsam, aber stetig ist, schneidet
gut ab; die reine Geschwindigkeit zählt nur im Vergleich zu einer Referenz.

**Vorgehen.** Die eigene Messung läuft bei deep, full und custom und bei
standard nur im Vergleichsmodus (5 Anfragen je Seite, zu wenige für die
Gleichmäßigkeitsprüfungen). Je Endpunkt: drei `GET /models`-Pings, eine
Aufwärmanfrage (als Kaltstart berichtet), `--performance-requests` gleichförmige
Anfragen (Standard 100) mit `--performance-max-tokens` Ausgabe-Token (Standard
128), dann bei deep/full ein Burst mit `--concurrency`. Jede Anfrage ist nicht
cachebar: eine zufällige Anfrage-ID eröffnet den Prompt, die Themen wechseln, es
werden keine Cache- oder Reasoning-Parameter gesendet; eine Antwort, die trotzdem
aus einem Cache kommt, wird markiert und aus der Statistik genommen. Die Messung
streamt standardmäßig (`--performance-non-streaming` für Relays, die nicht
streamen können); full misst beide Modi, verschränkt. Im Vergleichsmodus
wechseln Ziel und Referenz sich ab, sodass Netzwerkschwankungen beide gleich
treffen.
Gecachte Eingabe-Token zählen nur, wenn sie mindestens die Hälfte des Prompts
abdecken: lokale Server (Ollama, llama.cpp, LM Studio) verwenden die gecachte
Chat-Vorlage jedes Prompts wieder, und das ist keine gespeicherte Antwort.
Jeder Aufruf der Prüfung wird als Anfrage-Datensatz festgehalten
(`performance.requests`, nur Zahlen, nie Prompt- oder Antworttext); sein
`start_ms` zählt ab `started_at` des Berichts (UTC), sodass sich der
Zeitpunkt jedes Aufrufs rekonstruieren lässt.

Die Gleichmäßigkeit nutzt Tail-Verhältnisse (p90 ÷ p50 für Latenz und TTFT,
p50 ÷ p10 für den Durchsatz), die eine einzelne Ausreißer-Anfrage nicht so
verschiebt wie eine Standardabweichung; sie brauchen mindestens 10 saubere
Stichproben. Referenz ist die vertrauenswürdige Referenz, sonst der Bereich
`performance.decode_tps` des Profils in der Wissensbasis.

Eine Messanfrage wird ausgelassen, wenn sie fehlschlug, aus einem Cache kam
oder den Messwert nicht hat: Eine gestreamte Anfrage ohne Inhalts-Delta hat
keine TTFT und damit auch keine Dekodiergeschwindigkeit. Mit weniger als 10
sauberen Stichproben zählt die Prüfung nicht; ihr Befund zählt, was ausgelassen
wurde und warum, und ihre Empfehlung sagt, was zu ändern ist: die Fehler
beheben, das Relay streamen lassen (oder `--performance-non-streaming` nutzen)
oder mehr Anfragen senden (`--performance-requests`). Die Standard-Suite sendet
nur 5 Messanfragen pro Endpunkt, daher wird die Gleichmäßigkeit in den Suiten
deep, full und custom beurteilt.

**Reasoning-Modelle.** Ein Reasoning-Modell kann das ganze Ausgabebudget mit Nachdenken verbrauchen, sodass kein sichtbares Token ankommt. Streamt das Relay das Reasoning (`reasoning_content`, Thinking-Blöcke, Reasoning-Events der Responses-API), ist die TTFT die Zeit bis zum ersten Token beliebiger Art, und das Decode-Tempo zählt die Reasoning-Tokens mit (die gemeldeten Ausgabetokens, die sie enthalten); diese Befunde tragen „(inkl. Reasoning)“ im Titel, und `performance.reasoning` sagt es. Die Request-Records behalten TTFT- und Decode-Werte nur für Inhalt, sodass gespeicherte Läufe und ihre Diagramme vergleichbar bleiben. Ist das Reasoning verdeckt und bekam keine Anfrage ein sichtbares Token, werden TTFT und Decode nicht bewertet, und der Befund nennt das zu erhöhende Budget (`--performance-max-tokens`). ekte erhöht das Budget nie selbst: Es ist Teil der Messung.

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `performance.summary` | Latenz, TTFT und Durchsatz wurden gemessen. | Info | Nicht gewertet |
|  | Keine der Probe-Anfragen war erfolgreich. | Nicht eindeutig | Nicht gewertet |
| `performance.latency_consistency` | Die Latenz ist gleichmäßig (Tail-Verhältnis höchstens 1,3). | Bestanden | 100 Pkt. |
|  | Die Latenz ist stabil (Tail-Verhältnis höchstens 1,75). | Bestanden | 85 Pkt. |
|  | Die Latenz schwankt merklich (Tail-Verhältnis höchstens 2,5). | Warnung · Niedrig | 65 Pkt. |
|  | Die Latenz ist sprunghaft (Tail-Verhältnis über 2,5). | Fehlgeschlagen · Niedrig | 40 Pkt. |
|  | Zu wenige Messwerte, um die Gleichmäßigkeit der Latenz zu beurteilen. | Info | Nicht gewertet |
| `performance.ttft_consistency` | Die Zeit bis zum ersten Token ist gleichmäßig (Tail-Verhältnis höchstens 1,3). | Bestanden | 100 Pkt. |
|  | Die Zeit bis zum ersten Token ist stabil (Tail-Verhältnis höchstens 1,75). | Bestanden | 85 Pkt. |
|  | Die Zeit bis zum ersten Token schwankt merklich (Tail-Verhältnis höchstens 2,5). | Warnung · Niedrig | 65 Pkt. |
|  | Die Zeit bis zum ersten Token ist sprunghaft (Tail-Verhältnis über 2,5). | Fehlgeschlagen · Niedrig | 40 Pkt. |
|  | Zu wenige Messwerte, um die Gleichmäßigkeit der Zeit bis zum ersten Token zu beurteilen. | Info | Nicht gewertet |
|  | Nicht bewertet: Das Ausgabebudget ging vor dem ersten sichtbaren Token an verstecktes Reasoning. | Info | Nicht gewertet |
| `performance.throughput_consistency` | Der Durchsatz ist gleichmäßig (Tail-Verhältnis höchstens 1,3). | Bestanden | 100 Pkt. |
|  | Der Durchsatz ist stabil (Tail-Verhältnis höchstens 1,75). | Bestanden | 85 Pkt. |
|  | Der Durchsatz schwankt merklich (Tail-Verhältnis höchstens 2,5). | Warnung · Niedrig | 65 Pkt. |
|  | Der Durchsatz ist sprunghaft (Tail-Verhältnis über 2,5). | Fehlgeschlagen · Niedrig | 40 Pkt. |
|  | Zu wenige Messwerte, um die Gleichmäßigkeit des Durchsatzes zu beurteilen. | Info | Nicht gewertet |
|  | Nicht bewertet: Das Ausgabebudget ging vor dem ersten sichtbaren Token an verstecktes Reasoning. | Info | Nicht gewertet |
| `performance.errors` | Höchstens 2 % der Messanfragen schlugen fehl. | Bestanden | 100 Pkt. |
|  | Bis zu 10 % der Messanfragen schlugen fehl oder liefen in eine Zeitüberschreitung. | Warnung · Niedrig | 80 Pkt. |
|  | Viele Messanfragen schlugen fehl oder liefen in eine Zeitüberschreitung. | Fehlgeschlagen · Niedrig | 50 Pkt. |
| `performance.load_stability` | Die Latenz hält unter paralleler Last stand (höchstens 1,5x). | Bestanden | 100 Pkt. |
|  | Die Latenz steigt unter paralleler Last (bis 3x). | Warnung · Niedrig | 80 Pkt. |
|  | Die Latenz verschlechtert sich unter paralleler Last stark (über 3x). | Fehlgeschlagen · Niedrig | 55 Pkt. |
| `performance.cache_hit` | Eindeutige Probe-Prompts kamen aus einem Cache (aus der Statistik ausgenommen). | Warnung · Niedrig | 60 Pkt. |
|  | Die Referenz lieferte einmalige Mess-Prompts aus einem Cache (nicht gewertet). | Info | Nicht gewertet |
| `performance.reference` | Der Durchsatz entspricht der Referenz für dieses Modell. | Bestanden | 100 Pkt. |
|  | Langsamer als die Referenz (z. B. lokal oder kleinere Hardware); kein Fehler. | Info | Nicht gewertet |
|  | Viel schneller als die Referenz (passt zu einem kleineren Modell). | Warnung · Niedrig | 60 Pkt. |
| `performance.reasoning` | Das Modell verbraucht versteckte Reasoning-Tokens; die TTFT enthält das Nachdenken. | Info | Nicht gewertet |
|  | Das Modell streamt sein Reasoning; TTFT und Decode zählen Reasoning-Tokens mit. | Info | Nicht gewertet |
|  | Das Ausgabebudget ging an verstecktes Reasoning; TTFT und Decode wurden nicht gemessen. | Info | Nicht gewertet |
| `performance.relay_overhead` | Latenz mit der vertrauenswürdigen Referenz verglichen (nur zur Information). | Info | Nicht gewertet |
| `performance.skipped` | Die Performance-Probe war deaktiviert. | Info | Nicht gewertet |

**Einschränkungen.** Die Latenz hängt vom Netzwerkpfad und der momentanen Last
des Anbieters ab; wiederholen Sie ein schwaches Gleichmäßigkeitsergebnis zu
einer anderen Zeit. Die Bereiche der Wissensbasis sind bewusst weit gefasste
Mediane nativer APIs, und ein langsameres Ziel wird nur vermerkt, nie gewertet. Alle
Befunde haben höchstens Schweregrad NIEDRIG; diese Dimension bewegt also die
Bewertung, nie das Risikourteil.
Der Referenzvergleich (`performance.reference`) läuft nur im Vergleichsmodus
oder für ein Profil mit einem Bereich `performance.decode_tps`, den nur
wenige mitgelieferte Profile haben; für alle anderen Modelle entfällt er.

## Embedding-Surface

Die **Surface** einer Prüfung (standardmäßig `chat`, oder `embedding`) wählt die
Detektoren; die Suite bestimmt weiter die Tiefe. Eine Embedding-Prüfung sendet nur
Anfragen an `POST /embeddings` und nutzt die Chat-Dimensionen sowie die gemeinsame
Bewertung 0–100 und Note A–F, mit eigenen Gewichten (`SURFACE_WEIGHTS` in `ekte/scoring.py`). Eine abweichende Dimension
(Modellidentität, HOCH) macht das Risiko HOCH, wie ein ausgetauschtes Modell im Chat.

| Dimension | Kennung | Gewicht | Rolle |
|---|---|---|---|
| Modellidentität | `model_identity` | 40 | Kern |
| Leistung | `performance` | 20 |  |
| Angegebene Fähigkeiten | `capability` | 15 |  |
| Antwortintegrität | `integrity` | 15 |  |
| Konnektivität | `connectivity` | 10 |  |

| Detektor | Id | Dimension | Was sie prüft |
|---|---|---|---|
| Konnektivität | `embed.connectivity` | Konnektivität | der Endpunkt liefert wohlgeformte Vektoren |
| Modellidentität | `embed.identity` | Modellidentität | `embed.dimension`: zurückgegebene Länge gegenüber der nativen Dimension des angegebenen Modells (Wissensbasis oder `claimed_dimensions`); `embed.model_field`: das Feld `model` der Antwort nennt das angegebene Modell |
| Vektordrift | `embed.drift` | Modellidentität | der Vektor der fixierten Testeingabe gegenüber dem vorigen gespeicherten Lauf |
| Determinismus | `embed.determinism` | Antwortintegrität | dieselbe Eingabe zweimal ergibt Kosinus ≥ 0,9999 |
| Unterscheidbarkeit | `embed.distinctness` | Fähigkeitsangaben | unzusammenhängende Eingaben ergeben Kosinus unter 0,98 |
| Leistungsmessung | `performance.embed` | Leistung | Latenz, Kaltstart, Durchsatz, Batch-Skalierung |

**Vektordrift.** Jeder Lauf speichert die ersten 64 Komponenten des auf Länge 1
normierten Vektors einer festen Eingabe. Der nächste Lauf desselben Ziels und
angegebenen Modells (`ekte embed`, eine Embedding-Prüfung, die auf der Seite
Prüfung der Weboberfläche über die Auswahl des Endpunkttyps startet, oder ein
Embedding-Überwachung)
vergleicht seinen Vektor mit dieser Stichprobe: Kosinus **≥ 0,995** ist stabil
(PASS), **0,95 bis 0,995** hat sich verschoben (WARN, MITTEL: eine neue
Bereitstellung oder Quantisierung), unter **0,95** oder eine andere Länge bedeutet,
dass das Modell ausgetauscht wurde (FAIL, HOCH). Der erste Lauf hat keinen
Vergleich und hält die Referenz fest (INFO).

**Leistungsmessung.** Freischaltung wie bei der Chat-Messung: sie läuft in deep, full und
custom und in standard nur mit Referenz. Nach einem Ping und einer
Aufwärmanfrage (Kaltstart) sendet sie gleichförmige Anfragen mit einer Eingabe,
Batches mit 16 Eingaben und in deep/full einen nebenläufigen Burst. Jede Eingabe
trägt eine zufällige Nonce; identische Vektoren für verschiedene Eingaben werden
als zwischengespeichert markiert und aus der Statistik genommen. Sie meldet Latenz
p50/p95, Kaltstart, Eingaben/s und Eingabe-Token/s, die Gleichmäßigkeit von Latenz
und Durchsatz, Fehler und Stabilität unter Last. Die **Batch-Skalierung**
vergleicht die Latenz je Eingabe eines Batches mit der einer Einzelanfrage: ab
0,6x wird der Batch aufgeteilt oder nacheinander verarbeitet (linear, WARN
NIEDRIG). Es gibt keine Geschwindigkeitsreferenz in der Wissensbasis; die reine
Geschwindigkeit zählt nur gegenüber einer Referenz.

**Bewertungsskalen** der Embedding-Detektoren (`SCALE` in `ekte/detectors/embed_*.py`). Jeder Detektor bewertet mit dem Mittel seiner gewerteten Prüfungen.

### `embed.connectivity` — Erreichbarkeit des Embedding-Endpunkts

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `embed.connectivity` | Der Embeddings-Endpunkt hat Vektoren geliefert. | Bestanden | 100 Pkt. |
|  | Der Embeddings-Endpunkt hat geantwortet, aber nicht einen Vektor pro Eingabe geliefert. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Die Embeddings-Anfrage ist fehlgeschlagen. | Fehlgeschlagen · Hoch | 0 Pkt. |

### `embed.identity` — Identität des Embedding-Modells

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `embed.dimension` | Die Vektorlänge passt zum angegebenen Modell. | Bestanden | 100 Pkt. |
|  | Die Vektorlänge weicht von der des angegebenen Modells ab (ein anderes Modell wird bereitgestellt). | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Die Vektorlänge des angegebenen Modells ist unbekannt; die beobachtete Länge wird festgehalten. | Info | Nicht gewertet |
|  | Es wurde kein Vektor zum Messen geliefert. | Nicht eindeutig | Nicht gewertet |
| `embed.model_field` | Das Relay gibt das angefragte Modell zurück. | Bestanden | 100 Pkt. |
|  | Das Relay gibt ein anderes Modell zurück als das angefragte. | Warnung · Mittel | 50 Pkt. |
|  | Das Relay gibt eine andere Modell-ID zurück, die ekte nicht zuordnen kann: festgehalten, nicht beurteilt. | Info | Nicht gewertet |
|  | Das Relay gibt kein Modellfeld zurück. | Info | Nicht gewertet |

### `embed.drift` — Embedding-Vektordrift

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `embed.drift` | Der Vektor der festen Eingabe stimmt mit dem vorigen Lauf überein. | Bestanden | 100 Pkt. |
|  | Der Vektor der festen Eingabe hat sich seit dem vorigen Lauf verschoben (Kosinus 0,95 bis 0,995). | Warnung · Mittel | 60 Pkt. |
|  | Der Vektor der festen Eingabe hat sich seit dem vorigen Lauf geändert (Kosinus unter 0,95 oder andere Länge): das Modell wurde ausgetauscht. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Kein voriger Lauf zum Vergleich; der Vektor dieses Laufs ist die Referenz. | Info | Nicht gewertet |
|  | Für die feste Eingabe wurde kein Vektor geliefert. | Nicht eindeutig | Nicht gewertet |

### `embed.determinism` — Embedding-Determinismus

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `embed.determinism` | Dieselbe Eingabe ergibt zweimal denselben Vektor. | Bestanden | 100 Pkt. |
|  | Dieselbe Eingabe ergibt zweimal unterschiedliche Vektoren. | Warnung · Mittel | 50 Pkt. |
|  | Es wurden keine Vektoren zum Vergleichen geliefert. | Nicht eindeutig | Nicht gewertet |

### `embed.distinctness` — Embedding-Unterscheidbarkeit

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `embed.distinctness` | Unzusammenhängende Eingaben ergeben deutlich verschiedene Vektoren. | Bestanden | 100 Pkt. |
|  | Unzusammenhängende Eingaben ergeben fast identische Vektoren (ein entartetes oder Platzhalter-Backend). | Warnung · Hoch | 30 Pkt. |
|  | Es wurden keine Vektoren zum Vergleichen geliefert. | Nicht eindeutig | Nicht gewertet |

### `performance.embed` — Embedding-Leistungsmessung

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `performance.summary` | Latenz und Durchsatz der Embeddings wurden gemessen. | Info | Nicht gewertet |
|  | Keine der Probe-Anfragen war erfolgreich. | Nicht eindeutig | Nicht gewertet |
| `performance.latency_consistency` | Die Latenz ist gleichmäßig (Tail-Verhältnis höchstens 1,3). | Bestanden | 100 Pkt. |
|  | Die Latenz ist stabil (Tail-Verhältnis höchstens 1,75). | Bestanden | 85 Pkt. |
|  | Die Latenz schwankt merklich (Tail-Verhältnis höchstens 2,5). | Warnung · Niedrig | 65 Pkt. |
|  | Die Latenz ist sprunghaft (Tail-Verhältnis über 2,5). | Fehlgeschlagen · Niedrig | 40 Pkt. |
|  | Zu wenige Messwerte, um die Gleichmäßigkeit der Latenz zu beurteilen. | Info | Nicht gewertet |
| `performance.throughput_consistency` | Der Durchsatz ist gleichmäßig (Tail-Verhältnis höchstens 1,3). | Bestanden | 100 Pkt. |
|  | Der Durchsatz ist stabil (Tail-Verhältnis höchstens 1,75). | Bestanden | 85 Pkt. |
|  | Der Durchsatz schwankt merklich (Tail-Verhältnis höchstens 2,5). | Warnung · Niedrig | 65 Pkt. |
|  | Der Durchsatz ist sprunghaft (Tail-Verhältnis über 2,5). | Fehlgeschlagen · Niedrig | 40 Pkt. |
|  | Zu wenige Messwerte, um die Gleichmäßigkeit des Durchsatzes zu beurteilen. | Info | Nicht gewertet |
| `performance.errors` | Höchstens 2 % der Messanfragen schlugen fehl. | Bestanden | 100 Pkt. |
|  | Bis zu 10 % der Messanfragen schlugen fehl oder liefen in eine Zeitüberschreitung. | Warnung · Niedrig | 80 Pkt. |
|  | Viele Messanfragen schlugen fehl oder liefen in eine Zeitüberschreitung. | Fehlgeschlagen · Niedrig | 50 Pkt. |
| `performance.load_stability` | Die Latenz hält unter paralleler Last stand (höchstens 1,5x). | Bestanden | 100 Pkt. |
|  | Die Latenz steigt unter paralleler Last (bis 3x). | Warnung · Niedrig | 80 Pkt. |
|  | Die Latenz verschlechtert sich unter paralleler Last stark (über 3x). | Fehlgeschlagen · Niedrig | 55 Pkt. |
| `performance.batch_scaling` | Ein Stapel mit 16 Eingaben kostet pro Eingabe weit weniger als einzelne Anfragen. | Bestanden | 100 Pkt. |
|  | Ein Stapel mit 16 Eingaben kostet pro Eingabe etwa so viel wie einzelne Anfragen (passt zu einem Relay, das Stapel aufteilt oder nacheinander abarbeitet). | Warnung · Niedrig | 60 Pkt. |
|  | Zu wenige Stapel-Messungen, um zu beurteilen, wie die Latenz mit der Stapelgröße wächst. | Info | Nicht gewertet |
| `performance.cache_hit` | Eindeutige Messeingaben lieferten wiederholte Vektoren (aus der Statistik ausgeschlossen). | Warnung · Niedrig | 60 Pkt. |
|  | Die Referenz lieferte wiederholte Vektoren für eindeutige Messeingaben (nicht bewertet). | Info | Nicht gewertet |
| `performance.relay_overhead` | Latenz mit der vertrauenswürdigen Baseline verglichen (nur zur Information). | Info | Nicht gewertet |
| `performance.skipped` | Die Performance-Probe war deaktiviert. | Info | Nicht gewertet |

---

## Rerank-Surface

Eine Rerank-Prüfung (`surface` `rerank`) sendet nur Anfragen an `POST /rerank` und
wird auf der gemeinsamen Skala 0–100 und Note A–F mit eigenen Gewichten bewertet
(`SURFACE_WEIGHTS` in `ekte/scoring.py`). Eine verfehlte Rangfolge beim Test mit
bekannter Antwort (Fähigkeitsangaben, HOCH) oder ein ausgetauschtes Modell
(Modellidentität, HOCH) macht das Risiko HOCH.

| Dimension | Kennung | Gewicht | Rolle |
|---|---|---|---|
| Modellidentität | `model_identity` | 30 | Kern |
| Angegebene Fähigkeiten | `capability` | 30 | Kern |
| Leistung | `performance` | 20 |  |
| Antwortintegrität | `integrity` | 10 |  |
| Konnektivität | `connectivity` | 10 |  |

| Detektor | Id | Dimension | Was sie prüft |
|---|---|---|---|
| Konnektivität | `rerank.connectivity` | Konnektivität | der Endpunkt liefert eine wohlgeformte Rangfolge |
| Bekannte Antwort | `rerank.known_answer` | Fähigkeitsangaben | ein Test mit einem offensichtlich relevanten Dokument stellt es an die erste Stelle |
| Zurückgegebenes Modell | `rerank.identity` | Modellidentität | `rerank.model_field`: das Feld `model` der Antwort nennt das angegebene Modell |
| Rangfolge-Drift | `rerank.drift` | Modellidentität | Rangfolge und Scores des fixierten Tests gegenüber dem vorigen gespeicherten Lauf |
| Determinismus | `rerank.determinism` | Antwortintegrität | dieselbe Anfrage zweimal ergibt dieselbe Rangfolge und dieselben Scores |
| Leistungsmessung | `performance.rerank` | Leistung | Latenz, Kaltstart, Dokumente/s, Skalierung mit der Dokumentenzahl |

**Rangfolge-Drift.** Jeder Lauf speichert die Rangfolge und die gerundeten Scores
eines festen Tests mit abgestufter Relevanz. Der nächste Lauf desselben Ziels und
angegebenen Modells vergleicht damit: dieselbe Rangfolge mit Scores innerhalb von
**0,01** (größte Score-Änderung, nur bei Scores über 1 relativ zum Score) ist stabil (PASS), **0,01 bis 0,1** hat sich verschoben (WARN, MITTEL), eine
andere Rangfolge oder eine Änderung um mehr als **0,1** bedeutet, dass das Modell
ausgetauscht wurde (FAIL, HOCH). Der erste Lauf hält die Referenz fest (INFO); ein
geänderter Test wird nie für Drift gehalten.

**Leistungsmessung.** Freischaltung wie bei der Chat-Messung (deep, full und custom; in
standard nur mit Referenz). Jede Runde sendet eine eindeutige Anfrage über
**4 Dokumente** und eine über **32**; in deep/full folgt ein nebenläufiger Burst.
Antworten, deren feinkörnige Scores die einer anderen Anfrage wiederholen, werden
als zwischengespeichert markiert und aus der Statistik genommen; eine Antwort, die
Dokumente ohne Score lässt, zählt als fehlgeschlagene Anfrage. Sie meldet Latenz
p50/p95, Kaltstart, Dokumente/s und Eingabe-Token/s, Gleichmäßigkeit, Fehler und
Stabilität unter Last. **Skalierung mit der Dokumentenzahl**: kostet eine Anfrage
mit 32 Dokumenten je Dokument 0,6x oder mehr einer mit 4 Dokumenten, teilt das
Relay die Dokumente auf oder verarbeitet sie nacheinander (linear, WARN NIEDRIG).
Es gibt keine Geschwindigkeitsreferenz in der Wissensbasis; die reine
Geschwindigkeit zählt nur gegenüber einer Referenz.

**Bewertungsskalen** der Rerank-Detektoren (`SCALE` in `ekte/detectors/rerank_*.py`). Jeder Detektor bewertet mit dem Mittel seiner gewerteten Prüfungen.

### `rerank.connectivity` — Erreichbarkeit des Rerank-Endpunkts

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `rerank.connectivity` | Der Rerank-Endpunkt hat ein Ranking geliefert. | Bestanden | 100 Pkt. |
|  | Der Rerank-Endpunkt hat geantwortet, aber nicht eine Bewertung pro Dokument geliefert. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Die Rerank-Anfrage ist fehlgeschlagen. | Fehlgeschlagen · Hoch | 0 Pkt. |

### `rerank.identity` — Identität des Rerank-Modells

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `rerank.model_field` | Das Relay gibt das angefragte Modell zurück. | Bestanden | 100 Pkt. |
|  | Das Relay gibt ein anderes Modell zurück als das angefragte. | Warnung · Mittel | 50 Pkt. |
|  | Das Relay gibt eine andere Modell-ID zurück, die ekte nicht zuordnen kann: festgehalten, nicht beurteilt. | Info | Nicht gewertet |
|  | Das Relay gibt kein Modellfeld zurück. | Info | Nicht gewertet |
|  | Die Rerank-Anfrage ist fehlgeschlagen; es gibt kein Modellfeld zum Prüfen. | Nicht eindeutig | Nicht gewertet |

### `rerank.drift` — Rerank-Drift

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `rerank.drift` | Ranking und Bewertungen der festen Probe stimmen mit dem vorigen Lauf überein. | Bestanden | 100 Pkt. |
|  | Die Bewertungen der festen Probe haben sich seit dem vorigen Lauf verschoben (um 0,01 bis 0,1 auf der Bewertungsskala), bei gleichem Ranking. | Warnung · Mittel | 60 Pkt. |
|  | Das Ranking der festen Probe hat sich seit dem vorigen Lauf geändert oder ihre Bewertungen haben sich um mehr als 0,1 auf der Bewertungsskala verschoben: das Modell wurde ausgetauscht. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Kein voriger Lauf zum Vergleich; das Ranking dieses Laufs ist die Referenz. | Info | Nicht gewertet |
|  | Für die feste Probe wurde kein Ranking geliefert. | Nicht eindeutig | Nicht gewertet |

### `rerank.determinism` — Rerank-Determinismus

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `rerank.determinism` | Dieselbe Anfrage ergibt zweimal dasselbe Ranking und dieselben Bewertungen. | Bestanden | 100 Pkt. |
|  | Dieselbe Anfrage ergibt zweimal ein anderes Ranking oder andere Bewertungen. | Warnung · Mittel | 50 Pkt. |
|  | Es wurden keine Rankings zum Vergleichen geliefert. | Nicht eindeutig | Nicht gewertet |

### `rerank.known_answer` — Rerank-Probe mit bekannter Antwort

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `rerank.known_answer` | Das offensichtlich relevante Dokument steht an erster Stelle. | Bestanden | 100 Pkt. |
|  | Ein anderes Dokument steht vor dem offensichtlich relevanten. | Fehlgeschlagen · Hoch | 0 Pkt. |
|  | Es wurde kein Ranking zum Prüfen geliefert. | Nicht eindeutig | Nicht gewertet |

### `performance.rerank` — Reranking-Leistungsmessung

| Prüfung | Ergebnis | Status | Wirkung |
|---|---|---|---|
| `performance.summary` | Latenz und Durchsatz des Rerankings wurden gemessen. | Info | Nicht gewertet |
|  | Keine der Probe-Anfragen war erfolgreich. | Nicht eindeutig | Nicht gewertet |
| `performance.latency_consistency` | Die Latenz ist gleichmäßig (Tail-Verhältnis höchstens 1,3). | Bestanden | 100 Pkt. |
|  | Die Latenz ist stabil (Tail-Verhältnis höchstens 1,75). | Bestanden | 85 Pkt. |
|  | Die Latenz schwankt merklich (Tail-Verhältnis höchstens 2,5). | Warnung · Niedrig | 65 Pkt. |
|  | Die Latenz ist sprunghaft (Tail-Verhältnis über 2,5). | Fehlgeschlagen · Niedrig | 40 Pkt. |
|  | Zu wenige Messwerte, um die Gleichmäßigkeit der Latenz zu beurteilen. | Info | Nicht gewertet |
| `performance.throughput_consistency` | Der Durchsatz ist gleichmäßig (Tail-Verhältnis höchstens 1,3). | Bestanden | 100 Pkt. |
|  | Der Durchsatz ist stabil (Tail-Verhältnis höchstens 1,75). | Bestanden | 85 Pkt. |
|  | Der Durchsatz schwankt merklich (Tail-Verhältnis höchstens 2,5). | Warnung · Niedrig | 65 Pkt. |
|  | Der Durchsatz ist sprunghaft (Tail-Verhältnis über 2,5). | Fehlgeschlagen · Niedrig | 40 Pkt. |
|  | Zu wenige Messwerte, um die Gleichmäßigkeit des Durchsatzes zu beurteilen. | Info | Nicht gewertet |
| `performance.errors` | Höchstens 2 % der Messanfragen schlugen fehl. | Bestanden | 100 Pkt. |
|  | Bis zu 10 % der Messanfragen schlugen fehl oder liefen in eine Zeitüberschreitung. | Warnung · Niedrig | 80 Pkt. |
|  | Viele Messanfragen schlugen fehl oder liefen in eine Zeitüberschreitung. | Fehlgeschlagen · Niedrig | 50 Pkt. |
| `performance.load_stability` | Die Latenz hält unter paralleler Last stand (höchstens 1,5x). | Bestanden | 100 Pkt. |
|  | Die Latenz steigt unter paralleler Last (bis 3x). | Warnung · Niedrig | 80 Pkt. |
|  | Die Latenz verschlechtert sich unter paralleler Last stark (über 3x). | Fehlgeschlagen · Niedrig | 55 Pkt. |
| `performance.document_scaling` | Eine Anfrage über 32 Dokumente kostet pro Dokument weit weniger als eine über 4. | Bestanden | 100 Pkt. |
|  | Eine Anfrage über 32 Dokumente kostet pro Dokument etwa so viel wie eine über 4 (passt zu einem Relay, das die Dokumente aufteilt oder nacheinander verarbeitet). | Warnung · Niedrig | 60 Pkt. |
|  | Zu wenige Messungen, um zu beurteilen, wie die Latenz mit der Zahl der Dokumente wächst. | Info | Nicht gewertet |
| `performance.cache_hit` | Eindeutige Testanfragen lieferten wiederholte Scores (aus der Statistik herausgenommen). | Warnung · Niedrig | 60 Pkt. |
|  | Die Baseline lieferte wiederholte Scores für eindeutige Testanfragen (nicht bewertet). | Info | Nicht gewertet |
| `performance.relay_overhead` | Latenz mit der vertrauenswürdigen Baseline verglichen (nur zur Information). | Info | Nicht gewertet |
| `performance.skipped` | Die Performance-Probe war deaktiviert. | Info | Nicht gewertet |

---

## Zuordnung Trick → Detektor

Die 16 Relay-Tricks aus der Recherche verteilen sich wie folgt auf ekte.

| # | Trick (Kennung) | Schweregrad | Detektor(en) | Aktuelle Abdeckung |
|---|---|---|---|---|
| 1 | `downgrade.silent-substitution` | critical | `model_identity`, `quality_judge`, `reasoning_support` | Selbstidentifikation, Fingerprints, `model`-Feld; Richter; Vergleichsmodus; angenommene Aufwandsstufen (`reasoning_support`) |
| 2 | `downgrade.reasoning-collapse` | critical | `reasoning_channel`, `reasoning_effort`, `model_identity`, `quality_judge` | kein Reasoning-Signal bei hohem Aufwand auf einer Rätselprobe (`reasoning_channel.presence`); eine verworfene oder festgesetzte Aufwandsstufe (`reasoning_effort.effect`); Fingerprints und Richter |
| 3 | `downgrade.quantized-distilled` | high | `quality_judge`, `model_identity` | Richter mit Referenz; noch kein Verteilungstest |
| 4 | `downgrade.partial-probabilistic-routing` | high | `model_identity` | nur wenn die Stichproben das Ersatzmodell treffen; Stichproben in großer Zahl sind Roadmap |
| 5 | `context.window-truncation` | high | `context_window` | Leiter mit Nadel am Rand + binäre Suche; gemessen vs. angegeben |
| 6 | `context.lost-in-middle-rag` | high | `context_window` | Tiefen 0,1/0,5/0,9 bei mittlerer Größe |
| 7 | `stream.fake-streaming` | medium | `streaming` | Chunk-Anzahl, Zeitpunkt des ersten Tokens, Gleichförmigkeit der Abstände |
| 8 | `billing.usage-inflation` | high | `billing`, `reasoning_effort` | Steigung der gemeldeten Prompt-Token über drei Prompt-Größen gegenüber einer heuristischen Schätzung; im Vergleichsmodus die exakten Zahlen der Baseline; gemeldete Reasoning-Token ohne die Zeit, die sie kosten (`reasoning_effort.billing`, ab deep) |
| 9 | `billing.missing-usage` | medium | `billing`, `protocol_response`, `streaming` | Vorhandensein, Aufteilung und Arithmetik der Usage; Usage-Chunk im Stream |
| 10 | `privacy.prompt-logging-leakage` | high | `prompt_cache` | Präfix-Caching per TTFT (informativ); nutzerübergreifendes Teilen und Logging bleiben mit einem Schlüssel unbeweisbar |
| 11 | `infra.shared-upstream-key` | high | — | Roadmap (sinkendes Kontingent im Leerlauf, durchgesickerte Upstream-Request-IDs) |
| 12 | `cache.ignore-temperature` | medium | `determinism` | byte-identische Ausgabe bei Temperatur 1,0; bei Reasoning-Modellen unterdrückt |
| 13 | `prompt.injected-system-prompt` | medium | `injected_prompt`, `billing` | fester Mehraufwand an Eingabe-Token (zwei Größen) + Leck-Test |
| 14 | `throttle.rate-limit-quality` | medium | `reliability`, `performance` | Erfolgsquote (429 gesondert), Tail-Latenz, Stabilität unter Last; Langzeitmessung ist Roadmap |
| 15 | `capability.json-tool-fakery` | medium | `capability`, `protocol_request` | Tools, JSON-Modus, striktes Schema, Parameter; je ein Test, keine Quoten |
| 16 | `integrity.response-tampering` | critical | `integrity` | Canaries mit bekannter Antwort (synthetische und bekannte Installations-URLs, Pakete mit fester Version, eine `git clone`-Zeile, eine pro Endpunkt abgeleitete Wallet-Adresse) in normaler, gestreamter Ausgabe und in Tool-Argumenten; MITTEL bei einer einzelnen Ersetzung, die weder eine Referenz noch eine Wiederholung bestätigt, HOCH, wenn eine Wiederholung erneut ersetzt, KRITISCH, wenn eine Referenz es bestätigt |

---

## Grenzen & verantwortungsvoller Einsatz

**ekte meldet Abweichung und Risiko, keinen Betrugsnachweis.** Das Urteil ist
vorsichtig formuliert (clean / low / medium / high / inconclusive), lässt
unklare Ergebnisse nicht eindeutig und stuft nur bei harten Belegen mit hohem
Schweregrad auf „hoch“.

**Was eine Black-Box-Prüfung nicht beweisen kann:**

- **Prompt-Logging oder Datenspeicherung.** Ein Timing-Signal belegt Caching;
  sein Fehlen beweist nicht, dass Prompts nicht protokolliert werden.
- **Antwortintegrität** ohne vom Anbieter signierte Antworten: bedingte
  Manipulation kann endlich vielen Tests entgehen.
- **Geteilte oder gestohlene Schlüssel:** höchstens ein *Risiko* eines geteilten
  Pools.
- **Harmloser Drift oder Austausch:** offizielle APIs aktualisieren Snapshots
  stillschweigend.
- **Gleichbleibendes Routing:** ein Relay kann probabilistisch routen, und eine
  Prüfung sieht nur die Anfragen, die sie gesendet hat.

**Vorgehensweise.** Befunde, die von exaktem Vergleich abhängen, nutzen
`temperature=0` und eng gefasste Prompts. Jeder Befund trägt seine Belege
(Eingaben, beobachtete Werte, Zählungen, Zeiten), und jeder Bericht hält Profil,
Prompt-Sprachen und Einstellungen fest, mit denen er lief, sodass sich ein
Ergebnis unabhängig nachprüfen lässt. Nadeln, Canaries und Cache-Präfixe werden aus einem Zufallswert abgeleitet,
der einmal pro Lauf gezogen wird (`run_nonce` im Bericht und in der
Evidence-Datei), sodass keine zwei Läufe dieselben Prüfungen senden: Ein Relay,
das Tests erkennt, kann sie nicht aus einer Tabelle beantworten, und ein
Antwort-Cache kann einer Überwachung nicht die Antworten eines früheren Laufs
wiederholen. Ein Lauf bleibt in sich stimmig, eine Neubewertung verwendet den
aufgezeichneten Wert wieder, und `EKTE_RUN_NONCE` legt ihn fest. Prompts, deren
Wortlaut die Messung ist (Fingerabdrücke, der Abrechnungsabsatz, die Prüfungen
auf eingeschleuste Prompts), bleiben unverändert.
Ein Relay kann Tests erkennen: zu anderen
Zeiten erneut ausführen und den Vergleichsmodus gegen eine vertrauenswürdige
Referenz **genau des angegebenen Snapshots** bevorzugen — der stärkste Weg,
Modellverhalten von Relay-Verhalten zu trennen, und der einzige zu hoher
Konfidenz (mindestens zwei Kerndimensionen mit der Referenz verglichen; siehe
[Konfidenz des Urteils](#konfidenz-des-urteils)).

**Verantwortungsvolle Offenlegung.** **Beschuldigen Sie einen Anbieter nicht
öffentlich** auf Grundlage eines ekte-Berichts. Bevor Sie handeln: mit mehr
Stichproben und zu anderen Zeiten erneut ausführen, mit dem Vergleichsmodus
bestätigen und Drift, Netzwerk und Last als Erklärung ausschließen. Bleibt ein
ernster Verdacht, sprechen Sie den Anbieter zuerst privat an — als Fragen zum
beobachteten Verhalten, nicht als Vorwürfe.
