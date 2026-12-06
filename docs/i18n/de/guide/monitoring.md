# Überwachung

> [🇬🇧 English](../../../guide/monitoring.md) · [🇨🇳 中文](../../zh-CN/guide/monitoring.md) · [🇫🇷 Français](../../fr/guide/monitoring.md) · [🇪🇸 Español](../../es/guide/monitoring.md) · [🇵🇹 Português](../../pt/guide/monitoring.md) · [🇮🇹 Italiano](../../it/guide/monitoring.md) · **🇩🇪 Deutsch** · [🇳🇴 Norsk](../../nb/guide/monitoring.md)

Ein Relay kann heute das echte Modell liefern und es nächste Woche
stillschweigend austauschen. `ekte watch` wiederholt die Prüfung nach Zeitplan,
speichert jeden Lauf im Verlauf und alarmiert einen Webhook, wenn das Risiko eine
Schwelle überschreitet oder sich gegenüber dem vorherigen Lauf
**verschlechtert**.

```bash
ekte watch --base-url https://relay.example.com/v1 --api-key env:EKTE_API_KEY \
  --model gpt-4o --suite standard --interval 3600 \
  --alert-on medium --webhook "$FEISHU_WEBHOOK" \
  --alert-lang de                                     # oder --once für cron
```

Warnungen werden für **Slack / Feishu / DingTalk / generisches JSON** formatiert,
automatisch anhand der Webhook-URL erkannt, und in der Warnsprache verfasst —
standardmäßig Englisch; `--alert-lang en|zh|fr|es|pt|it|de|nb`. Die generische
JSON-Nutzlast hält ihre Schlüssel und Maschinenwerte (`risk_level`, `score`, …)
sprachneutral, übersetzt die für Menschen lesbaren (`text`, `headline`,
`key_findings`) und gibt die `language` an.

**In der Weboberfläche** führt `ekte serve` dieselben Überwachungen in einem
Hintergrund-Scheduler im Serverprozess aus, speichert jeden Lauf im **Verlauf**
und sendet dieselben Webhook-Warnungen. Einen Lauf im **Verlauf** öffnen und **Als Überwachung
einplanen** wählen. ekte übernimmt die Konfiguration dieses Laufs (Relay,
Modell, angegebenes Modell, Anbieter, Suite, benutzerdefinierte Dimensionen) in
eine pausierte Überwachung auf der Seite **Überwachung**; dort Intervall und
API-Schlüssel setzen (der Verlauf speichert nie Schlüssel) und sie
einschalten. Intervall, Schlüssel, **Warnschwelle**, Webhooks und **Sprache der
Warnungen** lassen sich auf jeder Überwachung direkt bearbeiten. Ein Klick auf
den Namen klappt die Karte auf Name, Status und letzten Lauf zusammen
(**Alle einklappen** / **Alle aufklappen** über der Liste; pro Browser
gemerkt), und das Filterpanel (Suche, Status, letztes Risiko, Endpunkttyp,
Relay, Suite) grenzt eine lange Liste ein wie im **Verlauf**.

Jede Überwachung hat ihre eigene Warnsprache (standardmäßig die Sprache der
Oberfläche), lässt sich sofort ausführen, pausieren oder löschen und bleibt an
das Wissensbasis-Profil gebunden, mit dem sie angelegt wurde, bis Sie es neu
binden.

Jeder Überwachungslauf und jeder Zyklus von `ekte watch` behält seine rohen
Anfragen und Antworten beim gespeicherten Lauf (siehe [Datenschutz](privacy.md));
die Einstellung **Rohe Anfragen/Antworten** einer Überwachung (**Behalten** /
**Nicht behalten**) und `ekte watch --no-evidence` schalten das ab.

Fällige Überwachungen laufen gleichzeitig, jede als eigenes Audit, aber nie mehr
als ein Audit pro Relay-Host auf einmal und insgesamt höchstens
`EKTE_MAX_PARALLEL_AUDITS`; ein Lauf wartet auf einen freien Platz (auch ein von
Hand gestartetes Audit kann sich hinter laufenden Überwachungen einreihen). Die
Zeit eines Laufs ist der Start seines Audits, nach einer etwaigen Wartezeit. Die
Prüfung auf Verschlechterung vergleicht mit dem zuletzt gespeicherten Lauf
desselben Relays und Modells, egal wie viele andere Läufe seitdem gespeichert
wurden. Die Warn-Webhooks eines Laufs werden gleichzeitig gesendet, sodass ein
langsamer oder toter Webhook die anderen nicht aufhält. Schlüssel werden
verschlüsselt in Ihrem lokalen Datenverzeichnis gespeichert und nie an den Browser zurückgegeben.

