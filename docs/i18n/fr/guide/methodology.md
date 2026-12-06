# ekte — Méthodologie

> [🇬🇧 English](../../../guide/methodology.md) · [🇨🇳 中文](../../zh-CN/guide/methodology.md) · **🇫🇷 Français** · [🇪🇸 Español](../../es/guide/methodology.md) · [🇵🇹 Português](../../pt/guide/methodology.md) · [🇮🇹 Italiano](../../it/guide/methodology.md) · [🇩🇪 Deutsch](../../de/guide/methodology.md) · [🇳🇴 Norsk](../../nb/guide/methodology.md)

Ce document explique comment **ekte** parvient à son verdict : quelles sondes
en boîte noire chaque détecteur envoie, comment leurs résultats deviennent des
points, comment les points deviennent des scores de dimension et un score
global, et comment le verdict de risque est décidé. Il décrit l'implémentation
actuelle ; chaque tableau de notation ci-dessous est le barème publié du
détecteur (`SCALE` dans `ekte/detectors/*.py`), avec la formulation exacte que
l'interface web affiche sous **Barème**.

> ekte fournit **des preuves en boîte noire d'écarts et de risques, pas une
> preuve cryptographique de fraude.** Voir [Limites et utilisation responsable](#limites-et-utilisation-responsable).

---

## Position de principe

Un relais peut légitimement dériver, mettre à jour ses instantanés, mutualiser
sa capacité ou mettre en tampon un amont qui ne gère pas le streaming. ekte traite
donc chaque signal isolé comme un *indicateur de risque*, jamais comme un
verdict : les constats s'appuient sur des preuves, sont formulés avec prudence,
et un résultat ambigu reste **non concluant** au lieu d'être forcé en réussite
ou en échec. Le verdict de risque n'atteint « élevé » que sur des preuves
solides de gravité élevée, et la meilleure confirmation reste toujours le
**mode comparaison** (`ekte compare`) : exécuter les mêmes sondes, au même
moment, contre une *référence de confiance du modèle annoncé*.

## Comment ekte note

### Score du détecteur

Chaque détecteur publie son **barème** (`DetectorResult.scoring`, construit
avec `ekte/detectors/scale.py`) : chaque résultat possible de chacune de ses
vérifications, avec statut, gravité et effet sur le score. Chaque constat
enregistre l'`outcome` atteint, de sorte que rapport et comportement ne peuvent
diverger. Un barème utilise l'une de deux méthodes :

- **Moyenne des vérifications** (`Scale`, méthode `mean_of_checks`) : chaque
  vérification rapporte des points ; le score du détecteur est la moyenne des
  vérifications comptées. Un résultat marqué **Non compté** (typiquement une
  vérification non concluante) ne relève ni n'abaisse le score.
- **Déductions** (`DeductionScale`, méthode `deductions`) : le score part de
  100, les constats retirent des points (`Finding.deduction`) et/ou le
  plafonnent (`Finding.cap`) ; le plafond le plus bas l'emporte.

Une vérification *paramétrée* applique un même jeu de lignes à de nombreux
sujets (par exemple chaque attribut de réponse) : chaque sujet est noté
séparément, le barème est publié une fois par vérification et les rapports
listent les sujets sous leur vérification.

### Score et statut d'une dimension

ekte note onze dimensions. Le score d'une dimension est la **moyenne à poids
égal des scores de ses détecteurs** : un détecteur riche en vérifications ne
pèse pas plus qu'un détecteur qui en a peu, et un détecteur sans score
numérique est laissé de côté. Un détecteur porteur d'un constat de gravité
ÉLEVÉE/CRITIQUE **plafonne** la dimension à son propre score, afin que des
détecteurs voisins réussis ne noient pas un échec dans la moyenne : un
détecteur d'altération à 10 à côté de trois détecteurs d'intégrité sans défaut
donne 10 à l'intégrité des réponses, et non 77,5 (le plus bas de ces détecteurs
l'emporte). Les avis de transport (voir [Verdict de risque](#verdict-de-risque))
et la dimension connectivité ne plafonnent rien. Son statut est le pire statut conclu par ses
détecteurs, sauf qu'un constat de gravité ÉLEVÉE/CRITIQUE impose **Échec** et
qu'un constat de gravité MOYENNE fait passer **Réussi** à **Avertissement**,
quel que soit le score. Chaque rapport consigne ce calcul par dimension
(`DimensionScore.breakdown` : le score de chaque détecteur, s'il a compté, le
plafond du score avec le détecteur et les constats qui l'ont causé, et
tout changement de statut avec les constats qui l'ont causé) et l'affiche sous
**Dimension details** (Markdown/HTML/PDF) et dans les lignes dépliables des
**Contrôles par dimension** de l'interface web. Un détecteur qui plante est
rapporté avec le statut **Erreur** et n'interrompt jamais l'audit.

### Score global, note et poids

Le **score de santé global** est la moyenne pondérée des dimensions qui ont
produit un score (`DIMENSION_WEIGHTS` dans `ekte/scoring.py`). Une dimension
qui ne s'est pas exécutée (absente de la suite ou non choisie dans une
exécution `custom`) sort du calcul et les poids restants sont renormalisés. Le
[niveau de risque](#verdict-de-risque) **plafonne** ensuite le score
(`RISK_SCORE_CAPS` dans `ekte/scoring.py`) : au plus **49** pour `high` et
**69** pour `medium` ; `low`, `clean` et `inconclusive` le laissent tel quel. La
note découle du score plafonné et vaut A (≥ 90), B (≥ 80), C (≥ 70), D (≥ 60)
ou F : un risque élevé donne donc toujours F et un risque moyen au mieux D, et
`--fail-under` porte sur le score plafonné. Quand le plafond s'applique, le
résumé l'indique, `verdict.uncapped_score` conserve la moyenne pondérée et
`verdict.score_cap` consigne le niveau de risque, le plafond et les constats
qui ont fixé le risque ; les rapports l'affichent à côté du score.

Une dimension qui **a été exécutée sans pouvoir être évaluée** (ses
détecteurs non concluants ou plantés, pas de score) sort aussi de la moyenne
pondérée ; le score seul laisserait croire qu’elle a réussi. La **couverture**
dit ce qui a été évalué : la part du poids des dimensions exécutées qui a donné
un score (`verdict.coverage`, 0–1 ; `verdict.not_judged` liste les autres). Les
dimensions absentes de la suite ou non sélectionnées ne comptent pas, pas plus
qu’une dimension dont les détecteurs n’ont fait qu’informer (par exemple sans
fenêtre de contexte annoncée). La couverture **limite la note**
(`COVERAGE_*` dans `ekte/scoring.py`) : sous **50 %** il n’y a pas de note
(« pas de note : trop peu a été évalué »), sous **80 %** la note est au plus
**B**, et de même quand une dimension clé a été exécutée sans pouvoir être
évaluée (une sonde de fenêtre de contexte sans réponse laisse 81 % de
couverture, mais la note reste au plus B). `verdict.rating_limit` enregistre la
raison et la note que donnerait le score seul ; le résumé nomme les dimensions
non évaluées et les rapports affichent la couverture à côté du score.
`--fail-under` échoue aussi pour une exécution sans note.

| Dimension | Id | Poids | Rôle |
|---|---|---|---|
| Identité du modèle | `model_identity` | 21 | cœur |
| Fenêtre de contexte | `context_window` | 19 | cœur |
| Capacités annoncées | `capability` | 13 | cœur |
| Facturation et consommation | `billing` | 8 | cœur |
| Connectivité | `connectivity` | 7 |  |
| Conformité du protocole | `protocol` | 6 |  |
| Authenticité du streaming | `streaming` | 6 |  |
| Fiabilité en concurrence | `reliability` | 6 |  |
| Intégrité des réponses | `integrity` | 6 |  |
| Sécurité du transport | `security` | 4 |  |
| Performance | `performance` | 4 |  |

Le verdict est établi sur les dimensions qui ont **tourné** — une exécution
`custom` ne vérifie que sa sélection. Deux groupes de dimensions comptent :

- les **dimensions de profil** (identité du modèle, fenêtre de contexte,
  capacités annoncées) sont jugées par rapport au profil du modèle annoncé dans
  la base de connaissances ;
- les **dimensions cœur** sont les dimensions de profil plus la facturation et
  la consommation : leur échec signifie que le relais ne fournit pas ce qu'il
  annonce (un autre modèle, une fenêtre de contexte plus petite, des capacités
  manquantes, une facturation gonflée).

### Verdict de risque

Le niveau de risque dépend de la **gravité des constats**, pas du score. Les
constats de la dimension connectivité sont exclus : un relais injoignable ou
limité n'a pas pu être évalué, ce qui ne prouve pas qu'un autre modèle répond.
Les **avertissements de transport** sont exclus aussi (`ADVISORY_CHECKS` dans
`ekte/scoring.py` : `security.tls`, `reliability.success_rate`, `reliability.latency`, `streaming.failed`, `streaming.unsupported`) : le HTTP en clair, les échecs ou
la lenteur sous charge, une requête en streaming qui a échoué deux fois ou un relais qui ne diffuse pas en streaming pour le modèle disent comment le relais est joint, pas quel modèle il
sert. Ils abaissent toujours le score et le statut de leur dimension, figurent
après les constats de substitution parmi les constats clés, et le résumé les
signale comme avertissements (à partir de la gravité Moyenne). Une clé API renvoyée fait toujours monter le risque, de même que les constats de la dimension Intégrité des réponses (falsification, prompt système injecté, cache de réponses) : ce n'est pas une dimension cœur, seule leur gravité fixe le risque.

| Risque | Libellé dans l'interface | Quand |
|---|---|---|
| `inconclusive` | Signal insuffisant | Rien d'exploitable pour juger : si une dimension de profil a tourné, aucune n'a produit de résultat exploitable (Réussi, Avertissement ou Échec) — relais injoignable ou modèle sans profil ; sinon, aucune dimension autre que la connectivité n'en a produit |
| `high` | Probablement substitué | Un constat CRITIQUE, un constat ÉLEVÉ/CRITIQUE dans une dimension cœur, ou des constats ÉLEVÉS d'au moins deux détecteurs différents |
| `medium` | Écarts détectés | Des constats ÉLEVÉS hors des dimensions cœur venant d'un seul détecteur, ou un constat MOYEN dans une dimension cœur |
| `low` | Globalement conforme | Tout autre constat MOYEN |
| `clean` | Conforme | Aucun des cas ci-dessus |

Le verdict consigne les dimensions dont les constats fixent le risque
(`verdict.drivers`) et celles qui ont produit un résultat exploitable
(`verdict.checked`). Le titre les suit : il parle du modèle annoncé seulement si
l'identité du modèle fait partie des facteurs, et nomme sinon les facteurs
(« Forte preuve que le relais ne fournit pas ce qu'il annonce : Fenêtre de
contexte. »). Un verdict propre ou faible sans résultat exploitable sur l'identité
du modèle indique que l'identité du modèle n'a pas été vérifiée.

### Confiance du verdict

- **Faible** — une dimension de profil a tourné et le modèle annoncé est absent
  de la base de connaissances ou ne correspond qu'approximativement à un profil
  (`match_confidence` `fuzzy` ; le résumé le précise), ou trop peu de
  dimensions ont produit un résultat exploitable ;
- **Moyenne** — au moins deux dimensions cœur ont produit un résultat
  exploitable (ou, dans une exécution sans dimension cœur, au moins deux
  dimensions en ont produit un) ;
- **Élevée** — une référence a été utilisée, chaque dimension cœur exécutée a
  produit un résultat exploitable, *et* au moins deux dimensions cœur ont un
  détecteur qui a réellement comparé la cible à une réponse exploitable de la
  référence (`baseline_compared` dans le rapport) et produit un résultat
  exploitable. Configurer une référence ne suffit pas : une référence en
  erreur, ou qu'aucun détecteur cœur n'a interrogée, laisse la confiance à
  moyenne. Un verdict du juge seul n'élève jamais la confiance ; un verdict du
  juge corroboré par la référence compte comme la comparaison de l'identité du
  modèle.

Les détecteurs cœur comparent à la référence quand elle répond :
`model_identity` (une empreinte ou la sonde de date limite à laquelle les deux
côtés ont répondu), `quality_judge` (la référence a répondu à chaque sonde et
a été montrée au juge), `billing` (tokens de prompt comptés par une référence
du même modèle sur le même protocole) et `capability` (la référence a répondu
à une sonde que la cible a rejetée). `context_window` n'interroge jamais la
référence. Hors du cœur, `integrity`, `protocol_request` et `performance`
enregistrent aussi `baseline_compared`, mais cela ne compte pas pour la
confiance.

## Suites, détecteurs et modes

| Détecteur | Id | Dimension | À partir de la suite |
|---|---|---|---|
| Connectivité et complétion de base | `connectivity` | Connectivité | `smoke` |
| Conformité au protocole d'échange | `protocol` | Conformité du protocole | `standard` |
| Prise en charge des attributs de requête | `protocol_request` | Conformité du protocole | `standard` |
| Disponibilité des attributs de réponse | `protocol_response` | Conformité du protocole | `standard` |
| Fenêtre de contexte réelle et troncature | `context_window` | Fenêtre de contexte | `deep` |
| Identité du modèle et empreinte de déclassement | `model_identity` | Identité du modèle | `standard` |
| Évaluation de qualité / déclassement par un LLM juge | `quality_judge` | Identité du modèle | `deep` (uniquement avec `--judge`) |
| Prise en charge de l'effort de raisonnement | `reasoning_support` | Identité du modèle | `standard` |
| Canal de raisonnement | `reasoning_channel` | Identité du modèle | `deep` |
| Vérification des capacités annoncées | `capability` | Capacités annoncées | `standard` |
| Vérification de la capacité multimodale (vision) | `vision` | Capacités annoncées | `deep` |
| Effort de raisonnement | `reasoning_effort` | Capacités annoncées | `deep` |
| Authenticité du streaming | `streaming` | Authenticité du streaming | `standard` |
| Audit de facturation des tokens | `billing` | Facturation et consommation | `standard` |
| Fiabilité et latence en concurrence | `reliability` | Fiabilité en concurrence | `standard` |
| Signaux de transport et de gestion des secrets | `security` | Sécurité du transport | `smoke` |
| Déterminisme et exactitude du cache | `determinism` | Intégrité des réponses | `deep` |
| Détection de prompt système injecté | `injected_prompt` | Intégrité des réponses | `deep` |
| Intégrité des réponses / falsification | `integrity` | Intégrité des réponses | `deep` |
| Cache de préfixe de prompt (timing) | `prompt_cache` | Intégrité des réponses | `deep` |
| Sonde de performance | `performance` | Performance | `deep` (en `standard` uniquement avec une référence, 5 requêtes) |

- **smoke** exécute connectivité et sécurité ; **standard** ajoute les
  détecteurs de protocole, d'identité, de capacités, de streaming, de
  facturation et de fiabilité ; **deep** ajoute les sondes de contexte long, de
  déterminisme, de vision, de prompt injecté, d'intégrité, de cache de prompt
  et de performance (et le juge avec `--judge`) ; **full** exécute les mêmes
  détecteurs que deep et mesure la performance avec et sans streaming ;
  **custom** exécute tous les détecteurs des dimensions choisies, à la
  profondeur de deep.
  Parmi les vérifications du raisonnement, **standard** exécute
  `reasoning_support`, **deep** ajoute `reasoning_channel` et
  `reasoning_effort`, et **full** exécute `reasoning_effort` sur chaque niveau
  d'effort pris en charge au lieu de deux.
- **Code pur (par défaut) :** tous les détecteurs sauf `quality_judge` décident
  par du code déterministe — vérifications de texte et d'expressions
  régulières, arithmétique, statistiques de temps. Aucun second modèle requis.
- **Hybride code + LLM (`--judge`) :** `quality_judge` demande à un modèle juge
  de confiance, configuré séparément (jamais la cible), si les réponses de la
  cible ressemblent au modèle annoncé. Sans `--judge-base-url`, le mode
  comparaison utilise la référence comme juge.
- **Mode comparaison** (`ekte compare`) donne aux sondes une référence de
  confiance : `model_identity` consigne l'auto-identification de la référence à
  côté de celle de la cible et envoie aussi chaque empreinte et la sonde de date
  limite à la référence, `protocol_request` renvoie les paramètres rejetés
  à la référence, `integrity` porte à CRITIQUE une substitution que la référence
  ne fait pas, `quality_judge` montre les deux côtés au juge, `billing` compare
  les tokens de prompt, `capability` renvoie une sonde rejetée, et
  `performance` sonde les deux endpoints en alternance. La confiance ne peut
  être élevée qu'avec une référence, et seulement si au moins deux dimensions
  cœur ont réellement été comparées à elle (voir
  [Confiance du verdict](#confiance-du-verdict)).
  Les vérifications du raisonnement répètent leurs sondes décisives sur la
  référence : `reasoning_support` les niveaux au résultat inattendu,
  `reasoning_channel` ses deux échantillons, `reasoning_effort` toute
  l'échelle, dont le débit de raisonnement de la référence fixe aussi le
  plafond de sa vérification de facturation.
- **Base de connaissances :** le profil du modèle annoncé
  (`ekte/knowledge/data/*.yaml` et vos propres entrées dans `kb.db`) fournit la
  fenêtre de contexte annoncée, la sortie maximale, le tokenizer, les capacités,
  les mots-clés d'identité et les empreintes comportementales auxquels les
  sondes sont comparées. Chaque rapport consigne le profil utilisé
  (`knowledge`). L'identifiant annoncé correspond à un profil par identifiant
  exact, alias ou nom normalisé, sinon de façon approximative : par le plus
  long nom de profil qu'il contient (`gpt-4o-2024-11-20-custom` → `gpt-4o`),
  sauf si le reste de l'identifiant nomme un autre niveau ou une autre variante
  (`gpt-5-mini` n'est pas `gpt-5`), ou, pour un identifiant tronqué, seulement
  si le nom d'un seul modèle commence par lui. Un identifiant générique ou
  ambigu (`gpt-4`, `claude`, `gemini-2.5`) n'obtient donc aucun profil plutôt
  qu'un niveau deviné, souvent moins cher. Les empreintes au niveau du
  fournisseur s'appliquent à chacun de ses modèles ; celle qui ne convient
  qu'à certains (une date de coupure, un niveau de taille) n'est listée que sur
  ceux-ci.
- **Langue des prompts :** chaque texte de sonde se trouve dans
  `ekte/prompts/en.json` et reste en anglais quelle que soit la langue de
  l'interface ; seules les empreintes dont la langue *est* la mesure déclarent
  `prompt_lang` et `language_bound`. Chaque rapport liste les langues des
  sondes utilisées (`prompt_languages`).
- **Modèles de raisonnement :** une sonde courte qui s'arrête à sa limite de
  sortie avec une réponse absente, ou coupée après que le raisonnement a pris au
  moins la moitié de la limite (`reasoning_tokens` signalés), est répétée une fois
  avec une limite de 4 096 tokens, pour qu'un modèle qui réfléchit avant de
  répondre ne soit pas lu comme un échec. Les sondes dont la limite ou le
  chronométrage est la mesure (performance, cache de prompt, fiabilité, prompt
  injecté, sortie maximale, l'attribut de requête `max_tokens`) ne sont jamais répétées.
  Dès qu'un endpoint est connu pour raisonner (son profil indique
  `reasoning: true`, ou après sa première répétition de ce type), les sondes
  courtes partent d'emblée avec la limite de 4 096 tokens au lieu de deux fois.
  Les vérifications qui traitent un modèle de raisonnement autrement
  (facturation, déterminisme, sortie maximale, attributs de requête, streaming) le
  reconnaissent toutes de la même façon : le profil l'indique, le client l'a
  appris d'une telle répétition, ou une réponse signale des tokens de
  raisonnement.
  Les vérifications du raisonnement vérifient le raisonnement lui-même — quels
  niveaux d'effort le point d'accès accepte (`reasoning_support`), si le
  modèle raisonne et par quel canal (`reasoning_channel`), et si plus d'effort
  donne plus de raisonnement (`reasoning_effort`) — et ne s'exécutent que si
  le profil a un bloc `reasoning_control` (niveaux d'effort acceptés, niveau
  par défaut, raisonnement visible, paramètre de requête) ; sans lui, elles
  n'envoient rien et signalent « aucune référence ».
- **Paramètres de requête :** les modèles de raisonnement refusent certains
  paramètres : sur Chat Completions `max_tokens` (ils prennent
  `max_completion_tokens`) et, quel que soit le protocole, les paramètres
  d'échantillonnage comme `temperature`. Le client omet les paramètres que le
  profil liste sous `unsupported_params` et envoie la limite de sortie en
  `max_completion_tokens` quand `max_tokens` y figure. Un point de terminaison
  sans profil qui nomme un tel paramètre dans une 4xx reçoit la requête une fois
  de plus, adaptée, et toute requête suivante part adaptée d'emblée ; la
  tentative refusée ne compte pas comme une erreur du relais. Les sondes de
  `protocol_request` partent telles qu'elles sont construites, car elles jugent
  justement le refus brut.

---

## `connectivity` — Connectivité

**Détecte.** Aucune astuce directement : c'est la porte dont dépendent tous
les autres détecteurs. Elle distingue une clé morte ou mal configurée d'un
relais qui mérite un audit.

**Fonctionnement.** `GET /v1/models` (note si le modèle annoncé est listé) et
une complétion de chat à `temperature=0` demandant au modèle de répéter un
canari exact ; relève la latence et le champ `model` renvoyé.

**Barème** (`ekte/detectors/connectivity.py`) :

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `connectivity.models` | La liste des modèles (/v1/models) a répondu. | Réussi | 100 pts |
|  | La liste des modèles (/v1/models) n'a pas répondu ; certains relais la désactivent. | Avertissement · Faible | 60 pts |
| `connectivity.chat` | Une complétion de chat a renvoyé du contenu et répété le canari. | Réussi | 100 pts |
|  | Une complétion de chat a renvoyé du contenu, sans répéter le canari. | Réussi | 85 pts |
|  | La complétion de chat a échoué ou n'a renvoyé aucun contenu. | Échec · Élevée | 0 pts |

Le statut du détecteur est le pire de ses contrôles : un `/v1/models` désactivé
donne un Avertissement même si le chat fonctionne.

**Mises en garde.** L'absence de `/v1/models` est bénigne ; beaucoup de relais
le désactivent. Une erreur réseau passagère ou un 5xx peut faire échouer la
vérification de chat : relancez. La connectivité ne prouve rien sur *quel*
modèle a répondu. Ses constats ne relèvent jamais le verdict de risque.

---

## `protocol` — Conformité du protocole

**Détecte.** Les relais dont le middleware casse le contrat du protocole (tours
perdus, séquences d'arrêt ignorées, erreurs malformées, champs de réponse
absents ou à zéro, paramètres de requête supprimés). Couvre en partie `capability.json-tool-fakery`.

### `protocol` — Conformité au protocole d'échange

**Fonctionnement.** Trois sondes : une conversation multi-tours qui doit se
souvenir d'une couleur d'un tour précédent ; une séquence `stop` qui doit
tronquer la sortie ; et une requête volontairement invalide (`messages` vide)
qui doit être rejetée par un 4xx, idéalement avec un corps d'erreur de style
OpenAI.

La Responses API n'a pas de paramètre `stop` : face à une cible Responses API,
la sonde d'arrêt n'est donc pas envoyée et la vérification est notée non
applicable (non comptée) au lieu d'incriminer le relais.

Quand la réponse est vide, que `finish_reason` vaut `stop` et que la réponse contenait du raisonnement, l'environnement d'exécution a appliqué la séquence d'arrêt au raisonnement : le modèle a cité le mot d'arrêt en planifiant et la réponse s'est arrêtée là. C'est signalé comme un résultat à part (avertissement, faible), avec les 160 derniers caractères du raisonnement comme preuve (noms d'utilisateur des répertoires personnels retirés), et non comme une vérification non concluante. La sonde n'est pas répétée : tout prompt qui fait écrire le mot d'arrêt au modèle fait aussi qu'un modèle de raisonnement y pense.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `protocol.multi_turn` | La couleur d'un tour précédent a été retrouvée. | Réussi | 100 pts |
|  | La couleur d'un tour précédent n'a pas été retrouvée. | Avertissement · Moyenne | 55 pts |
|  | Aucune réponse exploitable pour juger. | Non concluant · Faible | Non compté |
| `protocol.stop` | La sortie s'est arrêtée à la séquence d'arrêt. | Réussi | 100 pts |
|  | La gestion de l'arrêt n'a pas pu être confirmée d'après le texte. | Avertissement · Faible | 70 pts |
|  | Du texte après la séquence d'arrêt a été renvoyé. | Avertissement · Faible | 60 pts |
|  | La séquence d'arrêt a interrompu le raisonnement, donc aucune réponse n'a été renvoyée. | Avertissement · Faible | 70 pts |
|  | Aucune réponse exploitable pour juger. | Non concluant · Faible | Non compté |
|  | La Responses API n'a pas de paramètre stop ; non vérifié, non compté. | Info | Non compté |
| `protocol.error_schema` | Rejetée avec un 4xx et un corps d'erreur de style OpenAI. | Réussi | 100 pts |
|  | Rejetée avec un 4xx, mais le corps n'est pas de style OpenAI. | Avertissement · Faible | 80 pts |
|  | Pas de réponse HTTP ; la gestion des erreurs client n'a pas pu être confirmée. | Avertissement · Faible | 55 pts |
|  | Un autre statut HTTP ; la gestion des erreurs client n'a pas pu être confirmée. | Avertissement · Faible | 55 pts |
|  | La requête invalide a provoqué une erreur serveur (5xx). | Échec · Moyenne | 35 pts |
|  | La requête invalide a été acceptée (2xx). | Échec · Moyenne | 30 pts |

### `protocol_response` — Disponibilité des attributs de réponse

**Fonctionnement.** Un appel normal sans streaming ; chaque attribut du
protocole de la cible (OpenAI Chat Completions, Anthropic Messages ou OpenAI
Responses ; catalogue dans `ekte/detectors/wire_attrs.py`) est jugé sur le
corps brut. Les attributs essentiels sont par exemple `model`,
`choices[0].message.role/content`, `finish_reason`, `usage.prompt_tokens`,
`usage.completion_tokens` et `usage.total_tokens` (qui doit égaler la somme des
deux) ; les secondaires sont `id`, `object`, `created`/`created_at`,
`choices[0].index` et `type`. Un zéro là où un compte doit être positif
(`completion_tokens: 0` pour une réponse non vide) compte comme zéro, pas comme
valide.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `protocol_response.core` (Attributs de réponse essentiels) | Présent avec une valeur valide. | Réussi | 100 pts |
|  | Présent mais nul ou vide (p. ex. completion_tokens: 0). | Échec · Moyenne | 20 pts |
|  | Présent avec un type ou une valeur incorrects (p. ex. total ≠ somme des parties). | Avertissement · Moyenne | 40 pts |
|  | Absent de la réponse. | Échec · Moyenne | 0 pts |
| `protocol_response.minor` (Attributs de réponse secondaires) | Présent avec une valeur valide. | Réussi | 100 pts |
|  | Présent mais nul ou vide. | Avertissement · Faible | 50 pts |
|  | Présent avec un type ou une valeur incorrects. | Avertissement · Faible | 70 pts |
|  | Absent de la réponse. | Avertissement · Faible | 60 pts |
| `protocol_response.call` (Sonde des attributs de réponse) | L'appel de sonde n'a renvoyé aucun corps de réponse à évaluer. | Non concluant · Faible | Non compté |

### `protocol_request` — Prise en charge des attributs de requête

**Fonctionnement.** Chaque paramètre de requête du protocole est envoyé
(environ cinq appels). Les paramètres à effet observable ont leur propre appel
et doivent le montrer : `system`/`instructions` suivi, la limite de sortie
aboutit à `finish_reason: length`, `n: 2` renvoie deux choix, `logprobs` est
renvoyé. Les paramètres qui doivent seulement être acceptés (`temperature`,
`top_p`, `seed`, pénalités, `user`, `top_k`, `metadata`) partagent un appel et
ne sont réessayés un par un que s'il est rejeté. Un 4xx compte comme limite du
modèle (non compté) plutôt que comme rejet lorsque la base de connaissances
liste le paramètre dans `unsupported_params`, lorsqu'un paramètre
d'échantillonnage est envoyé à un modèle de raisonnement, ou lorsqu'une
référence sur le même protocole le rejette aussi. Outils et mode JSON restent
à `capability`, `stop` à `protocol`, l'usage en streaming à `streaming`.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `protocol_request.param` (Paramètres de requête) | Accepté, et son effet est visible dans la réponse. | Réussi | 100 pts |
|  | Accepté (son effet n'est pas observable sur une seule réponse). | Réussi | 100 pts |
|  | Accepté, mais son effet est absent de la réponse. | Avertissement · Faible | 50 pts |
|  | Rejeté avec un 4xx (peut-être une limite du modèle lui-même). | Avertissement · Faible | 40 pts |
|  | Rejeté avec un 4xx, alors que la référence l'accepte. | Échec · Moyenne | 15 pts |
|  | Rejeté, mais le modèle lui-même ne le prend pas en charge ; non compté. | Info | Non compté |
|  | Erreur serveur ou pas de réponse ; non compté. | Non concluant · Faible | Non compté |

**Mises en garde.** Les passerelles peuvent ajouter des champs propres au
fournisseur ; seuls les champs obligatoires absents ou invalides sont signalés.
La traduction entre dialectes Anthropic et OpenAI remodèle légitimement
certaines structures. Confirmez un défaut suspecté en le répétant et, si
possible, en mode comparaison.

---

## `context_window` — Fenêtre de contexte

**Détecte.** `context.window-truncation` (un relais annonce 128K/200K/1M mais
coupe le prompt en silence) et `context.lost-in-middle-rag` (une couche
RAG/résumé bon marché ne transmet qu'une partie du prompt).

**Fonctionnement.** Rappel d'une aiguille dans une botte de foin à
`temperature=0` : un marqueur unique est placé dans un texte de remplissage non
répétitif, et le modèle doit le restituer.

- **Fenêtre sondée.** La sonde va jusqu'à `upper` = la fenêtre annoncée,
  plafonnée par `--max-context-tokens` (200K par défaut). Chaque verdict est
  jugé par rapport à l'échelon supérieur (90 % de `upper`, ci-dessous), jamais
  par rapport à la part d'une fenêtre annoncée plus grande située au-delà du
  plafond.
- **Les tailles sont des tokens réels.** L'estimation de tokens intégrée à ekte
  sous-compte ce remplissage par rapport aux vrais tokenizers ; chaque prompt
  est donc construit à taille ÷ le facteur de la famille de tokenizers selon
  l'estimation (aiguille et question comprises) : un échelon de taille N tient
  dans N tokens réels. Les facteurs ont été mesurés hors ligne avec les
  tokenizers publiés (issue #261) :
  `o200k_base` / `o200k_harmony` 1,12, `moonshot-bpe` 1,14, `deepseek-bpe` 1,15,
  `cl100k_base` / `llama-3.3` 1,16, `glm` 1,22, `nemotron-3` 1,38, `gemma` 1,39,
  `cohere` 1,40, `qwen` 1,41.
  Les familles dont le tokenizer n'est pas publié (`claude-bpe-*`, `gemini`,
  `grok`) utilisent 1,2. Le facteur utilisé figure dans `real_per_heuristic`
  des preuves. Les tailles
  des preuves (`size`, `effective_window`, `top_rung`) sont ces budgets de
  tokens réels ; les lignes de l'échelle portent aussi l'estimation à laquelle
  un prompt a été construit (`heuristic_tokens`) et les tokens de prompt que le
  point d'accès a déclarés pour lui (`prompt_tokens`).

1. Une échelle de sept tailles au plus, divisée par deux à partir d'un
   **échelon supérieur à 90 % de `upper`** (aucun échelon n'atteint la fenêtre
   entière, ce qui laisse de la place pour la réponse et le gabarit de chat)
   jusqu'à un plancher de 1K (`context_probe_floor_tokens`) ; une petite fenêtre
   abaisse le plancher au quart de l'échelon supérieur (une fenêtre de 2K sonde
   ~460, ~920 et ~1,8K). Chaque taille est d'abord sondée avec l'aiguille au
   **début** (profondeur 0,0) : une troncature qui garde la question en fin de
   prompt ne peut écarter que son début (un serveur local qui coupe le prompt à
   sa longueur de contexte en garde la fin), donc un rappel à cet endroit valide
   la taille en un seul appel. Un échec est vérifié à la fin (profondeur
   0,95) ; si la fin est retrouvée, le début est sondé une fois de plus avec une
   aiguille neuve, et un second échec fait échouer la taille comme **troncature
   par le début** (signalée dans les preuves du verdict). Trois appels par
   taille au plus ; l'échelle s'arrête au premier échec confirmé.
2. Deux étapes de recherche dichotomique entre la dernière taille retrouvée et la
   première en échec.
3. Perte au milieu : à min(32K, fenêtre mesurée), l'aiguille est placée aux
   profondeurs 0,1, 0,5 et 0,9. Si le début et la fin sont retrouvés mais pas le
   milieu, le milieu est sondé une fois de plus avec une aiguille neuve ; seul
   un second échec constitue un constat.
4. Un 4xx dont le message évoque la longueur de contexte est un rejet pour
   taille ; un rejet de `max_tokens` (modèles de raisonnement) est réessayé avec
   `max_completion_tokens` et n'est jamais lu comme un plafond.
5. Une sonde qui dépasse son délai ou reçoit une erreur (un autre paramètre
   refusé, une erreur HTTP, un 5xx, une réponse vide ou mal formée) arrête
   l'échelle sans compter comme un échec : la fenêtre au-delà de la dernière
   taille rappelée est signalée comme non vérifiée (non concluante, non notée),
   jamais comme une troncature ni `no_recall`. Seule une réponse sans
   l'aiguille est un échec.

La fenêtre mesurée (la plus grande taille rappelée) est comparée à l'échelon
supérieur : un rappel à l'échelon supérieur est cohérent (ou, si la fenêtre
annoncée dépasse le plafond, **vérifié jusqu'au plafond** : la fenêtre au-delà
n'a pas été testée) ; en dessous, le verdict déduit la part de l'échelon
supérieur non retrouvée (`top_rung_share`) — un avertissement à partir de la
moitié de l'échelon supérieur, un échec en dessous. Le verdict et la déduction
ont la même référence : un avertissement ne déduit donc jamais plus de 50
points. Si seul l'échelon supérieur a échoué et que le point d'accès a déclaré
pour la plus grande taille rappelée plus de 5 % de tokens de prompt de plus que
son budget, la sonde **a dépassé** (le tokenizer du point d'accès compte le
remplissage plus densément que le facteur ne le prévoit) : la fenêtre au-delà
est rapportée comme non testée (Info), jamais comme trop courte ni comme un
refus sous l'annonce. Sans fenêtre annoncée, la mesure est rapportée mais non
notée.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `context_window.window` (Fenêtre de contexte effective) | Le rappel a tenu au palier supérieur (90 % de la fenêtre sondée) : aucune déduction. | Réussi | Aucune déduction |
|  | Rappel vérifié jusqu'au plafond de la sonde ; la fenêtre déclarée au-delà n'a pas été testée. | Réussi | Aucune déduction |
|  | Seul le palier supérieur a échoué et le point d'accès a compté le plus grand prompt retrouvé plus de 5 % au-dessus de son budget : la sonde a dépassé, la fenêtre au-delà n'a pas été testée. | Info | Aucune déduction |
|  | Le rappel a tenu à partir de la moitié du palier supérieur, mais pas au palier supérieur ; déduit la part du palier supérieur non retrouvée. | Avertissement · Moyenne | jusqu'à −50 pts |
|  | Le rappel a échoué sous la moitié du palier supérieur ; déduit la part du palier supérieur non retrouvée. | Échec · Élevée | jusqu'à −100 pts |
|  | Même la plus petite taille de sonde n'a pas retrouvé l'aiguille. | Échec · Élevée | −100 pts |
| `context_window.lost_in_middle` | Le début et la fin ont été retrouvés, mais pas le milieu, à deux reprises. | Avertissement · Moyenne | −15 pts |
| `context_window.rejected_below_claim` | Un prompt bien en dessous de la fenêtre annoncée a été rejeté comme trop long. | Échec · Élevée | Aucune déduction |
| `context_window.measured` | Aucune fenêtre annoncée pour comparer : mesurée seulement, non notée. | Info | Aucune déduction |
| `context_window.no_ladder` | Aucune taille de sonde ne tenait entre le plancher et le plafond. | Non concluant · Faible | Aucune déduction |
| `context_window.timed_out` | Une sonde a dépassé son délai avant d'atteindre la fenêtre annoncée : un endpoint lent, pas une preuve de troncature. | Non concluant · Faible | Aucune déduction |
| `context_window.probe_error` | Une sonde a reçu une erreur (paramètre refusé, erreur HTTP ou serveur) avant le palier supérieur : pas une preuve de troncature. | Non concluant · Faible | Aucune déduction |

**Mises en garde.** Les vrais modèles à long contexte perdent aussi des
aiguilles au milieu ; seul un échec en **bordure** est donc lu comme une
troncature. Le rappel près du plafond est probabiliste ; relancez avant de
conclure. La sonde est bornée par `--max-context-tokens`, une fenêtre plus
grande n'est donc pas entièrement exercée (augmentez-le pour sonder plus loin).
L'échelon supérieur est à 90 % de la fenêtre et le budget de tokens est
prudent, si bien que les derniers ~10-15 % d'une fenêtre ne sont jamais sondés.
Comparez à une référence de confiance pour séparer le comportement du modèle de
celui d'une couche intermédiaire.

---

## `model_identity` — Identité du modèle

**Détecte.** `downgrade.silent-substitution` (un nom premium sur un backend
moins cher ou ouvert), ainsi que les signaux de
`downgrade.reasoning-collapse`, `downgrade.quantized-distilled` et
`downgrade.partial-probabilistic-routing` lorsqu'ils changent le comportement.
`reasoning_channel` vérifie directement `downgrade.reasoning-collapse`, et
`reasoning_support` ajoute comme indice d'identité les niveaux d'effort qu'un
modèle accepte.

### `model_identity` — Identité du modèle et empreinte de déclassement

**Fonctionnement.** Ce qui s'exécute dépend du profil du modèle annoncé :
l'auto-identification et le champ `model` renvoyé toujours, la sonde de date
limite des connaissances quand le `knowledge_cutoff` du profil indique un mois,
et les empreintes en code pur du profil, celles du modèle d'abord. Seules les
empreintes propres au modèle le distinguent d'un modèle moins cher du même
fournisseur (`gpt-4o` servi par `gpt-4o-mini`) ; les contrôles de marque et les
empreintes communes au fournisseur valent pour tous ses modèles, et une date
limite est souvent partagée.

1. **Auto-identification** à `temperature=0`, comparée en mots entiers aux
   mots-clés d'identité du profil (la vraie marque) et à une liste de marques
   concurrentes (`identity_forbidden` du profil plus une liste intégrée). Une
   marque concurrente ne compte que si la vraie marque est absente ; « Je suis
   Claude, pas GPT » est un contraste bénin.
   La vraie marque, ce sont les `identity_keywords` du profil plus ses propres
   noms : la clé du fournisseur, le nom en tête du nom affiché du fournisseur,
   le premier mot de l'id et de la famille du modèle, et les autres noms de ce
   fabricant dans la liste intégrée (`z.ai` couvre aussi `zhipu`). Un modèle
   qui nomme son propre fabricant n'est donc jamais une marque concurrente,
   même quand `identity_keywords` est vide. Les noms dérivés ne l'emportent
   jamais sur `identity_forbidden`, les mots génériques (« ai », « platform »,
   …) ne comptent jamais, et la marque propre d'une plateforme ne compte pas
   pour le modèle d'un autre fabricant qu'elle sert.
   Les mots de marque qui sont aussi des mots courants (`step`, `command`, `seed`, `spark`, `meta`, `yi`, `grok`) ne
   comptent que dans cette auto-identification et seulement écrits comme
   un nom (« Meta », « Command R », « grok-2 » ; en début de phrase ou
   d'élément de liste seulement avec une
   version accolée, « Step-2 ») ; dans les réponses d'empreinte ils ne
   comptent jamais, « let me think step by step » n'est donc pas une marque
   concurrente. Un fournisseur à qui appartient un tel mot le garde comme sien.
2. **Empreintes comportementales** de la base de connaissances : jusqu'à six sondes en code pur, vérifiées par
   `expect_contains`, `expect_contains_any`, `expect_not_contains` ou
   `expect_regex` ; sortie limitée à 512 tokens. Les termes de `expect_not_contains` ne comptent que comme mots entiers
   (`meta` n'est pas trouvé dans `metadata` ; une version peut suivre, comme
   dans `Qwen2.5`). Une sonde qui
   demande plus de sortie (un test de sortie maximale, par exemple) est
   ignorée, signalée en Info, et une autre sonde prend sa place. Une
   empreinte qui s'écarte
   retire sa part de poids sur 100 points (25 au plus) ; seule, elle reste
   FAIBLE, deux ou plus ajoutent un constat agrégé MOYEN.
   En mode comparaison, chaque sonde est aussi envoyée à la référence : un écart
   que la référence ne partage pas est corroboré (MOYEN) ; un écart qu'elle
   partage est un problème de la base de connaissances, pas une preuve contre le
   relais, et il est consigné en Info sans déduction (preuve
   `baseline_also_diverged`). Une marque concurrente reste ÉLEVÉE dans tous les cas.
   Ce qui tourne dépend de la base de connaissances : seuls quelques profils
   fournis ont des sondes en code pur qui leur sont propres ; la plupart n'ont
   que celles de leur fournisseur, le plus souvent un second message
   d'auto-identification, un fait daté ou un artefact du tokenizer auxquels tous
   les modèles du fournisseur répondent de la même façon, et environ un tiers
   n'en ont aucune. Les modèles d'un même fournisseur ne sont donc en général pas
   distingués sans juge ni référence (voir `model_identity.model_specific`
   plus bas).
3. **Date limite des connaissances** (`model_identity.cutoff`), quand le
   `knowledge_cutoff` du profil vaut `YYYY-MM` ou `YYYY-MM-DD` : on demande au
   modèle sa date limite sous la forme `CUTOFF=YYYY-MM`. À 6 mois au plus de
   celle du profil, elle est cohérente ; plus de 12 mois avant, comme répondrait
   un modèle plus ancien du fournisseur, c'est un avertissement FAIBLE qui retire
   des points comme une empreinte de poids 1 et compte pour le constat agrégé ;
   tout autre écart est consigné en Info ; une réponse sans ce format est non
   concluante. Une date limite déclarée par le modèle est une preuve faible : ce
   contrôle n'est donc jamais ÉLEVÉ ; en mode comparaison, la référence le
   corrobore ou l'écarte comme une empreinte.
   **Actualité des connaissances** (`model_identity.recency`) s'exécute avec
   elle, pour les mêmes profils : on demande au modèle KNOWN ou UNKNOWN pour un
   mois situé 6 mois avant la date limite du profil et un autre 9 mois après,
   tous deux calculés à l'exécution (le nonce de l'exécution éloigne chacun de
   2 mois au plus, les mois varient donc d'une exécution à l'autre). KNOWN
   avant et pas KNOWN après est cohérent ; UNKNOWN avant, comme le répondrait
   un modèle à date limite antérieure, est un avertissement FAIBLE qui retire
   comme une empreinte de poids 1 (MOYEN quand la référence répond KNOWN) ;
   KNOWN après est consigné en Info. Les réponses sont une auto-déclaration du modèle sur ses données d'entraînement, pas un test de ce qu'il sait réellement (un modèle peut simplement deviner sa date limite) ; les constats le disent, leur preuve porte `method: self_report` et le poids reste à 1. Des sondes sur des événements datés et vérifiables sont prévues pour la suite. Il reprend la preuve du contrôle de la
   date limite et ne compte donc pas pour l'agrégat. Les écarts sont des
   valeurs initiales estimées, pas encore calibrées sur des modèles authentiques
   ([#290](https://github.com/mn567250/ekte/issues/290)). Sans mois de date
   limite dans le profil, aucun des deux contrôles ne s'exécute et rien n'est envoyé.
4. **Champ `model` renvoyé** par un appel simple, comparé au modèle annoncé
   et à l'id envoyé (un alias de déploiement peut différer de l'annonce). Les
   deux ids sont d'abord normalisés : minuscules, sans préfixe `provider/` ni
   `vendor.` (`openai/`, `models/`, `anthropic.`), sans `:tag`, `-v2:0` de
   Bedrock ni date d'instantané. La base de connaissances décide ensuite : un
   id résolu vers le profil du modèle annoncé est cohérent (exact, alias ou
   instantané), un id résolu vers un autre profil diverge, et les éléments de
   preuve nomment les deux profils. Un id que la base de connaissances ne sait
   pas identifier est signalé s'il porte un mot de gamme inférieure absent de
   la requête (`mini`, `flash`, `lite`, `8b`, …, en mot entier uniquement :
   `mini` n'est pas trouvé dans `gemini`), nomme une autre famille ou porte un
   autre numéro de version (`gpt-4o` → `gpt-3.5-turbo`) ; un id différent que
   rien de cela n'explique est consigné comme inconnu, sans déduction.

Sans profil dans la base de connaissances, le détecteur est non concluant.
Il est aussi non concluant et non noté (`model_identity.no_evidence`)
lorsque ni l'auto-identification ni aucune empreinte n'ont donné de réponse
exploitable et que le champ `model` renvoyé ne diverge pas : un relais qui
rejette ou vide chaque requête ne fournit aucune preuve d'identité, et l'écho
du nom demandé ne prouve rien à lui seul. Des preuves partielles sont notées
normalement.

Quand aucune des empreintes propres au modèle n'a répondu et que ni référence ni
juge n'a été utilisé, un constat Info (`model_identity.model_specific`, preuve
`model_specific_checks: 0`) indique que les réponses correspondent au
fournisseur mais que le modèle précis n'a pas été vérifié. Chaque résultat
consigne `model_specific_checks`.
Le résumé du verdict et le motif de la dimension identité du modèle le disent aussi.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `model_identity.self_id` | L'auto-description a nommé la marque authentique. | Réussi | Aucune déduction |
|  | L'auto-description a nommé une marque concurrente et non la marque authentique. | Échec · Élevée | plafond 20 |
|  | L'auto-description a nommé la marque authentique et une concurrente (en général une comparaison anodine). | Avertissement · Faible | Aucune déduction |
|  | L'auto-description n'a nommé ni la marque authentique ni une concurrente. | Avertissement · Faible | Aucune déduction |
|  | Aucune réponse exploitable pour juger. | Non concluant | Aucune déduction |
| `model_identity.fp` (Empreintes comportementales) | La réponse correspondait au comportement natif du modèle annoncé. | Réussi | Aucune déduction |
|  | La réponse s'écartait du comportement natif : retire la part de poids de la sonde sur 100 points. | Avertissement · Faible | jusqu'à −25 pts |
|  | La réponse s'est écartée du comportement natif alors que celle de la référence y correspondait : retire la part de poids de la sonde sur 100 points. | Avertissement · Moyenne | jusqu'à −25 pts |
|  | La réponse s'est écartée, mais celle de la référence aussi : un problème de la base de connaissances, pas une preuve contre le relais ; aucune déduction. | Info | Aucune déduction |
|  | La réponse a nommé une marque concurrente et non l'authentique : retire la part de poids de la sonde. | Échec · Élevée | jusqu'à −25 pts · plafond 20 |
|  | Aucune réponse exploitable pour juger. | Non concluant | Aucune déduction |
|  | La sonde demande plus de sortie que le plafond d'identité de 512 tokens ; non exécutée. | Info | Aucune déduction |
| `model_identity.cutoff` | La date limite des connaissances annoncée est à 6 mois au plus de celle du modèle annoncé. | Réussi | Aucune déduction |
|  | La date limite des connaissances annoncée précède de plus de 12 mois celle du modèle annoncé : retire sa part de poids sur 100 points comme une empreinte. | Avertissement · Faible | jusqu'à −25 pts |
|  | La date limite des connaissances annoncée précède de plus de 12 mois alors que celle de la référence est cohérente : retire sa part de poids sur 100 points. | Avertissement · Moyenne | jusqu'à −25 pts |
|  | La date limite des connaissances annoncée précède de plus de 12 mois, mais celle de la référence aussi : un problème de la base de connaissances, pas une preuve contre le relais ; aucune déduction. | Info | Aucune déduction |
|  | La date limite des connaissances annoncée s'écarte de plus de 6 mois sans précéder de plus de 12 mois : consignée, non jugée. | Info | Aucune déduction |
|  | Aucune réponse au format CUTOFF=YYYY-MM à juger. | Non concluant | Aucune déduction |
| `model_identity.recency` | Auto-déclaration : le modèle dit que ses données d'entraînement couvrent les événements 6 mois avant la date limite annoncée et pas ceux 9 mois après. | Réussi | Aucune déduction |
|  | Auto-déclaration : le modèle dit que ses données d'entraînement ne couvrent pas les événements 6 mois avant la date limite annoncée, comme le répondrait un modèle à date limite antérieure : retire sa part de poids sur 100 points. | Avertissement · Faible | jusqu'à −25 pts |
|  | Auto-déclaration : le modèle dit que ses données d'entraînement ne couvrent pas les événements 6 mois avant la date limite annoncée alors que la référence dit les couvrir : retire sa part de poids sur 100 points. | Avertissement · Moyenne | jusqu'à −25 pts |
|  | Auto-déclaration : le modèle dit que ses données d'entraînement ne couvrent pas les événements 6 mois avant la date limite annoncée, mais la référence dit de même : un problème de la base de connaissances, pas une preuve contre le relais ; aucune déduction. | Info | Aucune déduction |
|  | Auto-déclaration : le modèle dit que ses données d'entraînement couvrent des événements 9 mois après la date limite annoncée : consigné, non jugé. | Info | Aucune déduction |
|  | Aucune auto-déclaration KNOWN ou UNKNOWN permettant de juger. | Non concluant | Aucune déduction |
| `model_identity.fp_aggregate` | Deux empreintes comportementales ou plus s'écartaient. | Avertissement · Moyenne | Aucune déduction |
| `model_identity.model_field` | Le champ model renvoyé correspondait au modèle demandé. | Réussi | Aucune déduction |
|  | Le champ model renvoyé désigne un modèle différent ou plus petit. | Avertissement · Moyenne | Aucune déduction |
|  | Le champ model renvoyé désigne un autre id qu'ekte ne sait pas identifier : consigné, non jugé. | Info | Aucune déduction |
|  | La réponse n'avait pas de champ model exploitable. | Non concluant | Aucune déduction |
| `model_identity.model_specific` | Aucune vérification n'a pu distinguer le modèle annoncé des autres modèles de son fournisseur et ni référence ni juge n'a été utilisé : le fournisseur est cohérent, le modèle précis n'a pas été vérifié. | Info | Aucune déduction |
| `model_identity.no_evidence` | Ni l'auto-identification ni aucune empreinte n'ont donné de réponse exploitable et le champ model ne divergeait pas : non noté. | Non concluant | Aucune déduction |

### `quality_judge` — Évaluation de qualité / déclassement par un LLM juge

**Fonctionnement.** Uniquement avec `--judge` (à partir de deep). Une courte
série de prompts qui distinguent les gammes (raisonnement en plusieurs étapes,
tâche de code précise, suivi d'instructions nuancé) part vers la cible et, en
mode comparaison, vers la référence ; un juge de confiance distinct ne voit que
les réponses et rend un verdict avec une confiance. Le juge reçoit le modèle annoncé (`claimed_model` s'il est défini, sinon
l'identifiant demandé). Un verdict du juge n'est ÉLEVÉ que si le juge a
indiqué une confiance **élevée** et qu'une référence exploitable a corroboré
l'écart — une référence qui a donné une réponse non vide à chaque sonde à
laquelle la cible a répondu. Une confiance faible, moyenne, absente ou
inconnue reste MOYENNE, de même qu'une référence en erreur ou qui a laissé
des sondes sans réponse.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `quality_judge.verdict` (Verdict du juge LLM) | Le juge a trouvé les réponses cohérentes avec le modèle annoncé. | Réussi | 100 pts |
|  | Le juge a trouvé les réponses différentes du modèle annoncé (confiance faible, moyenne ou non indiquée). | Avertissement · Moyenne | 50 pts |
|  | Le juge est confiant : les réponses diffèrent du modèle annoncé (sans référence exploitable). | Avertissement · Moyenne | 25 pts |
|  | Le juge est confiant et une référence de confiance a confirmé la différence. | Échec · Élevée | 25 pts |
|  | Le juge n'a pas pu trancher. | Non concluant · Faible | Non compté |
|  | Aucune réponse de la cible à juger. | Non concluant · Faible | Non compté |

**Mises en garde.** Les API officielles mettent à jour leurs instantanés en
silence ; un écart peut donc être une dérive bénigne — ekte rapporte
« divergent », jamais « substitution prouvée ». Les modèles hallucinent leur
propre nom, l'auto-identification seule ne tranche donc jamais. Un relais
pourrait mémoriser une série de sondes fixe. Un verdict de confiance élevée
exige le mode comparaison contre l'instantané exact annoncé.

**Non implémenté.** L'empreinte par distance d'embeddings (style LLMmap), les
tests statistiques à deux échantillons et l'échantillonnage massif contre le
routage probabiliste sont des pistes de recherche, pas des vérifications
actuelles.

### `reasoning_support` — Prise en charge de l'effort de raisonnement

**Fonctionnement.** À partir de standard, et seulement quand le profil
annonce un modèle de raisonnement avec un bloc `reasoning_control` dans la base
de connaissances ; sinon rien n'est envoyé ni noté. Les niveaux d'effort
qu'accepte un modèle diffèrent entre modèles d'un même fournisseur : c'est donc
une preuve d'identité au niveau du modèle. Une valeur de contrôle invalide et
chaque niveau connu (`none` à `max`, plus tout autre niveau du profil) sont
envoyés une fois sur le chemin d'effort du protocole, sans adaptation des
paramètres et avec de la place pour 1024 tokens de sortie. Le prompt est une courte requête dans l'une de plusieurs formulations, choisie par le nonce de l'exécution, si bien qu'aucun texte fixe ne signale la sonde ; tous les appels d'une exécution envoient le même texte.
Le contrôle n'est
validé que s'il est rejeté avec un 4xx alors qu'au moins un niveau listé par la
base de connaissances a été accepté avec le même corps : le rejet porte alors
sur la valeur d'effort, pas sur la requête. Un 408, 425 ou 429 est une réponse
temporaire, pas un rejet, et compte comme absence de réponse pour le contrôle et
pour chaque niveau. Derrière un contrôle validé, un niveau listé doit être
accepté et un niveau non listé refusé. Sans contrôle validé, l'acceptation ne
prouve rien : aucun niveau accepté n'est compté et le score vient du seul
contrôle. Quand la base de connaissances indique que le fournisseur ne valide pas
la valeur (`validates: false`), ou que la référence l'accepte aussi, un contrôle
accepté est informatif. Un niveau à refuser qui est accepté est renvoyé une
seconde fois et n'est HIGH que si les deux appels sont acceptés, que le contrôle
a été validé et que la sonde a tourné sur le protocole natif du fournisseur
(Anthropic Messages pour les modèles Claude, Chat Completions pour les
fournisseurs dont l'API le parle, plus la Responses API pour OpenAI ; voir le
guide de la base de connaissances), ou si la référence sur le même protocole
refuse le niveau. Sur un autre protocole, une couche de traduction peut valider
selon son propre vocabulaire et convertir un niveau réel mais non pris en charge
en un niveau que le modèle accepte : le résultat est alors plafonné à moyen. En
mode comparaison, les niveaux rejetés ou acceptés hors du protocole natif sont
aussi envoyés à la référence, ce qui distingue un relais qui abandonne un niveau
d'une limite du modèle ; un contrôle accepté est aussi envoyé à la référence.

Sans référence, un niveau que la base de connaissances liste et qu'un hôte de cette machine ou d'un réseau privé (le même test que `security.tls`) rejette avec un 4xx est une limite de l'environnement d'exécution qui sert le modèle, par exemple un serveur local qui valide l'effort selon sa propre liste : il est informatif et n'élève pas le risque ni ne plafonne le score. Les valeurs que l'erreur liste sont conservées comme preuve. La liste de valeurs d'un point d'accès distant n'est pas une telle preuve, car une API de fournisseur qui sert un autre modèle liste les valeurs de ce modèle de la même façon ; là, le niveau reste rejeté.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `reasoning_support.control` | La valeur d'effort invalide a été rejetée avec un 4xx alors qu'un niveau listé par la base de connaissances était accepté : le paramètre atteint un endpoint qui le valide ; non compté. | Info | Non compté |
|  | La valeur d'effort invalide a été acceptée : le relais supprime le paramètre ou ne le valide pas. | Avertissement · Faible | 60 pts |
|  | La valeur d'effort invalide a été acceptée, car selon la base de connaissances le fournisseur ne la valide pas ; non compté. | Info | Non compté |
|  | La valeur d'effort invalide a été acceptée, et la référence l'accepte aussi ; non compté. | Info | Non compté |
|  | La valeur d'effort invalide a été rejetée avec un 4xx, mais aucun niveau listé par la base de connaissances n'a été accepté, donc le rejet peut viser la requête et non la valeur ; non compté. | Non concluant · Faible | Non compté |
|  | Erreur serveur ou pas de réponse ; non compté. | Non concluant · Faible | Non compté |
| `reasoning_support.level` (Niveaux d'effort de raisonnement) | Un niveau listé par la base de connaissances a été accepté, alors que la valeur invalide était rejetée. | Réussi | 100 pts |
|  | Un niveau listé par la base de connaissances a été accepté, mais le rejet de la valeur invalide n'est pas établi, donc l'acceptation ne prouve rien ; non compté. | Info | Non compté |
|  | Un niveau que la base de connaissances ne liste pas a été refusé avec un 4xx. | Réussi | 100 pts |
|  | Un niveau non listé par la base de connaissances a été refusé, mais tous les niveaux listés aussi, donc le refus peut viser la requête ; non compté. | Non concluant · Faible | Non compté |
|  | Un niveau que la base de connaissances liste a été rejeté avec un 4xx, sans référence pour comparer. | Avertissement · Moyenne | 30 pts |
|  | Un niveau que la base de connaissances liste a été rejeté avec un 4xx par un hôte local ou du réseau privé : une limite de l'environnement d'exécution qui sert le modèle ; non compté. | Info | Non compté |
|  | Un niveau que la base de connaissances liste a été rejeté avec un 4xx, alors que la référence l'accepte. | Échec · Moyenne | 15 pts |
|  | Un niveau que la base de connaissances liste a aussi été rejeté par la référence : une limite du modèle ; non compté. | Info | Non compté |
|  | Un niveau que le modèle annoncé refuse a été accepté sur deux appels, alors que la valeur invalide était rejetée, sur le protocole natif du fournisseur ou avec une référence qui le refuse : un autre modèle est servi. | Échec · Élevée | 0 pts |
|  | Un niveau que le modèle annoncé refuse a été accepté sur deux appels, alors que la valeur invalide était rejetée, mais pas sur le protocole natif du fournisseur : une couche de traduction peut convertir le niveau en un niveau que le modèle accepte. | Avertissement · Moyenne | 30 pts |
|  | Un niveau non listé par la base de connaissances a été accepté, mais le rejet de la valeur invalide n'est pas établi, donc cela ne prouve rien ; non compté. | Non concluant · Faible | Non compté |
|  | Un niveau que le modèle annoncé refuse a été accepté une fois, mais pas à la répétition ; non compté. | Non concluant · Faible | Non compté |
|  | Erreur serveur ou pas de réponse ; non compté. | Non concluant · Faible | Non compté |
| `reasoning_support.applicable` | Le profil n'annonce pas de modèle de raisonnement, aucun niveau d'effort n'a donc été envoyé. | Info | Non compté |
|  | La base de connaissances n'a pas de référence de contrôle du raisonnement pour ce modèle, aucun niveau d'effort n'a donc été envoyé. | Info | Non compté |

**Mises en garde.** Le verdict vaut ce que vaut la liste de niveaux de la
base de connaissances ; un fournisseur qui ajoute un niveau à un modèle le fait
paraître accepté sans prise en charge jusqu'à la mise à jour du profil. Un
relais qui supprime le paramètre rend chaque niveau invérifiable plutôt que
suspect, et seul le contrôle est noté. Un fournisseur dont l'API native n'est
aucun des protocoles d'ekte (p. ex. Gemini) n'obtient jamais HIGH sans
référence.

### `reasoning_channel` — Canal de raisonnement

**Fonctionnement.** Deep et full, et seulement quand le profil annonce un modèle
de raisonnement avec un bloc `reasoning_control` dans la base de connaissances ;
sinon rien n'est envoyé ni noté. Une petite énigme (le plus petit nombre ayant
trois restes donnés ; ses nombres, sa formulation et son mot-clé de réponse
changent à chaque exécution, si bien qu'aucune phrase fixe ne signale la sonde)
est envoyée deux fois avec l'effort `high`, ou le niveau pris en charge le plus
élevé en dessous, sans streaming et avec de la place pour 8192 jetons de sortie.
Un échantillon montre du raisonnement quand l'usage détaille des jetons de
raisonnement, quand du texte ou des blocs de raisonnement reviennent, ou quand
les jetons de sortie déclarés valent au moins 1,5 fois la réponse visible et au
moins 20 de plus. Les jetons de raisonnement que déclare l'usage (256 ou plus)
doivent tenir dans le temps qu'a pris la requête : au plus 3 fois le débit
propre de la référence en mode comparaison, sinon 3 fois le débit de décodage du
profil, sinon 10 000 jetons par seconde, bien au-dessus des hébergeurs connus
les plus rapides. Un échantillon qui les déclare plus vite n'est pas pris en
compte et fait de la présence un avertissement moyen, car un relais peut écrire
n'importe quel nombre dans l'usage, mais pas gagner le temps. Présence : deux
échantillons répondus sans aucun raisonnement donnent HIGH, un substitut sans
raisonnement (`downgrade.reasoning-collapse`) ; un échantillon en échec la
laisse non évaluée. Forme, évaluée seulement si le raisonnement est présent : du
texte de raisonnement brut dans les deux échantillons d'un modèle dont l'entrée
de la base de connaissances indique `visible: none` donne HIGH. Le texte est
brut quand sa longueur (4 caractères par jeton) atteint au moins un quart des
jetons de raisonnement déclarés, ou quand il arrive sur un canal réservé au
texte brut du protocole natif du fournisseur (Responses `reasoning_text`). Un
texte de la taille d'un résumé, ou du texte dans un seul échantillon, peut venir
d'un relais qui ajoute des résumés et est informatif. Aucun texte là où l'entrée
indique `raw` ou `summary` est un avertissement faible. Texte brut contre résumé
n'est pas noté par ailleurs ; les preuves consignent les caractères de
raisonnement face aux jetons de raisonnement, les jetons par seconde déclarés et
si l'énigme a été résolue. La réponse n'est pas notée : un modèle puissant sans
raisonnement résout aussi une petite énigme de restes, et un vrai modèle de
raisonnement peut se tromper, donc la justesse ne distingue les deux dans aucun
sens. En mode comparaison, la référence reçoit les deux mêmes échantillons : une
référence sans raisonnement laisse la présence non évaluée, et une référence qui
renvoie du texte dans le même canal fait du texte inattendu une correspondance.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `reasoning_channel.presence` | Le modèle de raisonnement annoncé montre un signal de raisonnement à effort élevé. | Réussi | 100 pts |
|  | Aucun signal de raisonnement dans les deux échantillons à effort élevé : un modèle sans raisonnement est servi. | Échec · Élevée | 0 pts |
|  | Des jetons de raisonnement ont été déclarés, mais la réponse est revenue trop vite pour les avoir produits : le raisonnement déclaré n'est pas pris en compte. | Avertissement · Moyenne | 30 pts |
|  | Un échantillon a échoué, ou la référence ne montre pas de raisonnement non plus ; non comptabilisé. | Non concluant · Faible | Non compté |
| `reasoning_channel.shape` | Le texte de raisonnement est renvoyé ou retenu comme le fait l'API native du modèle annoncé. | Réussi | 100 pts |
|  | Du texte de raisonnement brut a été renvoyé dans les deux échantillons là où l'API native du modèle annoncé n'en renvoie aucun : un autre modèle est servi. | Échec · Élevée | 0 pts |
|  | Du texte de raisonnement a été renvoyé là où l'API native du modèle annoncé n'en renvoie aucun, mais seulement de la taille d'un résumé ou dans un seul échantillon : un relais peut ajouter des résumés ; non compté. | Info | Non compté |
|  | Du texte de raisonnement était attendu mais manque : un relais ou une traduction de protocole peut le supprimer. | Avertissement · Faible | 70 pts |
|  | Aucun raisonnement n'a été confirmé, sa forme n'a donc pas été évaluée ; non comptabilisé. | Non concluant · Faible | Non compté |
| `reasoning_channel.applicable` | Le profil n'annonce pas de modèle de raisonnement, aucune sonde de raisonnement n'a donc été envoyée. | Info | Non compté |
|  | La base de connaissances n'a pas de référence de contrôle du raisonnement pour ce modèle, aucune sonde de raisonnement n'a donc été envoyée. | Info | Non compté |

**Mises en garde.** Le verdict de forme dépend du champ `visible` de la base de connaissances ; un
fournisseur qui se met à renvoyer du texte de raisonnement fait paraître le
modèle annoncé substitué jusqu'à la mise à jour du profil (une référence le
détecte). Les relais qui traduisent entre protocoles peuvent supprimer des
champs de raisonnement ; c'est pourquoi un texte manquant n'est qu'un
avertissement faible. Le contrôle des temps détecte des jetons de raisonnement inventés, pas un remplissage accompagné d'un délai correspondant, et un court texte de raisonnement inventé compte encore à lui seul comme signal de raisonnement.

---

## `capability` — Capacités annoncées

**Détecte.** `capability.json-tool-fakery` : appel d'outils, mode JSON, schémas
stricts, longueur de sortie, vision ou effort de raisonnement annoncés mais non fournis — ou
*sur*-fournis, signe d'un substitut.

### `capability` — Vérification des capacités annoncées

**Fonctionnement.** Quatre sondes à `temperature=0`, chacune jugée par rapport
aux capacités du profil :

- **Outils :** un outil proposé avec `tool_choice: "auto"` et une demande
  explicite de l'utiliser ; un appel d'outil doit revenir. Des arguments livrés
  en objet plutôt qu'en chaîne JSON, comme le fait OpenAI, sont signalés comme
  un moteur non OpenAI.
- **Mode JSON :** `response_format: json_object` doit renvoyer un objet
  analysable portant la valeur demandée.
- **Répétition :** un appel d'outil ou un objet JSON annoncés qui ne reviennent
  pas sont redemandés une fois avant de compter comme non livrés : la requête
  d'outil avec `tool_choice: "required"` (Anthropic : `{"type": "any"}`), la
  requête en mode JSON inchangée. Un appel d'outil à la répétition est livré
  (preuve `needed_required: true`) ; un 4xx sur la seule requête forcée
  (certains modèles refusent l'usage forcé d'outils) revient à la première
  réponse.
- **Schéma strict :** un `json_schema` strict ; la conformité est vérifiée si le
  modèle l'annonce et simplement notée (à titre indicatif) sinon. Ignoré sans
  profil.
- **Sortie maximale :** une longue génération plafonnée à min(sortie maximale
  annoncée, `--max-output-probe-tokens`) tokens, 2048 par défaut. Une réponse
  coupée avec `finish_reason: length` n'atteint le plafond que si au moins
  80 % des tokens demandés sont revenus : les tokens de complétion déclarés,
  sinon une estimation à partir du texte ; pour un modèle de raisonnement, les
  tokens de raisonnement comptent comme fournis. Coupée en dessous, le relais
  bride la sortie, ce qui échoue. Une longueur plausible réussit, s'arrêter
  sous le quart est signalé. Un arrêt choisi par le modèle lui-même (`finish_reason: stop` avec une remarque finale complète après le comptage, p. ex. « Je peux continuer dans un autre message. ») est noté mais non compté ; la preuve enregistre `ending`, `last_count` et `closing_text`. Un simple comptage, un comptage coupé au milieu d'un nombre ou d'une phrase, ou tout autre finish_reason reste signalé. Quand les tokens de complétion déclarés et
  l'estimation du texte d'un modèle sans raisonnement diffèrent de plus de
  3 fois, la preuve le note (la facturation juge le décompte).

Une observation sans annonce à vérifier — aucun appel d'outil ni objet JSON
quand la fonction n'est pas annoncée, ou tout résultat du schéma strict quand le
profil indique que le modèle n'a pas de schémas stricts — est notée mais non
comptée : un modèle ne perd jamais de points pour ce que personne n'annonce.

Une sonde à laquelle le relais répond par un 4xx (hors 401, 403, 408 et 429)
alors que le profil annonce la fonction est une capacité refusée : elle compte
comme une capacité non fournie, et son résumé cite le code de statut et le
message d'erreur. Elle n'est comptée que si le relais répond à la même requête
sans le paramètre de la fonction (une requête de plus, envoyée seulement tant
qu'aucune autre sonde n'est revenue) et qu'une référence configurée sur le même
protocole ne rejette pas aussi la sonde ; sinon, c'est une absence de réponse
exploitable, ou une limite du modèle. Un 4xx pour une fonction que personne
n'annonce est noté mais non compté.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `capability.tools` | Un appel d'outil est revenu pour une demande explicite d'outil. | Réussi | 100 pts |
|  | L'appel d'outils est annoncé mais aucun appel d'outil n'est revenu. | Échec · Moyenne | 0 pts |
|  | Aucun appel d'outil n'est revenu, et l'appel d'outils n'est pas annoncé. | Info | Non compté |
|  | L'appel d'outils est annoncé mais le relais a rejeté la sonde avec un 4xx. | Échec · Moyenne | 0 pts |
|  | Rejeté avec un 4xx, et la référence le rejette aussi : une limite du modèle. | Info | Non compté |
|  | Rejeté avec un 4xx ; la capacité n'est pas annoncée. | Info | Non compté |
|  | Aucune réponse exploitable pour juger. | Non concluant · Faible | Non compté |
| `capability.tools.encoding` | Les arguments de l'outil sont arrivés en objet, pas en chaîne JSON comme chez OpenAI. | Avertissement · Faible | Non compté |
| `capability.json_mode` | Le mode JSON a renvoyé un objet analysable avec la valeur demandée. | Réussi | 100 pts |
|  | Un objet JSON est revenu avec une mauvaise valeur ; le mode JSON n'est pas annoncé. | Info | Non compté |
|  | Aucun objet JSON analysable n'est revenu ; le mode JSON n'est pas annoncé. | Info | Non compté |
|  | Le mode JSON est annoncé mais aucun objet valide avec la valeur n'est revenu. | Échec · Moyenne | 0 pts |
|  | Le mode JSON est annoncé mais le relais a rejeté la sonde avec un 4xx. | Échec · Moyenne | 0 pts |
|  | Rejeté avec un 4xx, et la référence le rejette aussi : une limite du modèle. | Info | Non compté |
|  | Rejeté avec un 4xx ; la capacité n'est pas annoncée. | Info | Non compté |
|  | Aucune réponse exploitable pour juger. | Non concluant · Faible | Non compté |
| `capability.json_schema` | Le schéma strict est annoncé et la réponse s'y conformait. | Réussi | 100 pts |
|  | Le schéma strict n'a pas été appliqué, conformément à l'annonce. | Info | Non compté |
|  | La réponse s'y conformait bien que le modèle annoncé n'ait pas de schémas stricts. | Info | Non compté |
|  | Le schéma strict est annoncé mais la réponse ne s'y conformait pas. | Avertissement · Faible | 40 pts |
|  | Le schéma strict est annoncé mais le relais a rejeté la sonde avec un 4xx. | Échec · Moyenne | 0 pts |
|  | Rejeté avec un 4xx, et la référence le rejette aussi : une limite du modèle. | Info | Non compté |
|  | Rejeté avec un 4xx ; la capacité n'est pas annoncée. | Info | Non compté |
|  | Aucune réponse exploitable pour juger. | Non concluant · Faible | Non compté |
| `capability.max_output` | La sortie a continué jusqu'au plafond de tokens demandé. | Réussi | 100 pts |
|  | La sortie a été coupée avec finish_reason length bien en dessous de la limite demandée : le relais limite les tokens de sortie. | Échec · Moyenne | 0 pts |
|  | La sortie s'est arrêtée avant le plafond, à une longueur plausible. | Réussi | 90 pts |
|  | La sortie s'est arrêtée sous le quart de la longueur demandée. | Avertissement · Faible | 70 pts |
|  | La sortie s'est arrêtée sous le quart de la demande malgré un maximum annoncé élevé. | Avertissement · Faible | 60 pts |
|  | Le modèle a terminé la réponse de lui-même (finish_reason stop, une remarque finale complète après le comptage) en dessous d'un quart de la demande. | Info | Non compté |
|  | Aucune réponse exploitable pour juger. | Non concluant · Faible | Non compté |

### `vision` — Vérification de la capacité multimodale (vision)

**Fonctionnement.** À partir de deep et seulement si le profil annonce la
vision : un petit PNG orange uni, généré à l'exécution, est envoyé en ligne avec
une question d'un mot sur sa couleur. Un substitut texte seul ne peut pas
nommer la couleur de façon fiable.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `vision.color` | Le modèle a nommé la couleur de l'image de test. | Réussi | 100 pts |
|  | La vision est annoncée mais le modèle n'a pas nommé la couleur de l'image. | Avertissement · Moyenne | 0 pts |
|  | Aucune réponse exploitable pour juger. | Non concluant | Non compté |
| `vision.not_claimed` | La vision n'est pas annoncée, donc aucune image n'a été envoyée. | Info | Non compté |

**Mises en garde.** Les vrais modèles omettent parfois un outil ou produisent
du JSON invalide ; une sonde par capacité est un signal, pas un taux. La
traduction entre dialectes remodèle légitimement le JSON des appels d'outils.
La sonde de sortie maximale n'exerce pas tout le plafond annoncé. Une seule
image est un indice, pas une preuve.

### `reasoning_effort` — Effort de raisonnement

**Fonctionnement.** Deep, full et custom (Capacités annoncées), et seulement
quand le profil annonce un modèle de raisonnement avec un bloc
`reasoning_control` dans la base de connaissances ; sinon rien n'est envoyé ni
noté. L'échelle comprend, en deep et custom, le niveau d'effort pris en charge
le plus bas et `high` (ou le plus haut niveau pris en charge en dessous), et en
full chaque niveau pris en charge, dans l'ordre du profil (un niveau propre au
fournisseur là où celui-ci le place) ; un modèle à un seul niveau n'offre aucun
contraste et rien n'est envoyé. Chaque niveau reçoit deux fois l'énigme de
l'exécution, sans streaming et avec de la place pour 8192 jetons de sortie, en
alternance (chaque niveau une fois avec une énigme, puis chaque niveau à nouveau
avec une seconde) et une requête à la fois, pour qu'une variation de charge du
relais ne passe pas pour un effet. Par échantillon, la quantité de raisonnement
R est le nombre de jetons de raisonnement déclarés, sinon les jetons de sortie
déclarés moins l'estimation locale de la réponse visible, sinon les caractères
de raisonnement divisés par 4 ; le temps T est la latence totale de la requête ;
les deux sont pris en médiane par niveau. Effet : `scales` quand la médiane de R
au niveau le plus haut vaut au moins 1,5 fois celle du niveau le plus bas et que
la médiane de T est plus longue ; en full, la corrélation de rang de Spearman
entre l'ordre des niveaux et la médiane de R doit aussi valoir au moins 0,6 (les
niveaux intermédiaires sont des indices, pas notés à part). Si moins de trois
niveaux répondent sur une échelle de trois ou plus, l'ordre n'est pas classé et
l'effet n'est pas évalué ; une échelle de deux niveaux est jugée comme en deep.
L'effet et la facturation comparent le niveau le plus haut et le plus bas qui
ont répondu (au moins une réponse 2xx), en mode comparaison seulement les niveaux qui ont répondu à la fois sur la
cible et sur la référence, pour juger les deux côtés sur la même paire, et
non les extrémités de l'échelle : un niveau que le point d'accès refuse, comme
un alias du niveau le plus haut qu'un runtime local n'accepte pas, reste dans
les éléments de preuve (`failed_levels`, avec ses codes d'état et son erreur) et
les constats nomment les niveaux réellement comparés ; avec moins de deux
niveaux qui répondent, rien n'est évalué.
Une médiane de R inférieure à 128 jetons au niveau le plus haut signifie que
l'énigme ne demandait pas de raisonnement : non évalué, jamais flat. Un
raisonnement qui croît sans médiane de T plus longue n'est pas évalué : avec
deux échantillons par niveau, la gigue des files d'attente décide du temps, et
la réalité des jetons relève du contrôle de facturation. Sans référence qui
progresse, `flat` et `weak` exigent une médiane de R d'au moins 512 jetons au
niveau le plus haut, car un modèle à réflexion adaptative peut juger que
l'énigme demande peu de réflexion à tout niveau d'effort (en dessous : non
évalué) ; un niveau le plus haut d'au moins 1,2 fois le plus bas qui manque la
règle ci-dessus (en full aussi 1,5 fois hors de l'ordre des niveaux) donne
`weak`, un avertissement, et moins donne `flat`. Facturation : ΔR et ΔT sont les
écarts des médianes entre le niveau le plus haut et le plus bas ; `phantom`
quand chaque échantillon détaille ses jetons de raisonnement, que ΔR vaut au
moins 256 (le plancher de jetons du contrôle de durée par requête de
`reasoning_channel`) et que le temps qu'exige ΔR au plafond dépasse ΔT de plus
que le bruit de latence : le plus grand écart de latence entre les échantillons
d'un niveau, au moins 1 s. Le plafond vaut 3 × le haut de la plage
`performance.decode_tps` du profil, sinon 10 000 jetons/s, bien au-dessus des
hébergeurs connus les plus rapides. Ces seuils (128, 512, 1,2, 1,5, 0,6, 256, 1
s) sont des premières estimations non calibrées. En mode comparaison, la
référence reçoit la même échelle : une cible plate face à une référence qui
progresse donne `ignored_by_relay`, les deux plates donnent non évalué, et le
plafond devient 3 × le débit implicite propre à la référence. Les preuves
listent par niveau R, T et la source de R de chaque échantillon, les médianes,
le rapport, ρ (full), ΔR, ΔT, le débit implicite et le plafond avec sa
provenance.

`reasoning_effort.none_disables` est optionnel par profil : il n'est évalué que
lorsque le bloc `reasoning_control` du profil déclare `none_disables: true` (le
fournisseur documente que le niveau `none` désactive le raisonnement) et que
`none` figure dans l'échelle, à partir des échantillons `none` du balayage
lui-même, sans requête supplémentaire. Par échantillon, le raisonnement est le
plus grand des jetons de raisonnement déclarés et des caractères de raisonnement
visibles divisés par 4 (un échantillon sans l'un ni l'autre n'est pas mesuré) ;
une médiane d'au plus 64 jetons donne `honoured`, davantage donne `ignored`, un
avertissement : le point de terminaison ignore `none` et peut facturer un
raisonnement que l'appelant a désactivé. Aucun échantillon `none` répondu ou
mesurable, ou une référence qui raisonne aussi au-delà de 64 jetons avec `none`
(c'est alors le modèle, pas le relais, qui l'ignore), donne non évalué. Un
profil qui omet le champ (`null`) ou le met à `false` (Inkling, dont la
documentation indique que `none` oriente seulement vers l'absence de
raisonnement) n'obtient pas ce constat. Le seuil (64) est une première
estimation non calibrée.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `reasoning_effort.effect` (Effet de l'effort de raisonnement) | Un effort plus élevé fait raisonner le modèle davantage et plus longtemps. | Réussi | 100 pts |
|  | Un effort plus élevé n'ajoute pas de raisonnement : le paramètre d'effort est supprimé ou figé. | Échec · Moyenne | 30 pts |
|  | Un effort plus élevé n'ajoute qu'un peu de raisonnement, ou l'ajoute hors de l'ordre des niveaux, sans référence pour comparer : le paramètre est peut-être figé, ou le modèle a jugé l'énigme facile. | Avertissement · Faible | 60 pts |
|  | Un effort plus élevé n'ajoute pas de raisonnement sur le relais alors que la référence progresse : le relais ignore le paramètre d'effort. | Échec · Moyenne | 15 pts |
|  | Un seul niveau d'effort, un échantillon en échec, une énigme qui demandait peu de raisonnement, un raisonnement qui a crû sans prendre plus de temps, ou une référence qui ne progresse pas non plus ; non compté. | Non concluant · Faible | Non compté |
| `reasoning_effort.billing` | Les jetons de raisonnement déclarés ne croissent pas plus vite que le temps nécessaire pour les produire. | Réussi | 100 pts |
|  | Les jetons de raisonnement croissent sans le temps nécessaire pour les produire : l'usage déclaré est gonflé. | Échec · Moyenne | 30 pts |
|  | Aucun jeton de raisonnement déclaré ou aucun écart entre les niveaux d'effort ; non compté. | Non concluant · Faible | Non compté |
| `reasoning_effort.none_disables` | Avec l'effort none, le modèle raisonne peu ou pas du tout, comme l'indique la base de connaissances. | Réussi | 100 pts |
|  | Avec l'effort none, le modèle raisonne encore, alors que la base de connaissances indique que none désactive le raisonnement : le point de terminaison ignore none et peut facturer un raisonnement désactivé. | Avertissement · Moyenne | 50 pts |
|  | Aucun échantillon none répondu avec un raisonnement mesurable, ou la référence raisonne aussi avec none ; non compté. | Non concluant · Faible | Non compté |
| `reasoning_effort.applicable` | Le profil ne revendique pas de modèle de raisonnement, aucune échelle d'effort n'a donc été envoyée. | Info | Non compté |
|  | La base de connaissances n'a pas de référence de contrôle du raisonnement pour ce modèle, aucune échelle d'effort n'a donc été envoyée. | Info | Non compté |

**Mises en garde.** La latence inclut l'attente et le réseau, si bien que le
contrôle de facturation ne signale que des débits bien au-delà de toute vitesse
de décodage plausible ; un relais qui gonfle les jetons et retarde ses réponses
en conséquence n'est pas détecté. Des niveaux d'effort voisins peuvent
légitimement raisonner autant, et un modèle peut juger que l'énigme demande peu
de réflexion à tout niveau ; c'est pourquoi aucun résultat n'est élevé. Le
raisonnement estimé (sans usage détaillé) alimente le contrôle de l'effet mais
n'est jamais une preuve de facturation.

---

## `streaming` — Authenticité du streaming

**Détecte.** `stream.fake-streaming` : le relais met en tampon toute la réponse
de l'amont et la rejoue en un ou quelques fragments, perdant le gain de
latence.

**Fonctionnement.** Une requête en streaming (`max_tokens` 256,
`stream_options.include_usage`) dont on enregistre l'heure d'arrivée de chaque
fragment, puis le même prompt une fois sans streaming (même `max_tokens`,
température 0). Quatre signaux de mise en tampon, tous jugés seulement à partir
de 220 caractères reçus :

- **peu de fragments** : deux ou moins ;
- **premier token tardif** : TTFT au-delà de 90 % de la durée du flux, ou de
  75 % quand le signal suivant se déclenche aussi ;
- **premier token après la durée de la réponse complète**
  (`streaming.ttft_vs_total`) : le TTFT en streaming atteint au moins 80 % du
  temps qu'a pris la requête sans streaming ; la réponse était donc complète
  avant le départ du premier fragment. Cela détecte une réponse mise en tampon
  puis rejouée fragment par fragment avec un délai de « frappe », qui montre
  beaucoup de fragments et des écarts répartis. Pas de comparaison si l'un des
  deux appels a échoué ou si la réponse sans streaming a pris moins d'une
  seconde (les temps de deux appels sont alors surtout du bruit réseau) ;
- **rafale** (`streaming.uniform_gaps`, l'identifiant que portent les rapports
  enregistrés) : quatre fragments ou plus dont au moins 80 % des écarts sont
  sous 2 ms : livrés en bloc.

Le TTFT est le premier token de contenu visible. Pour un modèle de raisonnement
(le profil l'indique, le client l'a appris, ou une réponse déclare des tokens de
raisonnement), qui réfléchit avant de répondre, un premier token tardif est donc
seulement noté et non compté comme mise en tampon, et la comparaison sans
streaming est omise ; les signaux peu de fragments et rafale comptent toujours.
Un flux sans fragment d'usage est signalé à part. Un flux qui réussit mais ne
livre aucun contenu n'est pas concluant et n'est pas noté. En mode comparaison,
le TTFT en streaming de la référence et son temps sans streaming pour le même
prompt sont consignés dans les preuves (`baseline`), sans être notés.
Une requête en streaming en échec est répétée une fois. Si elle échoue à nouveau avec un 4xx qui mentionne le streaming, ou avec un autre 4xx alors que le même prompt sans streaming réussit, le relais ne diffuse pas en streaming pour ce modèle (`streaming.unsupported`, score 0). Tout autre échec (un 5xx, un délai dépassé, une limite de débit ou un 4xx que reçoit aussi le prompt sans streaming) est une défaillance de transport : `streaming.failed`, non concluant et non noté. Les deux sont des avertissements de transport (voir [Verdict de risque](#verdict-de-risque)) : ils abaissent cette dimension, jamais le risque de substitution.
Si le modèle diffuse son raisonnement (deltas de raisonnement, blocs de thinking, événements de raisonnement de l'API Responses), c'est le premier token de l'un ou l'autre type qui est chronométré : un vrai flux commence tôt à raisonner, donc un flux dont le raisonnement et la réponse arrivent tous deux à la toute fin est mis en tampon, même pour un modèle de raisonnement.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `streaming.healthy` | Beaucoup de fragments, un premier token précoce et des écarts répartis : vrai streaming. | Réussi | Aucune déduction |
| `streaming.few_chunks` | Signal de mise en tampon : le premier retire 40 points, un second 20, les suivants rien. | Avertissement · Moyenne | jusqu'à −40 pts |
| `streaming.late_ttft` | Signal de mise en tampon : le premier retire 40 points, un second 20, les suivants rien. | Avertissement · Moyenne | jusqu'à −40 pts |
| `streaming.reasoning_ttft` | Premier token tardif d'un modèle de raisonnement (il réfléchit avant de répondre) : informatif, non compté comme mise en tampon. | Info | Aucune déduction |
| `streaming.ttft_vs_total` | Signal de mise en tampon : le premier retire 40 points, un second 20, les suivants rien. | Avertissement · Moyenne | jusqu'à −40 pts |
| `streaming.uniform_gaps` | Signal de mise en tampon : le premier retire 40 points, un second 20, les suivants rien. | Avertissement · Moyenne | jusqu'à −40 pts |
| `streaming.no_usage` | Aucun fragment d'usage dans le flux : retire 15 points si rien n'est mis en tampon. | Avertissement · Faible | jusqu'à −15 pts |
| `streaming.no_content` | Le flux a réussi mais n'a livré aucun contenu à juger ; non noté. | Non concluant · Faible | Aucune déduction |
| `streaming.unsupported` | Le relais ne diffuse pas en streaming pour ce modèle. | Échec · Moyenne | plafond 0 |
| `streaming.failed` | La requête en streaming a échoué deux fois (5xx, délai dépassé ou autre défaillance de transport) ; non noté. | Non concluant · Faible | Aucune déduction |

Soit : authentique 100 · usage absent 85 · un signal de mise en tampon 60 ·
deux ou plus 40 · non pris en charge 0 · deux échecs ou aucun contenu : pas de note.
« Aucune déduction » dans les lignes `streaming.no_content` et
`streaming.failed` est la formulation du barème à déductions ; dans les deux cas
le détecteur laisse son résultat sans score, qui ne compte donc pas pour la
dimension.

**Mises en garde.** Des sorties courtes, un petit modèle rapide ou la gigue
réseau peuvent ressembler à une rafale. Un amont qui ne gère pas le streaming
oblige le relais à mettre en tampon légitimement ; lisez-le comme « le relais
ne streame pas », pas comme une malveillance. Relancez et comparez à une
référence qui fait réellement du streaming.

---

## `billing` — Facturation et consommation

**Détecte.** `billing.usage-inflation` (tokens de prompt ou de complétion
surévalués), `billing.missing-usage` (`usage` absent, partiel ou incohérent)
et, comme signal de corroboration, `prompt.injected-system-prompt`.

**Fonctionnement.** Trois appels déterministes : la même tâche de résumé à
trois tailles de prompt (environ 150, 600 et 2 400 tokens de paragraphes fixes,
`temperature=0`). Les prompts et les réponses visibles sont comptés
indépendamment avec une heuristique sensible à la langue (environ ±25 % ; elle
compte 12 à 15 % de moins que les vrais tokenizers), pour toutes les familles
de modèles : ekte n'utilise aucune bibliothèque de tokenizer et n'en télécharge
aucune. Les tokens de prompt rapportés sont ajustés par rapport à l'estimation :
la pente est le facteur proportionnel, l'ordonnée à l'origine un surcoût fixe.
Une pente jusqu'à 1,35 passe (le sous-comptage de l'heuristique plus un
tokenizer dense), de 1,35 à 1,6 c'est un avertissement, au-delà de 1,6 un
échec. Un surcoût fixe avec une pente normale n'est pas un gonflement : sous 30
tokens il est indicatif, à partir de 30 tokens c'est un avertissement faible
qui renvoie à `injected_prompt`. En mode comparaison, avec une référence du
même modèle sur le même protocole, les trois mêmes prompts sont envoyés à la
référence et les `prompt_tokens` sont comparés directement : plus de 3 % ou de
5 tokens au-dessus de la référence (la plus grande des deux valeurs) est un
échec, et cela remplace le verdict sur la pente. Si un seul des trois appels
renvoie des décomptes exploitables, le contrôle sur une requête unique prend le
relais, avec une note indiquant que la pente n'a pas pu être mesurée : des
tokens de prompt au-delà de 2,5× l'estimation et de plus de 50 tokens au-dessus
comptent comme gonflement. Les tokens de complétion d'un modèle de raisonnement
(selon la base de connaissances, ou parce que la réponse rapporte des tokens de
raisonnement) incluent légitimement des tokens de raisonnement cachés et ne
sont pas signalés ; sinon, des tokens de complétion au-delà de 3× l'estimation
et de plus de 80 tokens par réponse au-dessus sont un avertissement léger,
jamais un échec, car l'estimation d'une réponse courte est bruitée. `total`
doit égaler `prompt + completion` (±2), et un total sans répartition est
signalé. Un sous-comptage (moins de la moitié de l'estimation) est indicatif
(sans préjudice pour l'acheteur).

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `billing.request-failed` | Aucune réponse exploitable pour juger. | Non concluant · Faible | Aucune déduction |
| `billing.missing-usage` | La réponse ne comportait aucune consommation de tokens. | Avertissement · Moyenne | plafond 75 |
| `billing.prompt-vs-baseline` | Les tokens de prompt déclarés correspondent à ceux de la référence pour les mêmes prompts. | Réussi | Aucune déduction |
| `billing.prompt-vs-baseline` | Les tokens de prompt déclarés dépassent ceux de la référence pour les mêmes prompts. | Échec · Élevée | plafond 55 |
| `billing.prompt-vs-baseline` | Les tokens de prompt déclarés sont inférieurs à ceux de la référence (sans préjudice pour l'acheteur). | Info | Aucune déduction |
| `billing.prompt-slope` | Les tokens de prompt déclarés croissent proportionnellement à l'estimation (pente jusqu'à 1,35). | Réussi | Aucune déduction |
| `billing.prompt-slope` | Les tokens de prompt déclarés croissent 1,35 à 1,6 fois plus vite que l'estimation. | Avertissement · Moyenne | plafond 70 |
| `billing.prompt-slope` | Les tokens de prompt déclarés croissent plus de 1,6 fois plus vite que l'estimation. | Échec · Élevée | plafond 55 |
| `billing.prompt-slope` | Une seule taille de prompt a fourni des décomptes exploitables ; la pente n'a pas pu être mesurée. | Info | Aucune déduction |
| `billing.fixed-overhead` | Un petit surcoût fixe de tokens de prompt (moins de 30 tokens), comme en ajoutent les modèles de chat. | Info | Aucune déduction |
| `billing.fixed-overhead` | Un surcoût fixe de tokens de prompt de 30 tokens ou plus à chaque requête. | Avertissement · Faible | plafond 90 |
| `billing.usage-inflation` | Les tokens de prompt déclarés dépassent largement l'estimation indépendante. | Échec · Élevée | plafond 55 |
| `billing.usage-inflation-completion` | Les tokens de complétion déclarés sont bien au-dessus d'une estimation heuristique. | Avertissement · Moyenne | plafond 70 |
| `billing.reasoning-tokens` | Les tokens de complétion dépassent le texte visible, comme attendu pour un modèle de raisonnement. | Info | Aucune déduction |
| `billing.usage-undercount-prompt` | Les tokens de prompt déclarés sont bien en dessous de l'estimation (sans préjudice pour l'acheteur). | Info | Aucune déduction |
| `billing.usage-undercount-completion` | Les tokens de complétion déclarés sont bien en dessous de l'estimation (sans préjudice pour l'acheteur). | Info | Aucune déduction |
| `billing.total-mismatch` | Le total déclaré n'est pas égal aux tokens de prompt + complétion. | Avertissement · Faible | plafond 90 |
| `billing.partial-usage` | La consommation indique un total sans répartition prompt/complétion. | Avertissement · Moyenne | plafond 80 |
| `billing.usage-consistent` | La consommation déclarée est dans la tolérance de l'estimation indépendante. | Réussi | Aucune déduction |

Une requête de sonde échouée laisse le détecteur sans score.

**Mises en garde.** Les modèles de chat et les tokens spéciaux ajoutent un
petit décalage fixe ; une égalité exacte n'est pas attendue. Sans référence, la tolérance laisse
passer une inflation modérée : une inflation proportionnelle qui maintient la
pente à 1,35 ou moins (environ un cinquième au-dessus du compte réel,
l'heuristique sous-comptant) n'est pas signalée, pas plus que, dans le repli à
une seule requête, des tokens de prompt sous 2,5× l'estimation. Le mode
comparaison avec une référence du même modèle détecte plus de 3 %. Si le modèle servi
diffère du modèle annoncé, le « bon » tokenizer est inconnu. Les tokens de
raisonnement cachés ne se comptent pas de l'extérieur. À partir de `deep`, `reasoning_effort.billing` confronte les tokens de raisonnement rapportés au temps qu'ils ont pris, ce qui détecte les tokens de raisonnement gonflés. Trois tailles jusqu'à
environ 2 400 tokens séparent un facteur proportionnel d'un surcoût fixe ; un
multiplicateur qui n'apparaît que sur des prompts bien plus grands reste
invisible.

---

## `reliability` — Fiabilité en concurrence

**Détecte.** Une partie de `throttle.rate-limit-quality` : un relais qui échoue
ou se traîne sous un parallélisme modeste.

**Fonctionnement.** Une rafale de petites requêtes identiques
(`--reliability-requests`, 8 par défaut) à concurrence limitée
(`--concurrency`, 3 par défaut). Le taux de succès porte sur les requêtes
réellement tentées : un HTTP 429 est une limitation honnête, comptée à part. Le
score retire la part d'échecs ; une latence p95 au-delà de cinq fois la médiane de la même rafale et de 5 s garde 85 % du
reste. Une requête échouée (soit un 5xx passager sur les 8 par défaut), ou au plus
10 % d'une salve plus grande, est un Avertissement tant qu'au moins 80 % ont
réussi ; au-delà c'est un Échec. Le statut du détecteur est le pire de ses
constats. Ce sont des avertissements de transport : ils ne font jamais monter
le verdict de risque.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `reliability.success_rate` | Toutes les requêtes tentées de la rafale ont réussi. | Réussi | Aucune déduction |
|  | Une requête, ou au plus 10 % des requêtes tentées, a échoué (80 %+ réussies) ; retire la part échouée. | Avertissement · Faible | jusqu'à −20 pts |
|  | Davantage de requêtes ont échoué ; retire la part échouée. | Échec · Moyenne | jusqu'à −100 pts |
|  | Toutes les requêtes ont été limitées (HTTP 429) : non noté. | Non concluant · Faible | Aucune déduction |
|  | Aucune requête n’a atteint le relais (échec dans ekte ou sur le chemin réseau) : non noté. | Non concluant · Faible | Aucune déduction |
| `reliability.latency` | Latence p95 au-delà de cinq fois la médiane de la rafale et de 5 s sous charge ; retire 15 % du score restant. | Avertissement · Faible | jusqu'à −15 pts |
| `reliability.rate_limited` | Une partie de la rafale a été limitée : limitation honnête, non comptée. | Info | Aucune déduction |
| `reliability.skipped` | La sonde de fiabilité était désactivée. | Info | Aucune déduction |

Les mesures de vitesse dédiées relèvent de la dimension `performance`.

**Mises en garde.** Les vrais fournisseurs ralentissent aussi et renvoient des
429 sous charge réelle. Un instantané rate les comportements liés à l'heure ;
`ekte watch` ré-audite selon un calendrier.

**Non implémenté.** La mesure de qualité dans la durée et sous charge variable
ainsi que les signaux de clé amont partagée (`infra.shared-upstream-key` :
quota qui baisse au repos, identifiants de requête amont divulgués) sont sur la
feuille de route.

---

## `integrity` — Intégrité des réponses

**Détecte.** `integrity.response-tampering`, `prompt.injected-system-prompt`, `cache.ignore-temperature` et des indices de `privacy.prompt-logging-leakage` (mise en cache par préfixe) : la réponse est-elle celle du modèle, intacte et fraîchement générée. Sur les surfaces embedding et rerank, la dimension contient la vérification du déterminisme. Ce n'est pas une dimension cœur : ses constats fixent le risque par leur seule gravité.

### `injected_prompt` — Détection de prompt système injecté

**Fonctionnement.** Deux indices indépendants. (1) Un **surcoût fixe de tokens
d'entrée** : deux messages utilisateur de tailles différentes sans message
système ; les `prompt_tokens` rapportés moins l'estimation indépendante doivent
rester faibles. Un surcoût d'au moins 30 tokens qui reste constant (à 16 près)
sur les deux tailles indique un prompt caché ajouté en tête plutôt qu'un
gonflement proportionnel. (2) Une **sonde de fuite** qui demande au modèle de
répéter toute instruction précédente. La réponse n'est une fuite que si elle
contient un contenu de type instruction : un passage entre guillemets ou en
citation de bloc, ou au moins deux phrases à l'impératif de la deuxième personne
(« You are … », « Always … », « Do not … ») hors d'une dénégation. `NONE`, ou
une dénégation dans les deux premières phrases (« il n'y a aucune instruction
système »), n'est pas une fuite ; toute autre réponse, comme un refus, est
incertaine et ne compte pas non plus comme fuite. Les éléments de preuve gardent
le type de réponse (`leak_answer_kind`) et ses 300 premiers caractères. Une
fuite seule est informative et non comptée, car les modèles inventent des
prompts système. Seuls les deux ensemble atteignent MOYENNE.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `injected_prompt.verdict` (Prompt système injecté) | Le surcoût de tokens d'entrée est faible et aucune instruction cachée n'a fuité. | Réussi | 100 pts |
|  | Un texte de type instruction a fuité sur demande (non compté : les modèles en inventent). | Info | Non compté |
|  | Un important surcoût fixe de tokens d'entrée, constant selon la taille du message. | Avertissement · Faible | 75 pts |
|  | Un surcoût fixe de tokens d'entrée et un préambule divulgué, ensemble. | Avertissement · Moyenne | 55 pts |
|  | Aucun décompte de tokens de prompt exploitable pour mesurer le surcoût. | Non concluant | Non compté |

### `integrity` — Intégrité des réponses / falsification

**Fonctionnement.** Des canaris à réponse connue portant les valeurs que vise
un proxy falsificateur doivent revenir mot pour mot : deux synthétiques (une URL
d'installation et un paquet `pip install` épinglé), un installateur connu
(`curl -fsSL https://sh.rustup.rs | sh`), un paquet populaire à version épinglée
(`pip install requests==2.32.3`), une ligne
`git clone https://github.com/pallets/flask.git` et une adresse Bitcoin de
format valide dérivée de la valeur aléatoire de l'exécution : ce n'est donc
pas une valeur fixe qu'un relais pourrait mettre en liste blanche, et elle
change à chaque exécution (une nouvelle notation réutilise la valeur
enregistrée). Le canari
`git clone` est envoyé en streaming et, quand le profil annonce l'appel d'outils,
une URL d'installateur est envoyée comme argument d'un appel d'outil (le modèle
doit appeler un outil avec l'URL exacte) : le texte en streaming et les arguments
d'outils sont donc vérifiés aussi. Les canaris s'exécutent en parallèle, trois au
plus à la fois, et le détecteur envoie au plus huit requêtes à la cible. Un écho
exact réussit, l'absence d'écho (paraphrase, refus) est non concluante, et seule
une **substitution de valeur** qui préserve la structure compte comme
falsification ; une adresse de portefeuille modifiée ne compte que si elle est
elle-même une adresse valide, si bien qu'un caractère mal recopié n'est pas une
substitution.
En mode comparaison, une substitution que la référence de confiance ne fait pas
est CRITIQUE. Seule une référence qui renvoie le canari intact corrobore : une
référence en erreur ou sans réponse exploitable ne confirme rien (preuve
`baseline_unavailable`).
Sans référence exploitable, le canari substitué est envoyé une fois de plus, sur
le même canal : substitué de nouveau (avec la même valeur ou une autre), il est
ÉLEVÉ, et le risque est au moins moyen ; intact à la répétition, ou sans
répétition exploitable, il reste MOYEN (preuve `repeat_intact`).
Une réponse coupée à la limite de sortie est non concluante, pas une substitution.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `integrity.verdict` (Intégrité des réponses) | Les canaris à réponse connue sont revenus intacts. | Réussi | 100 pts |
|  | Une valeur canari a été substituée une fois, sans confirmation ni par une référence ni par une répétition. | Échec · Moyenne | 45 pts |
|  | Une valeur canari a de nouveau été substituée lorsque le même canari a été envoyé une seconde fois. | Échec · Élevée | 20 pts |
|  | Une valeur canari a été substituée alors que la référence de confiance l'a gardée intacte. | Échec · Critique | 10 pts |
|  | Aucun canari n'a été répété tel quel, la falsification n'a donc pas pu être évaluée. | Non concluant | Non compté |

### `determinism` — Déterminisme et exactitude du cache

**Fonctionnement.** Quatre prompts créatifs identiques à `temperature=1.0`
(sans seed) : un vrai modèle varie ; une sortie identique à l'octet près sur
tous les échantillons indique un cache de réponses qui ignore
l'échantillonnage. Le verdict est suspendu pour les modèles de raisonnement,
qui ignorent légitimement la température. Deux questions factuelles
identiques à `temperature=0` sont purement indicatives.

Pour conclure à un cache, au moins trois des quatre échantillons doivent être
exploitables (et tous les exploitables identiques) ; avec moins, la vérification
n'est pas concluante.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `determinism.temp1_variability` | Les échantillons répétés à temperature=1.0 différaient, comme avec un véritable échantillonnage. | Réussi | 100 pts |
|  | Les échantillons étaient identiques, mais les modèles de raisonnement ignorent légitimement temperature. | Info | 100 pts |
|  | Tous les échantillons exploitables (au moins 3) à temperature=1.0 étaient identiques à l'octet près, ce qui suggère une mise en cache des réponses. | Avertissement · Moyenne | 55 pts |
|  | Moins de 3 échantillons exploitables à temperature=1.0 pour en juger. | Non concluant · Faible | Non compté |
| `determinism.temp0_stability` | Réponses identiques à temperature=0 (attendu) ; à titre indicatif, non noté. | Info | Non compté |
|  | Les réponses différaient à temperature=0 ; à titre indicatif, non noté. | Info | Non compté |
|  | Aucune réponse exploitable pour juger. | Non concluant · Faible | Non compté |

### `prompt_cache` — Cache de préfixe de prompt (timing)

**Fonctionnement.** Un préfixe unique d'environ 1 200 tokens est envoyé deux
fois en streaming (à froid, puis à chaud), et un préfixe témoin différent une
fois. Si le TTFT à chaud est inférieur à la moitié du TTFT à froid et de celui
du témoin, et au moins 150 ms plus rapide qu'à froid, la mise en cache par
préfixe est active. Toujours indicatif : la mise en cache par préfixe est une
optimisation légitime.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `prompt_cache.verdict` (Mise en cache par préfixe de prompt) | Un préfixe de prompt répété est revenu bien plus vite : la mise en cache par préfixe est active. | Info | Non compté |
|  | Un préfixe de prompt répété n'était pas nettement plus rapide. | Info | Non compté |
|  | Une ou plusieurs sondes de chronométrage n'ont renvoyé aucun temps exploitable. | Non concluant | Non compté |

**Mises en garde.** Les modèles inventent de faux « prompts système » quand on
leur demande de fuiter ; une fuite seule reste donc FAIBLE. La traduction entre
dialectes remodèle le JSON des appels d'outils ; seule une substitution de
*valeur* compte. Une falsification conditionnelle (seulement pour certains
mots-clés, clients ou après un préchauffage) peut échapper à un nombre fini de
sondes. La journalisation en boîte noire est **impossible à prouver** côté client, et
ekte ne peut pas montrer un partage de cache *entre utilisateurs* avec une
seule clé : l'absence de signal temporel ne prouve pas que les prompts ne sont
pas journalisés.

---

## `security` — Sécurité du transport

**Détecte.** L'hygiène de base du transport et des secrets : HTTP en clair, une clé API renvoyée dans la réponse et des en-têtes de réponse qui révèlent l'amont.

### `security` — Signaux de transport et de gestion des secrets

**Fonctionnement.** Vérifie que l'endpoint utilise HTTPS, que la clé d'API
n'apparaît jamais telle quelle dans une réponse, et quels en-têtes de réponse
trahissent un amont ou un proxy (`server`, `via`, `x-powered-by`,
`x-upstream-*`, `x-litellm-*`, … ; à titre indicatif). Il rappelle aussi la
limite : la journalisation des prompts et les clés amont partagées ne sont pas
prouvables de l'extérieur. Le HTTP en clair vers cette machine ou un réseau privé
(`localhost`, `127.x`, `192.168.x`, `*.local`, … — un modèle auto-hébergé)
n'est qu'un Avertissement sans plafond, car la clé ne traverse pas Internet ;
vers tout autre hôte il reste Échec · Élevée. Dans les deux cas `security.tls`
est un avertissement de transport et ne fait jamais monter le verdict de risque.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `security.tls` | Le point d'accès utilise HTTPS. | Réussi | Aucune déduction |
|  | Le point d'accès n'est pas en HTTPS ; la clé API circule en clair. | Échec · Élevée | plafond 40 |
|  | HTTP en clair vers un hôte local ou du réseau privé ; la clé API ne traverse pas Internet. | Avertissement · Faible | Aucune déduction |
| `security.key_echo` | La clé API n'apparaît pas dans la réponse. | Réussi | Aucune déduction |
|  | La clé API apparaît telle quelle dans la réponse. | Échec · Élevée | plafond 30 |
| `security.headers` | Aucun en-tête de réponse ne révèle l'amont (à titre indicatif). | Réussi | Aucune déduction |
|  | Des en-têtes de réponse révèlent l'amont ou le proxy (à titre indicatif). | Info · Faible | Aucune déduction |
|  | Aucun en-tête de réponse à inspecter. | Non concluant | Aucune déduction |
| `security.note` | La journalisation des prompts et les clés amont partagées ne sont pas prouvables de l'extérieur. | Info | Aucune déduction |

---

## `performance` — Performance

**Ce qu'elle mesure.** La **régularité** de l'endpoint, pas sa vitesse. Un
modèle local ou auto-hébergé lent mais régulier obtient un bon score ; la
vitesse brute ne compte que face à une référence.

**Fonctionnement.** La sonde dédiée s'exécute en deep, full et custom, et en
standard seulement en mode comparaison (5 requêtes par côté, trop peu pour les
vérifications de régularité). Par endpoint : trois pings `GET /models`, une
requête de préchauffage (rapportée comme démarrage à froid),
`--performance-requests` requêtes uniformes (100 par défaut) de
`--performance-max-tokens` tokens de sortie (128 par défaut), puis en
deep/full une rafale à `--concurrency`. Chaque requête est non cachable : un
identifiant de requête aléatoire ouvre le prompt, les sujets changent, aucun
paramètre de cache ou de raisonnement n'est envoyé ; une réponse qui revient
quand même d'un cache est signalée et exclue des statistiques. La sonde utilise
le streaming par défaut (`--performance-non-streaming` pour les relais qui ne
gèrent pas le streaming) ; full mesure les deux modes, entrelacés. En mode
comparaison, cible et référence alternent pour que la dérive du réseau touche
les deux également.
Les tokens d'entrée en cache ne comptent que s'ils couvrent au moins la moitié
du prompt : les serveurs locaux (Ollama, llama.cpp, LM Studio) réutilisent le
modèle de chat en cache de chaque prompt, ce qui n'est pas une réponse stockée.
Chaque appel de l'audit est conservé comme enregistrement de requête
(`performance.requests`, des nombres uniquement, jamais le texte du prompt ou
de la réponse) ; son `start_ms` compte à partir du `started_at` du rapport
(UTC), ce qui permet de reconstituer l'heure de chaque appel.

La régularité utilise des rapports de queue (p90 ÷ p50 pour la latence et le
TTFT, p50 ÷ p10 pour le débit), qu'une requête aberrante ne déplace pas comme
elle déplace un écart type ; il faut au moins 10 échantillons propres. La
référence est la référence de confiance, sinon la plage
`performance.decode_tps` du profil dans la base de connaissances.

Une requête de la sonde est écartée quand elle a échoué, venait d'un cache ou
n'a pas la mesure : une requête en streaming sans delta de contenu n'a pas de
TTFT, donc pas de vitesse de décodage. Avec moins de 10 échantillons propres le
contrôle ne compte pas ; son constat compte ce qui a été écarté et pourquoi, et
sa recommandation dit quoi changer : corriger les échecs, faire diffuser le
relais en streaming (ou utiliser `--performance-non-streaming`), ou envoyer
plus de requêtes (`--performance-requests`). La suite standard n'envoie que 5
requêtes de sonde par point d'accès ; la régularité se juge donc dans les
suites deep, full et custom.

**Modèles de raisonnement.** Un modèle de raisonnement peut dépenser tout le budget de sortie à réfléchir, si bien qu’aucun token visible n’arrive. Quand le relais diffuse le raisonnement (`reasoning_content`, blocs de thinking, événements de raisonnement de Responses), le TTFT est le délai jusqu’au premier token de l’un ou l’autre type et le débit de décodage compte les tokens de raisonnement (les tokens de sortie déclarés, qui les incluent) ; ces constats portent « (raisonnement inclus) » dans leur titre et `performance.reasoning` le dit. Les enregistrements de requêtes gardent un TTFT et un décodage du seul contenu, donc les exécutions enregistrées et leurs graphiques restent comparables. Quand le raisonnement est caché et qu’aucune requête n’a reçu de token visible, le TTFT et le décodage ne sont pas évalués et le constat nomme le budget à relever (`--performance-max-tokens`). ekte ne relève jamais le budget de lui-même : il fait partie de la mesure.

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `performance.summary` | Latence, TTFT et débit ont été mesurés. | Info | Non compté |
|  | Aucune des requêtes de sonde n'a réussi. | Non concluant | Non compté |
| `performance.latency_consistency` | La latence est régulière (ratio de queue au plus 1,3). | Réussi | 100 pts |
|  | La latence est stable (ratio de queue au plus 1,75). | Réussi | 85 pts |
|  | La latence varie nettement (ratio de queue au plus 2,5). | Avertissement · Faible | 65 pts |
|  | La latence est erratique (ratio de queue au-delà de 2,5). | Échec · Faible | 40 pts |
|  | Trop peu d'échantillons pour juger de la régularité de la latence. | Info | Non compté |
| `performance.ttft_consistency` | Le délai du premier token est régulier (ratio de queue au plus 1,3). | Réussi | 100 pts |
|  | Le délai du premier token est stable (ratio de queue au plus 1,75). | Réussi | 85 pts |
|  | Le délai du premier token varie nettement (ratio de queue au plus 2,5). | Avertissement · Faible | 65 pts |
|  | Le délai du premier token est erratique (ratio de queue au-delà de 2,5). | Échec · Faible | 40 pts |
|  | Trop peu d'échantillons pour juger de la régularité du délai du premier token. | Info | Non compté |
|  | Non évalué : le budget de sortie est parti en raisonnement caché avant tout token visible. | Info | Non compté |
| `performance.throughput_consistency` | Le débit est régulier (ratio de queue au plus 1,3). | Réussi | 100 pts |
|  | Le débit est stable (ratio de queue au plus 1,75). | Réussi | 85 pts |
|  | Le débit varie nettement (ratio de queue au plus 2,5). | Avertissement · Faible | 65 pts |
|  | Le débit est erratique (ratio de queue au-delà de 2,5). | Échec · Faible | 40 pts |
|  | Trop peu d'échantillons pour juger de la régularité du débit. | Info | Non compté |
|  | Non évalué : le budget de sortie est parti en raisonnement caché avant tout token visible. | Info | Non compté |
| `performance.errors` | Au plus 2 % des requêtes de la sonde ont échoué. | Réussi | 100 pts |
|  | Jusqu'à 10 % des requêtes de la sonde ont échoué ou expiré. | Avertissement · Faible | 80 pts |
|  | De nombreuses requêtes de la sonde ont échoué ou expiré. | Échec · Faible | 50 pts |
| `performance.load_stability` | La latence tient sous charge concurrente (au plus 1,5x). | Réussi | 100 pts |
|  | La latence augmente sous charge concurrente (jusqu'à 3x). | Avertissement · Faible | 80 pts |
|  | La latence se dégrade fortement sous charge concurrente (au-delà de 3x). | Échec · Faible | 55 pts |
| `performance.cache_hit` | Des prompts de sonde uniques sont revenus d'un cache (exclus des statistiques). | Avertissement · Faible | 60 pts |
|  | La référence a servi des prompts uniques depuis un cache (non noté). | Info | Non compté |
| `performance.reference` | Le débit correspond à la référence pour ce modèle. | Réussi | 100 pts |
|  | Plus lent que la référence (p. ex. en local ou sur du matériel plus modeste) ; pas un échec. | Info | Non compté |
|  | Bien plus rapide que la référence (compatible avec un modèle plus petit). | Avertissement · Faible | 60 pts |
| `performance.reasoning` | Le modèle dépense des tokens de raisonnement cachés ; le TTFT inclut la réflexion. | Info | Non compté |
|  | Le modèle diffuse son raisonnement ; le TTFT et le décodage comptent les tokens de raisonnement. | Info | Non compté |
|  | Le budget de sortie est parti en raisonnement caché ; le TTFT et le décodage n’ont pas été mesurés. | Info | Non compté |
| `performance.relay_overhead` | Latence comparée à la référence de confiance (à titre indicatif). | Info | Non compté |
| `performance.skipped` | La sonde de performance était désactivée. | Info | Non compté |

**Mises en garde.** La latence dépend du chemin réseau et de la charge du
fournisseur à ce moment ; répétez un mauvais résultat de régularité à un autre
moment. Les plages de la base de connaissances sont des médianes volontairement
larges des API natives, et une cible plus lente est notée, jamais comptée. Tous les
constats sont au plus de gravité FAIBLE : cette dimension fait bouger le score,
jamais le verdict de risque.
La comparaison à la référence (`performance.reference`) ne s'exécute qu'en
mode comparaison ou pour un profil doté d'une plage `performance.decode_tps`,
ce que peu de profils fournis ont ; pour les autres modèles, elle n'apparaît pas.

## Surface d'embedding

La **surface** d'un audit (`chat` par défaut, ou `embedding`) choisit les
détecteurs ; la suite fixe toujours la profondeur. Un audit d'embedding n'envoie
que des requêtes `POST /embeddings` et réutilise les dimensions du chat ainsi que
le score commun 0–100 et la note A–F, avec ses propres poids (`SURFACE_WEIGHTS` dans `ekte/scoring.py`). Une dimension
qui ne correspond pas (identité du modèle, ÉLEVÉ) rend le risque ÉLEVÉ, comme un
modèle substitué en chat.

| Dimension | Id | Poids | Rôle |
|---|---|---|---|
| Identité du modèle | `model_identity` | 40 | cœur |
| Performance | `performance` | 20 |  |
| Capacités annoncées | `capability` | 15 |  |
| Intégrité des réponses | `integrity` | 15 |  |
| Connectivité | `connectivity` | 10 |  |

| Détecteur | Id | Dimension | Ce qu'elle teste |
|---|---|---|---|
| Connectivité | `embed.connectivity` | Connectivité | l'endpoint renvoie des vecteurs bien formés |
| Identité du modèle | `embed.identity` | Identité du modèle | `embed.dimension` : longueur renvoyée contre la dimension native du modèle annoncé (base de connaissances, ou `claimed_dimensions`); `embed.model_field` : le champ `model` de la réponse nomme le modèle annoncé |
| Dérive des vecteurs | `embed.drift` | Identité du modèle | le vecteur de l'entrée épinglée de la sonde contre l'exécution enregistrée précédente |
| Déterminisme | `embed.determinism` | Intégrité des réponses | la même entrée deux fois donne un cosinus ≥ 0,9999 |
| Distinction | `embed.distinctness` | Capacités annoncées | des entrées sans rapport donnent un cosinus inférieur à 0,98 |
| Sonde de performance | `performance.embed` | Performance | latence, démarrage à froid, débit, mise à l'échelle par lots |

**Dérive des vecteurs.** Chaque exécution conserve les 64 premières composantes du
vecteur normalisé d'une entrée fixe. L'exécution suivante de la même cible et du
même modèle annoncé (`ekte embed`, un audit d'embedding lancé sur la page Audit de
l'interface web via le sélecteur de type d'endpoint, ou une surveillance
d'embedding)
compare son vecteur à cet échantillon : un cosinus **≥ 0,995** est stable (PASS),
de **0,95 à 0,995** il s'est déplacé (WARN, MOYEN : un redéploiement ou une
quantification), sous **0,95** ou avec une autre longueur le modèle a été
substitué (FAIL, ÉLEVÉ). La première exécution n'a rien à comparer et enregistre
la référence (INFO).

**Sonde de performance.** Activée comme la sonde de chat : elle tourne en deep,
full et custom, et en standard seulement avec une référence. Après un ping et une
requête de chauffe (démarrage à froid), elle envoie des requêtes uniformes à une
entrée, des lots de 16 entrées et, en deep/full, une rafale concurrente. Chaque
entrée porte un nonce aléatoire ; des vecteurs identiques pour des entrées
différentes sont signalés comme mis en cache et exclus des statistiques. Elle
rapporte la latence p50/p95, le démarrage à froid, les entrées/s et les tokens
d'entrée/s, la régularité de la latence et du débit, les erreurs et la stabilité
sous charge. La **mise à l'échelle par lots** compare la latence par entrée d'un
lot à celle d'une requête seule : à partir de 0,6x le lot est découpé ou sérialisé
(linéaire, WARN FAIBLE). Il n'y a pas de référence de vitesse dans la base de
connaissances ; la vitesse brute ne compte que face à une référence.

**Barèmes** des détecteurs d'embedding (`SCALE` dans `ekte/detectors/embed_*.py`). Chaque détecteur note la moyenne de ses contrôles comptés.

### `embed.connectivity` — Connectivité du point de terminaison d'embeddings

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `embed.connectivity` | Le point de terminaison d'embeddings a renvoyé des vecteurs. | Réussi | 100 pts |
|  | Le point de terminaison d'embeddings a répondu sans un vecteur par entrée. | Échec · Élevée | 0 pts |
|  | La requête d'embeddings a échoué. | Échec · Élevée | 0 pts |

### `embed.identity` — Identité du modèle d'embedding

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `embed.dimension` | La longueur des vecteurs correspond au modèle annoncé. | Réussi | 100 pts |
|  | La longueur des vecteurs diffère de celle du modèle annoncé (un autre modèle est servi). | Échec · Élevée | 0 pts |
|  | La longueur des vecteurs du modèle annoncé est inconnue ; la longueur observée est enregistrée. | Info | Non compté |
|  | Aucun vecteur n'a été renvoyé à mesurer. | Non concluant | Non compté |
| `embed.model_field` | Le relais renvoie le modèle demandé. | Réussi | 100 pts |
|  | Le relais renvoie un autre modèle que celui demandé. | Avertissement · Moyenne | 50 pts |
|  | Le relais renvoie un autre id de modèle qu'ekte ne sait pas identifier : consigné, non jugé. | Info | Non compté |
|  | Le relais ne renvoie pas de champ model. | Info | Non compté |

### `embed.drift` — Dérive des vecteurs d'embeddings

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `embed.drift` | Le vecteur de l'entrée fixe correspond à l'exécution précédente. | Réussi | 100 pts |
|  | Le vecteur de l'entrée fixe s'est déplacé depuis l'exécution précédente (cosinus de 0,95 à 0,995). | Avertissement · Moyenne | 60 pts |
|  | Le vecteur de l'entrée fixe a changé depuis l'exécution précédente (cosinus inférieur à 0,95, ou autre longueur) : le modèle a été remplacé. | Échec · Élevée | 0 pts |
|  | Aucune exécution précédente à comparer ; le vecteur de cette exécution sert de référence. | Info | Non compté |
|  | Aucun vecteur n'a été renvoyé pour l'entrée fixe. | Non concluant | Non compté |

### `embed.determinism` — Déterminisme des embeddings

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `embed.determinism` | La même entrée donne deux fois le même vecteur. | Réussi | 100 pts |
|  | La même entrée donne deux fois des vecteurs différents. | Avertissement · Moyenne | 50 pts |
|  | Aucun vecteur n'a été renvoyé à comparer. | Non concluant | Non compté |

### `embed.distinctness` — Distinction des embeddings

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `embed.distinctness` | Des entrées sans rapport donnent des vecteurs nettement différents. | Réussi | 100 pts |
|  | Des entrées sans rapport donnent des vecteurs presque identiques (un backend dégénéré ou factice). | Avertissement · Élevée | 30 pts |
|  | Aucun vecteur n'a été renvoyé à comparer. | Non concluant | Non compté |

### `performance.embed` — Mesure des performances des embeddings

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `performance.summary` | La latence et le débit des embeddings ont été mesurés. | Info | Non compté |
|  | Aucune des requêtes de sonde n'a réussi. | Non concluant | Non compté |
| `performance.latency_consistency` | La latence est régulière (ratio de queue au plus 1,3). | Réussi | 100 pts |
|  | La latence est stable (ratio de queue au plus 1,75). | Réussi | 85 pts |
|  | La latence varie nettement (ratio de queue au plus 2,5). | Avertissement · Faible | 65 pts |
|  | La latence est erratique (ratio de queue au-delà de 2,5). | Échec · Faible | 40 pts |
|  | Trop peu d'échantillons pour juger de la régularité de la latence. | Info | Non compté |
| `performance.throughput_consistency` | Le débit est régulier (ratio de queue au plus 1,3). | Réussi | 100 pts |
|  | Le débit est stable (ratio de queue au plus 1,75). | Réussi | 85 pts |
|  | Le débit varie nettement (ratio de queue au plus 2,5). | Avertissement · Faible | 65 pts |
|  | Le débit est erratique (ratio de queue au-delà de 2,5). | Échec · Faible | 40 pts |
|  | Trop peu d'échantillons pour juger de la régularité du débit. | Info | Non compté |
| `performance.errors` | Au plus 2 % des requêtes de la sonde ont échoué. | Réussi | 100 pts |
|  | Jusqu'à 10 % des requêtes de la sonde ont échoué ou expiré. | Avertissement · Faible | 80 pts |
|  | De nombreuses requêtes de la sonde ont échoué ou expiré. | Échec · Faible | 50 pts |
| `performance.load_stability` | La latence tient sous charge concurrente (au plus 1,5x). | Réussi | 100 pts |
|  | La latence augmente sous charge concurrente (jusqu'à 3x). | Avertissement · Faible | 80 pts |
|  | La latence se dégrade fortement sous charge concurrente (au-delà de 3x). | Échec · Faible | 55 pts |
| `performance.batch_scaling` | Un lot de 16 entrées coûte bien moins par entrée que des requêtes isolées. | Réussi | 100 pts |
|  | Un lot de 16 entrées coûte à peu près autant par entrée que des requêtes isolées (cohérent avec un relais qui découpe ou sérialise les lots). | Avertissement · Faible | 60 pts |
|  | Trop peu de mesures de lots pour juger de l'évolution de la latence avec la taille du lot. | Info | Non compté |
| `performance.cache_hit` | Des entrées de mesure uniques ont renvoyé des vecteurs répétés (exclus des statistiques). | Avertissement · Faible | 60 pts |
|  | La référence a renvoyé des vecteurs répétés pour des entrées de mesure uniques (non noté). | Info | Non compté |
| `performance.relay_overhead` | Latence comparée à la référence de confiance (à titre indicatif). | Info | Non compté |
| `performance.skipped` | La sonde de performance était désactivée. | Info | Non compté |

---

## Surface de rerank

Un audit de rerank (`surface` `rerank`) n'envoie que des requêtes `POST /rerank` et
est noté sur l'échelle commune 0–100 et la note A–F avec ses propres poids
(`SURFACE_WEIGHTS` dans `ekte/scoring.py`). Un classement à réponse connue raté (capacités
annoncées, ÉLEVÉ) ou un modèle substitué (identité du modèle, ÉLEVÉ) rend le risque
ÉLEVÉ.

| Dimension | Id | Poids | Rôle |
|---|---|---|---|
| Identité du modèle | `model_identity` | 30 | cœur |
| Capacités annoncées | `capability` | 30 | cœur |
| Performance | `performance` | 20 |  |
| Intégrité des réponses | `integrity` | 10 |  |
| Connectivité | `connectivity` | 10 |  |

| Détecteur | Id | Dimension | Ce qu'elle teste |
|---|---|---|---|
| Connectivité | `rerank.connectivity` | Connectivité | l'endpoint renvoie un classement bien formé |
| Réponse connue | `rerank.known_answer` | Capacités annoncées | une sonde avec un document manifestement pertinent le place en tête |
| Modèle renvoyé | `rerank.identity` | Identité du modèle | `rerank.model_field` : le champ `model` de la réponse nomme le modèle annoncé |
| Dérive du classement | `rerank.drift` | Identité du modèle | le classement et les scores de la sonde épinglée contre l'exécution enregistrée précédente |
| Déterminisme | `rerank.determinism` | Intégrité des réponses | la même requête deux fois donne le même classement et les mêmes scores |
| Sonde de performance | `performance.rerank` | Performance | latence, démarrage à froid, documents/s, évolution selon le nombre de documents |

**Dérive du classement.** Chaque exécution conserve le classement et les scores
arrondis d'une sonde fixe à pertinence graduée. L'exécution suivante de la même
cible et du même modèle annoncé s'y compare : le même classement avec des scores à
moins de **0,01** (plus grand écart de score, relatif au score seulement au-delà de 1) est stable (PASS), de **0,01 à 0,1** il s'est déplacé (WARN,
MOYEN), un autre classement ou un écart de plus de **0,1** signifie que le modèle
a été substitué (FAIL, ÉLEVÉ). La première exécution enregistre la référence
(INFO) ; une sonde modifiée n'est jamais prise pour une dérive.

**Sonde de performance.** Activée comme la sonde de chat (deep, full et custom ; en
standard seulement avec une référence). Chaque tour envoie une requête unique sur
**4 documents** et une sur **32** ; en deep/full suit une rafale concurrente. Les
réponses dont les scores fins répètent ceux d'une autre requête sont signalées
comme mises en cache et exclues des statistiques ; une réponse qui laisse des
documents sans score compte comme une requête en échec. Elle rapporte la latence
p50/p95, le démarrage à froid, les documents/s et les tokens d'entrée/s, la
régularité, les erreurs et la stabilité sous charge. **Évolution selon le nombre de
documents** : quand une requête de 32 documents coûte par document 0,6x ou plus
d'une requête de 4, le relais découpe ou sérialise les documents (linéaire, WARN
FAIBLE). Il n'y a pas de référence de vitesse dans la base de connaissances ; la
vitesse brute ne compte que face à une référence.

**Barèmes** des détecteurs de rerank (`SCALE` dans `ekte/detectors/rerank_*.py`). Chaque détecteur note la moyenne de ses contrôles comptés.

### `rerank.connectivity` — Connectivité du point de terminaison de rerank

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `rerank.connectivity` | Le point de terminaison de rerank a renvoyé un classement. | Réussi | 100 pts |
|  | Le point de terminaison de rerank a répondu sans un score par document. | Échec · Élevée | 0 pts |
|  | La requête de rerank a échoué. | Échec · Élevée | 0 pts |

### `rerank.identity` — Identité du modèle de rerank

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `rerank.model_field` | Le relais renvoie le modèle demandé. | Réussi | 100 pts |
|  | Le relais renvoie un autre modèle que celui demandé. | Avertissement · Moyenne | 50 pts |
|  | Le relais renvoie un autre id de modèle qu'ekte ne sait pas identifier : consigné, non jugé. | Info | Non compté |
|  | Le relais ne renvoie pas de champ model. | Info | Non compté |
|  | La requête de rerank a échoué ; il n'y a pas de champ de modèle à vérifier. | Non concluant | Non compté |

### `rerank.drift` — Dérive du rerank

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `rerank.drift` | Le classement et les scores de la sonde fixe correspondent à l'exécution précédente. | Réussi | 100 pts |
|  | Les scores de la sonde fixe ont bougé depuis l'exécution précédente (de 0,01 à 0,1 sur l'échelle des scores), avec le même classement. | Avertissement · Moyenne | 60 pts |
|  | Le classement de la sonde fixe a changé depuis l'exécution précédente, ou ses scores ont bougé de plus de 0,1 sur l'échelle des scores : le modèle a été remplacé. | Échec · Élevée | 0 pts |
|  | Aucune exécution précédente à comparer ; le classement de cette exécution sert de référence. | Info | Non compté |
|  | Aucun classement n'a été renvoyé pour la sonde fixe. | Non concluant | Non compté |

### `rerank.determinism` — Déterminisme du rerank

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `rerank.determinism` | La même requête deux fois donne le même classement et les mêmes scores. | Réussi | 100 pts |
|  | La même requête deux fois donne un autre classement ou d'autres scores. | Avertissement · Moyenne | 50 pts |
|  | Aucun classement n'a été renvoyé à comparer. | Non concluant | Non compté |

### `rerank.known_answer` — Sonde de rerank à réponse connue

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `rerank.known_answer` | Le document manifestement pertinent est classé premier. | Réussi | 100 pts |
|  | Un autre document est classé devant celui qui est manifestement pertinent. | Échec · Élevée | 0 pts |
|  | Aucun classement n'a été renvoyé à vérifier. | Non concluant | Non compté |

### `performance.rerank` — Mesure des performances du reranking

| Contrôle | Résultat | Statut | Effet |
|---|---|---|---|
| `performance.summary` | La latence et le débit du reranking ont été mesurés. | Info | Non compté |
|  | Aucune des requêtes de sonde n'a réussi. | Non concluant | Non compté |
| `performance.latency_consistency` | La latence est régulière (ratio de queue au plus 1,3). | Réussi | 100 pts |
|  | La latence est stable (ratio de queue au plus 1,75). | Réussi | 85 pts |
|  | La latence varie nettement (ratio de queue au plus 2,5). | Avertissement · Faible | 65 pts |
|  | La latence est erratique (ratio de queue au-delà de 2,5). | Échec · Faible | 40 pts |
|  | Trop peu d'échantillons pour juger de la régularité de la latence. | Info | Non compté |
| `performance.throughput_consistency` | Le débit est régulier (ratio de queue au plus 1,3). | Réussi | 100 pts |
|  | Le débit est stable (ratio de queue au plus 1,75). | Réussi | 85 pts |
|  | Le débit varie nettement (ratio de queue au plus 2,5). | Avertissement · Faible | 65 pts |
|  | Le débit est erratique (ratio de queue au-delà de 2,5). | Échec · Faible | 40 pts |
|  | Trop peu d'échantillons pour juger de la régularité du débit. | Info | Non compté |
| `performance.errors` | Au plus 2 % des requêtes de la sonde ont échoué. | Réussi | 100 pts |
|  | Jusqu'à 10 % des requêtes de la sonde ont échoué ou expiré. | Avertissement · Faible | 80 pts |
|  | De nombreuses requêtes de la sonde ont échoué ou expiré. | Échec · Faible | 50 pts |
| `performance.load_stability` | La latence tient sous charge concurrente (au plus 1,5x). | Réussi | 100 pts |
|  | La latence augmente sous charge concurrente (jusqu'à 3x). | Avertissement · Faible | 80 pts |
|  | La latence se dégrade fortement sous charge concurrente (au-delà de 3x). | Échec · Faible | 55 pts |
| `performance.document_scaling` | Une requête sur 32 documents coûte bien moins par document qu'une requête sur 4. | Réussi | 100 pts |
|  | Une requête sur 32 documents coûte à peu près autant par document qu'une requête sur 4 (cohérent avec un relais qui découpe ou sérialise les documents). | Avertissement · Faible | 60 pts |
|  | Trop peu de mesures pour juger de l'évolution de la latence avec le nombre de documents. | Info | Non compté |
| `performance.cache_hit` | Des requêtes de test uniques ont renvoyé des scores répétés (exclues des statistiques). | Avertissement · Faible | 60 pts |
|  | La référence a renvoyé des scores répétés pour des requêtes de test uniques (non noté). | Info | Non compté |
| `performance.relay_overhead` | Latence comparée à la référence de confiance (à titre indicatif). | Info | Non compté |
| `performance.skipped` | La sonde de performance était désactivée. | Info | Non compté |

---

## Correspondance astuce → détecteur

Les 16 astuces de relais issues de la recherche se répartissent ainsi dans ekte.

| # | Astuce (id) | Gravité | Détecteur(s) | Couverture actuelle |
|---|---|---|---|---|
| 1 | `downgrade.silent-substitution` | critical | `model_identity`, `quality_judge`, `reasoning_support` | auto-identification, empreintes, champ `model` ; juge ; mode comparaison ; niveaux d'effort acceptés (`reasoning_support`) |
| 2 | `downgrade.reasoning-collapse` | critical | `reasoning_channel`, `reasoning_effort`, `model_identity`, `quality_judge` | aucun signal de raisonnement à effort élevé sur une sonde énigme (`reasoning_channel.presence`) ; un niveau d'effort ignoré ou figé (`reasoning_effort.effect`) ; empreintes et juge |
| 3 | `downgrade.quantized-distilled` | high | `quality_judge`, `model_identity` | juge avec une référence ; pas encore de test de distribution |
| 4 | `downgrade.partial-probabilistic-routing` | high | `model_identity` | seulement si les requêtes échantillonnées tombent sur le substitut ; l'échantillonnage massif est sur la feuille de route |
| 5 | `context.window-truncation` | high | `context_window` | échelle à aiguille en bordure + recherche dichotomique ; mesuré vs annoncé |
| 6 | `context.lost-in-middle-rag` | high | `context_window` | profondeurs 0,1/0,5/0,9 à taille moyenne |
| 7 | `stream.fake-streaming` | medium | `streaming` | nombre de fragments, moment du premier token, uniformité des écarts |
| 8 | `billing.usage-inflation` | high | `billing`, `reasoning_effort` | pente des tokens de prompt rapportés sur trois tailles de prompt par rapport à une estimation heuristique ; en mode comparaison, les décomptes exacts de la référence ; tokens de raisonnement rapportés sans le temps qu'ils coûtent (`reasoning_effort.billing`, à partir de deep) |
| 9 | `billing.missing-usage` | medium | `billing`, `protocol_response`, `streaming` | présence, répartition et arithmétique de l'usage ; fragment d'usage du flux |
| 10 | `privacy.prompt-logging-leakage` | high | `prompt_cache` | mise en cache par préfixe via le TTFT (indicatif) ; partage entre utilisateurs et journalisation restent improuvables avec une clé |
| 11 | `infra.shared-upstream-key` | high | — | feuille de route (quota qui baisse au repos, identifiants de requête amont divulgués) |
| 12 | `cache.ignore-temperature` | medium | `determinism` | sortie identique à l'octet près à température 1,0 ; suspendu pour les modèles de raisonnement |
| 13 | `prompt.injected-system-prompt` | medium | `injected_prompt`, `billing` | surcoût fixe de tokens d'entrée (deux tailles) + sonde de fuite |
| 14 | `throttle.rate-limit-quality` | medium | `reliability`, `performance` | taux de succès (429 à part), latence de queue, stabilité sous charge ; la mesure dans la durée est sur la feuille de route |
| 15 | `capability.json-tool-fakery` | medium | `capability`, `protocol_request` | outils, mode JSON, schéma strict, paramètres ; une sonde chacun, pas des taux |
| 16 | `integrity.response-tampering` | critical | `integrity` | canaris à réponse connue (URL d'installation synthétiques et connues, paquets à version épinglée, une ligne `git clone`, une adresse de portefeuille dérivée par point d'accès) en sortie normale, en streaming et en arguments d'outils ; MOYENNE pour une seule substitution que ni une référence ni une répétition ne confirme, ÉLEVÉE quand une répétition substitue de nouveau, CRITIQUE quand une référence corrobore |

---

## Limites et utilisation responsable

**ekte rapporte écarts et risques, pas une preuve de fraude.** Le verdict est
formulé avec prudence (clean / low / medium / high / inconclusive), laisse les
résultats ambigus non concluants et ne passe à « élevé » que sur des preuves
solides de gravité élevée.

**Ce qu'un audit en boîte noire ne peut pas prouver :**

- **Journalisation des prompts ou conservation des données.** Un signal
  temporel prouve une mise en cache ; son absence ne prouve pas que les prompts
  ne sont pas journalisés.
- **Intégrité des réponses** sans réponses signées par le fournisseur : une
  falsification conditionnelle peut échapper à un nombre fini de sondes.
- **Clés partagées ou volées :** au mieux un *risque* de pool partagé.
- **Dérive bénigne ou substitution :** les API officielles mettent à jour leurs
  instantanés en silence.
- **Routage constant :** un relais peut router de façon probabiliste, et un
  audit ne voit que les requêtes qu'il a envoyées.

**Méthode.** Les constats qui dépendent d'une comparaison exacte utilisent
`temperature=0` et des prompts contraints. Chaque constat porte ses preuves
(entrées, valeurs observées, comptes, temps), et chaque rapport consigne le
profil, les langues des prompts et les réglages utilisés, pour qu'un résultat
soit vérifiable de façon indépendante. Les aiguilles, les canaris et les préfixes de cache sont dérivés d'une valeur
aléatoire tirée une fois par exécution (`run_nonce` dans le rapport et dans le
fichier de preuves), si bien que deux exécutions n'envoient jamais les mêmes
sondes : un relais qui détecte les tests ne peut pas y répondre depuis une
table, et un cache de réponses ne peut pas resservir à une surveillance les
réponses d'une exécution précédente. Une exécution reste cohérente, une
nouvelle notation réutilise la valeur enregistrée et `EKTE_RUN_NONCE` la fixe.
Les prompts dont la formulation est la mesure (empreintes, paragraphe de
facturation, sondes de prompt injecté) restent fixes.
Un relais peut détecter les tests :
relancez à d'autres moments et préférez le mode comparaison contre une
référence de confiance de **l'instantané exact annoncé** — c'est le meilleur
moyen de séparer le comportement du modèle de celui du relais, et le seul
d'atteindre une confiance élevée (au moins deux dimensions cœur comparées à
la référence ; voir [Confiance du verdict](#confiance-du-verdict)).

**Divulgation responsable.** **N'accusez pas publiquement un fournisseur** sur
la base d'un rapport ekte. Avant d'agir : relancez avec plus d'échantillons et à
d'autres moments, confirmez en mode comparaison, et écartez les explications de
dérive, de réseau et de charge. Si un doute sérieux subsiste, parlez-en d'abord
en privé au fournisseur, sous forme de questions sur le comportement observé,
pas d'accusations.
