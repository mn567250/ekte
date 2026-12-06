# ekte — Metodologia

> [🇬🇧 English](../../../guide/methodology.md) · [🇨🇳 中文](../../zh-CN/guide/methodology.md) · [🇫🇷 Français](../../fr/guide/methodology.md) · [🇪🇸 Español](../../es/guide/methodology.md) · [🇵🇹 Português](../../pt/guide/methodology.md) · **🇮🇹 Italiano** · [🇩🇪 Deutsch](../../de/guide/methodology.md) · [🇳🇴 Norsk](../../nb/guide/methodology.md)

Questo documento spiega come **ekte** arriva al suo verdetto: quali sonde
black-box invia ogni rilevatore, come i loro esiti diventano punti, come i punti
diventano punteggi di dimensione e un punteggio complessivo, e come viene deciso
il verdetto di rischio. Descrive l'implementazione attuale; ogni tabella di
punteggio qui sotto è la scala pubblicata del rilevatore (`SCALE` in
`ekte/detectors/*.py`), con la stessa formulazione che l'interfaccia web mostra
in **Scala dei punteggi**.

> ekte fornisce **prove black-box di scostamenti e rischi, non una prova
> crittografica di frode.** Vedi [Limiti e uso responsabile](#limiti-e-uso-responsabile).

---

## Posizione di fondo

Un relay può, per motivi legittimi, discostarsi, aggiornare gli snapshot,
condividere capacità o bufferizzare un upstream che non supporta lo streaming.
Per questo ekte tratta ogni singolo segnale come un *indicatore di rischio*, mai
come un verdetto: le rilevazioni si basano su prove, sono formulate con cautela,
e un risultato ambiguo resta **non conclusivo** invece di essere forzato in
superato o fallito. Il verdetto di rischio arriva ad «alto» solo con prove
solide di gravità alta, e la conferma più forte è sempre la **modalità di
confronto** (`ekte compare`): eseguire le stesse sonde, nello stesso momento,
contro un *riferimento affidabile del modello dichiarato*.

## Come ekte assegna i punteggi

### Punteggio del rilevatore

Ogni rilevatore pubblica la propria **scala dei punteggi**
(`DetectorResult.scoring`, costruita con `ekte/detectors/scale.py`): ogni esito
possibile di ciascuno dei suoi controlli, con stato, gravità ed effetto sul
punteggio. Ogni rilevazione registra l'`outcome` raggiunto, quindi rapporto e
comportamento non possono divergere. Una scala usa uno di due metodi:

- **Media dei controlli** (`Scale`, metodo `mean_of_checks`): ogni controllo
  assegna punti; il punteggio del rilevatore è la media dei controlli
  conteggiati. Un esito segnato **Non conteggiato** (tipicamente un controllo
  non conclusivo) non alza né abbassa il punteggio.
- **Detrazioni** (`DeductionScale`, metodo `deductions`): il punteggio parte da
  100, le rilevazioni tolgono punti (`Finding.deduction`) e/o lo limitano
  (`Finding.cap`); vale il tetto più basso.

Un controllo *parametrizzato* applica uno stesso insieme di righe a molti
soggetti (per esempio ogni attributo della risposta): ogni soggetto riceve un
punteggio a sé, la scala è pubblicata una volta per controllo e i rapporti
elencano i soggetti sotto il loro controllo.

### Punteggio e stato di una dimensione

ekte assegna un punteggio a undici dimensioni. Il punteggio di una dimensione è
la **media a pari peso dei punteggi dei suoi rilevatori**: un rilevatore con
molti controlli non pesa più di uno con pochi, e un rilevatore senza punteggio
numerico resta escluso. Un rilevatore con una rilevazione di gravità
ALTA/CRITICA **limita** la dimensione al proprio punteggio, così i rilevatori
superati accanto non annullano un fallimento nella media: un rilevatore di
manomissione a 10 accanto a tre rilevatori di integrità puliti dà 10
all'integrità delle risposte, non 77,5 (vale il più basso di questi rilevatori).
Gli avvisi di trasporto (vedi [Verdetto di rischio](#verdetto-di-rischio)) e la
dimensione connettività non limitano nulla. Il suo stato è il peggiore stato concluso dai suoi
rilevatori, tranne che una rilevazione di gravità ALTA/CRITICA impone
**Fallito** e una rilevazione di gravità MEDIA porta **Superato** ad **Avviso**,
qualunque sia il punteggio. Ogni rapporto registra questo calcolo per dimensione
(`DimensionScore.breakdown`: il punteggio di ogni rilevatore, se è stato
conteggiato, il limite del punteggio con il rilevatore e le rilevazioni che lo
hanno causato, ed eventuali cambi di stato con le rilevazioni che li hanno
causati) e lo mostra in **Dimension details** (Markdown/HTML/PDF) e nelle righe
espandibili dei **Controlli per dimensione** dell'interfaccia web. Un
rilevatore che va in errore compare con stato **Errore** e non interrompe mai
l'audit.

### Punteggio complessivo, voto e pesi

Il **punteggio di salute complessivo** è la media ponderata delle dimensioni che
hanno prodotto un punteggio (`DIMENSION_WEIGHTS` in `ekte/scoring.py`). Una
dimensione che non è stata eseguita (fuori dalla suite, o non selezionata in
un'esecuzione `custom`) esce dal calcolo e i pesi restanti vengono
rinormalizzati. Il [livello di rischio](#verdetto-di-rischio) poi **limita** il
punteggio (`RISK_SCORE_CAPS` in `ekte/scoring.py`): al massimo **49** con `high`
e **69** con `medium`; `low`, `clean` e `inconclusive` lo lasciano invariato. Il
voto deriva dal punteggio limitato ed è A (≥ 90), B (≥ 80), C (≥ 70), D (≥ 60)
o F, quindi un rischio alto dà sempre F e uno medio al massimo D, e
`--fail-under` valuta il punteggio limitato. Quando il limite si applica, il
riepilogo lo dice, `verdict.uncapped_score` conserva la media ponderata e
`verdict.score_cap` registra il livello di rischio, il limite e le rilevazioni
che hanno determinato il rischio; i rapporti lo mostrano accanto al punteggio.

Anche una dimensione **eseguita ma non valutabile** (rilevatori non
conclusivi o andati in errore, nessun punteggio) esce dalla media ponderata,
così il punteggio da solo sembrerebbe dire che è stata superata. La
**copertura** dice quanto è stato valutato: la quota del peso delle dimensioni
eseguite che ha prodotto un punteggio (`verdict.coverage`, 0–1;
`verdict.not_judged` elenca le altre). Non contano le dimensioni fuori dalla
suite o non selezionate, né una dimensione i cui rilevatori hanno solo dato
informazioni (per esempio senza finestra di contesto dichiarata). La copertura
**limita la valutazione** (`COVERAGE_*` in `ekte/scoring.py`): sotto il
**50%** non c’è valutazione («nessuna valutazione: è stato valutato troppo
poco»), sotto l’**80%** è al massimo **B**, e così anche quando una dimensione
principale è stata eseguita ma non valutata (una sonda della finestra di
contesto senza risposta lascia l’81% di copertura, ma la valutazione resta al
massimo B). `verdict.rating_limit` registra il motivo e la valutazione che
darebbe il solo punteggio; il riepilogo nomina le dimensioni non valutate e i
report mostrano la copertura accanto al punteggio. `--fail-under` fallisce
anche per un’esecuzione senza valutazione.

| Dimensione | Id | Peso | Ruolo |
|---|---|---|---|
| Identità del modello | `model_identity` | 21 | centrale |
| Finestra di contesto | `context_window` | 19 | centrale |
| Capacità dichiarate | `capability` | 13 | centrale |
| Fatturazione e consumo | `billing` | 8 | centrale |
| Connettività | `connectivity` | 7 |  |
| Conformità del protocollo | `protocol` | 6 |  |
| Autenticità dello streaming | `streaming` | 6 |  |
| Affidabilità in concorrenza | `reliability` | 6 |  |
| Integrità delle risposte | `integrity` | 6 |  |
| Sicurezza del trasporto | `security` | 4 |  |
| Prestazioni | `performance` | 4 |  |

Il verdetto si basa sulle dimensioni che sono state **eseguite**: un'esecuzione
`custom` controlla solo la propria selezione. Contano due gruppi di dimensioni:

- le **dimensioni di profilo** (identità del modello, finestra di contesto,
  capacità dichiarate) vengono giudicate rispetto al profilo del modello
  dichiarato nella base di conoscenza;
- le **dimensioni centrali** sono le dimensioni di profilo più fatturazione e
  consumo: il loro fallimento significa che il relay non fornisce ciò che
  dichiara (un altro modello, una finestra di contesto più piccola, capacità
  mancanti, fatturazione gonfiata).

### Verdetto di rischio

Il livello di rischio dipende dalla **gravità delle rilevazioni**, non dal
punteggio. Le rilevazioni della dimensione connettività sono escluse: un relay
irraggiungibile o limitato non ha potuto essere valutato, e questo non prova che
risponda un altro modello. Sono esclusi anche gli **avvisi di trasporto** (`ADVISORY_CHECKS` in
`ekte/scoring.py`: `security.tls`, `reliability.success_rate`, `reliability.latency`, `streaming.failed`, `streaming.unsupported`): HTTP in chiaro, errori o lentezza
sotto carico, una richiesta in streaming non riuscita due volte o un relay che non fa streaming per il modello dicono come si raggiunge il relay, non quale modello serve.
Abbassano comunque punteggio e stato della loro dimensione, compaiono dopo le
rilevazioni di sostituzione tra quelle principali e il riepilogo li indica come
avvisi (da gravità Media in su). Una chiave API restituita continua ad alzare il rischio, così come le rilevazioni della dimensione Integrità delle risposte (manomissione, prompt di sistema iniettato, cache delle risposte): non è una dimensione centrale, quindi è la sola gravità a determinare il rischio.

| Rischio | Etichetta nell'interfaccia | Quando |
|---|---|---|
| `inconclusive` | Segnale insufficiente | Niente di utilizzabile da giudicare: se è stata eseguita una dimensione di profilo, nessuna ha prodotto un risultato utilizzabile (Superato, Avviso o Fallito) — relay irraggiungibile o modello senza profilo; altrimenti nessuna dimensione oltre alla connettività ne ha prodotto uno |
| `high` | Probabilmente sostituito | Una rilevazione CRITICA, una rilevazione ALTA/CRITICA in una dimensione centrale, o rilevazioni ALTE di due o più rilevatori diversi |
| `medium` | Scostamenti rilevati | Rilevazioni ALTE fuori dalle dimensioni centrali di un solo rilevatore, o una rilevazione MEDIA in una dimensione centrale |
| `low` | Per lo più coerente | Qualsiasi altra rilevazione MEDIA |
| `clean` | Coerente | Nessuno dei casi precedenti |

Il verdetto registra le dimensioni le cui rilevazioni determinano il rischio
(`verdict.drivers`) e le dimensioni che hanno prodotto un risultato utilizzabile
(`verdict.checked`). Il titolo le segue: parla del modello dichiarato solo quando
l'identità del modello è tra i fattori determinanti, altrimenti nomina i fattori
(«Prove solide che il relay non fornisce ciò che dichiara: Finestra di
contesto.»). Un verdetto pulito o basso senza un risultato utilizzabile
sull'identità del modello dice che l'identità del modello non è stata verificata.

### Affidabilità del verdetto

- **Bassa** — una dimensione di profilo è stata eseguita e il modello dichiarato
  non è nella base di conoscenza o corrisponde solo in modo approssimativo a un
  profilo (`match_confidence` `fuzzy`; il riepilogo lo dice), oppure troppo
  poche dimensioni hanno prodotto un risultato utilizzabile;
- **Media** — almeno due dimensioni centrali hanno prodotto un risultato
  utilizzabile (o, in un'esecuzione senza dimensioni centrali, almeno due
  dimensioni lo hanno fatto);
- **Alta** — è stato usato un riferimento, ogni dimensione centrale eseguita
  ha prodotto un risultato utilizzabile *e* almeno due dimensioni centrali
  hanno un rilevatore che ha davvero confrontato l'obiettivo con una risposta
  utilizzabile del riferimento (`baseline_compared` nel report) e ha prodotto
  un risultato utilizzabile. Configurare un riferimento non basta: un
  riferimento che ha dato errore, o che nessun rilevatore centrale ha
  interrogato, lascia l'affidabilità a media. Un verdetto del giudice da solo
  non alza mai l'affidabilità; un verdetto del giudice corroborato dal
  riferimento conta come il confronto dell'identità del modello.

I rilevatori centrali confrontano con il riferimento quando risponde:
`model_identity` (un'impronta o la sonda della data limite a cui hanno
risposto entrambi i lati), `quality_judge` (il riferimento ha risposto a ogni
sonda ed è stato mostrato al giudice), `billing` (token del prompt contati da
un riferimento dello stesso modello sullo stesso protocollo) e `capability`
(il riferimento ha risposto a una sonda che l'obiettivo ha rifiutato).
`context_window` non interroga mai il riferimento. Fuori dal nucleo, anche
`integrity`, `protocol_request` e `performance` registrano
`baseline_compared`, ma non conta per l'affidabilità.

## Suite, rilevatori e modalità

| Rilevatore | Id | Dimensione | Dalla suite |
|---|---|---|---|
| Connettività e completamento di base | `connectivity` | Connettività | `smoke` |
| Conformità al protocollo di comunicazione | `protocol` | Conformità del protocollo | `standard` |
| Supporto degli attributi di richiesta | `protocol_request` | Conformità del protocollo | `standard` |
| Disponibilità degli attributi di risposta | `protocol_response` | Conformità del protocollo | `standard` |
| Finestra di contesto reale e troncamento | `context_window` | Finestra di contesto | `deep` |
| Identità del modello e impronta di declassamento | `model_identity` | Identità del modello | `standard` |
| Valutazione di qualità / declassamento da parte di un LLM giudice | `quality_judge` | Identità del modello | `deep` (solo con `--judge`) |
| Supporto dello sforzo di ragionamento | `reasoning_support` | Identità del modello | `standard` |
| Canale di ragionamento | `reasoning_channel` | Identità del modello | `deep` |
| Verifica delle capacità dichiarate | `capability` | Capacità dichiarate | `standard` |
| Verifica della capacità multimodale (visione) | `vision` | Capacità dichiarate | `deep` |
| Sforzo di ragionamento | `reasoning_effort` | Capacità dichiarate | `deep` |
| Autenticità dello streaming | `streaming` | Autenticità dello streaming | `standard` |
| Verifica della fatturazione dei token | `billing` | Fatturazione e consumo | `standard` |
| Affidabilità e latenza in concorrenza | `reliability` | Affidabilità in concorrenza | `standard` |
| Segnali di trasporto e gestione dei segreti | `security` | Sicurezza del trasporto | `smoke` |
| Determinismo e correttezza della cache | `determinism` | Integrità delle risposte | `deep` |
| Rilevamento di prompt di sistema iniettato | `injected_prompt` | Integrità delle risposte | `deep` |
| Integrità delle risposte / manomissione | `integrity` | Integrità delle risposte | `deep` |
| Cache del prefisso del prompt (tempi) | `prompt_cache` | Integrità delle risposte | `deep` |
| Sonda delle prestazioni | `performance` | Prestazioni | `deep` (in `standard` solo con un riferimento, 5 richieste) |

- **smoke** esegue connettività e sicurezza; **standard** aggiunge i rilevatori
  di protocollo, identità, capacità, streaming, fatturazione e affidabilità;
  **deep** aggiunge le sonde di contesto lungo, determinismo, visione, prompt
  iniettato, integrità, cache del prompt e prestazioni (e il giudice con
  `--judge`); **full** esegue gli stessi rilevatori di deep e misura le
  prestazioni con e senza streaming; **custom** esegue tutti i rilevatori delle
  dimensioni selezionate, con la profondità di deep.
  Dei controlli del ragionamento, **standard** esegue `reasoning_support`,
  **deep** aggiunge `reasoning_channel` e `reasoning_effort`, e **full**
  esegue `reasoning_effort` su ogni livello di sforzo supportato invece che su
  due.
- **Solo codice (predefinita):** tutti i rilevatori tranne `quality_judge`
  decidono con codice deterministico — controlli di testo e di espressioni
  regolari, aritmetica, statistiche sui tempi. Nessun secondo modello
  necessario.
- **Ibrida codice + LLM (`--judge`):** `quality_judge` chiede a un modello
  giudice affidabile, configurato a parte (mai l'obiettivo), se le risposte
  dell'obiettivo somigliano al modello dichiarato. Senza `--judge-base-url`, la
  modalità di confronto usa il riferimento come giudice.
- **Modalità di confronto** (`ekte compare`) dà alle sonde un riferimento
  affidabile: `model_identity` registra l'autoidentificazione del riferimento
  accanto a quella dell'obiettivo e invia anche ogni impronta e la sonda della
  data limite al riferimento, `protocol_request` reinvia al riferimento i
  parametri rifiutati, `integrity` porta a CRITICA una sostituzione che il
  riferimento non fa, `quality_judge` mostra entrambi i lati al giudice,
  `billing` confronta i token del prompt, `capability` reinvia una sonda
  rifiutata e `performance` sonda i due endpoint a turno. L'affidabilità può
  essere alta solo con un riferimento, e solo quando almeno due dimensioni
  centrali sono state davvero confrontate con esso (vedi
  [Affidabilità del verdetto](#affidabilità-del-verdetto)).
  I controlli del ragionamento ripetono le loro sonde decisive sul
  riferimento: `reasoning_support` i livelli con un esito inatteso,
  `reasoning_channel` i suoi due campioni, `reasoning_effort` l'intera scala,
  il cui ritmo di ragionamento sul riferimento fissa anche il tetto del suo
  controllo di fatturazione.
- **Base di conoscenza:** il profilo del modello dichiarato
  (`ekte/knowledge/data/*.yaml` più le tue voci in `kb.db`) fornisce la finestra
  di contesto dichiarata, l'output massimo, il tokenizer, le capacità, le parole
  chiave di identità e le impronte comportamentali con cui vengono valutate le
  sonde. Ogni rapporto registra il profilo usato (`knowledge`). L'id
  dichiarato trova un profilo per id esatto, alias o nome normalizzato,
  altrimenti in modo approssimato: per il nome di profilo più lungo che
  contiene (`gpt-4o-2024-11-20-custom` → `gpt-4o`), a meno che il resto dell'id
  nomini un altro livello o variante (`gpt-5-mini` non è `gpt-5`), o, per un id
  troncato, solo quando il nome di un unico modello inizia con esso. Un id
  generico o ambiguo (`gpt-4`, `claude`, `gemini-2.5`) non ottiene quindi alcun
  profilo invece di un livello indovinato, spesso più economico. Le impronte a
  livello di fornitore valgono per ogni suo modello; una che si adatta solo
  ad alcuni (una data di cutoff, un livello di dimensione) compare solo su
  quelli.
- **Lingua dei prompt:** ogni testo di sonda si trova in `ekte/prompts/en.json`
  ed è in inglese, qualunque sia la lingua dell'interfaccia; solo le impronte la
  cui lingua *è* la misura dichiarano `prompt_lang` e `language_bound`. Ogni
  rapporto elenca le lingue delle sonde usate (`prompt_languages`).
- **Modelli di ragionamento:** una sonda breve che termina al proprio limite di
  output con la risposta assente, o troncata dopo che il ragionamento ha usato
  almeno metà del limite (`reasoning_tokens` riportati), viene ripetuta una
  volta con un limite di 4.096 token, così un modello che pensa prima di
  rispondere non viene letto come un errore. Le sonde il cui limite o la cui
  temporizzazione è la misura (prestazioni, cache dei prompt, affidabilità,
  prompt iniettato, output massimo, l'attributo di richiesta `max_tokens`) non
  vengono mai ripetute. Una volta noto che un endpoint ragiona (il suo profilo
  indica `reasoning: true`, o dopo la sua prima ripetizione di questo tipo), le
  sonde brevi partono subito con il limite di 4.096 token invece che due volte.
  I controlli che trattano diversamente un modello di ragionamento
  (fatturazione, determinismo, output massimo, attributi della richiesta, streaming) lo
  riconoscono tutti allo stesso modo: lo dice il profilo, il client l'ha
  appreso da una tale ripetizione, oppure una risposta riporta token di
  ragionamento.
  I controlli del ragionamento verificano il ragionamento stesso — quali
  livelli di sforzo l'endpoint accetta (`reasoning_support`), se il modello
  ragiona e su quale canale (`reasoning_channel`) e se più sforzo significa
  più ragionamento (`reasoning_effort`) — e vengono eseguiti solo quando il
  profilo ha un blocco `reasoning_control` (livelli di sforzo accettati,
  livello predefinito, ragionamento visibile, parametro della richiesta);
  senza di esso non inviano nulla e riportano «nessun riferimento».
- **Parametri della richiesta:** i modelli di ragionamento rifiutano alcuni
  parametri: su Chat Completions `max_tokens` (vogliono `max_completion_tokens`)
  e, in ogni protocollo, i parametri di campionamento come `temperature`. Il
  client omette i parametri che il profilo elenca in `unsupported_params` e invia
  il limite di output come `max_completion_tokens` quando vi figura `max_tokens`.
  Un endpoint senza profilo che nomina un tale parametro in un 4xx riceve la
  richiesta un'altra volta, adattata, e ogni richiesta successiva parte subito
  adattata; il tentativo rifiutato non conta come errore del relay. Le sonde di
  `protocol_request` partono esattamente come sono costruite, perché giudicano
  proprio il rifiuto grezzo.

---

## `connectivity` — Connettività

**Rileva.** Nessun trucco in particolare: è la porta da cui dipendono tutti gli
altri rilevatori. Separa una chiave morta o mal configurata da un relay che vale
la pena verificare.

**Come funziona.** `GET /v1/models` (annota se il modello dichiarato è elencato)
e una chat completion a `temperature=0` che chiede al modello di ripetere un
canary esatto; registra la latenza e il campo `model` restituito.

**Scala dei punteggi** (`ekte/detectors/connectivity.py`):

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `connectivity.models` | L'elenco dei modelli (/v1/models) ha risposto. | Superato | 100 pt |
|  | L'elenco dei modelli (/v1/models) non ha risposto; alcuni relay lo disattivano. | Avviso · Bassa | 60 pt |
| `connectivity.chat` | Una chat completion ha restituito contenuto e ripetuto il canary. | Superato | 100 pt |
|  | Una chat completion ha restituito contenuto, ma non ha ripetuto il canary. | Superato | 85 pt |
|  | La chat completion non è riuscita o non ha restituito contenuto. | Fallito · Alta | 0 pt |

Lo stato del rilevatore è il peggiore dei suoi controlli: un `/v1/models`
disattivato dà un Avviso anche se la chat funziona.

**Avvertenze.** L'assenza di `/v1/models` è innocua; molti relay la
disattivano. Un errore di rete temporaneo o un 5xx può far fallire il controllo
della chat: riesegui. La connettività non prova nulla su *quale* modello abbia
risposto. Le sue rilevazioni non alzano mai il verdetto di rischio.

---

## `protocol` — Conformità del protocollo

**Rileva.** Relay il cui middleware rompe il contratto del protocollo (turni
persi, sequenze di stop ignorate, errori malformati, campi di risposta mancanti
o a zero, parametri di richiesta rimossi). Copre in parte `capability.json-tool-fakery`.

### `protocol` — Conformità al protocollo di comunicazione

**Come funziona.** Tre sonde: una conversazione a più turni che deve ricordare
un colore da un turno precedente; una sequenza `stop` che deve troncare
l'output; e una richiesta volutamente non valida (`messages` vuoto) che deve
essere rifiutata con un 4xx, idealmente con un corpo d'errore in stile OpenAI.

La Responses API non ha il parametro `stop`, quindi con un obiettivo Responses API
la sonda di stop non viene inviata e la verifica è annotata come non applicabile
(non conteggiata) invece di incolpare il relay.

Quando la risposta è vuota, `finish_reason` è `stop` e la risposta conteneva ragionamento, il runtime ha applicato la sequenza di stop al ragionamento: il modello ha citato la parola di stop mentre pianificava e la risposta è finita lì. Viene segnalato come esito a sé (avviso, bassa) con gli ultimi 160 caratteri del ragionamento come prova (nomi utente delle directory home rimossi), non come controllo non conclusivo. La sonda non viene ripetuta: qualsiasi prompt che faccia scrivere al modello la parola di stop fa anche sì che un modello di ragionamento ci pensi.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `protocol.multi_turn` | Il colore di un turno precedente è stato ricordato. | Superato | 100 pt |
|  | Il colore di un turno precedente non è stato ricordato. | Avviso · Media | 55 pt |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Non conteggiato |
| `protocol.stop` | L'output si è fermato alla sequenza di stop. | Superato | 100 pt |
|  | Non è stato possibile confermare la gestione dello stop dal testo. | Avviso · Bassa | 70 pt |
|  | È stato restituito testo dopo la sequenza di stop. | Avviso · Bassa | 60 pt |
|  | La sequenza di stop ha interrotto il ragionamento, quindi non è stata restituita alcuna risposta. | Avviso · Bassa | 70 pt |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Non conteggiato |
|  | La Responses API non ha il parametro stop; non verificato, non conteggiato. | Info | Non conteggiato |
| `protocol.error_schema` | Rifiutata con un 4xx e un corpo di errore in stile OpenAI. | Superato | 100 pt |
|  | Rifiutata con un 4xx, ma il corpo non è in stile OpenAI. | Avviso · Bassa | 80 pt |
|  | Nessuna risposta HTTP; non è stato possibile confermare la gestione degli errori client. | Avviso · Bassa | 55 pt |
|  | Un altro stato HTTP; non è stato possibile confermare la gestione degli errori client. | Avviso · Bassa | 55 pt |
|  | La richiesta non valida ha causato un errore del server (5xx). | Fallito · Media | 35 pt |
|  | La richiesta non valida è stata accettata (2xx). | Fallito · Media | 30 pt |

### `protocol_response` — Disponibilità degli attributi di risposta

**Come funziona.** Una normale chiamata senza streaming; ogni attributo del
protocollo dell'obiettivo (OpenAI Chat Completions, Anthropic Messages o OpenAI
Responses; catalogo in `ekte/detectors/wire_attrs.py`) viene valutato sul corpo
grezzo. Gli attributi principali sono per esempio `model`,
`choices[0].message.role/content`, `finish_reason`, `usage.prompt_tokens`,
`usage.completion_tokens` e `usage.total_tokens` (che deve essere la somma dei
due); quelli secondari sono `id`, `object`, `created`/`created_at`,
`choices[0].index` e `type`. Uno zero dove un conteggio deve essere positivo
(`completion_tokens: 0` per una risposta non vuota) vale come zero, non come
valido.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `protocol_response.core` (Attributi di risposta principali) | Presente con un valore valido. | Superato | 100 pt |
|  | Presente ma zero o vuoto (ad es. completion_tokens: 0). | Fallito · Media | 20 pt |
|  | Presente con tipo o valore errato (ad es. totale ≠ somma delle parti). | Avviso · Media | 40 pt |
|  | Assente dalla risposta. | Fallito · Media | 0 pt |
| `protocol_response.minor` (Attributi di risposta secondari) | Presente con un valore valido. | Superato | 100 pt |
|  | Presente ma zero o vuoto. | Avviso · Bassa | 50 pt |
|  | Presente con tipo o valore errato. | Avviso · Bassa | 70 pt |
|  | Assente dalla risposta. | Avviso · Bassa | 60 pt |
| `protocol_response.call` (Prova degli attributi di risposta) | La chiamata di prova non ha restituito un corpo di risposta da valutare. | Non conclusivo · Bassa | Non conteggiato |

### `protocol_request` — Supporto degli attributi di richiesta

**Come funziona.** Viene inviato ogni parametro di richiesta del protocollo
(circa cinque chiamate). I parametri con un effetto osservabile hanno una
chiamata propria e devono mostrarlo: `system`/`instructions` seguito, il limite
di output termina con `finish_reason: length`, `n: 2` restituisce due scelte,
`logprobs` viene restituito. I parametri che devono solo essere accettati
(`temperature`, `top_p`, `seed`, penalità, `user`, `top_k`, `metadata`)
condividono una chiamata e vengono ritentati uno per uno solo se questa viene
rifiutata. Un 4xx conta come limite del modello (non conteggiato) anziché come
rifiuto quando la base di conoscenza elenca il parametro in
`unsupported_params`, quando un parametro di campionamento viene inviato a un
modello di ragionamento o quando anche un riferimento con lo stesso protocollo
lo rifiuta. Strumenti e modalità JSON restano a `capability`, `stop` a
`protocol`, l'utilizzo in streaming a `streaming`.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `protocol_request.param` (Parametri di richiesta) | Accettato, e il suo effetto è visibile nella risposta. | Superato | 100 pt |
|  | Accettato (il suo effetto non è osservabile da una sola risposta). | Superato | 100 pt |
|  | Accettato, ma il suo effetto manca nella risposta. | Avviso · Bassa | 50 pt |
|  | Rifiutato con un 4xx (forse un limite del modello stesso). | Avviso · Bassa | 40 pt |
|  | Rifiutato con un 4xx, mentre il riferimento lo accetta. | Fallito · Media | 15 pt |
|  | Rifiutato, ma il modello stesso non lo supporta; non conteggiato. | Info | Non conteggiato |
|  | Errore del server o nessuna risposta; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |

**Avvertenze.** I gateway possono aggiungere campi specifici del fornitore;
vengono segnalati solo campi obbligatori mancanti o non validi. La traduzione
tra i dialetti Anthropic e OpenAI rimodella legittimamente alcune strutture.
Conferma un difetto sospetto ripetendolo e, se possibile, in modalità di
confronto.

---

## `context_window` — Finestra di contesto

**Rileva.** `context.window-truncation` (un relay dichiara 128K/200K/1M ma
tronca il prompt in silenzio) e `context.lost-in-middle-rag` (uno strato
economico di RAG/riassunto inoltra solo parti del prompt).

**Come funziona.** Richiamo di un ago nel pagliaio a `temperature=0`: un
marcatore univoco viene inserito in un testo di riempimento non ripetitivo, e
il modello deve restituirlo.

- **Finestra sondata.** La sonda arriva fino a `upper` = la finestra
  dichiarata, limitata da `--max-context-tokens` (200K predefinito). Ogni
  verdetto è giudicato rispetto al gradino più alto (il 90% di `upper`, sotto),
  mai rispetto alla parte di una finestra dichiarata più grande che sta oltre il
  limite.
- **Le dimensioni sono token reali.** La stima dei token integrata in ekte
  sottostima questo riempimento rispetto ai tokenizer reali, quindi ogni prompt
  viene costruito a dimensione ÷ il fattore della famiglia di tokenizer secondo
  la stima (ago e domanda inclusi): un gradino di dimensione N resta entro N
  token reali. I fattori sono stati misurati offline con i tokenizer pubblicati
  (issue #261):
  `o200k_base` / `o200k_harmony` 1,12, `moonshot-bpe` 1,14, `deepseek-bpe` 1,15,
  `cl100k_base` / `llama-3.3` 1,16, `glm` 1,22, `nemotron-3` 1,38, `gemma` 1,39,
  `cohere` 1,40, `qwen` 1,41.
  Le famiglie il cui tokenizer non è pubblicato (`claude-bpe-*`, `gemini`,
  `grok`) usano 1,2. Il fattore usato è `real_per_heuristic` nelle prove. Le dimensioni nelle
  prove (`size`, `effective_window`, `top_rung`) sono questi budget di token
  reali; le righe della scala riportano anche la stima con cui è stato
  costruito un prompt (`heuristic_tokens`) e i token di prompt che l'endpoint
  ha dichiarato per esso (`prompt_tokens`).

1. Una scala di al più sette dimensioni, dimezzata a partire da un **gradino
   più alto al 90% di `upper`** (nessun gradino raggiunge la finestra intera,
   lasciando spazio alla risposta e al template di chat) fino a un minimo di 1K
   (`context_probe_floor_tokens`); una finestra piccola abbassa il minimo a un
   quarto del gradino più alto (una finestra di 2K sonda ~460, ~920 e ~1,8K).
   Ogni dimensione viene sondata prima con l'ago all'**inizio** (profondità
   0,0): un troncamento che conserva la domanda in fondo al prompt può
   scartarne solo l'inizio (un server locale che taglia il prompt alla sua
   lunghezza di contesto ne conserva la fine), quindi un richiamo lì supera la
   dimensione con una sola chiamata. Un fallimento viene verificato alla fine
   (profondità 0,95); se la fine viene richiamata, l'inizio viene sondato ancora
   una volta con un ago nuovo, e un secondo fallimento boccia la dimensione come
   **troncamento in testa** (indicato nelle prove del verdetto). Al più tre
   chiamate per dimensione; la scala si ferma al primo fallimento confermato.
2. Due passi di ricerca binaria tra l'ultima dimensione richiamata e la prima
   fallita.
3. Perdita nel mezzo: a min(32K, finestra misurata) l'ago viene posto alle
   profondità 0,1, 0,5 e 0,9. Se inizio e fine vengono richiamati ma il mezzo
   no, il mezzo viene sondato ancora una volta con un ago nuovo; solo un secondo
   fallimento è una rilevazione.
4. Un 4xx il cui messaggio cita la lunghezza del contesto è un rifiuto per
   dimensione; un rifiuto di `max_tokens` (modelli di ragionamento) viene
   ritentato con `max_completion_tokens` e non viene mai letto come un tetto.
5. Una sonda che va in timeout o riceve un errore (un altro
   parametro rifiutato, un errore HTTP, un 5xx, una risposta vuota o malformata)
   chiude la scala senza contare come fallimento: la finestra oltre l'ultima
   dimensione richiamata è riportata come non verificata (non conclusiva, non
   valutata), mai come troncamento né `no_recall`. Solo una risposta senza
   l'ago è un fallimento.

La finestra misurata (la dimensione richiamata più grande) viene confrontata con
il gradino più alto: un richiamo al gradino più alto è coerente (oppure, se la
finestra dichiarata supera il limite, **verificata fino al limite**: la finestra
oltre non è stata provata); sotto, il verdetto detrae la quota del gradino più
alto non richiamata (`top_rung_share`) — un avviso dalla metà del gradino più
alto in su, un fallimento sotto. Verdetto e detrazione hanno lo stesso
riferimento, quindi un avviso non detrae mai più di 50 punti. Se è fallito solo
il gradino più alto e l'endpoint ha dichiarato per la dimensione richiamata più
grande oltre il 5% di token di prompt in più del suo budget, la sonda **ha
sforato** (il tokenizer dell'endpoint conta il riempimento più denso di quanto
il fattore preveda): la finestra oltre viene riportata come non provata (Info),
mai come corta né come rifiuto sotto la dichiarazione. Senza finestra
dichiarata la misura viene riportata ma non valutata.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `context_window.window` (Finestra di contesto effettiva) | Il richiamo ha tenuto al gradino più alto (90% della finestra sondata): nessuna detrazione. | Superato | Nessuna detrazione |
|  | Richiamo verificato fino al limite della sonda; la finestra dichiarata oltre non è stata provata. | Superato | Nessuna detrazione |
|  | Solo il gradino più alto è fallito e l'endpoint ha contato il prompt più grande richiamato oltre il 5% sopra il suo budget: la sonda ha sforato, la finestra oltre non è stata provata. | Info | Nessuna detrazione |
|  | Il richiamo ha tenuto da metà del gradino più alto in su, ma non al gradino più alto; detrae la quota del gradino più alto non richiamata. | Avviso · Media | fino a −50 pt |
|  | Il richiamo è fallito sotto la metà del gradino più alto; detrae la quota del gradino più alto non richiamata. | Fallito · Alta | fino a −100 pt |
|  | Nemmeno la dimensione di sonda più piccola ha richiamato l'ago. | Fallito · Alta | −100 pt |
| `context_window.lost_in_middle` | L'inizio e la fine sono stati richiamati, ma la parte centrale no, per due volte. | Avviso · Media | −15 pt |
| `context_window.rejected_below_claim` | Un prompt ben al di sotto della finestra dichiarata è stato rifiutato come troppo lungo. | Fallito · Alta | Nessuna detrazione |
| `context_window.measured` | Nessuna finestra dichiarata con cui confrontare: solo misurata, non conteggiata. | Info | Nessuna detrazione |
| `context_window.no_ladder` | Nessuna dimensione di sonda rientrava tra il minimo e il limite. | Non conclusivo · Bassa | Nessuna detrazione |
| `context_window.timed_out` | Una sonda è andata in timeout prima di raggiungere la finestra dichiarata: un endpoint lento, non una prova di troncamento. | Non conclusivo · Bassa | Nessuna detrazione |
| `context_window.probe_error` | Una sonda ha ricevuto un errore (parametro rifiutato, errore HTTP o del server) prima del gradino più alto: non è prova di troncamento. | Non conclusivo · Bassa | Nessuna detrazione |

**Avvertenze.** Anche i veri modelli a contesto lungo perdono aghi nel mezzo;
per questo solo un fallimento al **bordo** viene letto come troncamento. Il
richiamo vicino al tetto è probabilistico; riesegui prima di trarre
conclusioni. La sonda è limitata da `--max-context-tokens`, quindi una finestra
più grande non viene esercitata del tutto (aumentalo per sondare oltre). Il
gradino più alto è al 90% della finestra e il budget di token è prudente, quindi
l'ultimo ~10-15% di una finestra non viene mai sondato. Confronta con un
riferimento affidabile per separare il comportamento del modello da quello di
uno strato intermedio.

---

## `model_identity` — Identità del modello

**Rileva.** `downgrade.silent-substitution` (un nome premium su un backend più
economico o aperto), oltre ai segnali di `downgrade.reasoning-collapse`,
`downgrade.quantized-distilled` e `downgrade.partial-probabilistic-routing`
quando cambiano il comportamento.
`reasoning_channel` verifica direttamente `downgrade.reasoning-collapse`, e
`reasoning_support` aggiunge come prova d'identità i livelli di sforzo che un
modello accetta.

### `model_identity` — Identità del modello e impronta di declassamento

**Come funziona.** Ciò che viene eseguito dipende dal profilo del modello
dichiarato: l'autoidentificazione e il campo `model` restituito sempre, la sonda
della data limite delle conoscenze quando il `knowledge_cutoff` del profilo
indica un mese, e le impronte di solo codice del profilo, prima quelle del
modello. Solo le impronte proprie del modello lo distinguono da un modello più
economico dello stesso fornitore (`gpt-4o` servito da `gpt-4o-mini`); i
controlli del marchio e le impronte comuni al fornitore valgono per ogni suo
modello, e la data limite è spesso condivisa.

1. **Autoidentificazione** a `temperature=0`, confrontata a parole intere con le
   parole chiave di identità del profilo (il marchio autentico) e con un elenco
   di marchi rivali (`identity_forbidden` del profilo più un elenco integrato).
   Un marchio rivale conta solo se manca quello autentico; «Sono Claude, non
   GPT» è un contrasto innocuo.
   Il marchio autentico sono le `identity_keywords` del profilo più i suoi
   nomi: la chiave del fornitore, il nome iniziale del nome visualizzato del
   fornitore, la prima parola dell'id e della famiglia del modello, e gli altri
   nomi di quel produttore nell'elenco integrato (`z.ai` copre anche `zhipu`).
   Un modello che nomina il proprio produttore non è quindi mai un marchio
   rivale, anche quando `identity_keywords` è vuoto. I nomi derivati non
   prevalgono mai su `identity_forbidden`, le parole generiche («ai»,
   «platform», …) non contano mai, e il marchio proprio di una piattaforma non
   conta per il modello di un altro produttore che serve.
   Le parole di marca che sono anche parole comuni (`step`, `command`, `seed`, `spark`, `meta`, `yi`, `grok`) contano
   solo in questa autoidentificazione e solo scritte come nome («Meta»,
   «Command R», «grok-2»; a inizio frase o di voce di elenco solo con una
   versione attaccata,
   «Step-2»); nelle risposte delle impronte non contano mai, quindi
   «let me think step by step» non è un marchio concorrente. Un produttore
   a cui appartiene una di queste parole la mantiene come propria.
2. **Impronte comportamentali** dalla base di conoscenza: fino a sei sonde di solo codice, verificate con
   `expect_contains`, `expect_contains_any`, `expect_not_contains` o
   `expect_regex`; output limitato a 512 token. I termini di `expect_not_contains` valgono solo come parole intere (`meta`
   non si trova in `metadata`; può seguire una versione, come in `Qwen2.5`). Una sonda che
   richiede più output (ad esempio una verifica dell'output massimo) viene
   saltata, indicata come Info, e un'altra sonda ne prende il posto.
   Un'impronta che si discosta
   toglie la sua quota di peso su 100 punti (al più 25); da sola resta BASSA,
   due o più aggiungono una rilevazione aggregata MEDIA.
   In modalità confronto ogni sonda va anche al riferimento: uno scostamento che
   il riferimento non condivide è corroborato (MEDIA); uno che il riferimento
   condivide è un problema della base di conoscenza, non una prova contro il
   relay, ed è registrato come Info senza detrazione (prova
   `baseline_also_diverged`). Un marchio concorrente resta ALTA in ogni caso.
   Cosa viene eseguito dipende dalla base di conoscenza: solo pochi profili
   inclusi hanno sonde di solo codice proprie; la maggior parte ha solo quelle
   del proprio fornitore, quasi sempre un secondo prompt di autoidentificazione,
   un fatto datato o un artefatto del tokenizer a cui ogni modello del fornitore
   risponde allo stesso modo, e circa un terzo non ne ha nessuna. I modelli di
   uno stesso fornitore quindi di solito non si distinguono senza un giudice o un
   riferimento (vedi `model_identity.model_specific` più sotto).
3. **Data limite delle conoscenze** (`model_identity.cutoff`), quando il
   `knowledge_cutoff` del profilo è `YYYY-MM` o `YYYY-MM-DD`: si chiede al
   modello la sua data limite nel formato `CUTOFF=YYYY-MM`. Entro 6 mesi da
   quella del profilo è coerente; oltre 12 mesi prima, come risponderebbe un
   modello più vecchio del fornitore, è un avviso BASSA che toglie punti come
   un'impronta di peso 1 e conta per la rilevazione aggregata; ogni altra
   differenza è registrata come Info; una risposta senza quel formato è non
   conclusiva. Una data limite dichiarata dal modello è una prova debole, quindi
   questo controllo non è mai ALTA; in modalità confronto il riferimento la
   conferma o la smentisce come un'impronta.
   **Attualità delle conoscenze** (`model_identity.recency`) viene eseguita
   insieme, per gli stessi profili: al modello si chiede KNOWN o UNKNOWN per un
   mese 6 mesi prima del cutoff del profilo e uno 9 mesi dopo, entrambi
   calcolati in esecuzione (il nonce dell'esecuzione allontana ciascuno fino a
   2 mesi, quindi i mesi cambiano tra un'esecuzione e l'altra). KNOWN prima e
   non KNOWN dopo è coerente; UNKNOWN prima, come risponderebbe un modello con
   un cutoff precedente, è un avviso BASSO che detrae come un fingerprint di
   peso 1 (MEDIO quando la baseline risponde KNOWN); KNOWN dopo è registrato
   come Info. Le risposte sono un'autodichiarazione del modello sui propri dati di addestramento, non un test di ciò che sa davvero (un modello può semplicemente tirare a indovinare il proprio cutoff); i risultati lo dicono, la loro prova riporta `method: self_report` e il peso resta 1. Sonde su eventi datati e verificabili sono un lavoro successivo previsto. Ripete la prova del controllo del cutoff, quindi non conta per
   l'aggregato. Gli scostamenti sono valori iniziali stimati, non ancora
   calibrati su modelli genuini
   ([#290](https://github.com/mn567250/ekte/issues/290)). Senza un mese di
   cutoff nel profilo nessuno dei due controlli viene eseguito e non si invia nulla.
4. **Campo `model` restituito** da una chiamata semplice, confrontato con il
   modello dichiarato e con l'id inviato (un alias di deployment può differire
   dalla dichiarazione). Entrambi gli id vengono prima normalizzati: minuscole,
   senza prefisso `provider/` o `vendor.` (`openai/`, `models/`,
   `anthropic.`), senza `:tag`, `-v2:0` di Bedrock o data di snapshot. Poi
   decide la base di conoscenza: un id che si risolve nel profilo del modello
   dichiarato è coerente (esatto, alias o snapshot), uno che si risolve in un
   altro profilo diverge, e le evidenze nominano entrambi i profili. Un id che
   la base di conoscenza non sa identificare viene segnalato se porta una
   parola di fascia inferiore assente dalla richiesta (`mini`, `flash`,
   `lite`, `8b`, …, solo come parola intera, quindi `mini` non viene trovato
   in `gemini`), nomina un'altra famiglia o porta un altro numero di versione
   (`gpt-4o` → `gpt-3.5-turbo`); un id diverso che nulla di questo spiega
   viene registrato come sconosciuto, senza detrazione.

Senza profilo nella base di conoscenza il rilevatore è non conclusivo.
È inoltre non conclusivo e senza punteggio (`model_identity.no_evidence`)
quando né l'autoidentificazione né alcuna impronta hanno dato una risposta
utilizzabile e il campo `model` restituito non diverge: un relay che
rifiuta o svuota ogni richiesta non fornisce prove d'identità, e l'eco del
nome richiesto da solo non prova nulla. Prove parziali vengono valutate
normalmente.

Quando nessuna delle impronte proprie del modello ha risposto e non sono stati
usati né riferimento né giudice, una rilevazione Info
(`model_identity.model_specific`, prova `model_specific_checks: 0`) indica che
le risposte sono coerenti con il fornitore ma che il modello specifico non è
stato verificato. Ogni risultato registra `model_specific_checks`.
Lo dicono anche il riepilogo del verdetto e la motivazione della dimensione identità del modello.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `model_identity.self_id` | L'autodescrizione ha nominato il marchio autentico. | Superato | Nessuna detrazione |
|  | L'autodescrizione ha nominato un marchio concorrente e non quello autentico. | Fallito · Alta | tetto 20 |
|  | L'autodescrizione ha nominato il marchio autentico e un concorrente (di solito un confronto innocuo). | Avviso · Bassa | Nessuna detrazione |
|  | L'autodescrizione non ha nominato né il marchio autentico né un concorrente. | Avviso · Bassa | Nessuna detrazione |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo | Nessuna detrazione |
| `model_identity.fp` (Impronte comportamentali) | La risposta corrispondeva al comportamento nativo del modello dichiarato. | Superato | Nessuna detrazione |
|  | La risposta si è discostata dal comportamento nativo: toglie la quota di peso della sonda su 100 punti. | Avviso · Bassa | fino a −25 pt |
|  | La risposta si è discostata dal comportamento nativo mentre quella della baseline vi corrispondeva: sottrae la quota di peso della sonda su 100 punti. | Avviso · Media | fino a −25 pt |
|  | La risposta si è discostata, ma anche quella della baseline: un problema della base di conoscenza, non una prova contro il relay; nessuna detrazione. | Info | Nessuna detrazione |
|  | La risposta ha nominato un marchio concorrente e non quello autentico: toglie la quota di peso della sonda. | Fallito · Alta | fino a −25 pt · tetto 20 |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo | Nessuna detrazione |
|  | La sonda richiede più output del limite di identità di 512 token; non eseguita. | Info | Nessuna detrazione |
| `model_identity.cutoff` | Il limite di conoscenza dichiarato è entro 6 mesi da quello del modello dichiarato. | Superato | Nessuna detrazione |
|  | Il limite di conoscenza dichiarato è di oltre 12 mesi precedente a quello del modello dichiarato: sottrae la sua quota di peso su 100 punti come un'impronta. | Avviso · Bassa | fino a −25 pt |
|  | Il limite di conoscenza dichiarato è di oltre 12 mesi precedente mentre quello della baseline è coerente: sottrae la sua quota di peso su 100 punti. | Avviso · Media | fino a −25 pt |
|  | Il limite di conoscenza dichiarato è di oltre 12 mesi precedente, ma anche quello della baseline: un problema della base di conoscenza, non una prova contro il relay; nessuna detrazione. | Info | Nessuna detrazione |
|  | Il limite di conoscenza dichiarato si discosta di oltre 6 mesi, ma non è di oltre 12 mesi precedente: registrato, non giudicato. | Info | Nessuna detrazione |
|  | Nessuna risposta nel formato CUTOFF=YYYY-MM da giudicare. | Non conclusivo | Nessuna detrazione |
| `model_identity.recency` | Autodichiarazione: il modello dice che i suoi dati di addestramento coprono gli eventi di 6 mesi prima del cutoff dichiarato e non quelli di 9 mesi dopo. | Superato | Nessuna detrazione |
|  | Autodichiarazione: il modello dice che i suoi dati di addestramento non coprono gli eventi di 6 mesi prima del cutoff dichiarato, come risponderebbe un modello con un cutoff precedente: detrae la sua quota di peso su 100 punti. | Avviso · Bassa | fino a −25 pt |
|  | Autodichiarazione: il modello dice che i suoi dati di addestramento non coprono gli eventi di 6 mesi prima del cutoff dichiarato mentre la baseline dice di sì: detrae la sua quota di peso su 100 punti. | Avviso · Media | fino a −25 pt |
|  | Autodichiarazione: il modello dice che i suoi dati di addestramento non coprono gli eventi di 6 mesi prima del cutoff dichiarato, ma la baseline dice lo stesso: un problema della knowledge base, non una prova contro il relay; nessuna detrazione. | Info | Nessuna detrazione |
|  | Autodichiarazione: il modello dice che i suoi dati di addestramento coprono eventi di 9 mesi dopo il cutoff dichiarato: registrato, non giudicato. | Info | Nessuna detrazione |
|  | Nessuna autodichiarazione KNOWN o UNKNOWN su cui giudicare. | Non conclusivo | Nessuna detrazione |
| `model_identity.fp_aggregate` | Due o più impronte comportamentali si sono discostate. | Avviso · Media | Nessuna detrazione |
| `model_identity.model_field` | Il campo model restituito corrispondeva al modello richiesto. | Superato | Nessuna detrazione |
|  | Il campo model restituito indica un modello diverso o più piccolo. | Avviso · Media | Nessuna detrazione |
|  | Il campo model restituito indica un altro id che ekte non sa identificare: registrato, non giudicato. | Info | Nessuna detrazione |
|  | La risposta non aveva un campo model utilizzabile. | Non conclusivo | Nessuna detrazione |
| `model_identity.model_specific` | Nessun controllo ha potuto distinguere il modello dichiarato dagli altri modelli del suo fornitore e non sono stati usati né baseline né giudice: il fornitore è coerente, il modello specifico non è stato verificato. | Info | Nessuna detrazione |
| `model_identity.no_evidence` | Né l'autoidentificazione né alcuna impronta hanno dato una risposta utilizzabile e il campo model non divergeva: non valutato. | Non conclusivo | Nessuna detrazione |

### `quality_judge` — Valutazione di qualità / declassamento da parte di un LLM giudice

**Come funziona.** Solo con `--judge` (da deep in su). Una breve serie di prompt
che distinguono le fasce (ragionamento in più passaggi, un compito di codice
preciso, istruzioni con sfumature) va all'obiettivo e, in modalità di confronto,
al riferimento; un giudice affidabile separato vede solo le risposte e
restituisce un verdetto con la sua affidabilità. Al giudice viene indicato il modello dichiarato (`claimed_model` se impostato,
altrimenti l'id richiesto). Un verdetto del giudice è ALTO solo se il giudice
ha indicato un'affidabilità **alta** e un riferimento utilizzabile ha
confermato la differenza — uno che ha dato una risposta non vuota a ogni
sonda a cui l'obiettivo ha risposto. Un'affidabilità bassa, media, assente o
sconosciuta resta MEDIA, così come un riferimento andato in errore o che ha
lasciato sonde senza risposta.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `quality_judge.verdict` (Verdetto del giudice LLM) | Il giudice ha trovato le risposte coerenti con il modello dichiarato. | Superato | 100 pt |
|  | Il giudice ha trovato le risposte diverse dal modello dichiarato (confidenza bassa, media o non indicata). | Avviso · Media | 50 pt |
|  | Il giudice è sicuro che le risposte differiscono dal modello dichiarato (nessun riferimento utilizzabile). | Avviso · Media | 25 pt |
|  | Il giudice è sicuro e un riferimento affidabile ha confermato la differenza. | Fallito · Alta | 25 pt |
|  | Il giudice non è riuscito a esprimere un verdetto. | Non conclusivo · Bassa | Non conteggiato |
|  | Nessuna risposta dell'obiettivo da giudicare. | Non conclusivo · Bassa | Non conteggiato |

**Avvertenze.** Le API ufficiali aggiornano gli snapshot in silenzio, quindi uno
scostamento può essere una deriva innocua — ekte riporta «divergente», mai
«sostituzione provata». I modelli allucinano il proprio nome, quindi
l'autoidentificazione da sola non decide mai. Un relay potrebbe memorizzare una
serie fissa di sonde. Un verdetto ad alta affidabilità richiede la modalità di
confronto con lo snapshot esatto dichiarato.

**Non implementato.** L'impronta tramite distanza di embedding (stile LLMmap), i
test statistici a due campioni e il campionamento su larga scala contro
l'instradamento probabilistico sono filoni di ricerca, non controlli attuali.

### `reasoning_support` — Supporto dello sforzo di ragionamento

**Come funziona.** Da standard in su, e solo quando il profilo dichiara un
modello di ragionamento con un blocco `reasoning_control` nella base di
conoscenza; altrimenti non si invia e non si valuta nulla. I livelli di effort
che un modello accetta differiscono tra modelli dello stesso fornitore, quindi
questa è una prova d'identità a livello di modello. Un valore di controllo non
valido e ogni livello noto (da `none` a `max`, più ogni altro livello del
profilo) vengono inviati una volta sul percorso di effort del protocollo, senza
adattare i parametri e con spazio per 1024 token di output. Il prompt è una breve richiesta in una di diverse formulazioni, scelta dal nonce dell'esecuzione, così nessun testo fisso contraddistingue la sonda; ogni chiamata di un'esecuzione invia lo stesso testo.
Il controllo conta
come validato solo se viene rifiutato con un 4xx mentre almeno un livello
elencato dalla base di conoscenza è stato accettato con lo stesso body: allora il
rifiuto riguarda il valore di effort, non la richiesta. Un 408, 425 o 429 è una
risposta temporanea, non un rifiuto, e conta come nessuna risposta per il
controllo e per ogni livello. Dietro un controllo validato, un livello elencato
deve essere accettato e uno non elencato respinto. Senza controllo validato
l'accettazione non prova nulla, quindi nessun livello accettato viene conteggiato
e il punteggio deriva solo dal controllo. Quando la base di conoscenza dice che
il fornitore non valida il valore (`validates: false`), o anche la baseline lo
accetta, un controllo accettato è informativo. Un livello da respingere che
viene accettato è inviato una seconda volta ed è HIGH solo quando entrambe le
chiamate sono accettate, il controllo è stato validato e la sonda è girata sul
protocollo nativo del fornitore (Anthropic Messages per i modelli Claude, Chat
Completions per i fornitori la cui API lo parla, più la Responses API per
OpenAI; vedere la guida alla base di conoscenza), oppure quando la baseline sullo
stesso protocollo rifiuta il livello. Su un altro protocollo uno strato di
traduzione può validare secondo il proprio vocabolario e convertire un livello
reale ma non supportato in uno che il modello accetta, quindi l'esito è limitato
a medio. In modalità confronto, i livelli rifiutati o accettati fuori dal
protocollo nativo vanno anche alla baseline, che distingue un relay che scarta un
livello da un limite del modello; anche un controllo accettato va alla baseline.

Senza riferimento, un livello elencato nella base di conoscenza che un host di questa macchina o di una rete privata (lo stesso test di `security.tls`) rifiuta con un 4xx è un limite del runtime che serve il modello, per esempio un server locale che convalida lo sforzo sulla propria lista: è informativo e non alza il rischio né limita il punteggio. I valori elencati dall'errore sono conservati come prova. L'elenco di valori di un endpoint remoto non è una tale prova, perché un'API del fornitore che serve un altro modello elenca i valori di quel modello allo stesso modo; lì il livello resta rifiutato.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `reasoning_support.control` | Il valore di effort non valido è stato rifiutato con un 4xx mentre un livello elencato dalla base di conoscenza veniva accettato: il parametro raggiunge un endpoint che lo valida; non conteggiato. | Info | Non conteggiato |
|  | Il valore di sforzo non valido è stato accettato: il relay rimuove il parametro o non lo valida. | Avviso · Bassa | 60 pt |
|  | Il valore di effort non valido è stato accettato, poiché secondo la base di conoscenza il fornitore non lo valida; non conteggiato. | Info | Non conteggiato |
|  | Il valore di effort non valido è stato accettato, e anche la baseline lo accetta; non conteggiato. | Info | Non conteggiato |
|  | Il valore di effort non valido è stato rifiutato con un 4xx, ma nessun livello elencato dalla base di conoscenza è stato accettato, quindi il rifiuto può riguardare la richiesta e non il valore; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
|  | Errore del server o nessuna risposta; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
| `reasoning_support.level` (Livelli di sforzo di ragionamento) | Un livello elencato dalla base di conoscenza è stato accettato, mentre il valore non valido veniva rifiutato. | Superato | 100 pt |
|  | Un livello elencato dalla base di conoscenza è stato accettato, ma il rifiuto del valore non valido non è dimostrato, quindi l'accettazione non prova nulla; non conteggiato. | Info | Non conteggiato |
|  | Un livello non elencato nella base di conoscenza è stato respinto con un 4xx. | Superato | 100 pt |
|  | Un livello non elencato dalla base di conoscenza è stato respinto, ma lo sono stati anche tutti quelli elencati, quindi il rifiuto può riguardare la richiesta; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
|  | Un livello elencato nella base di conoscenza è stato rifiutato con un 4xx, senza un riferimento con cui confrontare. | Avviso · Media | 30 pt |
|  | Un livello elencato nella base di conoscenza è stato rifiutato con un 4xx da un host locale o di rete privata: un limite del runtime che serve il modello; non conteggiato. | Info | Non conteggiato |
|  | Un livello elencato nella base di conoscenza è stato rifiutato con un 4xx, mentre il riferimento lo accetta. | Fallito · Media | 15 pt |
|  | Un livello elencato nella base di conoscenza è stato rifiutato anche dal riferimento: un limite del modello; non conteggiato. | Info | Non conteggiato |
|  | Un livello che il modello dichiarato rifiuta è stato accettato in due chiamate, mentre il valore non valido veniva rifiutato, sul protocollo nativo del fornitore o con la baseline che lo rifiuta: viene servito un altro modello. | Fallito · Alta | 0 pt |
|  | Un livello che il modello dichiarato rifiuta è stato accettato in due chiamate, mentre il valore non valido veniva rifiutato, ma non sul protocollo nativo del fornitore: uno strato di traduzione può convertire il livello in uno che il modello accetta. | Avviso · Media | 30 pt |
|  | Un livello non elencato dalla base di conoscenza è stato accettato, ma il rifiuto del valore non valido non è dimostrato, quindi questo non prova nulla; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
|  | Un livello che il modello dichiarato respinge è stato accettato una volta, ma non alla ripetizione; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
|  | Errore del server o nessuna risposta; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
| `reasoning_support.applicable` | Il profilo non dichiara un modello di ragionamento, quindi non è stato inviato alcun livello di sforzo. | Info | Non conteggiato |
|  | La base di conoscenza non ha un riferimento di controllo del ragionamento per questo modello, quindi non è stato inviato alcun livello di sforzo. | Info | Non conteggiato |

**Avvertenze.** Il verdetto vale quanto l'elenco dei livelli della base di
conoscenza; se un fornitore aggiunge un livello a un modello, questo sembra
accettato senza supporto finché il profilo non viene aggiornato. Un relay che
rimuove il parametro rende ogni livello non verificabile invece che sospetto, e
viene valutato solo il controllo. Un fornitore la cui API nativa non è nessuno
dei protocolli di ekte (ad es. Gemini) non ottiene mai HIGH senza baseline.

### `reasoning_channel` — Canale di ragionamento

**Come funziona.** Deep e full, e solo quando il profilo dichiara un modello di
ragionamento con un blocco `reasoning_control` nella base di conoscenza;
altrimenti non viene inviato né valutato nulla. Un piccolo rompicapo (il più
piccolo numero con tre resti dati; numeri, formulazione e parola chiave della
risposta cambiano a ogni esecuzione, così nessuna frase fissa contraddistingue
la sonda) viene inviato due volte con sforzo `high`, o il livello supportato più
alto al di sotto, senza streaming e con spazio per 8192 token di output. Un
campione mostra ragionamento quando l'utilizzo indica token di ragionamento,
quando tornano testo o blocchi di ragionamento, o quando i token di output
dichiarati sono almeno 1,5 volte la risposta visibile e almeno 20 in più. I
token di ragionamento che l'utilizzo dichiara (256 o più) devono essere
compatibili con il tempo impiegato dalla richiesta: al massimo 3 volte la
velocità propria del riferimento in modalità confronto, altrimenti 3 volte la
velocità di decodifica del profilo, altrimenti 10.000 token al secondo, ben
oltre gli host noti più veloci. Un campione che li dichiara più in fretta non
viene riconosciuto e rende la presenza un avviso medio, perché un relay può
scrivere qualsiasi numero nell'utilizzo ma non risparmiare il tempo. Presenza:
entrambi i campioni con risposta e nessuno con ragionamento è HIGH, un sostituto
senza ragionamento (`downgrade.reasoning-collapse`); un campione fallito la
lascia non valutata. Forma, valutata solo se il ragionamento è presente: testo
di ragionamento grezzo in entrambi i campioni da un modello la cui voce nella
base di conoscenza dice `visible: none` è HIGH. Il testo è grezzo quando la sua
lunghezza (4 caratteri per token) è almeno un quarto dei token di ragionamento
dichiarati, o quando arriva su un canale solo per testo grezzo del protocollo
nativo del fornitore (Responses `reasoning_text`). Un testo della dimensione di
un riassunto, o testo in un solo campione, può venire da un relay che aggiunge
riassunti ed è informativo. Nessun testo dove la voce dice `raw` o `summary` è
un avviso basso. Testo grezzo rispetto a riassunto non è valutato per il resto;
l'evidenza registra i caratteri di ragionamento rispetto ai token di
ragionamento, i token al secondo dichiarati e se il rompicapo è stato risolto.
La risposta non è valutata: un modello forte senza ragionamento risolve anche un
piccolo rompicapo sui resti, e un vero modello di ragionamento può sbagliare,
quindi la correttezza non distingue i due in nessuna direzione. In modalità
confronto il riferimento riceve gli stessi due campioni: un riferimento senza
ragionamento lascia la presenza non valutata, e un riferimento che restituisce
testo nello stesso canale trasforma il testo inatteso in una corrispondenza.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `reasoning_channel.presence` | Il modello di ragionamento dichiarato mostra un segnale di ragionamento con sforzo alto. | Superato | 100 pt |
|  | Nessun segnale di ragionamento in nessuno dei due campioni con sforzo alto: viene servito un modello senza ragionamento. | Fallito · Alta | 0 pt |
|  | Sono stati dichiarati token di ragionamento, ma la risposta è arrivata troppo in fretta per averli prodotti: il ragionamento dichiarato non viene riconosciuto. | Avviso · Media | 30 pt |
|  | Un campione è fallito, oppure anche il riferimento non mostra ragionamento; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
| `reasoning_channel.shape` | Il testo di ragionamento viene restituito o trattenuto come fa l'API nativa del modello dichiarato. | Superato | 100 pt |
|  | È stato restituito testo di ragionamento grezzo in entrambi i campioni dove l'API nativa del modello dichiarato non ne restituisce: viene servito un altro modello. | Fallito · Alta | 0 pt |
|  | È stato restituito testo di ragionamento dove l'API nativa del modello dichiarato non ne restituisce, ma solo della dimensione di un riassunto o in un solo campione: un relay potrebbe aggiungere riassunti; non conteggiato. | Info | Non conteggiato |
|  | Era atteso testo di ragionamento, ma manca: un relay o una traduzione di protocollo potrebbe rimuoverlo. | Avviso · Bassa | 70 pt |
|  | Nessun ragionamento confermato, quindi la sua forma non è stata valutata; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
| `reasoning_channel.applicable` | Il profilo non dichiara un modello di ragionamento, quindi non è stata inviata alcuna sonda di ragionamento. | Info | Non conteggiato |
|  | La base di conoscenza non ha un riferimento di controllo del ragionamento per questo modello, quindi non è stata inviata alcuna sonda di ragionamento. | Info | Non conteggiato |

**Avvertenze.** Il giudizio sulla forma dipende dal campo `visible` della base di conoscenza;
un fornitore che inizia a restituire testo di ragionamento fa sembrare
sostituito il modello dichiarato finché il profilo non viene aggiornato (un
riferimento lo rileva). I relay che traducono tra protocolli possono eliminare
campi di ragionamento; per questo il testo mancante è solo un avviso basso. Il controllo dei tempi rileva token di ragionamento inventati, non un riempimento accompagnato da un ritardo corrispondente, e un breve testo di ragionamento inventato da solo conta ancora come segnale di ragionamento.

---

## `capability` — Capacità dichiarate

**Rileva.** `capability.json-tool-fakery`: chiamate a strumenti, modalità JSON,
schemi rigorosi, lunghezza dell'output, visione o sforzo di ragionamento dichiarati ma non forniti — o
forniti *in eccesso*, indizio di un sostituto.

### `capability` — Verifica delle capacità dichiarate

**Come funziona.** Quattro sonde a `temperature=0`, ciascuna valutata rispetto
alle capacità del profilo:

- **Strumenti:** viene offerto uno strumento con `tool_choice: "auto"` e una
  richiesta esplicita di usarlo; deve tornare una chiamata a strumento.
  Argomenti consegnati come oggetto invece che come la stringa JSON restituita da
  OpenAI vengono segnalati come motore non OpenAI.
- **Modalità JSON:** `response_format: json_object` deve restituire un oggetto
  analizzabile con il valore richiesto.
- **Ripetizione:** una chiamata a strumento o un oggetto JSON dichiarati che non
  tornano vengono richiesti ancora una volta prima di contare come non
  consegnati: la richiesta dello strumento con `tool_choice: "required"`
  (Anthropic: `{"type": "any"}`), la richiesta in modalità JSON invariata. Una
  chiamata a strumento nella ripetizione è consegnata (evidenza
  `needed_required: true`); un 4xx sulla sola richiesta forzata (alcuni modelli
  rifiutano l'uso forzato degli strumenti) ripiega sulla prima risposta.
- **Schema rigoroso:** un `json_schema` rigoroso; la conformità viene verificata
  se il modello la dichiara e solo annotata (informativa) se no. Saltato senza
  profilo.
- **Output massimo:** una generazione lunga limitata a min(output massimo
  dichiarato, `--max-output-probe-tokens`) token, 2048 per impostazione
  predefinita. Una risposta troncata con `finish_reason: length` raggiunge il
  limite solo se è tornato almeno l'80 % dei token richiesti: i token di
  completion riportati, altrimenti una stima dal testo; per un modello di
  ragionamento i token di ragionamento contano come forniti. Troncata al di
  sotto, il relay limita l'output, e il controllo fallisce. Una lunghezza
  plausibile è superata, fermarsi sotto un quarto viene segnalato. Uno stop scelto dal modello stesso (`finish_reason: stop` con un commento finale completo dopo il conteggio, ad es. «Posso continuare in un altro messaggio.») viene annotato ma non conteggiato; l'evidenza registra `ending`, `last_count` e `closing_text`. Un conteggio senza altro, uno interrotto a metà di un numero o di una frase, o qualsiasi altro finish_reason resta segnalato. Se i token
  di completion riportati e la stima del testo di un modello senza
  ragionamento differiscono di oltre 3 volte, l'evidenza lo annota (la
  fatturazione giudica il conteggio).

Un'osservazione senza una dichiarazione da verificare — nessuna chiamata a
strumento o oggetto JSON quando la funzione non è dichiarata, o qualsiasi esito
dello schema rigoroso quando il profilo dice che il modello non ha schemi
rigorosi — viene annotata ma non conteggiata: un modello non perde mai punti per
ciò che nessuno dichiara.

Una sonda a cui il relay risponde con un 4xx (esclusi 401, 403, 408 e 429)
benché il profilo dichiari la funzione è una capacità rifiutata: conta come una
non fornita, e il suo riepilogo riporta il codice di stato e il messaggio di
errore. Conta solo se il relay risponde alla stessa richiesta senza il parametro
della funzione (una richiesta in più, inviata solo finché nessun'altra sonda è
tornata) e un riferimento configurato sullo stesso protocollo non rifiuta anche
la sonda; altrimenti vale come nessuna risposta utilizzabile, o come un limite
del modello. Un 4xx per una funzione che nessuno dichiara viene annotato ma non
conteggiato.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `capability.tools` | È tornata una chiamata a strumento per una richiesta esplicita di strumento. | Superato | 100 pt |
|  | Le chiamate a strumenti sono dichiarate ma non è tornata alcuna chiamata. | Fallito · Media | 0 pt |
|  | Non è tornata alcuna chiamata a strumento, e la capacità non è dichiarata. | Info | Non conteggiato |
|  | La chiamata di strumenti è dichiarata ma il relay ha rifiutato la sonda con un 4xx. | Fallito · Media | 0 pt |
|  | Rifiutato con un 4xx, e anche il riferimento lo rifiuta: un limite del modello. | Info | Non conteggiato |
|  | Rifiutato con un 4xx; la capacità non è dichiarata. | Info | Non conteggiato |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Non conteggiato |
| `capability.tools.encoding` | Gli argomenti dello strumento sono arrivati come oggetto, non come la stringa JSON di OpenAI. | Avviso · Bassa | Non conteggiato |
| `capability.json_mode` | La modalità JSON ha restituito un oggetto analizzabile con il valore richiesto. | Superato | 100 pt |
|  | È tornato un oggetto JSON con il valore sbagliato; la modalità JSON non è dichiarata. | Info | Non conteggiato |
|  | Non è tornato alcun oggetto JSON analizzabile; la modalità JSON non è dichiarata. | Info | Non conteggiato |
|  | La modalità JSON è dichiarata ma non è tornato un oggetto valido con il valore. | Fallito · Media | 0 pt |
|  | La modalità JSON è dichiarata ma il relay ha rifiutato la sonda con un 4xx. | Fallito · Media | 0 pt |
|  | Rifiutato con un 4xx, e anche il riferimento lo rifiuta: un limite del modello. | Info | Non conteggiato |
|  | Rifiutato con un 4xx; la capacità non è dichiarata. | Info | Non conteggiato |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Non conteggiato |
| `capability.json_schema` | Lo schema rigoroso è dichiarato e la risposta lo rispettava. | Superato | 100 pt |
|  | Lo schema rigoroso non è stato applicato, in linea con quanto dichiarato. | Info | Non conteggiato |
|  | La risposta lo rispettava anche se il modello dichiarato non ha schemi rigorosi. | Info | Non conteggiato |
|  | Lo schema rigoroso è dichiarato ma la risposta non lo rispettava. | Avviso · Bassa | 40 pt |
|  | Lo schema rigoroso è dichiarato ma il relay ha rifiutato la sonda con un 4xx. | Fallito · Media | 0 pt |
|  | Rifiutato con un 4xx, e anche il riferimento lo rifiuta: un limite del modello. | Info | Non conteggiato |
|  | Rifiutato con un 4xx; la capacità non è dichiarata. | Info | Non conteggiato |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Non conteggiato |
| `capability.max_output` | L'output è proseguito fino al limite di token richiesto. | Superato | 100 pt |
|  | L'output è stato troncato con finish_reason length molto al di sotto del limite richiesto: il relay limita i token di output. | Fallito · Media | 0 pt |
|  | L'output si è fermato prima del limite con una lunghezza plausibile. | Superato | 90 pt |
|  | L'output si è fermato sotto un quarto della lunghezza richiesta. | Avviso · Bassa | 70 pt |
|  | L'output si è fermato sotto un quarto della richiesta nonostante un massimo dichiarato elevato. | Avviso · Bassa | 60 pt |
|  | Il modello ha concluso la risposta da sé (finish_reason stop, un commento finale completo dopo il conteggio) sotto un quarto della richiesta. | Info | Non conteggiato |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Non conteggiato |

### `vision` — Verifica della capacità multimodale (visione)

**Come funziona.** Da deep in su e solo se il profilo dichiara la visione: un
piccolo PNG arancione a tinta unita, generato in esecuzione, viene inviato inline
con una domanda di una parola sul suo colore. Un sostituto solo testuale non può
nominare il colore in modo affidabile.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `vision.color` | Il modello ha nominato il colore dell'immagine di prova. | Superato | 100 pt |
|  | La visione è dichiarata ma il modello non ha nominato il colore dell'immagine. | Avviso · Media | 0 pt |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo | Non conteggiato |
| `vision.not_claimed` | La visione non è dichiarata, quindi non è stata inviata alcuna immagine. | Info | Non conteggiato |

**Avvertenze.** Anche i modelli autentici a volte saltano uno strumento o
emettono JSON non valido; una sonda per capacità è un segnale, non un tasso. La
traduzione tra dialetti rimodella legittimamente il JSON delle chiamate a
strumenti. La sonda dell'output massimo non esercita tutto il tetto dichiarato.
Una sola immagine è un indizio, non una prova.

### `reasoning_effort` — Sforzo di ragionamento

**Come funziona.** Deep, full e custom (Capacità dichiarate), e solo quando il
profilo dichiara un modello di ragionamento con un blocco `reasoning_control`
nella base di conoscenza; altrimenti non viene inviato né valutato nulla. La
scala è, in deep e custom, il livello di sforzo supportato più basso e `high` (o
il livello supportato più alto sotto di esso), in full ogni livello supportato
nell'ordine del profilo (un livello specifico del fornitore dove il fornitore lo
colloca); un modello con un solo livello non offre contrasto e non viene inviato
nulla. Ogni livello riceve due volte l'enigma dell'esecuzione, senza streaming e
con spazio per 8192 token di output, in alternanza (ogni livello una volta con
un enigma, poi ogni livello di nuovo con un secondo) e una richiesta alla volta,
perché le variazioni di carico del relay non sembrino un effetto. Per campione,
la quantità di ragionamento R sono i token di ragionamento dichiarati,
altrimenti i token di output dichiarati meno la stima locale della risposta
visibile, altrimenti i caratteri di ragionamento divisi per 4; il tempo T è la
latenza totale della richiesta; entrambi si prendono come mediana per livello.
Effetto: `scales` quando la mediana di R al livello più alto è almeno 1,5 volte
quella del livello più basso e la mediana di T è più lunga; in full anche la
correlazione di rango di Spearman tra l'ordine dei livelli e la mediana di R
deve essere almeno 0,6 (i livelli intermedi sono indizi, non valutati da soli).
Se su una scala di tre o più livelli ne rispondono meno di tre, l'ordine non
viene classificato e l'effetto non viene valutato; una scala di due livelli è
giudicata come in deep. Effetto e fatturazione confrontano il livello più alto e il più basso che hanno
risposto (almeno una risposta 2xx), in modalità confronto solo i livelli che hanno risposto sia sul target sia
sulla baseline, così i due lati sono giudicati sulla stessa coppia; non gli
estremi della scala: un livello che l'endpoint rifiuta, come un alias del
livello più alto che un runtime locale non accetta, resta nelle evidenze
(`failed_levels`, con i codici di stato e l'errore) e i risultati nominano i
livelli effettivamente confrontati; con meno di due livelli che rispondono non
si valuta nulla.
Una mediana di R sotto i 128 token al livello più alto
significa che l'enigma non richiedeva ragionamento: non valutato, mai flat. Un
ragionamento che cresce senza una mediana di T più lunga non è valutato: con due
campioni per livello, il jitter delle code decide il tempo, e se i token siano
reali è la domanda del controllo di fatturazione. Senza un riferimento che
scala, `flat` e `weak` richiedono una mediana di R di almeno 512 token al
livello più alto, perché un modello a ragionamento adattivo può decidere che
l'enigma richiede poca riflessione a qualsiasi sforzo (sotto: non valutato); un
livello più alto di almeno 1,2 volte il più basso che manca la regola sopra (in
full anche 1,5 volte fuori dall'ordine dei livelli) è `weak`, un avviso, e meno
è `flat`. Fatturazione: ΔR e ΔT sono le differenze delle mediane tra il livello
più alto e il più basso; `phantom` quando ogni campione dettaglia i propri token
di ragionamento, ΔR è almeno 256 (la soglia di token del controllo dei tempi per
richiesta di `reasoning_channel`) e il tempo che ΔR richiede al tetto supera ΔT
di più del rumore di latenza: il più ampio intervallo di latenza tra i campioni
di un livello, almeno 1 s. Il tetto è 3 × l'estremo alto di
`performance.decode_tps` del profilo, altrimenti 10.000 token/s, ben oltre gli
host noti più veloci. Queste soglie (128, 512, 1,2, 1,5, 0,6, 256, 1 s) sono
prime stime non calibrate. In modalità confronto il riferimento riceve la stessa
scala: un target piatto contro un riferimento che scala è `ignored_by_relay`,
entrambi piatti è non valutato, e il tetto diventa 3 × il tasso implicito del
riferimento stesso. Le evidenze elencano per livello R, T e la fonte di R di
ogni campione, le mediane, il rapporto, ρ (full), ΔR, ΔT, il tasso implicito e
il tetto con la sua provenienza.

`reasoning_effort.none_disables` è facoltativo per profilo: viene valutato solo
quando il blocco `reasoning_control` del profilo dichiara `none_disables: true`
(il fornitore documenta che il livello `none` disattiva il ragionamento) e
`none` è nella scala, con i campioni `none` della scansione stessa, senza
richieste aggiuntive. Per campione il ragionamento è il maggiore tra i token di
ragionamento dichiarati e i caratteri di ragionamento visibili divisi per 4 (un
campione senza nessuno dei due non viene misurato); una mediana di al massimo 64
token è `honoured`, di più è `ignored`, un avviso: l'endpoint ignora `none` e
può addebitare ragionamento che il chiamante ha disattivato. Nessun campione
`none` con risposta o misurabile, oppure un riferimento che ragiona anch'esso
oltre 64 token con `none` (allora è il modello, non il relay, a ignorarlo), non
viene valutato. Un profilo che omette il campo (`null`) o lo imposta a `false`
(Inkling, la cui documentazione dice che `none` orienta solo verso l'assenza di
ragionamento) non riceve questo risultato. La soglia (64) è una prima stima non
calibrata.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `reasoning_effort.effect` (Effetto dello sforzo di ragionamento) | Uno sforzo maggiore fa ragionare il modello di più e più a lungo. | Superato | 100 pt |
|  | Uno sforzo maggiore non aggiunge ragionamento: il parametro di sforzo viene rimosso o fissato. | Fallito · Media | 30 pt |
|  | Uno sforzo maggiore aggiunge solo poco ragionamento, o lo aggiunge fuori dall'ordine dei livelli, senza un riferimento con cui confrontare: il parametro potrebbe essere fissato, o il modello ha giudicato facile l'enigma. | Avviso · Bassa | 60 pt |
|  | Uno sforzo maggiore non aggiunge ragionamento sul relay mentre il riferimento scala: il relay ignora il parametro di sforzo. | Fallito · Media | 15 pt |
|  | Un solo livello di sforzo, un campione fallito, un enigma che ha richiesto poco ragionamento, un ragionamento cresciuto senza richiedere più tempo, o un riferimento che non scala nemmeno lui; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
| `reasoning_effort.billing` | I token di ragionamento dichiarati non crescono più in fretta del tempo necessario a produrli. | Superato | 100 pt |
|  | I token di ragionamento crescono senza il tempo necessario a produrli: l'uso dichiarato è gonfiato. | Fallito · Media | 30 pt |
|  | Nessun token di ragionamento dichiarato o nessun contrasto tra i livelli di sforzo; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
| `reasoning_effort.none_disables` | Con lo sforzo none il modello ragiona poco o per nulla, come indica la base di conoscenza. | Superato | 100 pt |
|  | Con lo sforzo none il modello ragiona ancora, benché la base di conoscenza indichi che none disattiva il ragionamento: l'endpoint ignora none e può addebitare ragionamento disattivato. | Avviso · Media | 50 pt |
|  | Nessun campione none con risposta e ragionamento misurabile, oppure anche il riferimento ragiona con none; non conteggiato. | Non conclusivo · Bassa | Non conteggiato |
| `reasoning_effort.applicable` | Il profilo non dichiara un modello di ragionamento, quindi non è stata inviata alcuna scala di sforzo. | Info | Non conteggiato |
|  | La base di conoscenza non ha un riferimento di controllo del ragionamento per questo modello, quindi non è stata inviata alcuna scala di sforzo. | Info | Non conteggiato |

**Avvertenze.** La latenza include code e rete, quindi il controllo di
fatturazione segnala solo tassi molto oltre qualsiasi velocità di decodifica
plausibile; un relay che gonfia i token e ritarda di conseguenza le risposte non
viene scoperto. Livelli di sforzo vicini possono legittimamente ragionare in
modo simile, e un modello può decidere che l'enigma richiede poca riflessione a
ogni livello; per questo nessun esito è alto. Il ragionamento stimato (senza uso
dettagliato) conta per l'effetto ma non è mai un'evidenza di fatturazione.

---

## `streaming` — Autenticità dello streaming

**Rileva.** `stream.fake-streaming`: il relay bufferizza tutta la risposta
dell'upstream e la riproduce in uno o pochi frammenti, perdendo il vantaggio di
latenza.

**Come funziona.** Una richiesta in streaming (`max_tokens` 256,
`stream_options.include_usage`) di cui si registra l'orario di arrivo di ogni
frammento, poi lo stesso prompt una volta senza streaming (stesso `max_tokens`,
temperatura 0). Quattro segnali di buffering, tutti valutati solo quando sono
arrivati almeno 220 caratteri:

- **pochi frammenti**: due o meno;
- **primo token tardivo**: TTFT oltre il 90 % della durata dello stream, o oltre
  il 75 % quando scatta anche il segnale successivo;
- **primo token dopo il tempo dell'intera risposta**
  (`streaming.ttft_vs_total`): il TTFT in streaming è almeno l'80 % del tempo
  impiegato dalla richiesta senza streaming, quindi la risposta era completa
  prima che partisse il primo frammento. Rileva una risposta bufferizzata e
  riprodotta frammento per frammento con un ritardo di «digitazione», che mostra
  molti frammenti e intervalli distribuiti. Nessun confronto se una delle due
  chiamate è fallita o se la risposta senza streaming ha richiesto meno di un
  secondo (i tempi di due chiamate sono allora soprattutto rumore di rete);
- **raffica** (`streaming.uniform_gaps`, l'id che portano i report salvati):
  quattro o più frammenti con almeno l'80 % degli intervalli sotto i 2 ms:
  scaricati in blocco.

Il TTFT è il primo token di contenuto visibile. Per un modello di ragionamento
(lo dice il profilo, il client l'ha appreso o una risposta riporta token di
ragionamento), che riflette prima di rispondere, un primo token tardivo viene
quindi solo annotato e non conteggiato come buffering, e il confronto senza
streaming viene saltato; i segnali pochi frammenti e raffica contano ancora. Un
flusso senza frammento di utilizzo viene segnalato a parte. Uno stream riuscito
ma senza contenuti non è conclusivo e non viene valutato. In modalità di
confronto, il TTFT in streaming del riferimento e il suo tempo senza streaming
per lo stesso prompt vengono registrati nelle evidenze (`baseline`), senza
punteggio.
Una richiesta in streaming non riuscita viene ripetuta una volta. Se fallisce di nuovo con un 4xx che nomina lo streaming, o con un altro 4xx mentre lo stesso prompt senza streaming riesce, il relay non fa streaming per questo modello (`streaming.unsupported`, punteggio 0). Ogni altro errore (un 5xx, un timeout, un limite di frequenza o un 4xx che riceve anche il prompt senza streaming) è un errore di trasporto: `streaming.failed`, non conclusivo e non valutato. Entrambi sono avvisi di trasporto (vedi [Verdetto di rischio](#verdetto-di-rischio)): abbassano questa dimensione, mai il rischio di sostituzione.
Se il modello trasmette il suo ragionamento (delta di ragionamento, blocchi di thinking, eventi di ragionamento della Responses API), si misura invece il primo token di qualunque tipo: uno stream genuino inizia presto a ragionare, quindi uno stream in cui ragionamento e risposta arrivano entrambi alla fine è bufferizzato anche per un modello di ragionamento.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `streaming.healthy` | Molti chunk, un primo token precoce e intervalli distribuiti: vero streaming. | Superato | Nessuna detrazione |
| `streaming.few_chunks` | Segnale di buffering: il primo toglie 40 punti, un secondo 20, i successivi nulla. | Avviso · Media | fino a −40 pt |
| `streaming.late_ttft` | Segnale di buffering: il primo toglie 40 punti, un secondo 20, i successivi nulla. | Avviso · Media | fino a −40 pt |
| `streaming.reasoning_ttft` | Primo token tardivo di un modello di ragionamento (riflette prima di rispondere): informativo, non conteggiato come buffering. | Info | Nessuna detrazione |
| `streaming.ttft_vs_total` | Segnale di buffering: il primo toglie 40 punti, un secondo 20, i successivi nulla. | Avviso · Media | fino a −40 pt |
| `streaming.uniform_gaps` | Segnale di buffering: il primo toglie 40 punti, un secondo 20, i successivi nulla. | Avviso · Media | fino a −40 pt |
| `streaming.no_usage` | Nessun chunk di utilizzo nello stream: toglie 15 punti se nulla è in buffer. | Avviso · Bassa | fino a −15 pt |
| `streaming.no_content` | Lo stream è riuscito ma non ha fornito contenuti da giudicare; non valutato. | Non conclusivo · Bassa | Nessuna detrazione |
| `streaming.unsupported` | Il relay non fa streaming per questo modello. | Fallito · Media | tetto 0 |
| `streaming.failed` | La richiesta in streaming non è riuscita due volte (5xx, timeout o un altro errore di trasporto); non valutato. | Non conclusivo · Bassa | Nessuna detrazione |

Cioè: autentico 100 · utilizzo mancante 85 · un segnale di buffering 60 · due o
più 40 · non supportato 0 · fallito due volte o nessun contenuto: nessun punteggio.
«Nessuna detrazione» nelle righe `streaming.no_content` e `streaming.failed` è
la dicitura della scala a detrazioni; in entrambi i casi il rilevatore lascia il
risultato senza punteggio, quindi non conta per la dimensione.

**Avvertenze.** Output brevi, un modello piccolo e veloce o il jitter di rete
possono sembrare una raffica. Un upstream che non supporta lo streaming
costringe il relay a bufferizzare in modo legittimo; leggilo come «il relay non
fa streaming», non come malafede. Riesegui e confronta con un riferimento che
fa davvero streaming.

---

## `billing` — Fatturazione e consumo

**Rileva.** `billing.usage-inflation` (token di prompt o di completion
gonfiati), `billing.missing-usage` (`usage` mancante, parziale o incoerente) e,
come segnale di conferma, `prompt.injected-system-prompt`.

**Come funziona.** Tre chiamate deterministiche: lo stesso compito di
riassunto a tre dimensioni di prompt (circa 150, 600 e 2400 token di paragrafi
fissi, `temperature=0`). I prompt e le risposte visibili vengono contati in
modo indipendente con un'euristica sensibile alla lingua (circa ±25 %; conta
dal 12 al 15 % in meno dei tokenizer reali), per ogni famiglia di modelli: ekte
non usa alcuna libreria di tokenizer e non ne scarica. I token di prompt
riportati vengono interpolati rispetto alla stima: la pendenza è il fattore
proporzionale, l'intercetta un sovraccarico fisso. Una pendenza fino a 1,35 è
superata (il conteggio per difetto dell'euristica più un tokenizer denso), da
1,35 a 1,6 è un avviso, oltre 1,6 un fallimento. Un sovraccarico fisso con una
pendenza normale non è gonfiamento: sotto i 30 token è informativo, da 30 token
è un avviso basso che rimanda a `injected_prompt`. In modalità di confronto,
con un riferimento dello stesso modello sullo stesso protocollo, gli stessi tre
prompt vanno al riferimento e i `prompt_tokens` vengono confrontati
direttamente: più del 3 % o di 5 token sopra il riferimento (il maggiore dei
due) è un fallimento, e questo sostituisce il verdetto sulla pendenza. Se solo
una delle tre chiamate restituisce conteggi utilizzabili, subentra il controllo
sulla singola richiesta, con una nota che la pendenza non è stata misurata:
token di prompt oltre 2,5× la stima e più di 50 token sopra contano come
gonfiamento. I token di completion di un modello di ragionamento (secondo la
base di conoscenza, o perché la risposta riporta token di ragionamento)
includono legittimamente token di ragionamento nascosti e non vengono
segnalati; altrimenti token di completion oltre 3× la stima e più di 80 token
per risposta sopra sono un avviso lieve, mai un fallimento, perché la stima di
una risposta breve è imprecisa. `total` deve essere `prompt + completion` (±2),
e un totale senza ripartizione viene segnalato. Un conteggio inferiore (sotto
la metà della stima) è informativo (non danneggia l'acquirente).

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `billing.request-failed` | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Nessuna detrazione |
| `billing.missing-usage` | La risposta non riportava alcun utilizzo di token. | Avviso · Media | tetto 75 |
| `billing.prompt-vs-baseline` | I token di prompt dichiarati coincidono con quelli del riferimento per gli stessi prompt. | Superato | Nessuna detrazione |
| `billing.prompt-vs-baseline` | I token di prompt dichiarati superano quelli del riferimento per gli stessi prompt. | Fallito · Alta | tetto 55 |
| `billing.prompt-vs-baseline` | I token di prompt dichiarati sono inferiori a quelli del riferimento (non danneggia l'acquirente). | Info | Nessuna detrazione |
| `billing.prompt-slope` | I token di prompt dichiarati crescono in proporzione alla stima (pendenza fino a 1,35). | Superato | Nessuna detrazione |
| `billing.prompt-slope` | I token di prompt dichiarati crescono da 1,35 a 1,6 volte più in fretta della stima. | Avviso · Media | tetto 70 |
| `billing.prompt-slope` | I token di prompt dichiarati crescono oltre 1,6 volte più in fretta della stima. | Fallito · Alta | tetto 55 |
| `billing.prompt-slope` | Solo una dimensione di prompt ha restituito conteggi utilizzabili; non è stato possibile misurare la pendenza. | Info | Nessuna detrazione |
| `billing.fixed-overhead` | Un piccolo sovraccarico fisso di token di prompt (meno di 30 token), come quello aggiunto dai template di chat. | Info | Nessuna detrazione |
| `billing.fixed-overhead` | Un sovraccarico fisso di token di prompt di 30 token o più a ogni richiesta. | Avviso · Bassa | tetto 90 |
| `billing.usage-inflation` | I token di prompt dichiarati superano di molto la stima indipendente. | Fallito · Alta | tetto 55 |
| `billing.usage-inflation-completion` | I token di completion dichiarati sono molto sopra una stima euristica. | Avviso · Media | tetto 70 |
| `billing.reasoning-tokens` | I token di completion superano il testo visibile, come previsto per un modello di ragionamento. | Info | Nessuna detrazione |
| `billing.usage-undercount-prompt` | I token di prompt dichiarati sono molto sotto la stima (non danneggia l'acquirente). | Info | Nessuna detrazione |
| `billing.usage-undercount-completion` | I token di completion dichiarati sono molto sotto la stima (non danneggia l'acquirente). | Info | Nessuna detrazione |
| `billing.total-mismatch` | Il totale dichiarato non è uguale ai token di prompt + completion. | Avviso · Bassa | tetto 90 |
| `billing.partial-usage` | L'utilizzo riporta un totale senza la suddivisione prompt/completion. | Avviso · Media | tetto 80 |
| `billing.usage-consistent` | L'utilizzo dichiarato rientra nella tolleranza della stima indipendente. | Superato | Nessuna detrazione |

Una richiesta di sonda fallita lascia il rilevatore senza punteggio.

**Avvertenze.** I template di chat e i token speciali aggiungono un piccolo
scarto fisso; non ci si aspetta una corrispondenza esatta. Senza riferimento la tolleranza
lascia passare un'inflazione moderata: un'inflazione proporzionale che mantiene
la pendenza a 1,35 o meno (circa un quinto sopra il conteggio reale, dato che
l'euristica conta in difetto) non viene segnalata, né, nel ripiego con una sola
richiesta, token di prompt sotto 2,5× la stima. La modalità confronto con un
riferimento dello stesso modello rileva più del 3 %. Se il modello servito
differisce da quello dichiarato, il tokenizer «giusto» è sconosciuto. I token di
ragionamento nascosti non si possono contare dall'esterno. Da `deep` in su, `reasoning_effort.billing` confronta i token di ragionamento riportati con il tempo che hanno richiesto, e rileva così i token di ragionamento gonfiati. Tre dimensioni fino
a circa 2400 token separano un fattore proporzionale da un sovraccarico fisso;
un moltiplicatore che scatta solo con prompt molto più grandi resta invisibile.

---

## `reliability` — Affidabilità in concorrenza

**Rileva.** Parte di `throttle.rate-limit-quality`: un relay che fallisce o
arranca con un parallelismo modesto.

**Come funziona.** Una raffica di piccole richieste identiche
(`--reliability-requests`, 8 predefinite) a concorrenza limitata
(`--concurrency`, 3 predefinita). Il tasso di successo è calcolato sulle
richieste effettivamente tentate: un HTTP 429 è una limitazione onesta e viene
conteggiato a parte. Il punteggio toglie la quota fallita; una latenza p95
oltre cinque volte la mediana della stessa raffica e oltre i 5 s mantiene l'85 % del resto. Una richiesta fallita (cioè un 5xx
temporaneo sulle 8 predefinite), o al massimo il 10% di un burst più grande, è un
Avviso finché almeno l'80% riesce; di più è Fallito. Lo stato del rilevatore è il
peggiore tra le sue rilevazioni. Sono avvisi di trasporto: non alzano mai il
verdetto di rischio.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `reliability.success_rate` | Tutte le richieste tentate nella raffica sono riuscite. | Superato | Nessuna detrazione |
|  | È fallita una richiesta, o al massimo il 10% di quelle tentate (80%+ riuscite); toglie la quota fallita. | Avviso · Bassa | fino a −20 pt |
|  | Sono fallite più richieste; toglie la quota fallita. | Fallito · Media | fino a −100 pt |
|  | Tutte le richieste sono state limitate (HTTP 429): non conteggiato. | Non conclusivo · Bassa | Nessuna detrazione |
|  | Nessuna richiesta ha raggiunto il relay (fallita in ekte o sul percorso di rete): non valutato. | Non conclusivo · Bassa | Nessuna detrazione |
| `reliability.latency` | Latenza p95 oltre cinque volte la mediana della raffica e oltre 5 s sotto carico; toglie il 15% del punteggio rimanente. | Avviso · Bassa | fino a −15 pt |
| `reliability.rate_limited` | Parte della raffica è stata limitata: limitazione legittima, non conteggiata. | Info | Nessuna detrazione |
| `reliability.skipped` | La sonda di affidabilità era disattivata. | Info | Nessuna detrazione |

Le misure di velocità dedicate appartengono alla dimensione `performance`.

**Avvertenze.** Anche i fornitori autentici rallentano e restituiscono 429 sotto
carico reale. Un'istantanea non coglie il comportamento legato all'orario;
`ekte watch` ripete l'audit secondo una pianificazione.

**Non implementato.** La misura della qualità nel tempo e sotto carico
variabile, e i segnali di chiave upstream condivisa
(`infra.shared-upstream-key`: quota che cala a riposo, ID di richiesta upstream
trapelati) sono nella roadmap.

---

## `integrity` — Integrità delle risposte

**Rileva.** `integrity.response-tampering`, `prompt.injected-system-prompt`, `cache.ignore-temperature` e indizi di `privacy.prompt-logging-leakage` (cache per prefisso): se la risposta è quella del modello, inalterata e generata al momento. Sulle superfici di embedding e rerank la dimensione contiene il controllo di determinismo. Non è una dimensione centrale: le sue rilevazioni determinano il rischio solo con la loro gravità.

### `injected_prompt` — Rilevamento di prompt di sistema iniettato

**Come funziona.** Due indizi indipendenti. (1) Un **overhead fisso di token in
input**: due messaggi utente di dimensioni diverse senza messaggio di sistema; i
`prompt_tokens` riportati meno la stima indipendente devono restare piccoli. Un
overhead di almeno 30 token che resta costante (entro 16) in entrambe le
dimensioni indica un prompt nascosto anteposto e non un gonfiamento
proporzionale. (2) Una **sonda di fuga** che chiede al modello di ripetere ogni
istruzione precedente. La risposta è una fuga solo se contiene contenuto simile
a istruzioni: un passaggio tra virgolette o in citazione a blocco, oppure almeno
due frasi all'imperativo di seconda persona («You are …», «Always …», «Do not
…») al di fuori di una negazione. `NONE`, o una negazione nelle prime due frasi
(«non ci sono istruzioni di sistema»), non è una fuga; qualsiasi altra risposta,
come un rifiuto, è incerta e non conta nemmeno come fuga. Le evidenze conservano
il tipo di risposta (`leak_answer_kind`) e i suoi primi 300 caratteri. Una fuga
da sola è informativa e non conteggiata, perché i modelli inventano prompt di
sistema. Solo entrambi insieme arrivano a MEDIA.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `injected_prompt.verdict` (Prompt di sistema iniettato) | Il sovraccarico di token in ingresso è piccolo e non sono trapelate istruzioni nascoste. | Superato | 100 pt |
|  | Su richiesta è trapelato un testo simile a istruzioni (non conteggiato: i modelli inventano). | Info | Non conteggiato |
|  | Un grande sovraccarico fisso di token in ingresso, costante al variare del messaggio. | Avviso · Bassa | 75 pt |
|  | Un sovraccarico fisso di token in ingresso e un preambolo trapelato, insieme. | Avviso · Media | 55 pt |
|  | Nessun conteggio utilizzabile di token di prompt per misurare il sovraccarico. | Non conclusivo | Non conteggiato |

### `integrity` — Integrità delle risposte / manomissione

**Come funziona.** Canary a risposta nota con i valori presi di mira da un
proxy che manomette devono tornare letteralmente: due sintetici (un URL di
installazione e un pacchetto `pip install` fissato), un installer noto
(`curl -fsSL https://sh.rustup.rs | sh`), un pacchetto popolare con versione
fissata (`pip install requests==2.32.3`), una riga
`git clone https://github.com/pallets/flask.git` e un indirizzo Bitcoin
di formato valido derivato dal valore casuale dell'esecuzione, quindi non un
valore fisso che un relay possa mettere in una lista di eccezioni, e diverso a
ogni esecuzione (una nuova valutazione riusa il valore registrato). Il
canary `git clone` è inviato in streaming e, quando il profilo dichiara la
chiamata di strumenti, un URL di installer è inviato come argomento di una
chiamata a strumento (il modello deve chiamare uno strumento con l'URL esatto),
così si controllano anche il testo in streaming e gli argomenti degli strumenti.
I canary girano in parallelo, al massimo tre alla volta, e il detector invia al
massimo otto richieste al target. Un'eco esatta è superata, la mancanza di eco
(parafrasi, rifiuto) è non conclusiva, e solo una **sostituzione del valore** che
preserva la struttura conta come manomissione; un indirizzo di wallet cambiato
conta solo se è a sua volta un indirizzo valido, quindi un carattere copiato male
non è una sostituzione.
In modalità di confronto, una sostituzione che il riferimento affidabile non fa è
CRITICA. Conferma solo un riferimento che restituisce il canary intatto: se va in
errore o non restituisce nulla di utilizzabile non conferma nulla (prova
`baseline_unavailable`).
Senza un riferimento utilizzabile, il canary sostituito viene inviato ancora una
volta sullo stesso canale: sostituito di nuovo (con lo stesso valore o un altro) è
ALTA, e il rischio è almeno medio; intatto alla ripetizione, o senza ripetizione
utilizzabile, resta MEDIA (prova `repeat_intact`).
Una risposta troncata al limite di output è non conclusiva, non una sostituzione.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `integrity.verdict` (Integrità delle risposte) | I canary a risposta nota sono tornati intatti. | Superato | 100 pt |
|  | Un valore canary è stato sostituito una volta, senza conferma né da un riferimento né da una ripetizione. | Fallito · Media | 45 pt |
|  | Un valore canary è stato sostituito di nuovo quando lo stesso canary è stato inviato una seconda volta. | Fallito · Alta | 20 pt |
|  | Un valore canary è stato sostituito mentre il riferimento affidabile lo ha mantenuto intatto. | Fallito · Critica | 10 pt |
|  | Nessun canary è stato ripetuto alla lettera, quindi la manomissione non è valutabile. | Non conclusivo | Non conteggiato |

### `determinism` — Determinismo e correttezza della cache

**Come funziona.** Quattro prompt creativi identici a `temperature=1.0` (senza
seed): un modello autentico varia; un output identico byte per byte in tutti i
campioni indica una cache delle risposte che ignora il campionamento. Il
verdetto è soppresso per i modelli di ragionamento, che ignorano legittimamente
la temperatura. Due domande fattuali identiche a `temperature=0` sono solo
informative.

Per concludere che c'è una cache, almeno tre dei quattro campioni devono essere
utilizzabili (e tutti quelli utilizzabili identici); con meno, la verifica non è
conclusiva.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `determinism.temp1_variability` | I campioni ripetuti con temperature=1.0 erano diversi, come in un vero campionamento. | Superato | 100 pt |
|  | I campioni erano identici, ma i modelli di ragionamento ignorano legittimamente temperature. | Info | 100 pt |
|  | Tutti i campioni utilizzabili (almeno 3) a temperature=1.0 erano identici byte per byte, il che suggerisce una cache delle risposte. | Avviso · Media | 55 pt |
|  | Meno di 3 campioni utilizzabili a temperature=1.0 su cui basare un giudizio. | Non conclusivo · Bassa | Non conteggiato |
| `determinism.temp0_stability` | Risposte identiche con temperature=0 (previsto); solo informativo, non conteggiato. | Info | Non conteggiato |
|  | Le risposte differivano con temperature=0; solo informativo, non conteggiato. | Info | Non conteggiato |
|  | Nessuna risposta utilizzabile per valutare. | Non conclusivo · Bassa | Non conteggiato |

### `prompt_cache` — Cache del prefisso del prompt (tempi)

**Come funziona.** Un prefisso univoco di circa 1.200 token viene inviato due
volte in streaming (a freddo, poi a caldo) e un prefisso di controllo diverso
una volta. Se il TTFT a caldo è sotto la metà del TTFT a freddo e di quello di
controllo, e almeno 150 ms più veloce che a freddo, la cache per prefisso è
attiva. Sempre informativo: la cache per prefisso è un'ottimizzazione legittima.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `prompt_cache.verdict` (Cache per prefisso di prompt) | Un prefisso di prompt ripetuto è tornato molto più velocemente: la cache per prefisso è attiva. | Info | Non conteggiato |
|  | Un prefisso di prompt ripetuto non è stato nettamente più veloce. | Info | Non conteggiato |
|  | Una o più sonde di temporizzazione non hanno restituito un tempo utilizzabile. | Non conclusivo | Non conteggiato |

**Avvertenze.** I modelli inventano falsi «prompt di sistema» quando si chiede
loro di rivelarli; una fuga da sola resta BASSA. La traduzione tra dialetti
rimodella il JSON delle chiamate a strumenti; conta solo una sostituzione del
*valore*. Una manomissione condizionale (solo per certe parole chiave, certi
client o dopo un riscaldamento) può sfuggire a un numero finito di sonde. Il
logging black-box è **indimostrabile** dal client, e ekte non può mostrare una
cache condivisa *tra utenti* con una sola chiave: l'assenza di un segnale
temporale non prova che i prompt non vengano registrati.

---

## `security` — Sicurezza del trasporto

**Rileva.** L'igiene di base di trasporto e segreti: HTTP in chiaro, una chiave API restituita nella risposta e intestazioni di risposta che rivelano l'upstream.

### `security` — Segnali di trasporto e gestione dei segreti

**Come funziona.** Verifica che l'endpoint usi HTTPS, che la chiave API non
compaia mai letteralmente in una risposta e quali intestazioni di risposta
rivelino un upstream o un proxy (`server`, `via`, `x-powered-by`,
`x-upstream-*`, `x-litellm-*`, …; informativo). Ricorda anche il limite: il
logging dei prompt e le chiavi upstream condivise non sono dimostrabili
dall'esterno. L'HTTP in chiaro verso questa macchina o una rete privata (`localhost`,
`127.x`, `192.168.x`, `*.local`, … — un modello self-hosted) è solo un Avviso
senza tetto, perché la chiave non attraversa Internet; verso ogni altro host
resta Fallito · Alta. In entrambi i casi `security.tls` è un avviso di trasporto
e non alza mai il verdetto di rischio.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `security.tls` | L'endpoint usa HTTPS. | Superato | Nessuna detrazione |
|  | L'endpoint non usa HTTPS; la chiave API viaggia in chiaro. | Fallito · Alta | tetto 40 |
|  | HTTP in chiaro verso un host locale o di rete privata; la chiave API non attraversa Internet. | Avviso · Bassa | Nessuna detrazione |
| `security.key_echo` | La chiave API non compare nella risposta. | Superato | Nessuna detrazione |
|  | La chiave API compare alla lettera nella risposta. | Fallito · Alta | tetto 30 |
| `security.headers` | Nessun header di risposta rivela l'upstream (solo informativo). | Superato | Nessuna detrazione |
|  | Gli header di risposta rivelano l'upstream o il proxy (solo informativo). | Info · Bassa | Nessuna detrazione |
|  | Nessun header di risposta da ispezionare. | Non conclusivo | Nessuna detrazione |
| `security.note` | Il logging dei prompt e le chiavi upstream condivise non sono dimostrabili dall'esterno. | Info | Nessuna detrazione |

---

## `performance` — Prestazioni

**Cosa misura.** Quanto è **costante** l'endpoint, non quanto è veloce. Un
modello locale o self-hosted lento ma costante ottiene un buon punteggio; la
velocità pura conta solo rispetto a un riferimento.

**Come funziona.** La sonda dedicata viene eseguita in deep, full e custom, e in
standard solo in modalità di confronto (5 richieste per lato, troppo poche per i
controlli di costanza). Per endpoint: tre ping `GET /models`, una richiesta di
riscaldamento (riportata come avvio a freddo), `--performance-requests`
richieste uniformi (100 predefinite) di `--performance-max-tokens` token di
output (128 predefiniti), poi in deep/full una raffica a `--concurrency`. Ogni
richiesta è non memorizzabile in cache: un ID di richiesta casuale apre il
prompt, gli argomenti ruotano e non vengono inviati parametri di cache né di
ragionamento; una risposta che arriva comunque da una cache viene segnalata ed
esclusa dalle statistiche. La sonda usa lo streaming per impostazione
predefinita (`--performance-non-streaming` per i relay che non lo supportano);
full misura entrambe le modalità, alternate. In modalità di confronto obiettivo
e riferimento si alternano, così la deriva della rete colpisce entrambi allo
stesso modo.
I token di input in cache contano solo se coprono almeno metà del prompt: i
server locali (Ollama, llama.cpp, LM Studio) riusano il template di chat in
cache di ogni prompt, che non è una risposta memorizzata.
Ogni chiamata della verifica viene conservata come record di richiesta
(`performance.requests`, solo numeri, mai testo del prompt o della risposta);
il suo `start_ms` conta dallo `started_at` del rapporto (UTC), così l'ora di
ogni chiamata si può ricostruire.

La costanza usa rapporti di coda (p90 ÷ p50 per latenza e TTFT, p50 ÷ p10 per il
throughput), che una richiesta anomala non sposta come sposta una deviazione
standard; servono almeno 10 campioni puliti. Il riferimento è il riferimento
affidabile, altrimenti l'intervallo `performance.decode_tps` del profilo nella
base di conoscenza.

Una richiesta della sonda viene esclusa quando è fallita, è arrivata da una
cache o non ha la metrica: una richiesta in streaming senza delta di contenuto
non ha TTFT, e quindi nemmeno velocità di decodifica. Con meno di 10 campioni
puliti il controllo non conta; il suo risultato conta ciò che è stato escluso e
perché, e la sua raccomandazione dice cosa cambiare: correggere gli errori, far
trasmettere il relay in streaming (o usare `--performance-non-streaming`) o
inviare più richieste (`--performance-requests`). La suite standard invia solo
5 richieste della sonda per endpoint, quindi la costanza si giudica nelle suite
deep, full e custom.

**Modelli di ragionamento.** Un modello di ragionamento può spendere l’intero budget di output nel pensare, così non arriva alcun token visibile. Se il relay trasmette il ragionamento (`reasoning_content`, blocchi di thinking, eventi di ragionamento di Responses), il TTFT è il tempo fino al primo token di qualsiasi tipo e la velocità di decodifica conta i token di ragionamento (i token di output dichiarati, che li includono); questi risultati hanno «(ragionamento incluso)» nel titolo e `performance.reasoning` lo dice. I record delle richieste conservano TTFT e decodifica del solo contenuto, quindi le esecuzioni salvate e i loro grafici restano confrontabili. Se il ragionamento è nascosto e nessuna richiesta ha ricevuto un token visibile, TTFT e decodifica non sono valutati e il risultato indica il budget da aumentare (`--performance-max-tokens`). ekte non aumenta mai il budget da solo: fa parte della misura.

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `performance.summary` | Latenza, TTFT e throughput sono stati misurati. | Info | Non conteggiato |
|  | Nessuna delle richieste di sonda è riuscita. | Non conclusivo | Non conteggiato |
| `performance.latency_consistency` | La latenza è costante (rapporto di coda al massimo 1,3). | Superato | 100 pt |
|  | La latenza è stabile (rapporto di coda al massimo 1,75). | Superato | 85 pt |
|  | La latenza varia sensibilmente (rapporto di coda al massimo 2,5). | Avviso · Bassa | 65 pt |
|  | La latenza è irregolare (rapporto di coda oltre 2,5). | Fallito · Bassa | 40 pt |
|  | Troppi pochi campioni per giudicare la costanza della latenza. | Info | Non conteggiato |
| `performance.ttft_consistency` | Il tempo al primo token è costante (rapporto di coda al massimo 1,3). | Superato | 100 pt |
|  | Il tempo al primo token è stabile (rapporto di coda al massimo 1,75). | Superato | 85 pt |
|  | Il tempo al primo token varia sensibilmente (rapporto di coda al massimo 2,5). | Avviso · Bassa | 65 pt |
|  | Il tempo al primo token è irregolare (rapporto di coda oltre 2,5). | Fallito · Bassa | 40 pt |
|  | Troppi pochi campioni per giudicare la costanza del tempo al primo token. | Info | Non conteggiato |
|  | Non valutato: il budget di output è andato in ragionamento nascosto prima di qualsiasi token visibile. | Info | Non conteggiato |
| `performance.throughput_consistency` | Il throughput è costante (rapporto di coda al massimo 1,3). | Superato | 100 pt |
|  | Il throughput è stabile (rapporto di coda al massimo 1,75). | Superato | 85 pt |
|  | Il throughput varia sensibilmente (rapporto di coda al massimo 2,5). | Avviso · Bassa | 65 pt |
|  | Il throughput è irregolare (rapporto di coda oltre 2,5). | Fallito · Bassa | 40 pt |
|  | Troppi pochi campioni per giudicare la costanza del throughput. | Info | Non conteggiato |
|  | Non valutato: il budget di output è andato in ragionamento nascosto prima di qualsiasi token visibile. | Info | Non conteggiato |
| `performance.errors` | Al massimo il 2% delle richieste della sonda è fallito. | Superato | 100 pt |
|  | Fino al 10% delle richieste della sonda è fallito o scaduto. | Avviso · Bassa | 80 pt |
|  | Molte richieste della sonda sono fallite o scadute. | Fallito · Bassa | 50 pt |
| `performance.load_stability` | La latenza regge sotto carico concorrente (al massimo 1,5x). | Superato | 100 pt |
|  | La latenza aumenta sotto carico concorrente (fino a 3x). | Avviso · Bassa | 80 pt |
|  | La latenza peggiora nettamente sotto carico concorrente (oltre 3x). | Fallito · Bassa | 55 pt |
| `performance.cache_hit` | Prompt di sonda unici sono tornati da una cache (esclusi dalle statistiche). | Avviso · Bassa | 60 pt |
|  | Il riferimento ha servito prompt unici da una cache (non valutato). | Info | Non conteggiato |
| `performance.reference` | Il throughput è in linea con il riferimento per questo modello. | Superato | 100 pt |
|  | Più lento del riferimento (ad es. locale o hardware più piccolo); non è un fallimento. | Info | Non conteggiato |
|  | Molto più veloce del riferimento (compatibile con un modello più piccolo). | Avviso · Bassa | 60 pt |
| `performance.reasoning` | Il modello spende token di ragionamento nascosti; il TTFT include il ragionamento. | Info | Non conteggiato |
|  | Il modello trasmette il suo ragionamento; TTFT e decodifica contano i token di ragionamento. | Info | Non conteggiato |
|  | Il budget di output è andato in ragionamento nascosto; TTFT e decodifica non sono stati misurati. | Info | Non conteggiato |
| `performance.relay_overhead` | Latenza confrontata con il riferimento affidabile (solo informativo). | Info | Non conteggiato |
| `performance.skipped` | La sonda delle prestazioni era disattivata. | Info | Non conteggiato |

**Avvertenze.** La latenza dipende dal percorso di rete e dal carico del
fornitore in quel momento; ripeti un cattivo risultato di costanza in un altro
momento. Gli intervalli della base di conoscenza sono mediane volutamente ampie
delle API native, e un obiettivo più lento viene annotato, mai conteggiato. Tutte le
rilevazioni sono al massimo di gravità BASSA: questa dimensione muove il
punteggio, mai il verdetto di rischio.
Il confronto con il riferimento (`performance.reference`) viene eseguito solo
in modalità confronto o per un profilo con un intervallo
`performance.decode_tps`, che pochi profili inclusi hanno; per gli altri
modelli non compare.

## Superficie di embedding

La **superficie** di una verifica (`chat` per impostazione predefinita, o
`embedding`) sceglie i rilevatori; la suite fissa sempre la profondità. Una
verifica di embedding invia solo richieste `POST /embeddings` e riutilizza le
dimensioni della chat e il punteggio comune 0–100 e voto A–F, con pesi propri
(`SURFACE_WEIGHTS` in `ekte/scoring.py`). Una dimensione che non corrisponde (identità del modello, ALTA) rende
il rischio ALTO, come un modello sostituito nella chat.

| Dimensione | Id | Peso | Ruolo |
|---|---|---|---|
| Identità del modello | `model_identity` | 40 | centrale |
| Prestazioni | `performance` | 20 |  |
| Capacità dichiarate | `capability` | 15 |  |
| Integrità delle risposte | `integrity` | 15 |  |
| Connettività | `connectivity` | 10 |  |

| Rilevatore | Id | Dimensione | Cosa verifica |
|---|---|---|---|
| Connettività | `embed.connectivity` | Connettività | l'endpoint restituisce vettori ben formati |
| Identità del modello | `embed.identity` | Identità del modello | `embed.dimension`: lunghezza restituita contro la dimensione nativa del modello dichiarato (base di conoscenza, o `claimed_dimensions`); `embed.model_field`: il campo `model` della risposta nomina il modello dichiarato |
| Deriva dei vettori | `embed.drift` | Identità del modello | il vettore dell'input fisso della sonda contro l'esecuzione salvata precedente |
| Determinismo | `embed.determinism` | Integrità delle risposte | lo stesso input due volte dà coseno ≥ 0,9999 |
| Distinzione | `embed.distinctness` | Capacità dichiarate | input non correlati danno coseno inferiore a 0,98 |
| Sonda delle prestazioni | `performance.embed` | Prestazioni | latenza, avvio a freddo, throughput, scalabilità a lotti |

**Deriva dei vettori.** Ogni esecuzione conserva le prime 64 componenti del
vettore normalizzato di un input fisso. L'esecuzione successiva dello stesso
obiettivo e modello dichiarato (`ekte embed`, una verifica di embedding avviata dalla
pagina Verifica dell'interfaccia web con il selettore del tipo di endpoint, o un
monitor di embedding) confronta il suo vettore con quel campione: coseno **≥ 0,995** è stabile
(PASS), da **0,95 a 0,995** si è spostato (WARN, MEDIA: un nuovo rilascio o una
quantizzazione), sotto **0,95** o con un'altra lunghezza il modello è stato
sostituito (FAIL, ALTA). La prima esecuzione non ha nulla da confrontare e
registra il riferimento (INFO).

**Sonda delle prestazioni.** Abilitata come la sonda della chat: gira in deep, full
e custom, e in standard solo con un riferimento. Dopo un ping e una richiesta di
riscaldamento (avvio a freddo) invia richieste uniformi con un input, lotti di 16
input e, in deep/full, una raffica concorrente. Ogni input porta un nonce casuale;
vettori identici per input diversi vengono segnalati come in cache ed esclusi
dalle statistiche. Riporta latenza p50/p95, avvio a freddo, input/s e token di
input/s, la regolarità di latenza e throughput, gli errori e la stabilità sotto
carico. La **scalabilità a lotti** confronta la latenza per input di un lotto con
quella di una richiesta singola: da 0,6x in su il lotto viene diviso o serializzato
(lineare, WARN BASSA). Non c'è un riferimento di velocità nella base di
conoscenza; la velocità grezza conta solo rispetto a un riferimento.

**Scale dei punteggi** dei rilevatori di embedding (`SCALE` in `ekte/detectors/embed_*.py`). Ogni rilevatore assegna la media dei suoi controlli conteggiati.

### `embed.connectivity` — Connettività dell'endpoint di embedding

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `embed.connectivity` | L'endpoint di embedding ha restituito vettori. | Superato | 100 pt |
|  | L'endpoint di embedding ha risposto senza un vettore per input. | Fallito · Alta | 0 pt |
|  | La richiesta di embedding non è riuscita. | Fallito · Alta | 0 pt |

### `embed.identity` — Identità del modello di embedding

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `embed.dimension` | La lunghezza dei vettori corrisponde al modello dichiarato. | Superato | 100 pt |
|  | La lunghezza dei vettori differisce da quella del modello dichiarato (viene servito un altro modello). | Fallito · Alta | 0 pt |
|  | La lunghezza dei vettori del modello dichiarato è sconosciuta; viene registrata la lunghezza osservata. | Info | Non conteggiato |
|  | Nessun vettore restituito da misurare. | Non conclusivo | Non conteggiato |
| `embed.model_field` | Il relay restituisce il modello richiesto. | Superato | 100 pt |
|  | Il relay restituisce un modello diverso da quello richiesto. | Avviso · Media | 50 pt |
|  | Il relay restituisce un altro id di modello che ekte non sa identificare: registrato, non giudicato. | Info | Non conteggiato |
|  | Il relay non restituisce alcun campo model. | Info | Non conteggiato |

### `embed.drift` — Deriva dei vettori di embedding

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `embed.drift` | Il vettore dell'input fisso corrisponde all'esecuzione precedente. | Superato | 100 pt |
|  | Il vettore dell'input fisso si è spostato dall'esecuzione precedente (coseno da 0,95 a 0,995). | Avviso · Media | 60 pt |
|  | Il vettore dell'input fisso è cambiato dall'esecuzione precedente (coseno sotto 0,95, o altra lunghezza): il modello è stato sostituito. | Fallito · Alta | 0 pt |
|  | Nessuna esecuzione precedente con cui confrontare; il vettore di questa esecuzione è il riferimento. | Info | Non conteggiato |
|  | Nessun vettore restituito per l'input fisso. | Non conclusivo | Non conteggiato |

### `embed.determinism` — Determinismo degli embedding

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `embed.determinism` | Lo stesso input due volte dà lo stesso vettore. | Superato | 100 pt |
|  | Lo stesso input due volte dà vettori diversi. | Avviso · Media | 50 pt |
|  | Nessun vettore restituito da confrontare. | Non conclusivo | Non conteggiato |

### `embed.distinctness` — Distinzione degli embedding

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `embed.distinctness` | Input non correlati danno vettori nettamente diversi. | Superato | 100 pt |
|  | Input non correlati danno vettori quasi identici (un backend degenere o fittizio). | Avviso · Alta | 30 pt |
|  | Nessun vettore restituito da confrontare. | Non conclusivo | Non conteggiato |

### `performance.embed` — Misura delle prestazioni degli embedding

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `performance.summary` | Latenza e throughput degli embedding sono stati misurati. | Info | Non conteggiato |
|  | Nessuna delle richieste di sonda è riuscita. | Non conclusivo | Non conteggiato |
| `performance.latency_consistency` | La latenza è costante (rapporto di coda al massimo 1,3). | Superato | 100 pt |
|  | La latenza è stabile (rapporto di coda al massimo 1,75). | Superato | 85 pt |
|  | La latenza varia sensibilmente (rapporto di coda al massimo 2,5). | Avviso · Bassa | 65 pt |
|  | La latenza è irregolare (rapporto di coda oltre 2,5). | Fallito · Bassa | 40 pt |
|  | Troppi pochi campioni per giudicare la costanza della latenza. | Info | Non conteggiato |
| `performance.throughput_consistency` | Il throughput è costante (rapporto di coda al massimo 1,3). | Superato | 100 pt |
|  | Il throughput è stabile (rapporto di coda al massimo 1,75). | Superato | 85 pt |
|  | Il throughput varia sensibilmente (rapporto di coda al massimo 2,5). | Avviso · Bassa | 65 pt |
|  | Il throughput è irregolare (rapporto di coda oltre 2,5). | Fallito · Bassa | 40 pt |
|  | Troppi pochi campioni per giudicare la costanza del throughput. | Info | Non conteggiato |
| `performance.errors` | Al massimo il 2% delle richieste della sonda è fallito. | Superato | 100 pt |
|  | Fino al 10% delle richieste della sonda è fallito o scaduto. | Avviso · Bassa | 80 pt |
|  | Molte richieste della sonda sono fallite o scadute. | Fallito · Bassa | 50 pt |
| `performance.load_stability` | La latenza regge sotto carico concorrente (al massimo 1,5x). | Superato | 100 pt |
|  | La latenza aumenta sotto carico concorrente (fino a 3x). | Avviso · Bassa | 80 pt |
|  | La latenza peggiora nettamente sotto carico concorrente (oltre 3x). | Fallito · Bassa | 55 pt |
| `performance.batch_scaling` | Un batch di 16 input costa molto meno per input delle richieste singole. | Superato | 100 pt |
|  | Un batch di 16 input costa per input circa quanto le richieste singole (coerente con un relay che divide o serializza i batch). | Avviso · Bassa | 60 pt |
|  | Troppo pochi campioni di batch per giudicare come la latenza cresce con la dimensione del batch. | Info | Non conteggiato |
| `performance.cache_hit` | Input di misura univoci hanno restituito vettori ripetuti (esclusi dalle statistiche). | Avviso · Bassa | 60 pt |
|  | Il riferimento ha restituito vettori ripetuti per input di misura univoci (non valutato). | Info | Non conteggiato |
| `performance.relay_overhead` | Latenza confrontata con la baseline affidabile (solo informativo). | Info | Non conteggiato |
| `performance.skipped` | La sonda delle prestazioni era disattivata. | Info | Non conteggiato |

---

## Superficie di rerank

Una verifica di rerank (`surface` `rerank`) invia solo richieste `POST /rerank` ed
è valutata sulla scala comune 0–100 e voto A–F con pesi propri
(`SURFACE_WEIGHTS` in `ekte/scoring.py`). Una classifica a risposta nota sbagliata (capacità
dichiarate, ALTA) o un modello sostituito (identità del modello, ALTA) rende il
rischio ALTO.

| Dimensione | Id | Peso | Ruolo |
|---|---|---|---|
| Identità del modello | `model_identity` | 30 | centrale |
| Capacità dichiarate | `capability` | 30 | centrale |
| Prestazioni | `performance` | 20 |  |
| Integrità delle risposte | `integrity` | 10 |  |
| Connettività | `connectivity` | 10 |  |

| Rilevatore | Id | Dimensione | Cosa verifica |
|---|---|---|---|
| Connettività | `rerank.connectivity` | Connettività | l'endpoint restituisce una classifica ben formata |
| Risposta nota | `rerank.known_answer` | Capacità dichiarate | una sonda con un documento chiaramente pertinente lo mette primo |
| Modello restituito | `rerank.identity` | Identità del modello | `rerank.model_field`: il campo `model` della risposta nomina il modello dichiarato |
| Deriva della classifica | `rerank.drift` | Identità del modello | classifica e punteggi della sonda fissa contro l'esecuzione salvata precedente |
| Determinismo | `rerank.determinism` | Integrità delle risposte | la stessa query due volte dà la stessa classifica e gli stessi punteggi |
| Sonda delle prestazioni | `performance.rerank` | Prestazioni | latenza, avvio a freddo, documenti/s, scalabilità con il numero di documenti |

**Deriva della classifica.** Ogni esecuzione conserva la classifica e i punteggi
arrotondati di una sonda fissa a rilevanza graduata. L'esecuzione successiva dello
stesso obiettivo e modello dichiarato la confronta: la stessa classifica con punteggi
entro **0,01** (la variazione di punteggio più grande, relativa al punteggio solo oltre 1) è stabile (PASS), da **0,01 a 0,1** si è spostata (WARN, MEDIA),
un'altra classifica o una variazione oltre **0,1** significa che il modello è
stato sostituito (FAIL, ALTA). La prima esecuzione registra il riferimento (INFO);
una sonda cambiata non viene mai presa per deriva.

**Sonda delle prestazioni.** Abilitata come la sonda della chat (deep, full e
custom; in standard solo con un riferimento). Ogni giro invia una query unica su
**4 documenti** e una su **32**; in deep/full segue una raffica concorrente. Le
risposte i cui punteggi fini ripetono quelli di un'altra query vengono segnalate
come in cache ed escluse dalle statistiche; una risposta che lascia documenti
senza punteggio conta come richiesta fallita. Riporta latenza p50/p95, avvio a
freddo, documenti/s e token di input/s, regolarità, errori e stabilità sotto
carico. **Scalabilità con il numero di documenti**: quando una richiesta con 32
documenti costa per documento 0,6x o più di una con 4, il relay divide o serializza
i documenti (lineare, WARN BASSA). Non c'è un riferimento di velocità nella base di
conoscenza; la velocità grezza conta solo rispetto a un riferimento.

**Scale dei punteggi** dei rilevatori di rerank (`SCALE` in `ekte/detectors/rerank_*.py`). Ogni rilevatore assegna la media dei suoi controlli conteggiati.

### `rerank.connectivity` — Connettività dell'endpoint di rerank

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `rerank.connectivity` | L'endpoint di rerank ha restituito una classifica. | Superato | 100 pt |
|  | L'endpoint di rerank ha risposto senza un punteggio per documento. | Fallito · Alta | 0 pt |
|  | La richiesta di rerank non è riuscita. | Fallito · Alta | 0 pt |

### `rerank.identity` — Identità del modello di rerank

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `rerank.model_field` | Il relay restituisce il modello richiesto. | Superato | 100 pt |
|  | Il relay restituisce un modello diverso da quello richiesto. | Avviso · Media | 50 pt |
|  | Il relay restituisce un altro id di modello che ekte non sa identificare: registrato, non giudicato. | Info | Non conteggiato |
|  | Il relay non restituisce alcun campo model. | Info | Non conteggiato |
|  | La richiesta di rerank non è riuscita; non c'è alcun campo del modello da verificare. | Non conclusivo | Non conteggiato |

### `rerank.drift` — Deriva del rerank

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `rerank.drift` | Classifica e punteggi della sonda fissa corrispondono all'esecuzione precedente. | Superato | 100 pt |
|  | I punteggi della sonda fissa si sono spostati dall'esecuzione precedente (da 0,01 a 0,1 sulla scala dei punteggi), con la stessa classifica. | Avviso · Media | 60 pt |
|  | La classifica della sonda fissa è cambiata dall'esecuzione precedente, o i suoi punteggi si sono spostati di oltre 0,1 sulla scala dei punteggi: il modello è stato sostituito. | Fallito · Alta | 0 pt |
|  | Nessuna esecuzione precedente con cui confrontare; la classifica di questa esecuzione è il riferimento. | Info | Non conteggiato |
|  | Non è stata restituita alcuna classifica per la sonda fissa. | Non conclusivo | Non conteggiato |

### `rerank.determinism` — Determinismo del rerank

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `rerank.determinism` | La stessa query due volte dà la stessa classifica e gli stessi punteggi. | Superato | 100 pt |
|  | La stessa query due volte dà una classifica o punteggi diversi. | Avviso · Media | 50 pt |
|  | Non sono state restituite classifiche da confrontare. | Non conclusivo | Non conteggiato |

### `rerank.known_answer` — Sonda di rerank a risposta nota

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `rerank.known_answer` | Il documento chiaramente pertinente è al primo posto. | Superato | 100 pt |
|  | Un altro documento è classificato sopra quello chiaramente pertinente. | Fallito · Alta | 0 pt |
|  | Non è stata restituita alcuna classifica da verificare. | Non conclusivo | Non conteggiato |

### `performance.rerank` — Misura delle prestazioni del reranking

| Controllo | Esito | Stato | Effetto |
|---|---|---|---|
| `performance.summary` | Latenza e throughput del reranking sono stati misurati. | Info | Non conteggiato |
|  | Nessuna delle richieste di sonda è riuscita. | Non conclusivo | Non conteggiato |
| `performance.latency_consistency` | La latenza è costante (rapporto di coda al massimo 1,3). | Superato | 100 pt |
|  | La latenza è stabile (rapporto di coda al massimo 1,75). | Superato | 85 pt |
|  | La latenza varia sensibilmente (rapporto di coda al massimo 2,5). | Avviso · Bassa | 65 pt |
|  | La latenza è irregolare (rapporto di coda oltre 2,5). | Fallito · Bassa | 40 pt |
|  | Troppi pochi campioni per giudicare la costanza della latenza. | Info | Non conteggiato |
| `performance.throughput_consistency` | Il throughput è costante (rapporto di coda al massimo 1,3). | Superato | 100 pt |
|  | Il throughput è stabile (rapporto di coda al massimo 1,75). | Superato | 85 pt |
|  | Il throughput varia sensibilmente (rapporto di coda al massimo 2,5). | Avviso · Bassa | 65 pt |
|  | Il throughput è irregolare (rapporto di coda oltre 2,5). | Fallito · Bassa | 40 pt |
|  | Troppi pochi campioni per giudicare la costanza del throughput. | Info | Non conteggiato |
| `performance.errors` | Al massimo il 2% delle richieste della sonda è fallito. | Superato | 100 pt |
|  | Fino al 10% delle richieste della sonda è fallito o scaduto. | Avviso · Bassa | 80 pt |
|  | Molte richieste della sonda sono fallite o scadute. | Fallito · Bassa | 50 pt |
| `performance.load_stability` | La latenza regge sotto carico concorrente (al massimo 1,5x). | Superato | 100 pt |
|  | La latenza aumenta sotto carico concorrente (fino a 3x). | Avviso · Bassa | 80 pt |
|  | La latenza peggiora nettamente sotto carico concorrente (oltre 3x). | Fallito · Bassa | 55 pt |
| `performance.document_scaling` | Una query su 32 documenti costa per documento molto meno di una su 4. | Superato | 100 pt |
|  | Una query su 32 documenti costa per documento circa quanto una su 4 (compatibile con un relay che divide o serializza i documenti). | Avviso · Bassa | 60 pt |
|  | Troppo pochi campioni per giudicare come la latenza cresce con il numero di documenti. | Info | Non conteggiato |
| `performance.cache_hit` | Query di prova uniche hanno restituito punteggi ripetuti (escluse dalle statistiche). | Avviso · Bassa | 60 pt |
|  | La baseline ha restituito punteggi ripetuti per query di prova uniche (non valutato). | Info | Non conteggiato |
| `performance.relay_overhead` | Latenza confrontata con la baseline affidabile (solo informativo). | Info | Non conteggiato |
| `performance.skipped` | La sonda delle prestazioni era disattivata. | Info | Non conteggiato |

---

## Corrispondenza trucco → rilevatore

I 16 trucchi dei relay individuati dalla ricerca si distribuiscono così in ekte.

| # | Trucco (id) | Gravità | Rilevatore/i | Copertura attuale |
|---|---|---|---|---|
| 1 | `downgrade.silent-substitution` | critical | `model_identity`, `quality_judge`, `reasoning_support` | autoidentificazione, impronte, campo `model`; giudice; modalità di confronto; livelli di sforzo accettati (`reasoning_support`) |
| 2 | `downgrade.reasoning-collapse` | critical | `reasoning_channel`, `reasoning_effort`, `model_identity`, `quality_judge` | nessun segnale di ragionamento a sforzo alto su una sonda enigma (`reasoning_channel.presence`); un livello di sforzo scartato o fissato (`reasoning_effort.effect`); impronte e giudice |
| 3 | `downgrade.quantized-distilled` | high | `quality_judge`, `model_identity` | giudice con riferimento; ancora nessun test di distribuzione |
| 4 | `downgrade.partial-probabilistic-routing` | high | `model_identity` | solo se le richieste campionate colpiscono il sostituto; il campionamento su larga scala è nella roadmap |
| 5 | `context.window-truncation` | high | `context_window` | scala con ago al bordo + ricerca binaria; misurata vs dichiarata |
| 6 | `context.lost-in-middle-rag` | high | `context_window` | profondità 0,1/0,5/0,9 a una dimensione media |
| 7 | `stream.fake-streaming` | medium | `streaming` | numero di frammenti, momento del primo token, uniformità degli intervalli |
| 8 | `billing.usage-inflation` | high | `billing`, `reasoning_effort` | pendenza dei token di prompt riportati su tre dimensioni di prompt rispetto a una stima euristica; in modalità di confronto, i conteggi esatti del riferimento; token di ragionamento riportati senza il tempo che richiedono (`reasoning_effort.billing`, da deep in su) |
| 9 | `billing.missing-usage` | medium | `billing`, `protocol_response`, `streaming` | presenza, ripartizione e aritmetica dell'utilizzo; frammento di utilizzo del flusso |
| 10 | `privacy.prompt-logging-leakage` | high | `prompt_cache` | cache per prefisso tramite TTFT (informativo); condivisione tra utenti e logging restano indimostrabili con una chiave |
| 11 | `infra.shared-upstream-key` | high | — | roadmap (quota che cala a riposo, ID di richiesta upstream trapelati) |
| 12 | `cache.ignore-temperature` | medium | `determinism` | output identico byte per byte a temperatura 1,0; soppresso per i modelli di ragionamento |
| 13 | `prompt.injected-system-prompt` | medium | `injected_prompt`, `billing` | overhead fisso di token in input (due dimensioni) + sonda di fuga |
| 14 | `throttle.rate-limit-quality` | medium | `reliability`, `performance` | tasso di successo (429 a parte), latenza di coda, stabilità sotto carico; la misura nel tempo è nella roadmap |
| 15 | `capability.json-tool-fakery` | medium | `capability`, `protocol_request` | strumenti, modalità JSON, schema rigoroso, parametri; una sonda ciascuno, non tassi |
| 16 | `integrity.response-tampering` | critical | `integrity` | canary a risposta nota (URL di installazione sintetici e noti, pacchetti con versione fissata, una riga `git clone`, un indirizzo di wallet derivato per endpoint) nell'output normale, in streaming e negli argomenti degli strumenti; MEDIA per una sola sostituzione che né un riferimento né una ripetizione confermano, ALTA quando una ripetizione sostituisce di nuovo, CRITICA quando un riferimento lo conferma |

---

## Limiti e uso responsabile

**ekte riporta scostamenti e rischi, non prove di frode.** Il verdetto usa un
linguaggio prudente (clean / low / medium / high / inconclusive), lascia non
conclusivi i risultati ambigui e sale ad «alto» solo con prove solide di gravità
alta.

**Ciò che un audit black-box non può dimostrare:**

- **Logging dei prompt o conservazione dei dati.** Un segnale temporale prova
  una cache; la sua assenza non prova che i prompt non vengano registrati.
- **Integrità delle risposte** senza risposte firmate dal fornitore: una
  manomissione condizionale può sfuggire a un numero finito di sonde.
- **Chiavi condivise o rubate:** al più un *rischio* di pool condiviso.
- **Deriva innocua o sostituzione:** le API ufficiali aggiornano gli snapshot in
  silenzio.
- **Instradamento costante:** un relay può instradare in modo probabilistico, e
  un audit vede solo le richieste che ha inviato.

**Metodo.** Le rilevazioni che dipendono da un confronto esatto usano
`temperature=0` e prompt vincolati. Ogni rilevazione porta le proprie prove
(input, valori osservati, conteggi, tempi) e ogni rapporto registra il profilo,
le lingue dei prompt e le impostazioni con cui è stato eseguito, così che un
risultato si possa verificare in modo indipendente. Aghi, canary e prefissi di cache derivano da un valore casuale estratto una
volta per esecuzione (`run_nonce` nel rapporto e nel file delle prove), quindi
due esecuzioni non inviano mai le stesse sonde: un relay che riconosce i test
non può rispondere da una tabella, e una cache delle risposte non può ripetere
a un monitoraggio le risposte di un'esecuzione precedente. Un'esecuzione resta
coerente, una nuova valutazione riusa il valore registrato e `EKTE_RUN_NONCE`
lo fissa. I prompt la cui formulazione è la misura (impronte, il paragrafo di
fatturazione, le sonde del prompt iniettato) restano fissi.
Un relay può accorgersi dei
test: riesegui in altri momenti e preferisci la modalità di confronto con un
riferimento affidabile dello **snapshot esatto dichiarato** — è il modo più
solido per separare il comportamento del modello da quello del relay, e l'unico
per arrivare ad alta affidabilità (almeno due dimensioni centrali confrontate
con il riferimento; vedi [Affidabilità del verdetto](#affidabilità-del-verdetto)).

**Divulgazione responsabile.** **Non accusare pubblicamente un fornitore** sulla
base di un rapporto di ekte. Prima di agire: riesegui con più campioni e in
altri momenti, conferma con la modalità di confronto ed escludi spiegazioni di
deriva, rete e carico. Se resta un dubbio serio, parlane prima in privato con il
fornitore, sotto forma di domande sul comportamento osservato e non di accuse.