**Neu bewertete Läufe.** Überwachungen folgen der jüngsten Bewertung. Werden
die Läufe einer Überwachung mit einem neueren ekte neu bewertet (**Mit dieser
Version neu bewerten** oder **Alle mit dieser Version neu bewerten** im
Verlauf, `ekte rescore --replace` oder `--all`, oder die automatische
Neubewertung nach einem Update), behält jeder Lauf seinen Platz im Verlauf der
Überwachung mit seiner neuen Punktzahl, und die Prüfung auf Verschlechterung
des nächsten Laufs vergleicht mit dem neu bewerteten Urteil. Ist der neu
bewertete Lauf der jüngste der Überwachung, zeigt ihre Karte das neue Urteil
(die Zeit des letzten Laufs bleibt), und ihre Warnregeln werden auf das neue
Urteil angewandt: Die Webhooks erhalten eine Warnung, wenn es die Schwelle
erreicht oder schlechter ist als vor der Neubewertung, im generischen
JSON-Format markiert mit `"rescored": true` und den Versionen von Prüfung und
Bewertung. Die Neubewertung eines älteren Laufs einer Überwachung, oder eines
Laufs einer pausierten Überwachung, sendet nichts.

**Speicherung der API-Schlüssel.** Standardmäßig **speichert** ekte die
API-Schlüssel der Überwachungen **nicht**: Ein eingegebener Schlüssel bleibt nur
im Arbeitsspeicher von `ekte serve` und wird nie auf die Festplatte geschrieben.
Nach einem Neustart nennt die Seite **Überwachung** die Überwachungen, die
ihren Schlüssel erneut brauchen; sie warten (kein Fehllauf, kein Alarm), bis Sie
ihn eingeben. Überwachungen ohne Schlüssel und `env:`/`file:`-Verweise laufen
weiter. Sollen Schlüssel Neustarts überstehen, wählen Sie auf der Seite
**Überwachung** unter **Speicherung der API-Schlüssel** die Option
**Verschlüsselt auf diesem Rechner speichern**: Die Schlüssel liegen dann mit
einem Hauptschlüssel verschlüsselt in `watches.db`. Zurückschalten verschiebt die
gespeicherten Schlüssel in den Arbeitsspeicher und löscht sie aus `watches.db`.
Der Seitenhinweis zeigt den aktiven Modus, fragt vor dem Umschalten nach und
meldet, was verschoben wurde. Installationen, die bereits verschlüsselte Schlüssel
speichern oder `EKTE_SECRET_KEY` setzen, speichern sie weiter, bis Sie umschalten.

**Hauptschlüssel.** Die API-Schlüssel der Überwachungen sind mit einem
Hauptschlüssel verschlüsselt, den ekte nie auf die Festplatte schreibt. Wenn Sie
zum ersten Mal einen API-Schlüssel speichern, erstellt die Seite **Überwachung**
ihn und zeigt ihn ein einziges Mal: kopieren oder herunterladen, in einem
Passwortmanager aufbewahren (Ihr Browser kann ihn speichern) und zur Bestätigung
wieder einfügen. Nach jedem Neustart von `ekte serve` fragt die Seite erneut
danach (der Browser kann ihn ausfüllen); bis dahin warten Überwachungen, die ihn
brauchen, während Überwachungen ohne Schlüssel oder mit
`env:`/`file:`-Schlüsseln weiterlaufen. Die Statusleiste der Seite bietet
außerdem **Sperren**, **Wechseln** und **Schlüssel vergessen?** (verwirft die
verschlüsselten API-Schlüssel, damit Sie sie neu eingeben können). Für
unbeaufsichtigten Betrieb oder Docker übergeben Sie den Schlüssel als
`EKTE_SECRET_KEY` (siehe [Docker](docker.md));
`ekte secret status | export | rotate` verwalten ihn auf der Kommandozeile.

### Laufzeitfenster

Eine Überwachung kann ein **Laufzeitfenster** haben: die Wochentage und Stunden, in denen der Scheduler sie startet, etwa Mo–Fr, 07:00–19:00, Europe/Berlin. Es wird direkt auf der Seite „Überwachung“ bearbeitet (**Laufzeitfenster**, nach **Prüfintervall**); eine aus dem Verlauf geplante Überwachung legt es in ihrer Einrichtung fest, bevor sie aktiviert wird. Außerhalb des Fensters läuft die Überwachung nicht; ohne Fenster läuft sie wie bisher rund um die Uhr.

- Nur volle Stunden; `24:00` ist das Tagesende. Ein Ende vor oder gleich dem Start ergibt ein Nachtfenster: Es endet am nächsten Morgen und gehört zu dem Tag, an dem es beginnt (Freitag 22:00–06:00 umfasst Samstag 00:00–06:00).
- Maßgeblich ist die mitgespeicherte Zeitzone (IANA-Name), nie die des Servers. Sommerzeitwechsel schaden nicht: ekte prüft nur, ob *jetzt* im Fenster liegt.
- Eine Überwachung ist fällig, wenn ihr Intervall abgelaufen ist **und** sie im Fenster liegt. Nach einer Sperrzeit läuft sie beim Öffnen des Fensters einmal, nicht einmal pro verpasstem Slot. Ein geplanter Lauf, der auf sein Relay gewartet hat und dabei das Fensterende erreicht, wird übersprungen und nichts wird gespeichert.
- **Jetzt ausführen** ignoriert das Fenster. Das Pausieren einer Überwachung ist unabhängig davon.
- **Blinder Fleck:** Stunden außerhalb des Fensters werden nicht geprüft, und ein unehrliches Relay kann das Muster lernen. Der Editor zeigt, wie viele Wochenstunden nicht geprüft werden.
- `ekte watch` kennt kein Laufzeitfenster; nutzen Sie cron mit `--once`.
