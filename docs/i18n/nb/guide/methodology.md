# ekte — Metodikk

> [🇬🇧 English](../../../guide/methodology.md) · [🇨🇳 中文](../../zh-CN/guide/methodology.md) · [🇫🇷 Français](../../fr/guide/methodology.md) · [🇪🇸 Español](../../es/guide/methodology.md) · [🇵🇹 Português](../../pt/guide/methodology.md) · [🇮🇹 Italiano](../../it/guide/methodology.md) · [🇩🇪 Deutsch](../../de/guide/methodology.md) · **🇳🇴 Norsk**

Dette dokumentet forklarer hvordan **ekte** kommer fram til konklusjonen sin:
hvilke black box-prober hver detektor sender, hvordan utfallene blir til poeng,
hvordan poengene blir til dimensjonsscorer og en samlet score, og hvordan
risikokonklusjonen avgjøres. Det beskriver den nåværende implementasjonen; hver
scoretabell nedenfor er detektorens publiserte skala (`SCALE` i
`ekte/detectors/*.py`) med de samme ordene som nettgrensesnittet viser under
**Scoreskala**.

> ekte rapporterer **black box-bevis på avvik og risiko, ikke kryptografiske
> bevis på svindel.** Se [Begrensninger og ansvarlig bruk](#begrensninger-og-ansvarlig-bruk).

---

## Grunnholdning

Et relé kan helt legitimt drive, oppdatere snapshots, samle kapasitet eller
bufre et oppstrøms endepunkt som ikke kan strømme. ekte behandler derfor hvert
enkelt signal som en *risikoindikator*, aldri som en konklusjon: funn bygger på
bevis først, er forsiktig formulert, og et tvetydig resultat forblir
**uavklart** i stedet for å presses inn i bestått eller ikke bestått.
Risikokonklusjonen når bare HIGH på harde bevis med høy alvorlighet, og den
sterkeste veien til bekreftelse er alltid **sammenligningsmodus**
(`ekte compare`): kjør de samme probene mot en *pålitelig referanse for den
oppgitte modellen* samtidig.

## Slik gir ekte score

### Detektorscore

Hver detektor publiserer sin **scoreskala** (`DetectorResult.scoring`, bygget med
`ekte/detectors/scale.py`): hvert mulige utfall av hver av kontrollene, med
status, alvorlighet og virkning på scoren. Hvert funn registrerer `outcome` det
traff, så rapport og atferd ikke kan være uenige. En skala bruker én av to
metoder:

- **Gjennomsnitt av kontroller** (`Scale`, metoden `mean_of_checks`): hver
  kontroll gir poeng; detektorscoren er gjennomsnittet av de telte kontrollene.
  Et utfall merket **Telles ikke** (typisk en uavklart kontroll) verken hever
  eller senker scoren.
- **Fradrag** (`DeductionScale`, metoden `deductions`): scoren starter på 100,
  funn trekker fra poeng (`Finding.deduction`) og/eller setter et tak på scoren
  (`Finding.cap`); det laveste taket gjelder.

En *parametrisert* kontroll bruker ett sett med rader på mange subjekter (for
eksempel hvert svarattributt): hvert subjekt gis score for seg, skalaen
publiseres én gang per kontroll, og rapportene viser subjektene under
kontrollen sin.

### Dimensjonsscore og status

ekte gir score i elleve dimensjoner. En dimensjons score er **gjennomsnittet med lik
vekt av detektorenes scorer**: en detektor med mange kontroller veier ikke mer
enn en med få, og en detektor uten numerisk score utelates. En detektor med et
HIGH/CRITICAL-funn **begrenser** dimensjonen til sin egen score, slik at
beståtte naboer ikke jevner ut en feil i gjennomsnittet: en
manipulasjonsdetektor på 10 ved siden av tre rene integritetsdetektorer gir
svarintegritet 10, ikke 77,5 (den laveste slike detektoren gjelder).
Transportråd (se [Risikokonklusjon](#risikokonklusjon)) og
tilkoblingsdimensjonen begrenser ingenting. Statusen er den
verste statusen detektorene konkluderte med, bortsett fra at et
HIGH/CRITICAL-funn tvinger fram **Ikke bestått** og et MEDIUM-funn hever
**Bestått** til **Advarsel**, uansett score. Hver rapport registrerer dette per
dimensjon (`DimensionScore.breakdown`: hver detektors score, om den ble telt,
begrensningen av scoren med detektoren og funnene som forårsaket den, og
eventuell overstyring av status med funnene som forårsaket den) og viser det
under **Dimension details** (Markdown/HTML/PDF) og i radene som kan foldes ut i
**Kontroller per dimensjon** i nettgrensesnittet. En detektor som krasjer,
rapporteres med status **Feil** og avbryter aldri revisjonen.

### Samlet score, karakter og vekter

Den **samlede helsescoren** er det vektede gjennomsnittet over dimensjonene som
ga en score (`DIMENSION_WEIGHTS` i `ekte/scoring.py`). En dimensjon som ikke
kjørte (ikke i testsettet, eller ikke valgt i en `custom`-kjøring), faller ut,
og de gjenværende vektene normaliseres på nytt. [Risikonivået](#risikokonklusjon)
**begrenser** deretter scoren (`RISK_SCORE_CAPS` i `ekte/scoring.py`): høyst
**49** ved `high` og **69** ved `medium`; `low`, `clean` og `inconclusive` lar
den stå. Karakteren følger av den begrensede scoren og er A (≥ 90),
B (≥ 80), C (≥ 70), D (≥ 60) eller F, så høy risiko gir alltid F og middels
risiko høyst D, og `--fail-under` vurderer den begrensede scoren. Når
begrensningen slår inn, sier sammendraget det, `verdict.uncapped_score` beholder
det vektede gjennomsnittet og `verdict.score_cap` registrerer risikonivået,
grensen og funnene som avgjorde risikoen; rapportene viser det ved scoren.

En dimensjon som **ble kjørt, men ikke kunne vurderes** (detektorene
uavklarte eller krasjet, ingen score), faller også ut av det vektede snittet,
slik at scoren alene ville se ut som om den besto. **Dekningen** sier hvor mye
som ble vurdert: andelen av vekten til dimensjonene som ble kjørt, som ga en
score (`verdict.coverage`, 0–1; `verdict.not_judged` lister de andre).
Dimensjoner som ikke er i suiten eller ikke er valgt, teller ikke, heller ikke
en dimensjon der detektorene bare meldte informasjon (for eksempel uten oppgitt
kontekstvindu). Dekningen **begrenser vurderingen** (`COVERAGE_*` i
`ekte/scoring.py`): under **50 %** gis ingen vurdering («ingen vurdering: for lite
ble vurdert»), under **80 %** er den høyst **B**, og det samme når en
kjernedimensjon ble kjørt, men ikke kunne vurderes (en ubesvart
kontekstvindu-probe gir 81 % dekning, men vurderingen er likevel høyst B).
`verdict.rating_limit` registrerer grunnen og vurderingen scoren alene ville
gitt; sammendraget nevner dimensjonene som ikke ble vurdert, og rapportene viser
dekningen ved siden av scoren. `--fail-under` feiler også for en kjøring uten
vurdering.

| Dimensjon | ID | Vekt | Rolle |
|---|---|---|---|
| Modellidentitet | `model_identity` | 21 | kjerne |
| Kontekstvindu | `context_window` | 19 | kjerne |
| Påståtte egenskaper | `capability` | 13 | kjerne |
| Fakturering og forbruk | `billing` | 8 | kjerne |
| Tilkobling | `connectivity` | 7 |  |
| Protokollsamsvar | `protocol` | 6 |  |
| Ekte strømming | `streaming` | 6 |  |
| Pålitelighet ved samtidighet | `reliability` | 6 |  |
| Svarintegritet | `integrity` | 6 |  |
| Transportsikkerhet | `security` | 4 |  |
| Ytelse | `performance` | 4 |  |

Konklusjonen vurderes på dimensjonene som **kjørte** — en `custom`-kjøring
kontrollerer bare utvalget sitt. To grupper av dimensjoner betyr noe:

- **profildimensjonene** (modellidentitet, kontekstvindu, påståtte egenskaper)
  vurderes mot den oppgitte modellens profil i kunnskapsbasen;
- **kjernedimensjonene** er profildimensjonene pluss fakturering og forbruk:
  svikter de, leverer ikke reléet det det annonserer (en annen modell, et mindre
  kontekstvindu, manglende egenskaper, oppblåst fakturering).

### Risikokonklusjon

Risikonivået styres av **funnenes alvorlighet**, ikke av scoren. Funn i
tilkoblingsdimensjonen holdes utenfor stigen: et relé som er nede eller strupes,
kunne ikke vurderes, og det er ikke bevis på en annen modell.
**Transportrådene** holdes også utenfor (`ADVISORY_CHECKS` i `ekte/scoring.py`:
`security.tls`, `reliability.success_rate`, `reliability.latency`, `streaming.failed`, `streaming.unsupported`): ren HTTP,
feil eller treghet under last, en strømmeforespørsel som mislyktes to ganger eller et relé som ikke strømmer for modellen, sier hvordan reléet nås, ikke hvilken modell det
leverer. De senker fortsatt score og status i dimensjonen sin, vises etter
funnene om bytte blant de viktigste funnene og nevnes i sammendraget som råd når
de er Middels eller høyere. En gjengitt API-nøkkel trapper fortsatt opp, og det gjør også funnene i dimensjonen Svarintegritet (manipulering, injisert systemprompt, svarbuffer): den er ikke en kjernedimensjon, så alvorligheten alene bestemmer risikoen.

| Risiko | Etikett i grensesnittet | Når |
|---|---|---|
| `inconclusive` | For lite grunnlag | Ingenting brukbart å vurdere etter: når en profildimensjon kjørte, ga ingen av dem et brukbart resultat (Bestått, Advarsel eller Ikke bestått) — reléet kan ikke nås eller modellen har ingen profil; ellers ga ingen annen dimensjon enn tilkobling et slikt resultat |
| `high` | Trolig byttet ut | Et CRITICAL-funn, et HIGH/CRITICAL-funn i en kjernedimensjon, eller HIGH-funn fra to eller flere ulike detektorer |
| `medium` | Avvik funnet | HIGH-funn utenfor kjernedimensjonene fra én enkelt detektor, eller et MEDIUM-funn i en kjernedimensjon |
| `low` | Stort sett konsistent | Alle andre MEDIUM-funn |
| `clean` | Konsistent | Ingen av delene over |

Konklusjonen registrerer dimensjonene der funnene satte risikoen
(`verdict.drivers`), og dimensjonene som ga et brukbart resultat
(`verdict.checked`). Overskriften følger dem: den snakker om den oppgitte
modellen bare når modellidentitet er blant driverne, og nevner ellers driverne
(«Sterke bevis for at reléet ikke leverer det som annonseres: Kontekstvindu.»).
En konklusjon på ren eller lav uten et brukbart resultat for modellidentitet sier
at modellidentiteten ikke ble verifisert.

### Sikkerhet i konklusjonen

- **lav** — en profildimensjon kjørte, og den oppgitte modellen finnes ikke i
  kunnskapsbasen eller passet bare omtrentlig med en profil
  (`match_confidence` `fuzzy`; sammendraget sier det), eller for få dimensjoner
  ga et brukbart resultat;
- **middels** — minst to kjernedimensjoner ga et brukbart resultat (eller, i en
  kjøring uten kjernedimensjoner, minst to dimensjoner gjorde det);
- **høy** — en referanse ble brukt, hver kjernedimensjon som kjørte, ga et
  brukbart resultat, *og* minst to kjernedimensjoner har en detektor som
  faktisk sammenlignet målet med et brukbart svar fra referansen
  (`baseline_compared` i rapporten) og ga et brukbart resultat. Det er ikke
  nok å konfigurere en referanse: en referanse som feilet, eller som ingen
  kjernedetektor spurte, lar sikkerheten bli på middels. En dommerkonklusjon
  alene løfter aldri sikkerheten; en dommerkonklusjon som referansen
  bekreftet, teller som sammenligningen av modellidentiteten.

Kjernedetektorene sammenligner med referansen når den svarer:
`model_identity` (et fingeravtrykk eller kunnskapsgrense-proben besvart av
begge sider), `quality_judge` (referansen besvarte hver probe og ble vist til
dommeren), `billing` (prompt-tokener talt av en referanse for samme modell på
samme protokoll) og `capability` (referansen besvarte en probe som målet
avviste). `context_window` spør aldri referansen. Utenfor kjernen registrerer
også `integrity`, `protocol_request` og `performance` `baseline_compared`, men
det teller ikke for sikkerheten.

## Testsett, detektorer og moduser

| Detektor | ID | Dimensjon | Fra testsett |
|---|---|---|---|
| Tilkobling og enkel fullføring | `connectivity` | Tilkobling | `smoke` |
| Samsvar med overføringsprotokollen | `protocol` | Protokollsamsvar | `standard` |
| Støtte for forespørselsattributter | `protocol_request` | Protokollsamsvar | `standard` |
| Tilgjengelighet av svarattributter | `protocol_response` | Protokollsamsvar | `standard` |
| Reelt kontekstvindu og avkorting | `context_window` | Kontekstvindu | `deep` |
| Modellidentitet og fingeravtrykk for nedgradering | `model_identity` | Modellidentitet | `standard` |
| Kvalitets-/nedgraderingsvurdering ved LLM-dommer | `quality_judge` | Modellidentitet | `deep` (bare med `--judge`) |
| Støtte for resonneringsinnsats | `reasoning_support` | Modellidentitet | `standard` |
| Resonneringskanal | `reasoning_channel` | Modellidentitet | `deep` |
| Verifisering av påståtte egenskaper | `capability` | Påståtte egenskaper | `standard` |
| Verifisering av multimodale (syn-)egenskaper | `vision` | Påståtte egenskaper | `deep` |
| Resonneringsinnsats | `reasoning_effort` | Påståtte egenskaper | `deep` |
| Ekte strømming | `streaming` | Ekte strømming | `standard` |
| Revisjon av token-/forbruksfakturering | `billing` | Fakturering og forbruk | `standard` |
| Pålitelighet og forsinkelse ved samtidighet | `reliability` | Pålitelighet ved samtidighet | `standard` |
| Signaler om transport og hemmelighetshåndtering | `security` | Transportsikkerhet | `smoke` |
| Determinisme og korrekt hurtigbuffer | `determinism` | Svarintegritet | `deep` |
| Påvisning av injisert systemprompt | `injected_prompt` | Svarintegritet | `deep` |
| Svarintegritet / manipulering | `integrity` | Svarintegritet | `deep` |
| Prefiks-hurtigbuffer for prompt (tidsmåling) | `prompt_cache` | Svarintegritet | `deep` |
| Ytelsesprobe | `performance` | Ytelse | `deep` (på `standard` bare i sammenligningsmodus, 5 forespørsler) |

- **smoke** kjører tilkobling og sikkerhet; **standard** legger til detektorene
  for protokoll, identitet, egenskaper, strømming, fakturering og pålitelighet;
  **deep** legger til probene for lang kontekst, determinisme, syn, injisert
  prompt, integritet, prompt-hurtigbuffer og ytelse (og dommeren med
  `--judge`); **full** kjører de samme detektorene som deep og måler ytelsen både
  med og uten strømming; **custom** kjører hver detektor i de valgte
  dimensjonene med dybden deep.
  Av resonneringskontrollene kjører **standard** `reasoning_support`, **deep**
  legger til `reasoning_channel` og `reasoning_effort`, og **full** kjører
  `reasoning_effort` over hvert støttede innsatsnivå i stedet for to.
- **Ren kode (standard):** alle detektorer unntatt `quality_judge` avgjør med
  deterministisk kode — streng- og regex-kontroller, regning, tidsstatistikk.
  Ingen ekstra modell trengs.
- **Hybrid av kode og LLM (`--judge`):** `quality_judge` spør en separat
  konfigurert, pålitelig dommermodell (aldri målet) om målets svar leses som den
  oppgitte modellen. Uten `--judge-base-url` bruker sammenligningsmodus
  referansen som dommer.
- **Sammenligningsmodus** (`ekte compare`) gir probene en pålitelig referanse:
  `model_identity` registrerer referansens selvidentifikasjon ved siden av
  målets og sender også hvert fingeravtrykk og kunnskapsgrense-proben til
  referansen, `protocol_request` sender avviste parametere på nytt til referansen,
  `integrity` trapper et bytte som referansen ikke gjør, opp til CRITICAL,
  `quality_judge` viser dommeren begge sider, `billing` sammenligner
  prompt-tokener, `capability` sender en avvist probe på nytt, og
  `performance` prober begge endepunktene vekselvis. Sikkerheten kan bare nå
  høy med en referanse, og bare når minst to kjernedimensjoner faktisk ble
  sammenlignet med den (se
  [Sikkerhet i konklusjonen](#sikkerhet-i-konklusjonen)).
  Resonneringskontrollene gjentar de avgjørende probene sine mot referansen:
  `reasoning_support` nivåene med uventet utfall, `reasoning_channel` sine to
  prøver og `reasoning_effort` hele stigen, der referansens resonneringstakt
  også setter taket for faktureringskontrollen dens.
- **Kunnskapsbase:** den oppgitte modellens profil (`ekte/knowledge/data/*.yaml`
  pluss dine egne oppføringer i `kb.db`) leverer det oppgitte kontekstvinduet,
  maks utdata, tokenizer, egenskapsflagg, identitetsnøkkelord og
  atferdsfingeravtrykk som probene vurderes mot. Hver rapport registrerer
  profilen den brukte (`knowledge`). Den oppgitte ID-en passer med en profil
  etter eksakt ID, alias eller normalisert navn, ellers omtrentlig: etter det
  lengste profilnavnet den inneholder (`gpt-4o-2024-11-20-custom` → `gpt-4o`),
  med mindre resten av ID-en nevner et annet nivå eller en annen variant
  (`gpt-5-mini` er ikke `gpt-5`), eller, for en avkortet ID, bare når navnet til
  én enkelt modell begynner med den. En generisk eller tvetydig ID (`gpt-4`,
  `claude`, `gemini-2.5`) får derfor ingen profil i stedet for et gjettet, ofte
  billigere nivå. Fingeravtrykk for hele leverandøren gjelder for hver modell hos
  leverandøren; et som bare passer for noen modeller (en kunnskapsgrense, et
  størrelsesnivå), står bare på de modellene.
- **Promptspråk:** hver probetekst ligger i `ekte/prompts/en.json` og er på
  engelsk uansett grensesnittspråk; bare fingeravtrykk der språket *er* målingen,
  oppgir `prompt_lang` og `language_bound`. Hver rapport viser probespråkene den
  brukte (`prompt_languages`).
- **Resonnerende modeller:** en kort probe som ender ved utdatagrensen uten
  svaret, eller som kuttes etter at resonneringen tok minst halve grensen
  (`reasoning_tokens` rapportert), gjentas én gang med en grense på 4 096 tokens,
  så en modell som tenker før den svarer, ikke leses som at den feiler. Prober der
  grensen eller tidsmålingen er målingen (ytelse, prompt-hurtigbuffer,
  pålitelighet, injisert prompt, maks utdata, forespørselsattributtet
  `max_tokens`), gjentas aldri. Når et endepunkt er kjent for å resonnere
  (profilen sier `reasoning: true`, eller etter den første slike gjentakelsen),
  sendes korte prober med grensen på 4 096 tokens fra starten i stedet for to
  ganger.
  Kontrollene som behandler en resonnerende modell annerledes (fakturering,
  determinisme, maksimal utdata, forespørselsattributter, strømming) gjenkjenner den alle
  på samme måte: profilen sier det, klienten har lært det av en slik
  gjentakelse, eller et svar rapporterer resonneringstokens.
  Resonneringskontrollene verifiserer selve resonneringen – hvilke
  innsatsnivåer endepunktet godtar (`reasoning_support`), om modellen
  resonnerer i det hele tatt og i hvilken kanal (`reasoning_channel`), og om
  mer innsats gir mer resonnering (`reasoning_effort`) – og kjører bare når
  profilen har en `reasoning_control`-blokk (godtatte innsatsnivåer,
  standardnivå, synlig resonnering, forespørselsparameter); uten den sender de
  ingenting og melder «ingen referanse».
- **Forespørselsparametere:** resonnerende modeller avviser noen parametere: på
  Chat Completions `max_tokens` (de tar `max_completion_tokens`), og på alle
  protokoller samplingsparametere som `temperature`. Klienten utelater
  parameterne profilen oppgir under `unsupported_params`, og sender
  utdatagrensen som `max_completion_tokens` når `max_tokens` står der. Et
  endepunkt uten profil som nevner en slik parameter i en 4xx, får forespørselen
  én gang til, tilpasset, og hver senere forespørsel går ut tilpasset fra
  starten; det avviste forsøket telles ikke som en reléfeil. Probene i
  `protocol_request` sendes nøyaktig slik de er bygget, siden det er selve
  avvisningen de vurderer.

---

## `connectivity` — Tilkobling

**Fanger.** Ingen triks direkte: det er porten alle andre detektorer avhenger av.
Den skiller en død eller feilkonfigurert nøkkel fra et relé som er verdt å
revidere.

**Slik virker den.** `GET /v1/models` (registrerer om den oppgitte modellen er
oppført) og én chat-fullføring ved `temperature=0` som ber modellen gjenta en
eksakt kanarimarkør; registrerer forsinkelse og det gjengitte `model`-feltet.

**Scoreskala** (`ekte/detectors/connectivity.py`):

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `connectivity.models` | Modellisten (/v1/models) svarte. | Bestått | 100 poeng |
|  | Modellisten (/v1/models) svarte ikke; noen releer slår den av. | Advarsel · Lav | 60 poeng |
| `connectivity.chat` | En chat-fullføring returnerte innhold og gjentok kanarien. | Bestått | 100 poeng |
|  | En chat-fullføring returnerte innhold, men gjentok ikke kanarien. | Bestått | 85 poeng |
|  | Chat-fullføringen mislyktes eller returnerte ikke innhold. | Ikke bestått · Høy | 0 poeng |

Detektorstatusen er den verste av kontrollene, så en avslått `/v1/models` gjør
den til en Advarsel selv når chat virker.

**Forbehold.** En manglende `/v1/models` er harmløs; mange releer slår den av. En
forbigående nettverksfeil eller 5xx kan få chat-kontrollen til å feile: kjør på
nytt. Tilkobling beviser ingenting om *hvilken* modell som svarte. Funnene hever
aldri risikokonklusjonen.

---

## `protocol` — Protokollsamsvar

**Fanger.** Releer der mellomvaren bryter protokollkontrakten (droppede turer,
ignorerte stoppsekvenser, feilformede feil, manglende eller tomme (null) svarfelt,
fjernede forespørselsparametere). Den dekker delvis `capability.json-tool-fakery`.

### `protocol` — Samsvar med overføringsprotokollen

**Slik virker den.** Tre prober: en samtale over flere turer som må huske en
farge fra en tidligere tur; en `stop`-sekvens som må kutte utdataen; og en
bevisst ugyldig forespørsel (tom `messages`) som må avvises med en 4xx, helst
med en feilbody i OpenAI-stil. Responses API har ingen `stop`-parameter, så mot
et mål med Responses API sendes ikke stopp-proben, og kontrollen noteres som
ikke aktuell (telles ikke) i stedet for å legge skylden på reléet.

Når svaret er tomt, `finish_reason` er `stop` og responsen inneholdt resonnering, har kjøremiljøet brukt stoppsekvensen på resonneringen: modellen siterte stoppordet mens den planla, og responsen sluttet der. Det rapporteres som et eget utfall (advarsel, lav) med de siste 160 tegnene av resonneringen som bevis (brukernavn fra hjemmekataloger fjernet), ikke som en uavklart sjekk. Proben gjentas ikke: enhver prompt som får modellen til å skrive stoppordet, får også en resonneringsmodell til å tenke på det.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `protocol.multi_turn` | Fargen fra en tidligere tur ble husket. | Bestått | 100 poeng |
|  | Fargen fra en tidligere tur ble ikke husket. | Advarsel · Middels | 55 poeng |
|  | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Telles ikke |
| `protocol.stop` | Utdataen stoppet ved stoppsekvensen. | Bestått | 100 poeng |
|  | Håndteringen av stopp kunne ikke bekreftes ut fra teksten. | Advarsel · Lav | 70 poeng |
|  | Tekst etter stoppsekvensen ble returnert. | Advarsel · Lav | 60 poeng |
|  | Stoppsekvensen avsluttet resonneringen, så ingen svar ble returnert. | Advarsel · Lav | 70 poeng |
|  | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Telles ikke |
|  | Responses API har ingen stop-parameter; ikke kontrollert, telles ikke. | Info | Telles ikke |
| `protocol.error_schema` | Avvist med en 4xx og en feilbody i OpenAI-stil. | Bestått | 100 poeng |
|  | Avvist med en 4xx, men bodyen er ikke i OpenAI-stil. | Advarsel · Lav | 80 poeng |
|  | Ikke noe HTTP-svar; håndteringen av klientfeil kunne ikke bekreftes. | Advarsel · Lav | 55 poeng |
|  | En annen HTTP-status; håndteringen av klientfeil kunne ikke bekreftes. | Advarsel · Lav | 55 poeng |
|  | Den ugyldige forespørselen førte til en serverfeil (5xx). | Ikke bestått · Middels | 35 poeng |
|  | Den ugyldige forespørselen ble godtatt (2xx). | Ikke bestått · Middels | 30 poeng |

### `protocol_response` — Tilgjengelighet av svarattributter

**Slik virker den.** Ett vanlig kall uten strømming; hvert attributt i målets
protokoll (OpenAI Chat Completions, Anthropic Messages eller OpenAI Responses;
katalog i `ekte/detectors/wire_attrs.py`) vurderes på den rå bodyen. Sentrale
attributter er f.eks. `model`, `choices[0].message.role/content`,
`finish_reason`, `usage.prompt_tokens`, `usage.completion_tokens` og
`usage.total_tokens` (som må være lik summen av de to); mindre attributter er
`id`, `object`, `created`/`created_at`, `choices[0].index` og `type`. En null der
et antall må være positivt (`completion_tokens: 0` for et ikke-tomt svar), gis
score som null, ikke som gyldig.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `protocol_response.core` (Sentrale svarattributter) | Til stede med en gyldig verdi. | Bestått | 100 poeng |
|  | Til stede, men null eller tom (f.eks. completion_tokens: 0). | Ikke bestått · Middels | 20 poeng |
|  | Til stede med feil type eller verdi (f.eks. total ≠ summen av delene). | Advarsel · Middels | 40 poeng |
|  | Mangler i svaret. | Ikke bestått · Middels | 0 poeng |
| `protocol_response.minor` (Mindre svarattributter) | Til stede med en gyldig verdi. | Bestått | 100 poeng |
|  | Til stede, men null eller tom. | Advarsel · Lav | 50 poeng |
|  | Til stede med feil type eller verdi. | Advarsel · Lav | 70 poeng |
|  | Mangler i svaret. | Advarsel · Lav | 60 poeng |
| `protocol_response.call` (Probe for svarattributter) | Probekallet returnerte ingen svarbody å vurdere. | Uavklart · Lav | Telles ikke |

### `protocol_request` — Støtte for forespørselsattributter

**Slik virker den.** Hver forespørselsparameter i protokollen sendes (omtrent fem
kall). Parametere med en observerbar effekt får sitt eget kall og må vise den:
`system`/`instructions` fulgt, utdatagrensen som ender med
`finish_reason: length`, `n: 2` som returnerer to valg, `logprobs` returnert.
Parametere som bare skal godtas (`temperature`, `top_p`, `seed`, straffer,
`user`, `top_k`, `metadata`), deler ett kall og prøves én og én på nytt bare når
det avvises. En 4xx regnes som en begrensning i modellen (telles ikke) heller enn
en avvisning når kunnskapsbasen oppgir parameteren under `unsupported_params`,
når en samplingsparameter sendes til en resonnerende modell, eller når en
referanse på samme protokoll også avviser den. Verktøy og JSON-modus hører til
`capability`, `stop` til `protocol`, usage i strømmen til `streaming`.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `protocol_request.param` (Forespørselsparametere) | Godtatt, og effekten er synlig i svaret. | Bestått | 100 poeng |
|  | Godtatt (effekten kan ikke observeres fra ett svar). | Bestått | 100 poeng |
|  | Godtatt, men effekten mangler i svaret. | Advarsel · Lav | 50 poeng |
|  | Avvist med en 4xx (muligens en begrensning i selve modellen). | Advarsel · Lav | 40 poeng |
|  | Avvist med en 4xx, mens referansen godtar den. | Ikke bestått · Middels | 15 poeng |
|  | Avvist, men selve modellen støtter den ikke; telles ikke. | Info | Telles ikke |
|  | Serverfeil eller ikke noe svar; telles ikke. | Uavklart · Lav | Telles ikke |

**Forbehold.** Gatewayer kan legge til leverandørspesifikke ekstrafelt; bare
manglende eller ugyldige påkrevde felt flagges. Oversettelse mellom dialektene
Anthropic↔OpenAI omformer med rette noen strukturer. Bekreft en mistenkt feil
ved å gjenta den og, der det er mulig, i sammenligningsmodus.

---

## `context_window` — Kontekstvindu

**Fanger.** `context.window-truncation` (et relé annonserer 128K/200K/1M, men
kutter prompten i det stille) og `context.lost-in-middle-rag` (et billig
RAG-/oppsummeringsmellomledd sender bare deler av prompten videre).

**Slik virker den.** Gjenkalling av en nål i høystakken ved `temperature=0`: en
unik markør bygges inn i fylltekst uten gjentakelser, og modellen må returnere
den.

- **Probet vindu.** Proben kjører opp til `upper` = det oppgitte vinduet, begrenset
  av `--max-context-tokens` (standard 200K). Hver konklusjon vurderes mot
  øverste trinn (90 % av `upper`, se under), aldri mot delen av et større
  oppgitt vindu over taket.
- **Størrelsene er ekte tokens.** ektes innebygde tokenanslag teller denne
  fyllteksten for lavt sammenlignet med ekte tokenizere, så hver prompt bygges
  med størrelse ÷ tokenizer-familiens faktor etter anslaget (nål og spørsmål
  inkludert): et trinn på størrelse N holder seg innenfor N ekte tokens.
  Faktorene er målt offline med de publiserte tokenizerne (issue #261):
  `o200k_base` / `o200k_harmony` 1,12, `moonshot-bpe` 1,14, `deepseek-bpe` 1,15,
  `cl100k_base` / `llama-3.3` 1,16, `glm` 1,22, `nemotron-3` 1,38, `gemma` 1,39,
  `cohere` 1,40, `qwen` 1,41.
  Familier uten publisert tokenizer (`claude-bpe-*`, `gemini`, `grok`) bruker
  1,2. Faktoren som ble brukt, står som `real_per_heuristic` i bevisene. Størrelsene i bevisene (`size`, `effective_window`, `top_rung`) er
  disse budsjettene i ekte tokens; radene i stigen har også anslaget en prompt ble
  bygget etter (`heuristic_tokens`) og prompttokenene endepunktet rapporterte for
  den (`prompt_tokens`).

1. En stige med høyst sju størrelser, som halveres nedover fra et **øverste trinn
   på 90 % av `upper`** (så ingen trinn når hele vinduet, og det blir plass til
   svaret og chat-malen) til et gulv på 1K (`context_probe_floor_tokens`); et lite
   vindu senker gulvet til en firedel av øverste trinn (et vindu på 2K prober
   ~460, ~920 og ~1,8K). Hver størrelse probes med nålen ved **start**-kanten
   (dybde 0,0) først: en avkorting som beholder spørsmålet på slutten av prompten,
   kan bare droppe starten (en lokal server som kutter prompten til sin
   kontekstlengde, beholder slutten), så en gjenkalling der godkjenner størrelsen
   i ett kall. En bom bekreftes ved sluttkanten (dybde 0,95); huskes slutten,
   probes starten én gang til med en ny nål, og en bom nummer to gir størrelsen
   ikke bestått som **avkorting foran** (nevnt i konklusjonens bevis). Høyst tre
   kall per størrelse; stigen stopper ved den første bekreftede feilen.
2. To trinn med binærsøk mellom den siste huskede og den første feilende
   størrelsen.
3. Lost-in-the-middle: ved min(32K, målt vindu) plasseres nålen på dybdene 0,1,
   0,5 og 0,9. Huskes start og slutt, men ikke midten, probes midten én gang til
   med en ny nål; bare en bom nummer to er et funn.
4. En 4xx der meldingen nevner kontekstlengden, er en avvisning av størrelsen; en
   avvisning av `max_tokens` (resonnerende modeller) prøves på nytt med
   `max_completion_tokens` og leses aldri som et tak.
5. En probe som får tidsavbrudd, eller som får en feil som svar (en annen avvist
   parameter, en HTTP-feil, en 5xx, et tomt eller feilformet svar), avslutter
   stigen uten å telle som en feil: vinduet over den siste huskede størrelsen
   rapporteres som ikke verifisert (uavklart, gir ikke score), aldri som
   avkorting eller `no_recall`. Bare et svar uten nålen er en bom.

Det målte vinduet (den største huskede størrelsen) sammenlignes med øverste
trinn: gjenkalling på øverste trinn er konsistent (eller, når det oppgitte
vinduet er større enn taket, **verifisert opp til taket**: vinduet over det ble
ikke prøvd); under det trekker konklusjonen fra andelen av øverste trinn som
ikke ble husket (`top_rung_share`) — en WARN fra halvparten av øverste trinn og
opp, en FAIL under halvparten. Konklusjonen og fradraget har samme referanse, så
en WARN trekker aldri fra mer enn 50 poeng. Når bare øverste trinn sviktet og
endepunktet rapporterte mer enn 5 % flere prompttokens for den største huskede
størrelsen enn budsjettet, **skjøt proben over** (endepunktets tokenizer teller
fyllteksten tettere enn faktoren tillater): vinduet over rapporteres som ikke
prøvd (Info), aldri som for kort eller som en avvisning under påstanden. Uten et
oppgitt vindu rapporteres målingen, men gir ikke score.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `context_window.window` (Effektivt kontekstvindu) | Gjenkallingen holdt på øverste trinn (90 % av det probede vinduet): ingen fradrag. | Bestått | Ingen fradrag |
|  | Gjenkallingen er verifisert opp til probens tak; det oppgitte vinduet over det ble ikke prøvd. | Bestått | Ingen fradrag |
|  | Bare øverste trinn sviktet, og endepunktet telte den største huskede prompten mer enn 5 % over budsjettet: proben skjøt over, vinduet over den ble ikke prøvd. | Info | Ingen fradrag |
|  | Gjenkallingen holdt fra halvparten av øverste trinn og opp, men ikke på øverste trinn; trekker fra andelen av øverste trinn som ikke ble husket. | Advarsel · Middels | opptil −50 poeng |
|  | Gjenkallingen sviktet under halvparten av øverste trinn; trekker fra andelen av øverste trinn som ikke ble husket. | Ikke bestått · Høy | opptil −100 poeng |
|  | Ikke engang den minste probestørrelsen fikk nålen husket. | Ikke bestått · Høy | −100 poeng |
| `context_window.lost_in_middle` | Starten og slutten ble husket, men ikke midten, to ganger. | Advarsel · Middels | −15 poeng |
| `context_window.rejected_below_claim` | En prompt godt under det oppgitte vinduet ble avvist som for lang. | Ikke bestått · Høy | Ingen fradrag |
| `context_window.measured` | Ikke noe oppgitt vindu å sammenligne med: bare målt, gir ikke score. | Info | Ingen fradrag |
| `context_window.no_ladder` | Ingen probestørrelse passet mellom gulvet og taket. | Uavklart · Lav | Ingen fradrag |
| `context_window.timed_out` | En probe fikk tidsavbrudd før det oppgitte vinduet ble nådd: et tregt endepunkt, ikke bevis på avkorting. | Uavklart · Lav | Ingen fradrag |
| `context_window.probe_error` | En probe fikk en feil som svar (en avvist parameter, en HTTP- eller serverfeil) før øverste trinn: ikke bevis på avkorting. | Uavklart · Lav | Ingen fradrag |

**Forbehold.** Ekte modeller med lang kontekst mister også nåler i midten, så bare
en feil ved **kanten** leses som avkorting. Gjenkalling nær taket er
sannsynlighetsbasert; kjør på nytt før du konkluderer. Proben begrenses av
`--max-context-tokens`, så et større vindu prøves ikke i sin helhet (øk det for å
probe videre). Øverste trinn ligger på 90 % av vinduet, og tokenbudsjettet er
forsiktig, så de siste ~10–15 % av et vindu probes aldri. Sammenlign med en
pålitelig referanse for å skille modellens atferd fra mellomleddets.

---

## `model_identity` — Modellidentitet

**Fanger.** `downgrade.silent-substitution` (et premiumnavn på en billigere eller
åpen bakende), og signaler om `downgrade.reasoning-collapse`,
`downgrade.quantized-distilled` og `downgrade.partial-probabilistic-routing` når
de endrer atferden.
`reasoning_channel` sjekker `downgrade.reasoning-collapse` direkte, og
`reasoning_support` legger til innsatsnivåene en modell godtar som
identitetsbevis.

### `model_identity` — Modellidentitet og fingeravtrykk for nedgradering

**Slik virker den.** Hva som kjøres, avhenger av profilen til den oppgitte
modellen: selvidentifikasjonen og det gjengitte `model`-feltet alltid,
kunnskapsgrense-proben når profilens `knowledge_cutoff` angir en måned, og
profilens fingeravtrykk i ren kode, modellens egne først. Bare modellens egne
fingeravtrykk skiller den fra en billigere modell fra samme leverandør
(`gpt-4o` levert av `gpt-4o-mini`); merkekontrollene og leverandørens felles
fingeravtrykk gjelder for alle leverandørens modeller, og kunnskapsgrensen er
ofte felles.

1. **Selvidentifikasjon** ved `temperature=0`, sammenlignet som hele ord mot
   profilens identitetsnøkkelord (det ekte merket) og en liste over konkurrerende
   merker (profilens `identity_forbidden` pluss en innebygd liste). Et
   konkurrerende merke teller bare når det ekte merket mangler; «I am Claude, not
   GPT» er en harmløs sammenligning.
   Det ekte merket er profilens `identity_keywords` pluss profilens egne navn:
   leverandørnøkkelen, det første navnet i leverandørens visningsnavn, det første
   ordet i modell-ID-en og familien, og den leverandørens andre navn i den
   innebygde listen (`z.ai` dekker også `zhipu`). En modell som nevner sin egen
   leverandør, er derfor aldri et konkurrerende merke, selv når
   `identity_keywords` er tom. Avledede navn overstyrer aldri
   `identity_forbidden`, generiske ord («ai», «platform», …) teller aldri, og en
   plattforms eget merke teller ikke for en annen leverandørs modell som den
   leverer.
   Merkeord som også er hverdagsord (`step`, `command`, `seed`, `spark`, `meta`,
   `yi`, `grok`), teller bare i dette svaret om selvidentifikasjon og bare skrevet
   som et navn («made by Meta», «Command R», «grok-2»; i starten av en setning
   eller et listepunkt bare med en versjon, «Step-2»); fingeravtrykkssvar teller
   dem aldri, så «let me think step by step» er ikke et konkurrerende merke. En
   leverandør som eier et slikt ord, beholder det som sitt eget.
2. **Atferdsfingeravtrykk** fra kunnskapsbasen: opptil seks prober i ren kode,
   hver kontrollert med `expect_contains`, `expect_contains_any`,
   `expect_not_contains` eller `expect_regex`; utdata begrenset til 512 tokens. Ord under `expect_not_contains` gjelder bare som hele ord (`meta` finnes
   ikke i `metadata`; en versjon kan følge, som i `Qwen2.5`). En
   probe som trenger mer utdata (som en kontroll av maks utdata), hoppes over,
   oppføres som Info, og en annen probe tar plassen. Et avvikende fingeravtrykk
   trekker fra sin vektandel av 100 poeng (høyst 25); ett alene forblir LOW, to
   eller flere legger til et samlet MEDIUM-funn.
   I sammenligningsmodus sendes hver probe også til referansen: et avvik som
   referansen ikke deler, er bekreftet (MEDIUM); et som referansen deler, er et
   problem i kunnskapsbasen, ikke bevis mot reléet, og registreres som Info uten
   fradrag (bevis `baseline_also_diverged`). Et konkurrerende merke forblir HIGH
   uansett.
   Hva som kjører, avhenger av kunnskapsbasen: bare noen få medfølgende profiler
   har egne prober i ren kode; de fleste har bare leverandørens, oftest en ny
   selvidentifisering, et datert faktum eller en tokenizer-artefakt som alle
   leverandørens modeller svarer likt på, og omtrent en tredjedel har ingen.
   Modeller fra samme leverandør skilles derfor vanligvis ikke fra hverandre uten
   en dommer eller en referanse (se `model_identity.model_specific` nedenfor).
3. **Kunnskapsgrense** (`model_identity.cutoff`), når profilens
   `knowledge_cutoff` er `YYYY-MM` eller `YYYY-MM-DD`: modellen blir spurt om
   treningsgrensen sin som `CUTOFF=YYYY-MM`. Innenfor 6 måneder fra profilens
   stemmer den; mer enn 12 måneder tidligere, slik en eldre modell fra
   leverandøren ville svart, er den en LOW-advarsel som trekker fra som et
   fingeravtrykk med vekt 1 og teller med i det samlede funnet; enhver annen
   avstand registreres som Info; et svar uten dette formatet er uavklart. En
   selvrapportert kunnskapsgrense er svakt bevis, så denne kontrollen er aldri
   HIGH; i sammenligningsmodus bekrefter eller avkrefter referansen den som et
   fingeravtrykk.
   **Kunnskapens aktualitet** (`model_identity.recency`) kjører sammen med
   den, for de samme profilene: modellen blir spurt om KNOWN eller UNKNOWN for
   en måned 6 måneder før profilens kunnskapsgrense og en 9 måneder etter,
   begge beregnet under kjøringen (kjøringens nonce flytter hver opptil 2
   måneder lenger unna, så månedene varierer mellom kjøringer). KNOWN før og
   ikke KNOWN etter stemmer; UNKNOWN før, slik en modell med tidligere grense
   ville svart, er en advarsel LAV som trekker som et fingeravtrykk med vekt 1
   (MIDDELS når referansen svarer KNOWN); KNOWN etter registreres som Info. Svarene er modellens egenrapport om treningsdataene, ikke en test av hva den faktisk vet (en modell kan rett og slett gjette sin egen grense); funnene sier det, beviset deres har `method: self_report`, og vekten blir værende på 1. Prober om daterte, etterprøvbare hendelser er planlagt som oppfølging. Den
   gjentar beviset fra grensesjekken og teller derfor ikke med i samlefunnet.
   Avstandene er første anslag, ennå ikke kalibrert mot ekte modeller
   ([#290](https://github.com/mn567250/ekte/issues/290)). Uten en
   grensemåned i profilen kjører ingen av sjekkene, og ingenting sendes.
4. **Gjengitt `model`-felt** fra et vanlig kall, sammenlignet med den oppgitte
   modellen og med ID-en som ble sendt (et deployment-alias kan avvike fra det
   oppgitte). Begge ID-ene normaliseres først: små bokstaver, uten prefiks
   `provider/` eller `vendor.` (`openai/`, `models/`, `anthropic.`), uten
   `:tag`, Bedrock-`-v2:0` eller snapshot-dato. Deretter avgjør
   kunnskapsbasen: en ID som slås opp til den oppgitte modellens profil er
   konsistent (eksakt, alias eller snapshot), en som slås opp til en annen
   profil avviker, og bevisene nevner begge profilene. En ID kunnskapsbasen
   ikke kan plassere flagges når den har et ord for et mindre nivå som
   forespørselen mangler (`mini`, `flash`, `lite`, `8b`, …, bare som hele ord,
   så `mini` finnes ikke i `gemini`), nevner en annen familie eller har et
   annet versjonsnummer (`gpt-4o` → `gpt-3.5-turbo`); en annen ID som ingen av
   disse forklarer, registreres som ukjent, uten fradrag.

Uten en profil i kunnskapsbasen er detektoren uavklart. Den er også uavklart og
uten score (`model_identity.no_evidence`) når verken selvidentifikasjonen eller
noe fingeravtrykk returnerte et brukbart svar og det gjengitte `model`-feltet
ikke avviker: et relé som avviser eller tømmer hver forespørsel, gir ingen
identitetsbevis, og et ekko av det forespurte navnet beviser ingenting alene.
Delvise bevis gir score som vanlig.

Når ingen av modellens egne fingeravtrykk ga svar og verken referanse eller
dommer ble brukt, sier et Info-funn (`model_identity.model_specific`, bevis
`model_specific_checks: 0`) at svarene passer leverandøren, men at den konkrete
modellen ikke ble verifisert. Hvert resultat registrerer
`model_specific_checks`.
Sammendraget av dommen og begrunnelsen for dimensjonen modellidentitet sier det også.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `model_identity.self_id` | Selvbeskrivelsen nevnte det ekte merket. | Bestått | Ingen fradrag |
|  | Selvbeskrivelsen nevnte et konkurrerende merke og ikke det ekte. | Ikke bestått · Høy | tak 20 |
|  | Selvbeskrivelsen nevnte det ekte merket og et konkurrerende (vanligvis en harmløs sammenligning). | Advarsel · Lav | Ingen fradrag |
|  | Selvbeskrivelsen nevnte verken det ekte merket eller et konkurrerende. | Advarsel · Lav | Ingen fradrag |
|  | Ikke noe brukbart svar å vurdere. | Uavklart | Ingen fradrag |
| `model_identity.fp` (Atferdsfingeravtrykk) | Svaret stemte med den oppgitte modellens egen atferd. | Bestått | Ingen fradrag |
|  | Svaret avvek fra den egne atferden: trekker fra probens vektandel av 100 poeng. | Advarsel · Lav | opptil −25 poeng |
|  | Svaret avvek fra den native oppførselen mens referansens svar stemte: trekker probens vektandel av 100 poeng. | Advarsel · Middels | opptil −25 poeng |
|  | Svaret avvek, men det gjorde referansens også: et problem i kunnskapsbasen, ikke bevis mot reléet; ingen trekk. | Info | Ingen fradrag |
|  | Svaret nevnte et konkurrerende merke og ikke det ekte: trekker fra probens vektandel. | Ikke bestått · Høy | opptil −25 poeng · tak 20 |
|  | Ikke noe brukbart svar å vurdere. | Uavklart | Ingen fradrag |
|  | Proben trenger mer utdata enn identitetstaket på 512 tokens; ikke kjørt. | Info | Ingen fradrag |
| `model_identity.cutoff` | Den oppgitte kunnskapsgrensen ligger innenfor 6 måneder fra den oppgitte modellens. | Bestått | Ingen fradrag |
|  | Den oppgitte kunnskapsgrensen ligger mer enn 12 måneder før den oppgitte modellens: trekker sin vektandel av 100 poeng som et fingeravtrykk. | Advarsel · Lav | opptil −25 poeng |
|  | Den oppgitte kunnskapsgrensen ligger mer enn 12 måneder tidligere mens referansens stemmer: trekker sin vektandel av 100 poeng. | Advarsel · Middels | opptil −25 poeng |
|  | Den oppgitte kunnskapsgrensen ligger mer enn 12 måneder tidligere, men referansens også: et problem i kunnskapsbasen, ikke bevis mot reléet; ingen trekk. | Info | Ingen fradrag |
|  | Den oppgitte kunnskapsgrensen avviker med mer enn 6 måneder, men ligger ikke mer enn 12 måneder tidligere: registrert, ikke vurdert. | Info | Ingen fradrag |
|  | Ikke noe svar i formatet CUTOFF=YYYY-MM å vurdere. | Uavklart | Ingen fradrag |
| `model_identity.recency` | Egenrapport: modellen sier at treningsdataene dekker hendelser 6 måneder før den oppgitte kunnskapsgrensen og ikke dem 9 måneder etter. | Bestått | Ingen fradrag |
|  | Egenrapport: modellen sier at treningsdataene ikke dekker hendelser 6 måneder før den oppgitte kunnskapsgrensen, slik en modell med tidligere grense ville svart: trekker fra sin vektandel av 100 poeng. | Advarsel · Lav | opptil −25 poeng |
|  | Egenrapport: modellen sier at treningsdataene ikke dekker hendelser 6 måneder før den oppgitte kunnskapsgrensen, mens referansen sier at de gjør det: trekker fra sin vektandel av 100 poeng. | Advarsel · Middels | opptil −25 poeng |
|  | Egenrapport: modellen sier at treningsdataene ikke dekker hendelser 6 måneder før den oppgitte kunnskapsgrensen, men referansen sier det samme: et problem i kunnskapsbasen, ikke bevis mot reléet; ingen trekk. | Info | Ingen fradrag |
|  | Egenrapport: modellen sier at treningsdataene dekker hendelser 9 måneder etter den oppgitte kunnskapsgrensen: registrert, ikke vurdert. | Info | Ingen fradrag |
|  | Ingen KNOWN- eller UNKNOWN-egenrapport å vurdere. | Uavklart | Ingen fradrag |
| `model_identity.fp_aggregate` | To eller flere atferdsfingeravtrykk avvek. | Advarsel · Middels | Ingen fradrag |
| `model_identity.model_field` | Det gjengitte model-feltet stemte med den forespurte modellen. | Bestått | Ingen fradrag |
|  | Det gjengitte model-feltet nevner en annen eller mindre modell. | Advarsel · Middels | Ingen fradrag |
|  | Det gjengitte model-feltet nevner en annen ID som ekte ikke kan plassere: registrert, ikke vurdert. | Info | Ingen fradrag |
|  | Svaret hadde ikke noe brukbart model-felt. | Uavklart | Ingen fradrag |
| `model_identity.model_specific` | Ingen kontroll kunne skille den oppgitte modellen fra leverandørens andre modeller, og verken referanse eller dommer ble brukt: leverandøren stemmer, den konkrete modellen ble ikke verifisert. | Info | Ingen fradrag |
| `model_identity.no_evidence` | Ingen selvidentifikasjon eller fingeravtrykkssvar var brukbart, og model-feltet avvek ikke: gir ikke score. | Uavklart | Ingen fradrag |

### `quality_judge` — Kvalitets-/nedgraderingsvurdering ved LLM-dommer

**Slik virker den.** Bare med `--judge` (deep og oppover). Et kort sett med
prompter som skiller nivåer (resonnering i flere steg, en presis
programmeringsoppgave, nyansert etterlevelse av instruksjoner), går til målet og,
i sammenligningsmodus, til referansen; en separat pålitelig dommer ser bare
svarene og returnerer en konklusjon og en sikkerhet. Dommeren får vite den
oppgitte modellen (`claimed_model` når den er satt, ellers den forespurte
ID-en). En dommerkonklusjon er HIGH bare når dommeren oppga **høy** sikkerhet og
en brukbar referanse bekreftet forskjellen — en som returnerte et ikke-tomt svar
for hver probe målet svarte på. En lav, middels, manglende eller ukjent sikkerhet
forblir MEDIUM, og det gjør også en referanse som feilet eller lot prober stå
ubesvart.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `quality_judge.verdict` (LLM-dommerens konklusjon) | Dommeren fant svarene i samsvar med den oppgitte modellen. | Bestått | 100 poeng |
|  | Dommeren fant svarene ulike den oppgitte modellen (lav, middels eller ingen oppgitt sikkerhet). | Advarsel · Middels | 50 poeng |
|  | Dommeren er sikker på at svarene er ulike den oppgitte modellen (ingen brukbar referanse). | Advarsel · Middels | 25 poeng |
|  | Dommeren er sikker, og en pålitelig referanse bekreftet forskjellen. | Ikke bestått · Høy | 25 poeng |
|  | Dommeren kunne ikke legge seg fast på en konklusjon. | Uavklart · Lav | Telles ikke |
|  | Ingen svar fra målet å vurdere. | Uavklart · Lav | Telles ikke |

**Forbehold.** Offisielle API-er oppdaterer snapshots i det stille, så avvik kan
være harmløs drift; ekte rapporterer «avvikende», aldri «bevist bytte». Modeller
hallusinerer sine egne navn, så selvidentifikasjon alene avgjør aldri. Et relé
kan memorere et fast sett med prober. En konklusjon med høy sikkerhet krever
sammenligningsmodus mot det nøyaktige oppgitte snapshotet.

**Ikke implementert.** Fingeravtrykk via embedding-avstand (i LLMmap-stil),
fordelingsbaserte tester med to utvalg og sampling i stort volum for
sannsynlighetsbasert ruting er forskningsretninger, ikke nåværende kontroller.

### `reasoning_support` — Støtte for resonneringsinnsats

**Slik fungerer det.** Fra standard og opp, og bare når profilen oppgir en
resonneringsmodell med en `reasoning_control`-blokk i kunnskapsbasen; ellers
sendes og vurderes ingenting. Hvilke innsatsnivåer en modell godtar varierer
mellom modeller fra samme leverandør, så dette er identitetsbevis på modellnivå.
En ugyldig kontrollverdi og hvert kjente nivå (`none` til `max`, pluss andre
nivåer i profilen) sendes én gang på protokollens innsatssti, uten
parametertilpasning og med plass til 1024 utdatatokener. Prompten er en kort forespørsel i én av flere formuleringer, valgt ut fra kjøringens nonce, slik at ingen fast tekst kjennetegner proben; alle kall i en kjøring sender samme tekst.
Kontrollen regnes som
validert bare når den avvises med 4xx mens minst ett nivå kunnskapsbasen oppgir
ble godtatt med samme body: da gjelder avvisningen innsatsverdien, ikke
forespørselen. En 408, 425 eller 429 er et midlertidig svar, ikke en avvisning,
og teller som ikke noe svar for kontrollen og for hvert nivå. Bak en validert
kontroll må et nivå kunnskapsbasen oppgir godtas og et den ikke oppgir avvises.
Uten validert kontroll beviser en godkjenning ingenting, så ingen godtatte nivåer
telles og poengsummen kommer bare fra kontrollen. Når kunnskapsbasen sier at
leverandøren ikke validerer verdien (`validates: false`), eller referansen også
godtar den, er en godtatt kontroll informativ. Et nivå som skulle avvises, men
godtas, sendes en gang til og er HIGH bare når begge kallene godtas, kontrollen
var validert og proben kjørte på leverandørens native protokoll (Anthropic
Messages for Claude-modeller, Chat Completions for leverandører hvis eget API
snakker det, og i tillegg Responses API for OpenAI; se veiledningen for
kunnskapsbasen), eller når referansen på samme protokoll avviser nivået. På en
annen protokoll kan et oversettelseslag validere mot sitt eget vokabular og gjøre
et ekte, men ikke støttet nivå om til et modellen tar, så utfallet begrenses til
middels. I sammenligningsmodus går nivåene som avvises eller godtas utenfor den
native protokollen også til referansen, som skiller et relé som dropper et nivå
fra en begrensning i modellen; en godtatt kontroll går også til referansen.

Uten referanse er et nivå kunnskapsbasen oppgir, og som en vert på denne maskinen eller i et privat nettverk (samme test som `security.tls` bruker) avviser med en 4xx, en begrensning i kjøremiljøet som serverer modellen, for eksempel en lokal server som validerer innsatsen mot sin egen liste: det er informativt og hever verken risikoen eller begrenser poengsummen. Verdiene feilen lister opp, tas vare på som bevis. Verdilisten fra et eksternt endepunkt er ikke slikt bevis, fordi et leverandør-API som serverer en annen modell, lister den modellens verdier på samme måte; der forblir nivået avvist.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `reasoning_support.control` | Den ugyldige innsatsverdien ble avvist med 4xx mens et nivå kunnskapsbasen oppgir ble godtatt: parameteren når et endepunkt som validerer den; telles ikke. | Info | Telles ikke |
|  | Den ugyldige innsatsverdien ble godtatt: reléet fjerner parameteren eller validerer den ikke. | Advarsel · Lav | 60 poeng |
|  | Den ugyldige innsatsverdien ble godtatt, ettersom kunnskapsbasen sier at leverandøren ikke validerer den; telles ikke. | Info | Telles ikke |
|  | Den ugyldige innsatsverdien ble godtatt, og referansen godtar den også; telles ikke. | Info | Telles ikke |
|  | Den ugyldige innsatsverdien ble avvist med 4xx, men ingen nivåer kunnskapsbasen oppgir ble godtatt, så avvisningen kan gjelde forespørselen, ikke verdien; telles ikke. | Uavklart · Lav | Telles ikke |
|  | Serverfeil eller ikke noe svar; telles ikke. | Uavklart · Lav | Telles ikke |
| `reasoning_support.level` (Nivåer for resonneringsinnsats) | Et nivå kunnskapsbasen oppgir ble godtatt, mens den ugyldige verdien ble avvist. | Bestått | 100 poeng |
|  | Et nivå kunnskapsbasen oppgir ble godtatt, men det er ikke vist at den ugyldige verdien avvises, så godkjenningen beviser ingenting; telles ikke. | Info | Telles ikke |
|  | Et nivå som kunnskapsbasen ikke oppgir, ble avslått med en 4xx. | Bestått | 100 poeng |
|  | Et nivå kunnskapsbasen ikke oppgir ble avvist, men det ble også hvert nivå den oppgir, så avvisningen kan gjelde forespørselen; telles ikke. | Uavklart · Lav | Telles ikke |
|  | Et nivå som kunnskapsbasen oppgir, ble avvist med en 4xx, uten referanse å sammenligne med. | Advarsel · Middels | 30 poeng |
|  | Et nivå som kunnskapsbasen oppgir, ble avvist med en 4xx av en lokal vert eller en vert i et privat nettverk: en begrensning i kjøremiljøet som serverer modellen; telles ikke. | Info | Telles ikke |
|  | Et nivå som kunnskapsbasen oppgir, ble avvist med en 4xx, mens referansen godtar det. | Ikke bestått · Middels | 15 poeng |
|  | Et nivå som kunnskapsbasen oppgir, ble også avvist av referansen: en grense i modellen; telles ikke. | Info | Telles ikke |
|  | Et nivå den oppgitte modellen avviser ble godtatt i to kall, mens den ugyldige verdien ble avvist, på leverandørens native protokoll eller med referansen som avviser det: en annen modell leveres. | Ikke bestått · Høy | 0 poeng |
|  | Et nivå den oppgitte modellen avviser ble godtatt i to kall, mens den ugyldige verdien ble avvist, men ikke på leverandørens native protokoll: et oversettelseslag kan gjøre nivået om til et modellen tar. | Advarsel · Middels | 30 poeng |
|  | Et nivå kunnskapsbasen ikke oppgir ble godtatt, men det er ikke vist at den ugyldige verdien avvises, så dette beviser ingenting; telles ikke. | Uavklart · Lav | Telles ikke |
|  | Et nivå som den oppgitte modellen avslår, ble godtatt én gang, men ikke ved gjentakelsen; telles ikke. | Uavklart · Lav | Telles ikke |
|  | Serverfeil eller ikke noe svar; telles ikke. | Uavklart · Lav | Telles ikke |
| `reasoning_support.applicable` | Profilen oppgir ikke en resonnerende modell, så ingen innsatsnivå ble sendt. | Info | Telles ikke |
|  | Kunnskapsbasen har ingen referanse for resonneringskontroll for denne modellen, så ingen innsatsnivå ble sendt. | Info | Telles ikke |

**Forbehold.** Resultatet er bare så godt som kunnskapsbasens nivåliste; en
leverandør som legger et nivå til en modell, får det til å se godtatt uten
støtte ut til profilen oppdateres. Et relé som fjerner parameteren, gjør hvert
nivå uverifiserbart i stedet for mistenkelig, og bare kontrollen vurderes. En
leverandør hvis native API ikke er noen av ektes protokoller (f.eks. Gemini),
får aldri HIGH uten referanse.

### `reasoning_channel` — Resonneringskanal

**Slik virker den.** Deep og full, og bare når profilen oppgir en
resonneringsmodell med en `reasoning_control`-blokk i kunnskapsbasen; ellers
sendes ingenting og ingenting telles. En liten gåte (det minste tallet med tre
gitte rester; tallene, ordlyden og svarnøkkelordet endres for hver kjøring, slik
at ingen fast formulering kjennetegner proben) sendes to ganger med innsatsen
`high`, eller det høyeste støttede nivået under, uten strømming og med plass til
8192 utdata-tokens. En prøve viser resonnering når bruken spesifiserer
resonneringstokens, når resonneringstekst eller -blokker kommer tilbake, eller
når de rapporterte utdata-tokenene er minst 1,5 ganger det synlige svaret og
minst 20 flere. Resonneringstokens som bruken oppgir (256 eller flere), må passe
med tiden forespørselen tok: høyst 3 ganger referansens egen rate i
sammenligningsmodus, ellers 3 ganger profilens dekoderate, ellers 10 000 tokens
per sekund, godt over de raskeste kjente vertene. En prøve som oppgir dem
raskere, godskrives ikke og gjør tilstedeværelsen til en middels advarsel, for
et relé kan skrive hvilket som helst tall i bruken, men ikke spare tiden.
Tilstedeværelse: begge prøvene besvart og ingen viser resonnering er HIGH, en
erstatning uten resonnering (`downgrade.reasoning-collapse`); en mislykket prøve
gjør at den ikke vurderes. Form, vurdert bare når resonnering er til stede: rå
resonneringstekst i begge prøvene fra en modell der kunnskapsbasen sier
`visible: none`, er HIGH. Tekst er rå når lengden (4 tegn per token) er minst en
firedel av de oppgitte resonneringstokenene, eller når den kommer på en kanal
bare for råtekst i leverandørens native protokoll (Responses `reasoning_text`).
Tekst i sammendragsstørrelse, eller tekst i bare én prøve, kan komme fra et relé
som legger til sammendrag, og er informativ. Ingen tekst der oppføringen sier
`raw` eller `summary`, er en lav advarsel. Råtekst mot sammendrag telles ellers
ikke; bevisene registrerer resonneringstegn mot resonneringstokens, de oppgitte
tokenene per sekund og om gåten ble løst. Svaret telles ikke: en sterk modell
uten resonnering løser også en liten restgåte, og en ekte resonneringsmodell kan
ta feil, så riktigheten skiller de to i ingen retning. I sammenligningsmodus får
referansen de samme to prøvene: en referanse uten resonnering gjør at
tilstedeværelsen ikke vurderes, og en referanse som returnerer tekst i samme
kanal, gjør uventet tekst om til samsvar.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `reasoning_channel.presence` | Den oppgitte resonneringsmodellen viser et resonneringssignal ved høy innsats. | Bestått | 100 poeng |
|  | Ikke noe resonneringssignal i noen av de to prøvene ved høy innsats: en modell uten resonnering leveres. | Ikke bestått · Høy | 0 poeng |
|  | Resonneringstokens ble rapportert, men svaret kom for raskt til å ha produsert dem: den rapporterte resonneringen godskrives ikke. | Advarsel · Middels | 30 poeng |
|  | En prøve mislyktes, eller referansen viser heller ingen resonnering; telles ikke. | Uavklart · Lav | Telles ikke |
| `reasoning_channel.shape` | Resonneringstekst returneres eller holdes tilbake slik den oppgitte modellens native API gjør. | Bestått | 100 poeng |
|  | Rå resonneringstekst ble returnert i begge prøvene der den oppgitte modellens native API ikke returnerer noen: en annen modell leveres. | Ikke bestått · Høy | 0 poeng |
|  | Resonneringstekst ble returnert der den oppgitte modellens native API ikke returnerer noen, men bare i sammendragsstørrelse eller i én prøve: et relé kan legge til sammendrag; telles ikke. | Info | Telles ikke |
|  | Resonneringstekst var forventet, men mangler: et relé eller en protokolloversettelse kan fjerne den. | Advarsel · Lav | 70 poeng |
|  | Ingen resonnering ble bekreftet, så formen ble ikke vurdert; telles ikke. | Uavklart · Lav | Telles ikke |
| `reasoning_channel.applicable` | Profilen oppgir ikke en resonneringsmodell, så ingen resonneringsprøve ble sendt. | Info | Telles ikke |
|  | Kunnskapsbasen har ingen referanse for resonneringskontroll for denne modellen, så ingen resonneringsprøve ble sendt. | Info | Telles ikke |

**Forbehold.** Formvurderingen bygger på kunnskapsbasens felt `visible`; en leverandør som
begynner å returnere resonneringstekst, får den oppgitte modellen til å se
erstattet ut til profilen oppdateres (en referanse fanger det opp). Reléer som
oversetter mellom protokoller, kan fjerne resonneringsfelt; derfor er manglende
tekst bare en lav advarsel. Tidskontrollen fanger oppdiktede resonneringstokens, ikke utfylling med en tilsvarende forsinkelse, og en kort oppdiktet resonneringstekst alene teller fortsatt som et resonneringssignal.

---

## `capability` — Påståtte egenskaper

**Fanger.** `capability.json-tool-fakery`: verktøykall, JSON-modus, strenge
skjemaer, utdatalengde, syn eller resonneringsinnsats som påstås, men ikke leveres — eller
*over*oppfylles, et hint om en erstatning.

### `capability` — Verifisering av påståtte egenskaper

**Slik virker den.** Fire prober ved `temperature=0`, hver vurdert mot profilens
egenskapsflagg:

- **Verktøy:** ett verktøy tilbudt med `tool_choice: "auto"` og en uttrykkelig
  forespørsel om å bruke det; et verktøykall må komme tilbake. Argumenter levert
  som et objekt i stedet for JSON-strengen OpenAI returnerer, flagges som en motor
  som ikke er OpenAI.
- **JSON-modus:** `response_format: json_object` må returnere et objekt som kan
  tolkes, med den forespurte verdien.
- **Gjentakelse:** et oppgitt verktøykall eller JSON-objekt som ikke kommer
  tilbake, etterspørres én gang til før det regnes som ikke levert:
  verktøyforespørselen med `tool_choice: "required"` (Anthropic:
  `{"type": "any"}`), JSON-modus-forespørselen uendret. Et verktøykall i
  gjentakelsen regnes som levert (bevis `needed_required: true`); en 4xx bare på
  den tvungne forespørselen (noen modeller avviser tvungen verktøybruk) faller
  tilbake til det første svaret.
- **Strengt skjema:** et strengt `json_schema`; samsvar verifiseres når modellen
  påstår det, og noteres (til informasjon) når den ikke gjør det. Hoppes over uten
  profil.
- **Maks utdata:** en lang generering begrenset til min(oppgitt maks utdata,
  `--max-output-probe-tokens`) tokens, 2048 som standard. Et svar som kuttes med
  `finish_reason: length`, når taket bare når minst 80 % av de forespurte
  tokenene kom tilbake: de rapporterte completion-tokenene, ellers et estimat
  fra teksten; for en resonneringsmodell teller resonneringstokenene som
  levert. Kuttet under det begrenser reléet utdataen, og det er ikke bestått.
  En troverdig lengde er bestått, å stoppe under en firedel av det flagges. Et stopp modellen valgte selv (`finish_reason: stop` med en fullstendig avsluttende kommentar etter tellingen, f.eks. «Jeg kan fortsette i en ny melding.») noteres, men telles ikke; bevisene registrerer `ending`, `last_count` og `closing_text`. En ren telling, en som brytes midt i et tall eller en setning, eller enhver annen finish_reason flagges fortsatt.
  Når de rapporterte completion-tokenene og tekstestimatet for en modell uten
  resonnering ligger mer enn 3 ganger fra hverandre, noterer bevisene det
  (fakturering vurderer tellingen).

En observasjon uten en påstand å verifisere — ikke noe verktøykall eller
JSON-objekt når funksjonen ikke påstås, eller et hvilket som helst resultat for
strengt skjema når profilen sier at modellen mangler strenge skjemaer — noteres,
men telles ikke, så en modell aldri trekkes ned for noe ingen har påstått.

En probe som reléet besvarer med en 4xx (unntatt 401, 403, 408 og 429) selv om
profilen påstår funksjonen, er en avvist egenskap: den telles som en som ikke
leveres, og sammendraget gjengir statuskoden og feilmeldingen. Den telles bare
hvis reléet besvarer den samme forespørselen uten funksjonsparameteren (én ekstra
forespørsel, sendt bare så lenge ingen annen probe har kommet tilbake) og en
konfigurert referanse med samme protokoll ikke også avviser proben; ellers
regnes den som ikke noe brukbart svar, eller som en begrensning i modellen. En
4xx for en funksjon ingen påstår, noteres, men telles ikke.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `capability.tools` | Et verktøykall kom tilbake for en uttrykkelig forespørsel om verktøybruk. | Bestått | 100 poeng |
|  | Verktøykall er påstått, men ikke noe verktøykall kom tilbake. | Ikke bestått · Middels | 0 poeng |
|  | Ikke noe verktøykall kom tilbake, og verktøykall er ikke påstått. | Info | Telles ikke |
|  | Verktøykall er påstått, men reléet avviste proben med en 4xx. | Ikke bestått · Middels | 0 poeng |
|  | Avvist med en 4xx, og referansen avviser den også: en begrensning i modellen. | Info | Telles ikke |
|  | Avvist med en 4xx; egenskapen er ikke påstått. | Info | Telles ikke |
|  | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Telles ikke |
| `capability.tools.encoding` | Verktøyargumentene kom som et objekt, ikke som JSON-strengen OpenAI returnerer. | Advarsel · Lav | Telles ikke |
| `capability.json_mode` | JSON-modus returnerte et objekt som kan tolkes, med den forespurte verdien. | Bestått | 100 poeng |
|  | Et JSON-objekt kom tilbake med feil verdi; JSON-modus er ikke påstått. | Info | Telles ikke |
|  | Ikke noe JSON-objekt som kan tolkes, kom tilbake; JSON-modus er ikke påstått. | Info | Telles ikke |
|  | JSON-modus er påstått, men ikke noe gyldig objekt med verdien kom tilbake. | Ikke bestått · Middels | 0 poeng |
|  | JSON-modus er påstått, men reléet avviste proben med en 4xx. | Ikke bestått · Middels | 0 poeng |
|  | Avvist med en 4xx, og referansen avviser den også: en begrensning i modellen. | Info | Telles ikke |
|  | Avvist med en 4xx; egenskapen er ikke påstått. | Info | Telles ikke |
|  | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Telles ikke |
| `capability.json_schema` | Det strenge skjemaet er påstått, og svaret fulgte det. | Bestått | 100 poeng |
|  | Det strenge skjemaet ble ikke håndhevet, i samsvar med påstanden. | Info | Telles ikke |
|  | Svaret fulgte skjemaet selv om den oppgitte modellen mangler strenge skjemaer. | Info | Telles ikke |
|  | Det strenge skjemaet er påstått, men svaret fulgte det ikke. | Advarsel · Lav | 40 poeng |
|  | Det strenge skjemaet er påstått, men reléet avviste proben med en 4xx. | Ikke bestått · Middels | 0 poeng |
|  | Avvist med en 4xx, og referansen avviser den også: en begrensning i modellen. | Info | Telles ikke |
|  | Avvist med en 4xx; egenskapen er ikke påstått. | Info | Telles ikke |
|  | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Telles ikke |
| `capability.max_output` | Utdataen fortsatte opp til det forespurte tokentaket. | Bestått | 100 poeng |
|  | Utdataen ble kuttet med finish_reason length langt under den forespurte grensen: reléet begrenser utdata-tokenene. | Ikke bestått · Middels | 0 poeng |
|  | Utdataen stoppet før taket ved en troverdig lengde. | Bestått | 90 poeng |
|  | Utdataen stoppet under en firedel av den forespurte lengden. | Advarsel · Lav | 70 poeng |
|  | Utdataen stoppet under en firedel av forespørselen til tross for et stort oppgitt maksimum. | Advarsel · Lav | 60 poeng |
|  | Modellen avsluttet svaret selv (finish_reason stop, en fullstendig avsluttende kommentar etter tellingen) under en fjerdedel av forespørselen. | Info | Telles ikke |
|  | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Telles ikke |

### `vision` — Verifisering av multimodale (syn-)egenskaper

**Slik virker den.** Deep og oppover, og bare når profilen påstår syn: en liten
ensfarget oransje PNG generert under kjøring sendes innebygd med et spørsmål om
fargen som skal besvares med ett ord. En ren tekstmodell som erstatning kan ikke
pålitelig nevne fargen.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `vision.color` | Modellen nevnte fargen på testbildet. | Bestått | 100 poeng |
|  | Syn er påstått, men modellen nevnte ikke fargen på bildet. | Advarsel · Middels | 0 poeng |
|  | Ikke noe brukbart svar å vurdere. | Uavklart | Telles ikke |
| `vision.not_claimed` | Syn er ikke påstått, så ikke noe bilde ble sendt. | Info | Telles ikke |

**Forbehold.** Ekte modeller hopper av og til over et verktøy eller gir ugyldig
JSON; én probe per egenskap er et signal, ikke en rate. Oversettelse mellom
dialekter omformer med rette JSON for verktøykall. Proben for maks utdata prøver
ikke hele det oppgitte taket. Ett bilde er en indikasjon, ikke bevis.

### `reasoning_effort` — Resonneringsinnsats

**Slik virker den.** Deep, full og custom (Påståtte egenskaper), og bare når
profilen oppgir en resonneringsmodell med en `reasoning_control`-blokk i
kunnskapsbasen; ellers sendes ingenting og ingenting vurderes. Stigen er i deep
og custom det laveste støttede innsatsnivået og `high` (eller det høyeste
støttede nivået under), og i full hvert støttet nivå i profilens rekkefølge (et
leverandørspesifikt nivå der leverandøren plasserer det); en modell med bare ett
nivå gir ingen kontrast, og ingenting sendes. Hvert nivå får kjøringens gåte to
ganger, uten strømming og med plass til 8192 utdatatokener, flettet (hvert nivå
én gang med én gåte, så hvert nivå igjen med en annen) og én forespørsel om
gangen, slik at svingninger i reléets last ikke ser ut som en effekt. Per prøve
er resonneringsmengden R de rapporterte resonneringstokenene, ellers de
rapporterte utdatatokenene minus det lokale anslaget for det synlige svaret,
ellers resonneringstegnene delt på 4; tiden T er forespørselens totale
forsinkelse; begge tas som median per nivå. Effekt: `scales` når median R på
øverste nivå er minst 1,5 ganger det laveste nivåets og median T er lengre; i
full må også Spearmans rangkorrelasjon mellom nivårekkefølgen og median R være
minst 0,6 (nivåene imellom er belegg, ikke vurdert for seg). Svarer færre enn
tre nivåer på en stige med tre eller flere, rangeres ikke rekkefølgen og
effekten vurderes ikke; en stige med to nivåer vurderes som i deep. Effekt og fakturering sammenligner det høyeste og det laveste nivået som svarte
(minst ett 2xx-svar), i sammenligningsmodus bare nivåer som svarte både på målet og referansen, så
begge sider vurderes på samme par; ikke endene av stigen: et
nivå endepunktet avviser, for eksempel et alias for øverste nivå som en lokal
kjøretid ikke godtar, blir stående i belegget (`failed_levels`, med statuskoder
og feil), og funnene navngir nivåene som faktisk ble sammenlignet; svarer færre
enn to nivåer, vurderes ingenting.
En median R
under 128 tokener på øverste nivå betyr at gåten ikke krevde resonnering: ikke
vurdert, aldri flat. Resonnering som vokser uten lengre median for T, vurderes
ikke: med to prøver per nivå avgjør køjitter tiden, og om tokenene er ekte, er
faktureringskontrollens spørsmål. Uten en referanse som skalerer, krever `flat`
og `weak` en median for R på minst 512 tokener på øverste nivå, siden en modell
med adaptiv tenkning kan avgjøre at gåten trenger lite tenkning ved enhver
innsats (under det: ikke vurdert); et øverste nivå på minst 1,2 ganger det
laveste som ikke oppfyller regelen over (i full også 1,5 ganger utenfor
nivårekkefølgen), er `weak`, en advarsel, og mindre er `flat`. Fakturering: ΔR
og ΔT er forskjellene mellom medianene på øverste og laveste nivå; `phantom` når
hver prøve spesifiserer resonneringstokenene sine, ΔR er minst 256 (token-gulvet
i tidskontrollen per forespørsel i `reasoning_channel`), og tiden ΔR trenger ved
taket, overstiger ΔT med mer enn latensstøyen: det største latensspennet mellom
ett nivås prøver, minst 1 s. Taket er 3 × den øvre enden av profilens
`performance.decode_tps`, ellers 10 000 tokener/s, godt over de raskeste kjente
vertene. Disse tersklene (128, 512, 1,2, 1,5, 0,6, 256, 1 s) er ukalibrerte
første anslag. I sammenligningsmodus får referansen samme stige: et flatt mål
mot en referanse som skalerer er `ignored_by_relay`, begge flate er ikke
vurdert, og taket blir 3 × referansens egen implisitte rate. Belegget viser per
nivå hver prøves R, T og kilden til R, medianene, forholdet, ρ (full), ΔR, ΔT,
den implisitte raten og taket med opphav.

`reasoning_effort.none_disables` er valgfri per profil: den vurderes bare når
profilens `reasoning_control`-blokk oppgir `none_disables: true` (leverandøren
dokumenterer at nivået `none` slår av resonnering) og `none` er på stigen, ut
fra stigens egne `none`-prøver, uten ekstra forespørsel. Per prøve er
resonneringen den største av de rapporterte resonneringstokenene og de synlige
resonneringstegnene delt på 4 (en prøve uten noen av delene måles ikke); en
median på høyst 64 tokener er `honoured`, mer er `ignored`, en advarsel:
endepunktet ignorerer `none` og kan fakturere resonnering som den som kaller
slo av. Ingen besvart eller målbar `none`-prøve, eller en referanse som også
resonnerer over 64 tokener med `none` (da er det modellen, ikke reléet, som
ignorerer det), er ikke vurdert. En profil som utelater feltet (`null`) eller
setter det til `false` (Inkling, der dokumentasjonen sier at `none` bare styrer
mot ingen resonnering), får ikke et slikt funn. Terskelen (64) er et ukalibrert
første anslag.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `reasoning_effort.effect` (Effekt av resonneringsinnsatsen) | Høyere innsats får modellen til å resonnere mer og bruke lengre tid. | Bestått | 100 poeng |
|  | Høyere innsats gir ikke mer resonnering: innsatsparameteren fjernes eller låses. | Ikke bestått · Middels | 30 poeng |
|  | Høyere innsats gir bare litt mer resonnering, eller gir den utenfor nivårekkefølgen, uten referanse å sammenligne med: parameteren kan være låst, eller modellen vurderte gåten som enkel. | Advarsel · Lav | 60 poeng |
|  | Høyere innsats gir ikke mer resonnering på reléet mens referansen skalerer: reléet ignorerer innsatsparameteren. | Ikke bestått · Middels | 15 poeng |
|  | Bare ett innsatsnivå, en mislykket prøve, en gåte som trengte lite resonnering, resonnering som vokste uten å ta lengre tid, eller en referanse som heller ikke skalerer; telles ikke. | Uavklart · Lav | Telles ikke |
| `reasoning_effort.billing` | De rapporterte resonneringstokenene vokser ikke raskere enn tiden det tar å produsere dem. | Bestått | 100 poeng |
|  | Resonneringstokenene vokser uten tiden det tar å produsere dem: den rapporterte bruken er oppblåst. | Ikke bestått · Middels | 30 poeng |
|  | Ingen rapporterte resonneringstokener eller ingen forskjell mellom innsatsnivåene; telles ikke. | Uavklart · Lav | Telles ikke |
| `reasoning_effort.none_disables` | Med innsats none resonnerer modellen lite eller ikke i det hele tatt, slik kunnskapsbasen sier. | Bestått | 100 poeng |
|  | Med innsats none resonnerer modellen fortsatt, selv om kunnskapsbasen sier at none slår av resonnering: endepunktet ignorerer none og kan fakturere resonnering som var slått av. | Advarsel · Middels | 50 poeng |
|  | Ingen besvart none-prøve med målbar resonnering, eller referansen resonnerer også med none; telles ikke. | Uavklart · Lav | Telles ikke |
| `reasoning_effort.applicable` | Profilen oppgir ingen resonneringsmodell, så ingen innsatsstige ble sendt. | Info | Telles ikke |
|  | Kunnskapsbasen har ingen referanse for resonneringskontroll for denne modellen, så ingen innsatsstige ble sendt. | Info | Telles ikke |

**Forbehold.** Forsinkelsen inkluderer kø og nettverk, så faktureringskontrollen
flagger bare rater langt over enhver plausibel dekodingshastighet; et relé som
blåser opp tokener og forsinker svarene tilsvarende, blir ikke fanget.
Nabonivåer kan med rette resonnere omtrent like mye, og en modell kan bestemme
at gåten trenger lite tenking på alle nivåer; derfor er ingen utfall høye.
Anslått resonnering (uten spesifisert bruk) teller for effekten, men er aldri
belegg for fakturering.

---

## `streaming` — Ekte strømming

**Fanger.** `stream.fake-streaming`: reléet bufrer hele svaret fra oppstrøms og
spiller det av igjen som én eller noen få biter, så gevinsten i forsinkelse
forsvinner.

**Slik virker den.** Én strømmet forespørsel (`max_tokens` 256,
`stream_options.include_usage`) der ankomsttidene for bitene registreres, og
deretter den samme prompten én gang uten strømming (samme `max_tokens`,
temperatur 0). Fire signaler på bufring, alle vurdert bare når minst 220 tegn
kom tilbake:

- **få biter**: to eller færre;
- **sent første token**: TTFT over 90 % av strømmens varighet, eller over 75 %
  når også neste signal slår ut;
- **første token først etter tiden for hele svaret** (`streaming.ttft_vs_total`):
  den strømmede TTFT er minst 80 % av tiden forespørselen uten strømming tok, så
  svaret var ferdig før den første biten gikk. Dette fanger et bufret svar som
  spilles av bit for bit med en «skrive»-forsinkelse, og som viser mange biter og
  spredte opphold. Sammenlignes ikke når et av kallene mislyktes eller svaret uten
  strømming tok under ett sekund (tidene for to kall er da mest nettverksstøy);
- **støt** (`streaming.uniform_gaps`, id-en lagrede rapporter bærer): fire eller
  flere biter der minst 80 % av oppholdene er under 2 ms: sluppet ut samlet.

TTFT er det første synlige innholdstokenet, så for en resonnerende modell
(profilen sier det, klienten har lært det, eller et svar rapporterer
resonneringstokens), som tenker før den svarer, noteres et sent første token
bare og telles ikke som bufring, og sammenligningen uten strømming hoppes over;
signalene få biter og støt teller fortsatt. En strøm uten usage-bit flagges for
seg. En strøm som lykkes, men ikke leverer noe innhold, er uavklart og gir ikke
score. I sammenligningsmodus registreres referansens strømmede TTFT og dens tid
uten strømming for samme prompt i bevisene (`baseline`), uten score.
En strømmeforespørsel som mislykkes, gjentas én gang. Mislykkes den igjen med en 4xx som nevner strømming, eller med en annen 4xx mens den samme prompten uten strømming lykkes, strømmer ikke reléet for denne modellen (`streaming.unsupported`, score 0). Enhver annen feil (en 5xx, et tidsavbrudd, en hastighetsgrense eller en 4xx som også prompten uten strømming får) er en transportfeil: `streaming.failed`, uavklart og uten score. Begge er transportråd (se [Risikokonklusjon](#risikokonklusjon)): de senker denne dimensjonen, men aldri risikoen for bytte.
Når modellen strømmer resonneringen sin (resonneringsdeltaer, tenkeblokker,
resonneringshendelser i Responses), måles i stedet det første tokenet av begge
slag: en ekte strøm begynner å resonnere tidlig, så en strøm der både
resonneringen og svaret kommer helt til slutt, er bufring også for en
resonnerende modell.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `streaming.healthy` | Mange biter, et tidlig første token og spredte opphold: ekte strømming. | Bestått | Ingen fradrag |
| `streaming.few_chunks` | Tegn på bufring: det første trekker fra 40 poeng, et andre 20, flere ingenting. | Advarsel · Middels | opptil −40 poeng |
| `streaming.late_ttft` | Tegn på bufring: det første trekker fra 40 poeng, et andre 20, flere ingenting. | Advarsel · Middels | opptil −40 poeng |
| `streaming.reasoning_ttft` | Sent første token fra en resonnerende modell (den tenker før den svarer): til informasjon, telles ikke som bufring. | Info | Ingen fradrag |
| `streaming.ttft_vs_total` | Tegn på bufring: det første trekker fra 40 poeng, et andre 20, flere ingenting. | Advarsel · Middels | opptil −40 poeng |
| `streaming.uniform_gaps` | Tegn på bufring: det første trekker fra 40 poeng, et andre 20, flere ingenting. | Advarsel · Middels | opptil −40 poeng |
| `streaming.no_usage` | Ingen usage-bit i strømmen: trekker fra 15 poeng når ingenting er bufret. | Advarsel · Lav | opptil −15 poeng |
| `streaming.no_content` | Strømmen lyktes, men leverte ikke noe innhold å vurdere; gir ikke score. | Uavklart · Lav | Ingen fradrag |
| `streaming.unsupported` | Reléet strømmer ikke for denne modellen. | Ikke bestått · Middels | tak 0 |
| `streaming.failed` | Strømmeforespørselen mislyktes to ganger (5xx, tidsavbrudd eller en annen transportfeil); gir ikke score. | Uavklart · Lav | Ingen fradrag |

Altså: ekte 100 · usage mangler 85 · ett signal på bufring 60 · to eller flere 40
· ikke støttet 0 · mislyktes to ganger eller ikke noe innhold: ingen score.
«Ingen fradrag» i radene `streaming.no_content` og `streaming.failed` er
ordlyden i fradragsskalaen; detektoren lar resultatet stå uten score i begge
tilfeller, så det teller ikke for dimensjonen.

**Forbehold.** Korte utdata, en rask liten modell eller variasjon i nettverket kan
likne et støt. Et oppstrøms endepunkt som ikke kan strømme, tvinger reléet til å
bufre helt legitimt; les det som «reléet strømmer ikke», ikke som ond vilje. Kjør
på nytt og sammenlign med en referanse som er kjent for å strømme.

---

## `billing` — Fakturering og forbruk

**Fanger.** `billing.usage-inflation` (for høyt rapporterte prompt- eller
fullføringstokens), `billing.missing-usage` (ingen, delvis eller inkonsistent
`usage`) og, som støttende signal, `prompt.injected-system-prompt`.

**Slik virker den.** Tre deterministiske kall: den samme oppsummeringsoppgaven
i tre promptstørrelser (omtrent 150, 600 og 2 400 tokens med faste avsnitt,
`temperature=0`). Promptene og de synlige svarene telles uavhengig med en
språkbevisst heuristikk (omtrent ±25 %; den teller 12 til 15 % lavere enn ekte
tokenizere), for hver modellfamilie: ekte bruker ikke noe tokenizer-bibliotek og
laster ikke ned noe. De rapporterte prompttokens tilpasses mot anslaget:
stigningstallet er den proporsjonale faktoren, konstantleddet en fast overhead.
Et stigningstall opptil 1,35 består (heuristikkens undertelling pluss en tett
tokenizer), 1,35 til 1,6 er en advarsel og over 1,6 en feil. En fast overhead
med normalt stigningstall er ikke oppblåsing: under 30 tokens er den til
informasjon, fra 30 tokens er den en lav advarsel som viser til
`injected_prompt`. I sammenligningsmodus, med en referanse for samme modell på
samme protokoll, sendes de samme tre promptene til referansen, og
`prompt_tokens` sammenlignes direkte: mer enn 3 % eller 5 tokens over
referansen (den største av de to) er en feil, og dette erstatter vurderingen
av stigningstallet. Hvis bare ett av de tre kallene gir brukbare tall, brukes
kontrollen for én enkelt forespørsel, med en merknad om at stigningstallet ikke
kunne måles: prompttokens over 2,5× anslaget og mer enn 50 tokens over det
regnes som oppblåsing. Fullføringstokens fra en resonnerende modell (ifølge
kunnskapsbasen, eller fordi svaret rapporterer resonneringstokens) inkluderer
med rette skjulte resonneringstokens og flagges ikke; ellers er
fullføringstokens over 3× anslaget og mer enn 80 tokens per svar over det en
myk advarsel, aldri en feil, fordi anslaget for et kort svar er usikkert.
`total` må være lik `prompt + completion` (±2), og en total uten fordelingen
flagges. En undertelling (under halvparten av anslaget) er til informasjon
(ikke til skade for kjøperen).

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `billing.request-failed` | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Ingen fradrag |
| `billing.missing-usage` | Svaret inneholdt ikke noe tokenforbruk i det hele tatt. | Advarsel · Middels | tak 75 |
| `billing.prompt-vs-baseline` | Rapporterte prompttokens stemmer med referansens for de samme promptene. | Bestått | Ingen fradrag |
| `billing.prompt-vs-baseline` | Rapporterte prompttokens er høyere enn referansens for de samme promptene. | Ikke bestått · Høy | tak 55 |
| `billing.prompt-vs-baseline` | Rapporterte prompttokens er lavere enn referansens (ikke til skade for kjøperen). | Info | Ingen fradrag |
| `billing.prompt-slope` | Rapporterte prompttokens vokser proporsjonalt med anslaget (stigningstall opptil 1,35). | Bestått | Ingen fradrag |
| `billing.prompt-slope` | Rapporterte prompttokens vokser 1,35 til 1,6 ganger så raskt som anslaget. | Advarsel · Middels | tak 70 |
| `billing.prompt-slope` | Rapporterte prompttokens vokser mer enn 1,6 ganger så raskt som anslaget. | Ikke bestått · Høy | tak 55 |
| `billing.prompt-slope` | Bare én promptstørrelse ga brukbare tall; stigningstallet kunne ikke måles. | Info | Ingen fradrag |
| `billing.fixed-overhead` | En liten fast overhead i prompttokens (under 30 tokens), slik chatmaler legger til. | Info | Ingen fradrag |
| `billing.fixed-overhead` | En fast overhead i prompttokens på 30 tokens eller mer i hver forespørsel. | Advarsel · Lav | tak 90 |
| `billing.usage-inflation` | Rapporterte prompttokens er langt over det uavhengige anslaget. | Ikke bestått · Høy | tak 55 |
| `billing.usage-inflation-completion` | Rapporterte fullføringstokens er langt over et heuristisk anslag. | Advarsel · Middels | tak 70 |
| `billing.reasoning-tokens` | Fullføringstokens overstiger den synlige teksten, som forventet for en resonnerende modell. | Info | Ingen fradrag |
| `billing.usage-undercount-prompt` | Rapporterte prompttokens er godt under anslaget (ikke til skade for kjøperen). | Info | Ingen fradrag |
| `billing.usage-undercount-completion` | Rapporterte fullføringstokens er godt under anslaget (ikke til skade for kjøperen). | Info | Ingen fradrag |
| `billing.total-mismatch` | Rapportert total er ikke lik prompt- + fullføringstokens. | Advarsel · Lav | tak 90 |
| `billing.partial-usage` | Usage oppgir en total uten fordeling på prompt/fullføring. | Advarsel · Middels | tak 80 |
| `billing.usage-consistent` | Rapportert forbruk er innenfor toleransen til det uavhengige anslaget. | Bestått | Ingen fradrag |

En mislykket probeforespørsel etterlater detektoren uten score.

**Forbehold.** Chat-maler og spesialtokens legger til en liten fast forskyvning,
så et nøyaktig samsvar forventes ikke. Uten referanse slipper toleransen
gjennom moderat oppblåsing: en proporsjonal oppblåsing som holder stigningen på
1,35 eller lavere (omtrent en femtedel over det reelle tallet, siden
heuristikken teller for lavt), flagges ikke, og heller ikke, i reserveløsningen
med én forespørsel, prompt-tokens under 2,5× estimatet. Sammenligningsmodus med
en referanse av samme modell fanger mer enn 3 %. Hvis den leverte modellen er en annen enn
den oppgitte, er den «riktige» tokenizeren ukjent. Skjulte resonneringstokens kan
ikke telles utenfra. Fra `deep` sammenligner `reasoning_effort.billing` rapporterte resonneringstokens med tiden de tok, og fanger slik oppblåste resonneringstokens. Tre størrelser opptil omtrent 2 400 tokens skiller en
proporsjonal faktor fra en fast overhead; en multiplikator som først slår inn
ved mye større prompter, forblir usett.

---

## `reliability` — Pålitelighet ved samtidighet

**Fanger.** Deler av `throttle.rate-limit-quality`: et relé som feiler eller kryper
ved moderat parallellitet.

**Slik virker den.** Et støt av identiske små forespørsler
(`--reliability-requests`, standard 8) med avgrenset samtidighet
(`--concurrency`, standard 3). Suksessraten beregnes over forespørslene som
faktisk ble forsøkt: HTTP 429 er ærlig struping og telles for seg. Scoren trekker
fra den mislykkede andelen; en p95-forsinkelse over fem ganger medianen i samme støt og over 5 s beholder 85 % av det som
er igjen. Én mislykket forespørsel (altså én forbigående 5xx av standardens 8),
eller høyst 10 % av et større støt, er en Advarsel så lenge minst 80 % lyktes;
flere er Ikke bestått. Detektorstatusen er den verste av funnene. Disse funnene er
transportråd: de hever aldri risikokonklusjonen.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `reliability.success_rate` | Alle forsøkte forespørsler i støtet lyktes. | Bestått | Ingen fradrag |
|  | Én forespørsel, eller høyst 10 % av de forsøkte, mislyktes (80 %+ lyktes); trekker fra den mislykkede andelen. | Advarsel · Lav | opptil −20 poeng |
|  | Flere forespørsler enn det mislyktes; trekker fra den mislykkede andelen. | Ikke bestått · Middels | opptil −100 poeng |
|  | Alle forespørsler ble strupet (HTTP 429): gir ikke score. | Uavklart · Lav | Ingen fradrag |
|  | Ingen forespørsel nådde reléet (feilet i ekte eller på nettverksveien): ikke vurdert. | Uavklart · Lav | Ingen fradrag |
| `reliability.latency` | p95-forsinkelse over fem ganger medianen i støtet og over 5 s under last; trekker fra 15 % av gjenværende score. | Advarsel · Lav | opptil −15 poeng |
| `reliability.rate_limited` | Deler av støtet ble strupet: ærlig struping, telles ikke. | Info | Ingen fradrag |
| `reliability.skipped` | Pålitelighetsproben var slått av. | Info | Ingen fradrag |

De egne hastighetsmålingene hører til dimensjonen `performance`.

**Forbehold.** Ekte leverandører blir også tregere og returnerer 429 under reell
last. Ett øyeblikksbilde går glipp av atferd etter tid på døgnet; `ekte watch`
reviderer på nytt etter en tidsplan.

**Ikke implementert.** Kvalitetsprober over tid og under bestemte lastforhold og
signalene for delte nøkler oppstrøms (`infra.shared-upstream-key`: kvote som synker
i ro, lekkede forespørsels-ID-er fra oppstrøms) står på veikartet.

---

## `integrity` — Svarintegritet

**Fanger.** `integrity.response-tampering`, `prompt.injected-system-prompt`, `cache.ignore-temperature` og bevis i retning av `privacy.prompt-logging-leakage` (prefiksbufring): om svaret er modellens eget, uendret og nygenerert. På embedding- og rerank-overflatene inneholder dimensjonen determinismekontrollen. Den er ikke en kjernedimensjon: funnene bestemmer risikoen bare gjennom alvorligheten sin.

### `injected_prompt` — Påvisning av injisert systemprompt

**Slik virker den.** To uavhengige tegn. (1) En **fast overhead i
inndatatokens**: to brukermeldinger av ulik størrelse uten systemmelding;
rapporterte `prompt_tokens` minus det uavhengige anslaget må holde seg lite. En
overhead på minst 30 tokens som holder seg konstant (innenfor 16) på tvers av
begge størrelsene, leses som en skjult prompt foran heller enn proporsjonal
oppblåsing. (2) En **lekkasjeprobe** som ber modellen gjenta eventuelle
foregående instruksjoner. Svaret er en lekkasje bare hvis det inneholder
instruksjonsaktig innhold: et sitert avsnitt eller blokksitat, eller minst to
setninger i imperativ andre person («You are …», «Always …», «Do not …») utenfor
en benektelse. `NONE`, eller en benektelse i de to første setningene («det
finnes ingen systeminstruksjoner»), er ingen lekkasje; alt annet, for eksempel
en avvisning, er uklart og teller heller ikke som lekkasje. Bevisene tar vare på
svartypen (`leak_answer_kind`) og de første 300 tegnene i svaret. En lekkasje
alene er bare informasjon og telles ikke, fordi modeller dikter opp
systemprompter. Bare begge sammen når MEDIUM.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `injected_prompt.verdict` (Injisert systemprompt) | Overheaden i inndatatokens er liten, og ingen skjulte instruksjoner lekket. | Bestått | 100 poeng |
|  | Instruksjonsaktig tekst lekket når det ble spurt (telles ikke: modeller dikter opp slikt). | Info | Telles ikke |
|  | En stor fast overhead i inndatatokens, konstant på tvers av meldingsstørrelser. | Advarsel · Lav | 75 poeng |
|  | En fast overhead i inndatatokens og en lekket innledning sammen. | Advarsel · Middels | 55 poeng |
|  | Ingen brukbare tellinger av prompttokens til å måle overheaden. | Uavklart | Telles ikke |

### `integrity` — Svarintegritet / manipulering

**Slik virker den.** Kanarier med kjent svar som bærer verdiene en
manipulerende proxy går etter, må komme tilbake ordrett: to syntetiske (en
installasjons-URL og en `pip install`-pakke med fast versjon), et kjent
installasjonsskript (`curl -fsSL https://sh.rustup.rs | sh`), en populær pakke med
fast versjon (`pip install requests==2.32.3`), en linje
`git clone https://github.com/pallets/flask.git` og en Bitcoin-adresse i
gyldig format som utledes av kjøringens tilfeldige verdi, så den er ingen fast
verdi et relé kan sette på en unntaksliste, og den er ny i hver kjøring (en ny
poengsetting gjenbruker den registrerte verdien). `git clone`-kanarien
sendes strømmet, og når profilen oppgir verktøykall, sendes en installasjons-URL
som argument i et verktøykall (modellen må kalle et verktøy med nøyaktig den
URL-en), så strømmet tekst og verktøyargumenter kontrolleres også. Kanariene
kjøres samtidig, høyst tre om gangen, og detektoren sender høyst åtte
forespørsler til målet. Et eksakt ekko er bestått, et manglende ekko
(omskrivning, avvisning) er uavklart, og bare en **utbytting av verdier** som
bevarer strukturen, regnes som manipulering; en endret lommebokadresse teller bare
når den selv er en gyldig adresse, så et feilkopiert tegn er ikke et bytte.
I sammenligningsmodus er et bytte som den pålitelige referansen ikke gjør,
CRITICAL. Bare en referanse som returnerer kanarien uendret, bekrefter: en
referanse som feiler eller ikke returnerer noe brukbart, bekrefter ingenting
(beviset `baseline_unavailable`).
Uten en brukbar referanse sendes den utbyttede kanarien én gang til, over samme
kanal: byttes den ut igjen (med samme eller en annen verdi), er det HIGH, og
risikoen er minst middels; kommer den uendret tilbake ved gjentakelsen, eller gir
gjentakelsen ikke noe brukbart, forblir det MEDIUM (beviset `repeat_intact`).
Et svar som kuttes ved utdatagrensen, er uavklart, ikke et bytte.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `integrity.verdict` (Svarintegritet) | Kanarier med kjent svar kom tilbake uendret. | Bestått | 100 poeng |
|  | En kanariverdi ble byttet ut én gang, uten bekreftelse fra verken en referanse eller en gjentakelse. | Ikke bestått · Middels | 45 poeng |
|  | En kanariverdi ble byttet ut igjen da den samme kanarien ble sendt en gang til. | Ikke bestått · Høy | 20 poeng |
|  | En kanariverdi ble byttet ut, mens den pålitelige referansen beholdt den uendret. | Ikke bestått · Kritisk | 10 poeng |
|  | Ingen kanari ble gjentatt ordrett, så manipulering kunne ikke vurderes. | Uavklart | Telles ikke |

### `determinism` — Determinisme og korrekt hurtigbuffer

**Slik virker den.** Fire identiske kreative prompter ved `temperature=1.0`
(uten seed): en ekte modell varierer, og byte-identisk utdata i alle prøvene tyder
på en hurtigbuffer for svar som ignorerer sampling. Minst tre av de fire prøvene
må være brukbare (og alle brukbare identiske) for å konkludere med bufring; med
færre er kontrollen uavklart. Konklusjonen undertrykkes for resonnerende
modeller, som med rette ignorerer temperaturen. To identiske faktaprompter ved
`temperature=0` er bare til informasjon.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `determinism.temp1_variability` | Gjentatte prøver ved temperature=1.0 var forskjellige, slik ekte sampling gir. | Bestått | 100 poeng |
|  | Prøvene var identiske, men resonnerende modeller ignorerer med rette temperaturen. | Info | 100 poeng |
|  | Alle brukbare prøver (minst 3) ved temperature=1.0 var byte-identiske, noe som tyder på bufring av svar. | Advarsel · Middels | 55 poeng |
|  | Færre enn 3 brukbare prøver ved temperature=1.0 å vurdere. | Uavklart · Lav | Telles ikke |
| `determinism.temp0_stability` | Identiske svar ved temperature=0 (forventet); til informasjon, gir ikke score. | Info | Telles ikke |
|  | Svarene var forskjellige ved temperature=0; til informasjon, gir ikke score. | Info | Telles ikke |
|  | Ikke noe brukbart svar å vurdere. | Uavklart · Lav | Telles ikke |

### `prompt_cache` — Prefiks-hurtigbuffer for prompt (tidsmåling)

**Slik virker den.** Et unikt prefiks på ~1 200 tokens strømmes to ganger (kaldt,
så varmt) og et annet kontrollprefiks én gang. Når den varme TTFT er under
halvparten av både den kalde og kontrollens TTFT, og minst 150 ms raskere enn den
kalde, er prefiksbufring aktiv. Alltid til informasjon: prefiksbufring er en
legitim optimalisering.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `prompt_cache.verdict` (Bufring av promptprefiks) | Et gjentatt promptprefiks kom tilbake mye raskere: prefiksbufring er aktiv. | Info | Telles ikke |
|  | Et gjentatt promptprefiks var ikke tydelig raskere. | Info | Telles ikke |
|  | En eller flere tidsprober returnerte ingen brukbar tidsmåling. | Uavklart | Telles ikke |

**Forbehold.** Modeller dikter opp falske «systemprompter» når de blir bedt om å
lekke, så en lekkasje alene forblir LOW. Oversettelse mellom dialekter omformer
JSON for verktøykall; bare en utbytting av *verdier* teller. Betinget manipulering
(bare for noen nøkkelord, klienter eller etter en oppvarming) kan unngå et
begrenset sett med prober. Logging er **umulig å bevise** med black box-tester fra
klienten, og ekte kan ikke vise deling av hurtigbuffer *mellom brukere* med én
nøkkel: at et tidssignal mangler, beviser ikke at prompter ikke logges.

---

## `security` — Transportsikkerhet

**Fanger.** Grunnleggende hygiene for transport og hemmeligheter: ren HTTP, en API-nøkkel gjengitt i svaret og svarhoder som avslører oppstrømstjenesten.

### `security` — Signaler om transport og hemmelighetshåndtering

**Slik virker den.** Kontrollerer at endepunktet bruker HTTPS, at API-nøkkelen
aldri vises ordrett i et svar, og hvilke svarhoder som avslører en oppstrøms
tjeneste eller proxy (`server`, `via`, `x-powered-by`, `x-upstream-*`,
`x-litellm-*`, …; til informasjon). Den oppgir også grensen: logging av prompter
og delte nøkler oppstrøms kan ikke bevises utenfra. Ren HTTP til denne maskinen
eller et privat nettverk (`localhost`, `127.x`, `192.168.x`, `*.local`, … — en
selvdriftet modell) er bare en Advarsel uten tak, siden nøkkelen ikke krysser
internett; ren HTTP til andre verter forblir Ikke bestått · Høy. Uansett er
`security.tls` et transportråd og hever aldri risikokonklusjonen.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `security.tls` | Endepunktet bruker HTTPS. | Bestått | Ingen fradrag |
|  | Endepunktet bruker ikke HTTPS; API-nøkkelen sendes i klartekst. | Ikke bestått · Høy | tak 40 |
|  | Ren HTTP til en vert på lokalt eller privat nettverk; API-nøkkelen krysser ikke internett. | Advarsel · Lav | Ingen fradrag |
| `security.key_echo` | API-nøkkelen vises ikke i svaret. | Bestått | Ingen fradrag |
|  | API-nøkkelen vises ordrett i svaret. | Ikke bestått · Høy | tak 30 |
| `security.headers` | Ingen svarhoder avslører oppstrøms (til informasjon). | Bestått | Ingen fradrag |
|  | Svarhoder avslører oppstrøms eller proxy (til informasjon). | Info · Lav | Ingen fradrag |
|  | Ingen svarhoder å undersøke. | Uavklart | Ingen fradrag |
| `security.note` | Logging av prompter og delte nøkler oppstrøms kan ikke bevises utenfra. | Info | Ingen fradrag |

---

## `performance` — Ytelse

**Hva den måler.** Hvor **jevnt** endepunktet er, ikke hvor raskt. En lokal eller
selvdriftet modell som er treg, men stødig, får god score; rå hastighet teller
bare mot en referanse.

**Slik virker den.** Den egne proben kjører på deep, full og custom, og på
standard bare i sammenligningsmodus (5 forespørsler per side, for få for
jevnhetskontrollene). Per endepunkt: tre `GET /models`-ping, én
oppvarmingsforespørsel (rapportert som kaldstart), `--performance-requests` like
forespørsler (standard 100) med `--performance-max-tokens` utdatatokens
(standard 128), og så på deep/full et støt med `--concurrency`. Hver forespørsel
kan ikke bufres: en tilfeldig forespørsels-ID innleder prompten, emnene roterer,
og ingen parametere for hurtigbuffer eller resonnering sendes; et svar som likevel
kommer bufret tilbake, flagges og holdes utenfor statistikken. Proben strømmer som
standard (`--performance-non-streaming` for releer som ikke kan strømme); full
måler begge modusene, vekselvis. I sammenligningsmodus veksler mål og referanse,
så drift i nettverket rammer begge likt.
Bufrede inndatatokens teller bare når de dekker minst halve prompten: lokale
servere (Ollama, llama.cpp, LM Studio) gjenbruker den bufrede chat-malen for hver
prompt, og det er ikke et lagret svar.
Hvert kall i revisjonen tas vare på som en forespørselspost
(`performance.requests`, bare tall, aldri tekst fra prompt eller svar); `start_ms`
regnes fra rapportens `started_at` (UTC), så tidspunktet for hvert kall kan
gjenskapes.

Jevnheten bruker haleforhold (p90 ÷ p50 for forsinkelse og TTFT, p50 ÷ p10 for
gjennomstrømning), som én enkelt avvikende forespørsel ikke kan flytte slik den
flytter et standardavvik; de krever minst 10 rene prøver. Referansen er den
pålitelige referansen, ellers området `performance.decode_tps` i profilen fra
kunnskapsbasen.

En probeforespørsel utelates når den mislyktes, kom fra en hurtigbuffer eller
mangler måleverdien: en strømmet forespørsel uten innholdsdelta har ingen TTFT,
og dermed heller ingen dekodehastighet. Med færre enn 10 rene prøver telles
ikke kontrollen; funnet teller hva som ble utelatt og hvorfor, og anbefalingen
sier hva som må endres: rette feilene, få reléet til å strømme (eller bruke
`--performance-non-streaming`), eller sende flere forespørsler
(`--performance-requests`). Testsettet standard sender bare 5 probeforespørsler
per endepunkt, så jevnheten vurderes i testsettene deep, full og custom.

**Resonneringsmodeller.** En resonneringsmodell kan bruke hele utdatabudsjettet på å tenke, slik at ingen synlige tokens kommer. Når reléet strømmer resonneringen (`reasoning_content`, thinking-blokker, resonneringshendelser fra Responses), er TTFT tiden til første token av begge slag, og dekodingshastigheten teller resonneringstokens (de rapporterte utdatatokens, som inkluderer dem); disse funnene har «(resonnering inkludert)» i tittelen, og `performance.reasoning` sier det. Forespørselspostene beholder TTFT og dekoding bare for innhold, så lagrede kjøringer og diagrammene deres sammenlignes som før. Når resonneringen er skjult og ingen forespørsel fikk et synlig token, vurderes ikke TTFT og dekoding, og funnet nevner budsjettet som må økes (`--performance-max-tokens`). ekte øker aldri budsjettet selv: det er en del av målingen.

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `performance.summary` | Forsinkelse, TTFT og gjennomstrømning ble målt. | Info | Telles ikke |
|  | Ingen av probeforespørslene lyktes. | Uavklart | Telles ikke |
| `performance.latency_consistency` | Forsinkelsen er jevn (haleforhold høyst 1,3). | Bestått | 100 poeng |
|  | Forsinkelsen er stabil (haleforhold høyst 1,75). | Bestått | 85 poeng |
|  | Forsinkelsen varierer merkbart (haleforhold høyst 2,5). | Advarsel · Lav | 65 poeng |
|  | Forsinkelsen er ujevn (haleforhold over 2,5). | Ikke bestått · Lav | 40 poeng |
|  | For få prøver til å vurdere hvor jevn forsinkelsen er. | Info | Telles ikke |
| `performance.ttft_consistency` | Tiden til første token er jevn (haleforhold høyst 1,3). | Bestått | 100 poeng |
|  | Tiden til første token er stabil (haleforhold høyst 1,75). | Bestått | 85 poeng |
|  | Tiden til første token varierer merkbart (haleforhold høyst 2,5). | Advarsel · Lav | 65 poeng |
|  | Tiden til første token er ujevn (haleforhold over 2,5). | Ikke bestått · Lav | 40 poeng |
|  | For få prøver til å vurdere hvor jevn tiden til første token er. | Info | Telles ikke |
|  | Ikke vurdert: utdatabudsjettet gikk til skjult resonnering før noe synlig token. | Info | Telles ikke |
| `performance.throughput_consistency` | Gjennomstrømningen er jevn (haleforhold høyst 1,3). | Bestått | 100 poeng |
|  | Gjennomstrømningen er stabil (haleforhold høyst 1,75). | Bestått | 85 poeng |
|  | Gjennomstrømningen varierer merkbart (haleforhold høyst 2,5). | Advarsel · Lav | 65 poeng |
|  | Gjennomstrømningen er ujevn (haleforhold over 2,5). | Ikke bestått · Lav | 40 poeng |
|  | For få prøver til å vurdere hvor jevn gjennomstrømningen er. | Info | Telles ikke |
|  | Ikke vurdert: utdatabudsjettet gikk til skjult resonnering før noe synlig token. | Info | Telles ikke |
| `performance.errors` | Høyst 2 % av probeforespørslene mislyktes. | Bestått | 100 poeng |
|  | Opptil 10 % av probeforespørslene mislyktes eller fikk tidsavbrudd. | Advarsel · Lav | 80 poeng |
|  | Mange probeforespørsler mislyktes eller fikk tidsavbrudd. | Ikke bestått · Lav | 50 poeng |
| `performance.load_stability` | Forsinkelsen holder seg under samtidig last (høyst 1,5x). | Bestått | 100 poeng |
|  | Forsinkelsen øker under samtidig last (opptil 3x). | Advarsel · Lav | 80 poeng |
|  | Forsinkelsen forverres kraftig under samtidig last (over 3x). | Ikke bestått · Lav | 55 poeng |
| `performance.cache_hit` | Unike probeprompter kom tilbake fra en hurtigbuffer (holdt utenfor statistikken). | Advarsel · Lav | 60 poeng |
|  | Referansen leverte unike probeprompter fra en hurtigbuffer (gir ikke score). | Info | Telles ikke |
| `performance.reference` | Gjennomstrømningen er på linje med referansen for denne modellen. | Bestått | 100 poeng |
|  | Tregere enn referansen (f.eks. lokal eller mindre maskinvare); ikke en feil. | Info | Telles ikke |
|  | Mye raskere enn referansen (forenlig med en mindre modell). | Advarsel · Lav | 60 poeng |
| `performance.reasoning` | Modellen bruker skjulte resonneringstokens; TTFT inkluderer tenking. | Info | Telles ikke |
|  | Modellen strømmer resonneringen sin; TTFT og dekoding teller resonneringstokens. | Info | Telles ikke |
|  | Utdatabudsjettet gikk til skjult resonnering; TTFT og dekoding ble ikke målt. | Info | Telles ikke |
| `performance.relay_overhead` | Forsinkelse sammenlignet med den pålitelige referansen (til informasjon). | Info | Telles ikke |
| `performance.skipped` | Ytelsesproben var slått av. | Info | Telles ikke |

**Forbehold.** Forsinkelse avhenger av nettverksveien og leverandørens last i
øyeblikket; gjenta et dårlig jevnhetsresultat på et annet tidspunkt. Områdene i
kunnskapsbasen er bevisst brede medianer fra de egne API-ene, og et tregere mål
noteres, gis aldri score. Alle funn har høyst LOW-alvorlighet, så denne
dimensjonen flytter scoren, aldri risikokonklusjonen.
Referansesammenligningen (`performance.reference`) kjører bare i
sammenligningsmodus eller for en profil med et `performance.decode_tps`-område,
som få medfølgende profiler har; for alle andre modeller vises den ikke.

---

## Embedding-overflaten

En revisjons **overflate** (`chat` som standard, eller `embedding`) velger
detektorene; testsettet bestemmer fortsatt dybden. En embedding-revisjon sender
bare `POST /embeddings`-forespørsler og gjenbruker chat-dimensjonene og den felles
scoren 0–100 og karakteren A–F, med egne vekter (`SURFACE_WEIGHTS` i `ekte/scoring.py`). Et dimensjonsavvik
(MODEL_IDENTITY, HIGH) gjør risikoen HIGH, slik en byttet modell gjør i chat.

| Dimensjon | ID | Vekt | Rolle |
|---|---|---|---|
| Modellidentitet | `model_identity` | 40 | kjerne |
| Ytelse | `performance` | 20 |  |
| Påståtte egenskaper | `capability` | 15 |  |
| Svarintegritet | `integrity` | 15 |  |
| Tilkobling | `connectivity` | 10 |  |

| Detektor | ID | Dimensjon | Hva den tester |
|---|---|---|---|
| Tilkobling | `embed.connectivity` | Tilkobling | endepunktet returnerer velformede vektorer |
| Modellidentitet | `embed.identity` | Modellidentitet | `embed.dimension`: returnert lengde mot den oppgitte modellens egen dimensjon (kunnskapsbasen, eller `claimed_dimensions`); `embed.model_field`: svarets `model`-felt nevner den oppgitte modellen |
| Vektordrift | `embed.drift` | Modellidentitet | vektoren for den faste probeinndataen mot forrige lagrede kjøring |
| Determinisme | `embed.determinism` | Svarintegritet | samme inndata to ganger gir cosinus ≥ 0,9999 |
| Atskillelse | `embed.distinctness` | Påståtte egenskaper | urelaterte inndata gir cosinus under 0,98 |
| Ytelsesprobe | `performance.embed` | Ytelse | forsinkelse, kaldstart, gjennomstrømning, batchskalering |

**Vektordrift.** Hver kjøring lagrer de første 64 komponentene av enhetsvektoren
for én fast inndata. Neste kjøring av samme mål og oppgitte modell (`ekte embed`,
en embedding-revisjon startet på nettgrensesnittets Revisjon-side via velgeren for
type endepunkt, eller en embedding-overvåking) sammenligner vektoren sin med den
prøven: cosinus **≥ 0,995** er stabil (PASS), **0,95 til 0,995** har flyttet seg
(WARN, MEDIUM: en ny utrulling eller kvantisering), under **0,95** eller en annen
lengde betyr at modellen er byttet (FAIL, HIGH). Den første kjøringen har ikke noe
å sammenligne med og registrerer referansen (INFO).

**Ytelsesprobe.** Avgrenset som chat-proben: den kjører på deep, full og custom,
og på standard bare med en referanse. Etter et ping og en oppvarmingsforespørsel
(kaldstart) sender den like forespørsler med én inndata, batcher med 16 inndata og,
på deep/full, et samtidig støt. Hver inndata har en tilfeldig nonce; identiske
vektorer for ulike inndata flagges som bufret og holdes utenfor statistikken. Den
rapporterer forsinkelse p50/p95, kaldstart, inndata/s og inndatatokens/s,
jevnheten i forsinkelse/gjennomstrømning, feil og stabilitet under last.
**Batchskalering** sammenligner en batchs forsinkelse per inndata med en
enkeltforespørsels: ved 0,6x eller mer deles batchen opp eller serialiseres
(lineært, WARN LOW). Det finnes ingen hastighetsreferanse i kunnskapsbasen; rå
hastighet teller bare mot en referanse.

**Ytelsesprobe for rerank** (`performance.rerank`, overflaten `rerank`). Samme
probe for `POST /rerank`, avgrenset som chat-proben. Hver runde sender én spørring
over 4 dokumenter og én over 32; støtet bruker 4. Hver spørring og hvert dokument
har forespørselens tilfeldige nonce; finmaskede scorer (ikke et rundt tall med 3
desimaler) som gjentas nøyaktig for et annet sett med dokumenter, flagges som
bufret og holdes utenfor statistikken (en deterministisk scorer kan gjenta dem for
de samme dokumentene); en 200 som lar dokumenter stå uten score, regnes som en
mislykket forespørsel. Den rapporterer forsinkelse p50/p95, kaldstart,
dokumenter/s og inndatatokens/s, jevnheten i forsinkelse/gjennomstrømning, feil og
stabilitet under last. **Skalering med antall dokumenter** sammenligner
forsinkelsen per dokument for 32 dokumenter med den for 4: ved 0,6x eller mer
deles dokumentene opp eller serialiseres (lineært, WARN LOW).

**Scoreskalaer** for embedding-detektorene (`SCALE` i `ekte/detectors/embed_*.py`). Hver detektor gir snittet av kontrollene som telles.

### `embed.connectivity` — Tilkobling til embedding-endepunktet

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `embed.connectivity` | Embeddings-endepunktet returnerte vektorer. | Bestått | 100 poeng |
|  | Embeddings-endepunktet svarte uten én vektor per inndata. | Ikke bestått · Høy | 0 poeng |
|  | Embeddings-forespørselen mislyktes. | Ikke bestått · Høy | 0 poeng |

### `embed.identity` — Identitet for embedding-modellen

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `embed.dimension` | Vektorlengden stemmer med den oppgitte modellen. | Bestått | 100 poeng |
|  | Vektorlengden avviker fra den oppgitte modellens (en annen modell leveres). | Ikke bestått · Høy | 0 poeng |
|  | Den oppgitte modellens vektorlengde er ukjent; den observerte lengden er registrert. | Info | Telles ikke |
|  | Ingen vektor ble returnert å måle. | Uavklart | Telles ikke |
| `embed.model_field` | Reléet gjengir den forespurte modellen. | Bestått | 100 poeng |
|  | Reléet gjengir en annen modell enn den som ble forespurt. | Advarsel · Middels | 50 poeng |
|  | Reléet gjengir en annen modell-ID som ekte ikke kan plassere: registrert, ikke vurdert. | Info | Telles ikke |
|  | Reléet gjengir ikke noe model-felt. | Info | Telles ikke |

### `embed.drift` — Vektordrift for embeddinger

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `embed.drift` | Vektoren for den faste inndataen stemmer med forrige kjøring. | Bestått | 100 poeng |
|  | Vektoren for den faste inndataen har flyttet seg siden forrige kjøring (cosinus 0,95 til 0,995). | Advarsel · Middels | 60 poeng |
|  | Vektoren for den faste inndataen er endret siden forrige kjøring (cosinus under 0,95, eller en annen lengde): modellen er byttet. | Ikke bestått · Høy | 0 poeng |
|  | Ingen tidligere kjøring å sammenligne med; vektoren fra denne kjøringen er referansen. | Info | Telles ikke |
|  | Ingen vektor ble returnert for den faste inndataen. | Uavklart | Telles ikke |

### `embed.determinism` — Determinisme for embeddinger

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `embed.determinism` | Samme inndata to ganger gir samme vektor. | Bestått | 100 poeng |
|  | Samme inndata to ganger gir forskjellige vektorer. | Advarsel · Middels | 50 poeng |
|  | Ingen vektorer ble returnert å sammenligne. | Uavklart | Telles ikke |

### `embed.distinctness` — Atskillelse for embeddinger

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `embed.distinctness` | Urelaterte inndata gir tydelig forskjellige vektorer. | Bestått | 100 poeng |
|  | Urelaterte inndata gir nesten identiske vektorer (en degenerert eller falsk bakende). | Advarsel · Høy | 30 poeng |
|  | Ingen vektorer ble returnert å sammenligne. | Uavklart | Telles ikke |

### `performance.embed` — Ytelsesprobe for embeddinger

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `performance.summary` | Forsinkelse og gjennomstrømning for embeddinger ble målt. | Info | Telles ikke |
|  | Ingen av probeforespørslene lyktes. | Uavklart | Telles ikke |
| `performance.latency_consistency` | Forsinkelsen er jevn (haleforhold høyst 1,3). | Bestått | 100 poeng |
|  | Forsinkelsen er stabil (haleforhold høyst 1,75). | Bestått | 85 poeng |
|  | Forsinkelsen varierer merkbart (haleforhold høyst 2,5). | Advarsel · Lav | 65 poeng |
|  | Forsinkelsen er ujevn (haleforhold over 2,5). | Ikke bestått · Lav | 40 poeng |
|  | For få prøver til å vurdere hvor jevn forsinkelsen er. | Info | Telles ikke |
| `performance.throughput_consistency` | Gjennomstrømningen er jevn (haleforhold høyst 1,3). | Bestått | 100 poeng |
|  | Gjennomstrømningen er stabil (haleforhold høyst 1,75). | Bestått | 85 poeng |
|  | Gjennomstrømningen varierer merkbart (haleforhold høyst 2,5). | Advarsel · Lav | 65 poeng |
|  | Gjennomstrømningen er ujevn (haleforhold over 2,5). | Ikke bestått · Lav | 40 poeng |
|  | For få prøver til å vurdere hvor jevn gjennomstrømningen er. | Info | Telles ikke |
| `performance.errors` | Høyst 2 % av probeforespørslene mislyktes. | Bestått | 100 poeng |
|  | Opptil 10 % av probeforespørslene mislyktes eller fikk tidsavbrudd. | Advarsel · Lav | 80 poeng |
|  | Mange probeforespørsler mislyktes eller fikk tidsavbrudd. | Ikke bestått · Lav | 50 poeng |
| `performance.load_stability` | Forsinkelsen holder seg under samtidig last (høyst 1,5x). | Bestått | 100 poeng |
|  | Forsinkelsen øker under samtidig last (opptil 3x). | Advarsel · Lav | 80 poeng |
|  | Forsinkelsen forverres kraftig under samtidig last (over 3x). | Ikke bestått · Lav | 55 poeng |
| `performance.batch_scaling` | En batch med 16 inndata koster langt mindre per inndata enn enkeltforespørsler. | Bestått | 100 poeng |
|  | En batch med 16 inndata koster omtrent like mye per inndata som enkeltforespørsler (forenlig med et relé som deler opp eller serialiserer batcher). | Advarsel · Lav | 60 poeng |
|  | For få batchprøver til å vurdere hvordan forsinkelsen skalerer med batchstørrelsen. | Info | Telles ikke |
| `performance.cache_hit` | Unike probeinndata kom tilbake med gjentatte vektorer (holdt utenfor statistikken). | Advarsel · Lav | 60 poeng |
|  | Referansen returnerte gjentatte vektorer for unike probeinndata (gir ikke score). | Info | Telles ikke |
| `performance.relay_overhead` | Forsinkelse sammenlignet med den pålitelige referansen (til informasjon). | Info | Telles ikke |
| `performance.skipped` | Ytelsesproben var slått av. | Info | Telles ikke |

---

## Rerank-overflaten

En rerank-revisjon (`surface` `rerank`) sender bare `POST /rerank`-forespørsler og
gis score på den felles skalaen 0–100 og karakteren A–F med egne vekter
(`SURFACE_WEIGHTS` i `ekte/scoring.py`). En mislykket rangering med kjent svar (påståtte
egenskaper, HIGH) eller en byttet modell (modellidentitet, HIGH) gjør risikoen
HIGH.

| Dimensjon | ID | Vekt | Rolle |
|---|---|---|---|
| Modellidentitet | `model_identity` | 30 | kjerne |
| Påståtte egenskaper | `capability` | 30 | kjerne |
| Ytelse | `performance` | 20 |  |
| Svarintegritet | `integrity` | 10 |  |
| Tilkobling | `connectivity` | 10 |  |

| Detektor | ID | Dimensjon | Hva den tester |
|---|---|---|---|
| Tilkobling | `rerank.connectivity` | Tilkobling | endepunktet returnerer en velformet rangering |
| Kjent svar | `rerank.known_answer` | Påståtte egenskaper | en probe med ett åpenbart relevant dokument rangerer det først |
| Gjengitt modell | `rerank.identity` | Modellidentitet | `rerank.model_field`: svarets `model`-felt nevner den oppgitte modellen |
| Rangeringsdrift | `rerank.drift` | Modellidentitet | den faste probens rangering og scorer mot forrige lagrede kjøring |
| Determinisme | `rerank.determinism` | Svarintegritet | samme spørring to ganger gir samme rangering og scorer |
| Ytelsesprobe | `performance.rerank` | Ytelse | forsinkelse, kaldstart, dokumenter/s, skalering med antall dokumenter |

**Rangeringsdrift.** Hver kjøring lagrer rangeringen og de avrundede scorene for
én fast probe med gradert relevans. Neste kjøring av samme mål og oppgitte modell
sammenligner med den: samme rangering med scorer innenfor **0,01** (den største
endringen i score, relativt til scoren bare der den er over 1) er stabil (PASS),
**0,01 til 0,1** har flyttet seg (WARN, MEDIUM), en annen rangering eller en
endring på mer enn **0,1** betyr at modellen er byttet (FAIL, HIGH). Den første
kjøringen registrerer referansen (INFO); en endret probe tas aldri for drift.

**Ytelsesprobe.** `performance.rerank`, beskrevet sammen med de andre probene
over: avgrenset som chat-proben (deep, full og custom; på standard bare med en
referanse), 4 mot 32 dokumenter per spørring, spørringer variert med nonce for å
oppdage bufring, og et svar som lar dokumenter stå uten score, regnes som en
mislykket forespørsel. Det finnes ingen hastighetsreferanse i kunnskapsbasen; rå
hastighet teller bare mot en referanse.

**Scoreskalaer** for rerank-detektorene (`SCALE` i `ekte/detectors/rerank_*.py`). Hver detektor gir snittet av kontrollene som telles.

### `rerank.connectivity` — Tilkobling til rerank-endepunktet

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `rerank.connectivity` | Rerank-endepunktet returnerte en rangering. | Bestått | 100 poeng |
|  | Rerank-endepunktet svarte uten én score per dokument. | Ikke bestått · Høy | 0 poeng |
|  | Rerank-forespørselen mislyktes. | Ikke bestått · Høy | 0 poeng |

### `rerank.identity` — Identitet for rerank-modellen

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `rerank.model_field` | Reléet gjengir den forespurte modellen. | Bestått | 100 poeng |
|  | Reléet gjengir en annen modell enn den som ble forespurt. | Advarsel · Middels | 50 poeng |
|  | Reléet gjengir en annen modell-ID som ekte ikke kan plassere: registrert, ikke vurdert. | Info | Telles ikke |
|  | Reléet gjengir ikke noe model-felt. | Info | Telles ikke |
|  | Rerank-forespørselen mislyktes; det finnes ikke noe model-felt å kontrollere. | Uavklart | Telles ikke |

### `rerank.drift` — Drift for rerank

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `rerank.drift` | Den faste probens rangering og scorer stemmer med forrige kjøring. | Bestått | 100 poeng |
|  | Den faste probens scorer har flyttet seg siden forrige kjøring (med 0,01 til 0,1 på scoreskalaen), med samme rangering. | Advarsel · Middels | 60 poeng |
|  | Den faste probens rangering er endret siden forrige kjøring, eller scorene har flyttet seg med mer enn 0,1 på scoreskalaen: modellen er byttet. | Ikke bestått · Høy | 0 poeng |
|  | Ingen tidligere kjøring å sammenligne med; rangeringen fra denne kjøringen er referansen. | Info | Telles ikke |
|  | Ingen rangering ble returnert for den faste proben. | Uavklart | Telles ikke |

### `rerank.determinism` — Determinisme for rerank

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `rerank.determinism` | Samme spørring to ganger gir samme rangering og scorer. | Bestått | 100 poeng |
|  | Samme spørring to ganger gir en annen rangering eller andre scorer. | Advarsel · Middels | 50 poeng |
|  | Ingen rangeringer ble returnert å sammenligne. | Uavklart | Telles ikke |

### `rerank.known_answer` — Rerank-probe med kjent svar

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `rerank.known_answer` | Det åpenbart relevante dokumentet er rangert først. | Bestått | 100 poeng |
|  | Et annet dokument er rangert over det åpenbart relevante. | Ikke bestått · Høy | 0 poeng |
|  | Ingen rangering ble returnert å kontrollere. | Uavklart | Telles ikke |

### `performance.rerank` — Ytelsesprobe for rerank

| Kontroll | Utfall | Status | Effekt |
|---|---|---|---|
| `performance.summary` | Forsinkelse og gjennomstrømning for rerank ble målt. | Info | Telles ikke |
|  | Ingen av probeforespørslene lyktes. | Uavklart | Telles ikke |
| `performance.latency_consistency` | Forsinkelsen er jevn (haleforhold høyst 1,3). | Bestått | 100 poeng |
|  | Forsinkelsen er stabil (haleforhold høyst 1,75). | Bestått | 85 poeng |
|  | Forsinkelsen varierer merkbart (haleforhold høyst 2,5). | Advarsel · Lav | 65 poeng |
|  | Forsinkelsen er ujevn (haleforhold over 2,5). | Ikke bestått · Lav | 40 poeng |
|  | For få prøver til å vurdere hvor jevn forsinkelsen er. | Info | Telles ikke |
| `performance.throughput_consistency` | Gjennomstrømningen er jevn (haleforhold høyst 1,3). | Bestått | 100 poeng |
|  | Gjennomstrømningen er stabil (haleforhold høyst 1,75). | Bestått | 85 poeng |
|  | Gjennomstrømningen varierer merkbart (haleforhold høyst 2,5). | Advarsel · Lav | 65 poeng |
|  | Gjennomstrømningen er ujevn (haleforhold over 2,5). | Ikke bestått · Lav | 40 poeng |
|  | For få prøver til å vurdere hvor jevn gjennomstrømningen er. | Info | Telles ikke |
| `performance.errors` | Høyst 2 % av probeforespørslene mislyktes. | Bestått | 100 poeng |
|  | Opptil 10 % av probeforespørslene mislyktes eller fikk tidsavbrudd. | Advarsel · Lav | 80 poeng |
|  | Mange probeforespørsler mislyktes eller fikk tidsavbrudd. | Ikke bestått · Lav | 50 poeng |
| `performance.load_stability` | Forsinkelsen holder seg under samtidig last (høyst 1,5x). | Bestått | 100 poeng |
|  | Forsinkelsen øker under samtidig last (opptil 3x). | Advarsel · Lav | 80 poeng |
|  | Forsinkelsen forverres kraftig under samtidig last (over 3x). | Ikke bestått · Lav | 55 poeng |
| `performance.document_scaling` | En spørring over 32 dokumenter koster langt mindre per dokument enn en over 4. | Bestått | 100 poeng |
|  | En spørring over 32 dokumenter koster omtrent like mye per dokument som en over 4 (forenlig med et relé som deler opp eller serialiserer dokumentene). | Advarsel · Lav | 60 poeng |
|  | For få prøver til å vurdere hvordan forsinkelsen skalerer med antall dokumenter. | Info | Telles ikke |
| `performance.cache_hit` | Unike probespørringer kom tilbake med gjentatte scorer (holdt utenfor statistikken). | Advarsel · Lav | 60 poeng |
|  | Referansen returnerte gjentatte scorer for unike probespørringer (gir ikke score). | Info | Telles ikke |
| `performance.relay_overhead` | Forsinkelse sammenlignet med den pålitelige referansen (til informasjon). | Info | Telles ikke |
| `performance.skipped` | Ytelsesproben var slått av. | Info | Telles ikke |

---

## Triks → detektor

De 16 relétriksene fra undersøkelsen fordeler seg slik på ekte.

| # | Triks (ID) | Alvorlighet | Detektor(er) | Nåværende dekning |
|---|---|---|---|---|
| 1 | `downgrade.silent-substitution` | kritisk | `model_identity`, `quality_judge`, `reasoning_support` | selvidentifikasjon, fingeravtrykk, `model`-felt; dommer; sammenligningsmodus; godtatte innsatsnivåer (`reasoning_support`) |
| 2 | `downgrade.reasoning-collapse` | kritisk | `reasoning_channel`, `reasoning_effort`, `model_identity`, `quality_judge` | ingen resonneringssignal ved høy innsats på en gåteprobe (`reasoning_channel.presence`); et innsatsnivå som forkastes eller låses (`reasoning_effort.effect`); fingeravtrykk og dommer |
| 3 | `downgrade.quantized-distilled` | høy | `quality_judge`, `model_identity` | dommer med en referanse; ingen fordelingstest ennå |
| 4 | `downgrade.partial-probabilistic-routing` | høy | `model_identity` | bare hvis de utvalgte forespørslene treffer erstatningen; sampling i stort volum står på veikartet |
| 5 | `context.window-truncation` | høy | `context_window` | stige med nål ved kanten + binærsøk; målt mot oppgitt |
| 6 | `context.lost-in-middle-rag` | høy | `context_window` | dybdene 0,1/0,5/0,9 ved en middels størrelse |
| 7 | `stream.fake-streaming` | middels | `streaming` | antall biter, tidspunkt for første token, jevnhet i oppholdene |
| 8 | `billing.usage-inflation` | høy | `billing`, `reasoning_effort` | stigningstallet for rapporterte prompttokens over tre promptstørrelser mot et heuristisk anslag; i sammenligningsmodus referansens eksakte tall; rapporterte resonneringstokens uten tiden de tar (`reasoning_effort.billing`, fra deep) |
| 9 | `billing.missing-usage` | middels | `billing`, `protocol_response`, `streaming` | om usage finnes, fordelingen og regnestykket; usage-bit i strømmen |
| 10 | `privacy.prompt-logging-leakage` | høy | `prompt_cache` | prefiksbufring etter TTFT (til informasjon); deling mellom brukere og logging kan fortsatt ikke bevises med én nøkkel |
| 11 | `infra.shared-upstream-key` | høy | — | veikart (kvote som synker i ro, lekkede forespørsels-ID-er fra oppstrøms) |
| 12 | `cache.ignore-temperature` | middels | `determinism` | byte-identisk utdata ved temperatur 1,0; undertrykt for resonnerende modeller |
| 13 | `prompt.injected-system-prompt` | middels | `injected_prompt`, `billing` | fast overhead i inndatatokens (to størrelser) + lekkasjeprobe |
| 14 | `throttle.rate-limit-quality` | middels | `reliability`, `performance` | suksessrate (429 for seg), haleforsinkelse, stabilitet under last; prober over tid står på veikartet |
| 15 | `capability.json-tool-fakery` | middels | `capability`, `protocol_request` | verktøy, JSON-modus, strengt skjema, parametere; én probe hver, ikke rater |
| 16 | `integrity.response-tampering` | kritisk | `integrity` | kanarier med kjent svar (syntetiske og kjente installasjons-URL-er, pakker med fast versjon, en `git clone`-linje, en lommebokadresse utledet per endepunkt) i vanlig og strømmet utdata og i verktøyargumenter; MEDIUM for én utskifting som verken en referanse eller en gjentakelse bekrefter, HIGH når en gjentakelse bytter ut igjen, CRITICAL når en referanse bekrefter |

---

## Begrensninger og ansvarlig bruk

**ekte rapporterer avvik og risiko, ikke bevis på svindel.** Konklusjonen bruker
forsiktig språk (ren / lav / middels / høy / uavklart), holder tvetydige resultater
uavklart og trapper bare opp til høy på harde bevis med høy alvorlighet.

**Hva black box-revisjon ikke kan bevise:**

- **Logging av prompter eller lagring av data.** Et tidssignal er bevis på
  bufring; at det mangler, beviser ikke at prompter ikke logges.
- **Svarintegritet** uten svar signert av leverandøren: betinget manipulering kan
  unngå et begrenset sett med prober.
- **Delte nøkler eller nøkkeltyveri:** høyst en *risiko* for en delt pool.
- **Harmløs drift mot bytte:** offisielle API-er oppdaterer snapshots i det stille.
- **Konstant ruting:** et relé kan rute tilfeldig, og én revisjon ser bare
  forespørslene den sendte.

**Metode.** Funn som avhenger av nøyaktig sammenligning, bruker `temperature=0` og
avgrensede prompter. Hvert funn har med seg bevisene sine (inndata, observerte
verdier, antall, tidsmålinger), og hver rapport registrerer profilen,
promptspråkene og innstillingene den kjørte med, så et resultat kan kontrolleres
uavhengig. Nåler, kanarier og cache-prefikser utledes av en tilfeldig verdi som trekkes én
gang per kjøring (`run_nonce` i rapporten og i bevisfilen), så to kjøringer
sender aldri de samme probene: et testbevisst relé kan ikke svare på dem fra en
tabell, og en svarbuffer kan ikke gi en overvåking svarene fra en tidligere
kjøring på nytt. Én kjøring forblir konsistent, en ny poengsetting gjenbruker
den registrerte verdien, og `EKTE_RUN_NONCE` låser den. Prompter der ordlyden
er selve målingen (fingeravtrykk, faktureringsavsnittet, probene for injisert
prompt), er faste.
Et relé kan være testbevisst: kjør på nytt på andre tidspunkter, og
foretrekk sammenligningsmodus mot en pålitelig referanse for **nøyaktig det
oppgitte snapshotet** — det er den sterkeste måten å skille modellens atferd fra
reléets atferd på, og den eneste måten å nå høy sikkerhet (minst to
kjernedimensjoner sammenlignet med referansen; se
[Sikkerhet i konklusjonen](#sikkerhet-i-konklusjonen)).

**Ansvarlig varsling.** **Ikke** anklag en leverandør offentlig på grunnlag av en
ekte-rapport. Før du handler, kjør på nytt med flere prøver og på andre
tidspunkter, bekreft med sammenligningsmodus, og utelukk drift, nettverk og last
som forklaringer. Hvis en alvorlig bekymring består, ta det først opp privat med
leverandøren, som spørsmål om observert atferd og ikke som anklager.
