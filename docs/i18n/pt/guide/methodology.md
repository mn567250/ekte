# ekte — Metodologia

> [🇬🇧 English](../../../guide/methodology.md) · [🇨🇳 中文](../../zh-CN/guide/methodology.md) · [🇫🇷 Français](../../fr/guide/methodology.md) · [🇪🇸 Español](../../es/guide/methodology.md) · **🇵🇹 Português** · [🇮🇹 Italiano](../../it/guide/methodology.md) · [🇩🇪 Deutsch](../../de/guide/methodology.md) · [🇳🇴 Norsk](../../nb/guide/methodology.md)

Este documento explica como o **ekte** chega ao seu veredito: que sondas de
caixa-preta cada detetor envia, como os seus resultados se tornam pontos, como
os pontos se tornam pontuações de dimensão e uma pontuação global, e como é
decidido o veredito de risco. Descreve a implementação atual; cada tabela de
pontuação abaixo é a escala publicada do detetor (`SCALE` em
`ekte/detectors/*.py`), com a mesma redação que a interface web mostra em
**Escala de pontuação**.

> O ekte fornece **evidências de caixa-preta de desvios e riscos, não uma prova
> criptográfica de fraude.** Consulte [Limites e utilização responsável](#limites-e-utilização-responsável).

---

## Posição de princípio

Um relay pode, por razões legítimas, desviar-se, atualizar snapshots, partilhar
capacidade ou fazer buffer de um upstream que não suporta streaming. Por isso o
ekte trata cada sinal isolado como um *indicador de risco*, nunca como um
veredito: as constatações assentam em evidências, são formuladas com cautela, e
um resultado ambíguo fica **inconclusivo** em vez de ser forçado a aprovado ou
falha. O veredito de risco só chega a «alto» com evidências sólidas de
gravidade alta, e a confirmação mais forte é sempre o **modo de comparação**
(`ekte compare`): executar as mesmas sondas, ao mesmo tempo, contra uma
*referência de confiança do modelo declarado*.

## Como o ekte pontua

### Pontuação do detetor

Cada detetor publica a sua **escala de pontuação** (`DetectorResult.scoring`,
construída com `ekte/detectors/scale.py`): cada resultado possível de cada uma
das suas verificações, com estado, gravidade e efeito na pontuação. Cada
constatação regista o `outcome` atingido, pelo que relatório e comportamento
não podem divergir. Uma escala usa um de dois métodos:

- **Média das verificações** (`Scale`, método `mean_of_checks`): cada
  verificação dá pontos; a pontuação do detetor é a média das verificações
  contabilizadas. Um resultado marcado **Não contabilizado** (tipicamente uma
  verificação inconclusiva) não sobe nem desce a pontuação.
- **Deduções** (`DeductionScale`, método `deductions`): a pontuação começa em
  100, as constatações descontam pontos (`Finding.deduction`) e/ou limitam-na
  (`Finding.cap`); vale o teto mais baixo.

Uma verificação *parametrizada* aplica um mesmo conjunto de linhas a muitos
sujeitos (por exemplo, cada atributo da resposta): cada sujeito é pontuado à
parte, a escala é publicada uma vez por verificação e os relatórios listam os
sujeitos sob a sua verificação.

### Pontuação e estado de uma dimensão

O ekte pontua onze dimensões. A pontuação de uma dimensão é a **média com peso
igual das pontuações dos seus detetores**: um detetor com muitas verificações
não pesa mais do que um com poucas, e um detetor sem pontuação numérica fica de
fora. Um detetor com uma constatação de gravidade ALTA/CRÍTICA **limita** a
dimensão à sua própria pontuação, para que detetores vizinhos aprovados não
diluam uma falha na média: um detetor de adulteração com 10 ao lado de três
detetores de integridade limpos dá 10 à integridade das respostas, não 77,5
(vale o detetor mais baixo deste tipo). Os avisos de transporte (ver
[Veredito de risco](#veredito-de-risco)) e a dimensão de conectividade não
limitam nada. O seu estado é o pior estado concluído pelos seus detetores, exceto que
uma constatação de gravidade ALTA/CRÍTICA impõe **Falha** e uma constatação de
gravidade MÉDIA eleva **Aprovado** a **Aviso**, seja qual for a pontuação. Cada
relatório regista este cálculo por dimensão (`DimensionScore.breakdown`: a
pontuação de cada detetor, se foi contabilizada, o limite da pontuação com o
detetor e as constatações que o causaram, e qualquer alteração de estado
com as constatações que a causaram) e mostra-o em **Dimension details**
(Markdown/HTML/PDF) e nas linhas expansíveis de **Verificações por dimensão**
da interface web. Um detetor que falha internamente aparece com o estado
**Erro** e nunca interrompe a auditoria.

### Pontuação global, nota e pesos

A **pontuação de saúde global** é a média ponderada das dimensões que
produziram uma pontuação (`DIMENSION_WEIGHTS` em `ekte/scoring.py`). Uma
dimensão que não foi executada (fora da suite, ou não selecionada numa execução
`custom`) sai do cálculo e os pesos restantes são renormalizados. O
[nível de risco](#veredito-de-risco) **limita** depois a pontuação
(`RISK_SCORE_CAPS` em `ekte/scoring.py`): no máximo **49** com `high` e **69**
com `medium`; `low`, `clean` e `inconclusive` deixam-na como está. A nota
resulta da pontuação limitada e é A (≥ 90), B (≥ 80), C (≥ 70), D (≥ 60) ou F,
pelo que um risco alto dá sempre F e um médio no máximo D, e `--fail-under`
avalia a pontuação limitada. Quando o limite se aplica, o resumo indica-o,
`verdict.uncapped_score` guarda a média ponderada e `verdict.score_cap` regista
o nível de risco, o limite e as constatações que determinaram o risco; os
relatórios mostram-no junto à pontuação.

Uma dimensão que **foi executada mas não pôde ser avaliada** (detectores
inconclusivos ou com falha, sem pontuação) também sai da média ponderada, e a
pontuação sozinha pareceria dizer que passou. A **cobertura** diz quanto foi
avaliado: a parcela do peso das dimensões executadas que produziu uma pontuação
(`verdict.coverage`, 0–1; `verdict.not_judged` lista as outras). Não contam as
dimensões fora da suíte ou não selecionadas, nem uma dimensão cujos detectores
só informaram (por exemplo, sem janela de contexto declarada). A cobertura
**limita a classificação** (`COVERAGE_*` em `ekte/scoring.py`): abaixo de
**50%** não há classificação («sem classificação: foi avaliado muito pouco»),
abaixo de **80%** é no máximo **B**, e o mesmo quando uma dimensão central foi
executada mas não pôde ser avaliada (uma sonda de janela de contexto sem
resposta deixa 81% de cobertura, mas a classificação continua no máximo B).
`verdict.rating_limit` regista o motivo e a classificação que a pontuação
sozinha daria; o resumo nomeia as dimensões não avaliadas e os relatórios
mostram a cobertura ao lado da pontuação. `--fail-under` também falha numa
execução sem classificação.

| Dimensão | Id | Peso | Papel |
|---|---|---|---|
| Identidade do modelo | `model_identity` | 21 | núcleo |
| Janela de contexto | `context_window` | 19 | núcleo |
| Capacidades declaradas | `capability` | 13 | núcleo |
| Faturação e utilização | `billing` | 8 | núcleo |
| Conectividade | `connectivity` | 7 |  |
| Conformidade do protocolo | `protocol` | 6 |  |
| Autenticidade do streaming | `streaming` | 6 |  |
| Fiabilidade em concorrência | `reliability` | 6 |  |
| Integridade das respostas | `integrity` | 6 |  |
| Segurança do transporte | `security` | 4 |  |
| Desempenho | `performance` | 4 |  |

O veredito é avaliado sobre as dimensões que **foram executadas** — uma execução
`custom` verifica apenas a sua seleção. Importam dois grupos de dimensões:

- as **dimensões de perfil** (identidade do modelo, janela de contexto,
  capacidades declaradas) são avaliadas face ao perfil do modelo declarado na
  base de conhecimento;
- as **dimensões núcleo** são as dimensões de perfil mais faturação e
  utilização: a sua falha significa que o relay não entrega o que anuncia (outro
  modelo, uma janela de contexto menor, capacidades em falta, faturação
  inflacionada).

### Veredito de risco

O nível de risco depende da **gravidade das constatações**, não da pontuação.
As constatações da dimensão de conectividade ficam de fora: um relay em baixo
ou limitado não pôde ser avaliado, o que não prova que responda outro modelo.
Também ficam de fora os **avisos de transporte** (`ADVISORY_CHECKS` em
`ekte/scoring.py`: `security.tls`, `reliability.success_rate`, `reliability.latency`, `streaming.failed`, `streaming.unsupported`): HTTP sem cifra, falhas ou
lentidão sob carga, um pedido em streaming que falhou duas vezes ou um relay que não faz streaming para o modelo dizem como se chega ao relay, não que modelo ele serve.
Continuam a baixar a pontuação e o estado da sua dimensão, aparecem depois das
constatações de substituição entre as principais e o resumo indica-os como
avisos quando são de gravidade Média ou superior. Uma chave de API devolvida continua a elevar o risco, tal como as constatações da dimensão Integridade das respostas (adulteração, prompt de sistema injetado, cache de respostas): não é uma dimensão núcleo, pelo que só a gravidade determina o risco.

| Risco | Rótulo na interface | Quando |
|---|---|---|
| `inconclusive` | Sinal insuficiente | Nada utilizável para julgar: se foi executada alguma dimensão de perfil, nenhuma produziu um resultado utilizável (Aprovado, Aviso ou Falha) — o relay está inacessível ou o modelo não tem perfil; caso contrário, nenhuma dimensão além da conectividade o produziu |
| `high` | Provavelmente substituído | Uma constatação CRÍTICA, uma constatação ALTA/CRÍTICA numa dimensão núcleo, ou constatações ALTAS de dois ou mais detetores diferentes |
| `medium` | Desvios detetados | Constatações ALTAS fora das dimensões núcleo de um único detetor, ou uma constatação MÉDIA numa dimensão núcleo |
| `low` | Maioritariamente coerente | Qualquer outra constatação MÉDIA |
| `clean` | Coerente | Nenhum dos casos acima |

O veredito regista as dimensões cujas constatações definem o risco
(`verdict.drivers`) e as dimensões que produziram um resultado utilizável
(`verdict.checked`). O título segue-as: fala do modelo declarado apenas quando a
identidade do modelo está entre os fatores determinantes e, caso contrário, nomeia
os fatores («Evidência sólida de que o relay não entrega o que anuncia: Janela de
contexto.»). Um veredito limpo ou baixo sem resultado utilizável de identidade do
modelo diz que a identidade do modelo não foi verificada.

### Confiança do veredito

- **Baixa** — foi executada uma dimensão de perfil e o modelo declarado não está
  na base de conhecimento ou só corresponde de forma aproximada a um perfil
  (`match_confidence` `fuzzy`; o resumo indica-o), ou poucas dimensões
  produziram um resultado utilizável;
- **Média** — pelo menos duas dimensões núcleo produziram um resultado
  utilizável (ou, numa execução sem dimensões núcleo, pelo menos duas
  dimensões);
- **Alta** — foi usada uma referência, cada dimensão núcleo que foi executada
  produziu um resultado utilizável *e* pelo menos duas dimensões núcleo têm um
  detetor que comparou de facto o alvo com uma resposta utilizável da
  referência (`baseline_compared` no relatório) e produziu um resultado
  utilizável. Configurar uma referência não basta: uma referência que falhou,
  ou que nenhum detetor núcleo consultou, deixa a confiança em média. Um
  veredito do juiz por si só nunca eleva a confiança; um veredito do juiz
  corroborado pela referência conta como a comparação da identidade do modelo.

Os detetores núcleo comparam com a referência quando esta responde:
`model_identity` (uma impressão ou a sonda da data de corte respondida pelos
dois lados), `quality_judge` (a referência respondeu a todas as sondas e foi
mostrada ao juiz), `billing` (tokens de prompt contados por uma referência do
mesmo modelo no mesmo protocolo) e `capability` (a referência respondeu a uma
sonda que o alvo rejeitou). `context_window` nunca consulta a referência. Fora
do núcleo, `integrity`, `protocol_request` e `performance` também registam
`baseline_compared`, mas não conta para a confiança.

## Suites, detetores e modos

| Detetor | Id | Dimensão | A partir da suite |
|---|---|---|---|
| Conectividade e conclusão básica | `connectivity` | Conectividade | `smoke` |
| Conformidade com o protocolo de comunicação | `protocol` | Conformidade do protocolo | `standard` |
| Suporte aos atributos de pedido | `protocol_request` | Conformidade do protocolo | `standard` |
| Disponibilidade dos atributos de resposta | `protocol_response` | Conformidade do protocolo | `standard` |
| Janela de contexto real e truncagem | `context_window` | Janela de contexto | `deep` |
| Identidade do modelo e impressão digital de degradação | `model_identity` | Identidade do modelo | `standard` |
| Avaliação de qualidade / degradação por um LLM juiz | `quality_judge` | Identidade do modelo | `deep` (só com `--judge`) |
| Suporte ao esforço de raciocínio | `reasoning_support` | Identidade do modelo | `standard` |
| Canal de raciocínio | `reasoning_channel` | Identidade do modelo | `deep` |
| Verificação das capacidades declaradas | `capability` | Capacidades declaradas | `standard` |
| Verificação da capacidade multimodal (visão) | `vision` | Capacidades declaradas | `deep` |
| Esforço de raciocínio | `reasoning_effort` | Capacidades declaradas | `deep` |
| Autenticidade do streaming | `streaming` | Autenticidade do streaming | `standard` |
| Auditoria de faturação de tokens | `billing` | Faturação e utilização | `standard` |
| Fiabilidade e latência em concorrência | `reliability` | Fiabilidade em concorrência | `standard` |
| Sinais de transporte e gestão de segredos | `security` | Segurança do transporte | `smoke` |
| Determinismo e correção da cache | `determinism` | Integridade das respostas | `deep` |
| Deteção de prompt de sistema injetado | `injected_prompt` | Integridade das respostas | `deep` |
| Integridade das respostas / adulteração | `integrity` | Integridade das respostas | `deep` |
| Cache de prefixo de prompt (tempos) | `prompt_cache` | Integridade das respostas | `deep` |
| Sonda de desempenho | `performance` | Desempenho | `deep` (em `standard` só com uma referência, 5 pedidos) |

- **smoke** executa conectividade e segurança; **standard** acrescenta os
  detetores de protocolo, identidade, capacidades, streaming, faturação e
  fiabilidade; **deep** acrescenta as sondas de contexto longo, determinismo,
  visão, prompt injetado, integridade, cache de prompt e desempenho (e o juiz
  com `--judge`); **full** executa os mesmos detetores que deep e mede o
  desempenho com e sem streaming; **custom** executa todos os detetores das
  dimensões selecionadas, com a profundidade de deep.
  Das verificações de raciocínio, **standard** executa `reasoning_support`,
  **deep** acrescenta `reasoning_channel` e `reasoning_effort`, e **full**
  executa `reasoning_effort` em cada nível de esforço suportado em vez de
  dois.
- **Código puro (por omissão):** todos os detetores exceto `quality_judge`
  decidem com código determinístico — verificações de texto e de expressões
  regulares, aritmética, estatística de tempos. Não é necessário um segundo
  modelo.
- **Híbrido código + LLM (`--judge`):** `quality_judge` pergunta a um modelo
  juiz de confiança, configurado à parte (nunca o alvo), se as respostas do
  alvo se parecem com o modelo declarado. Sem `--judge-base-url`, o modo de
  comparação usa a referência como juiz.
- **Modo de comparação** (`ekte compare`) dá às sondas uma referência de
  confiança: `model_identity` regista a autoidentificação da referência ao lado
  da do alvo e envia também cada impressão e a sonda da data de corte à
  referência, `protocol_request` reenvia à referência os parâmetros rejeitados,
  `integrity` eleva a CRÍTICA uma substituição que a referência não faz,
  `quality_judge` mostra os dois lados ao juiz, `billing` compara os tokens de
  prompt, `capability` reenvia uma sonda rejeitada e `performance` sonda os
  dois endpoints alternadamente. A confiança só pode ser alta com uma
  referência, e só quando pelo menos duas dimensões núcleo foram de facto
  comparadas com ela (ver [Confiança do veredito](#confiança-do-veredito)).
  As verificações de raciocínio repetem as suas sondas decisivas na
  referência: `reasoning_support` os níveis com resultado inesperado,
  `reasoning_channel` as suas duas amostras e `reasoning_effort` toda a
  escada, cuja taxa de raciocínio na referência fixa também o teto da sua
  verificação de faturação.
- **Base de conhecimento:** o perfil do modelo declarado
  (`ekte/knowledge/data/*.yaml` mais as suas próprias entradas em `kb.db`)
  fornece a janela de contexto declarada, a saída máxima, o tokenizer, as
  capacidades, as palavras-chave de identidade e as impressões comportamentais
  com que as sondas são avaliadas. Cada relatório regista o perfil usado
  (`knowledge`). O id declarado corresponde a um perfil por id exato, alias
  ou nome normalizado e, caso contrário, de forma aproximada: pelo nome de
  perfil mais longo que contém (`gpt-4o-2024-11-20-custom` → `gpt-4o`), a menos
  que o resto do id nomeie outro nível ou variante (`gpt-5-mini` não é
  `gpt-5`), ou, para um id truncado, apenas quando o nome de um único modelo
  começa por ele. Um id genérico ou ambíguo (`gpt-4`, `claude`, `gemini-2.5`)
  fica assim sem perfil em vez de um nível adivinhado, muitas vezes mais
  barato. As impressões ao nível do fornecedor aplicam-se a cada um dos seus
  modelos; uma que só se ajusta a alguns (uma data de corte, um nível de
  tamanho) consta apenas nesses.
- **Idioma dos prompts:** cada texto de sonda está em `ekte/prompts/en.json` e
  é em inglês, seja qual for o idioma da interface; só as impressões cujo idioma
  *é* a medida declaram `prompt_lang` e `language_bound`. Cada relatório lista
  os idiomas das sondas usadas (`prompt_languages`).
- **Modelos de raciocínio:** uma sonda curta que termina no seu limite de saída
  com a resposta em falta, ou cortada depois de o raciocínio usar pelo
  menos metade do limite (`reasoning_tokens` reportados), é repetida uma vez
  com um limite de 4.096 tokens, para que um modelo que pensa antes de responder
  não seja lido como falha. As sondas cujo limite ou tempo é a medida
  (desempenho, cache de prompts, fiabilidade, prompt injetado, saída máxima, o
  atributo de pedido `max_tokens`) nunca são repetidas. Assim que se sabe que um
  endpoint raciocina (o seu perfil indica `reasoning: true`, ou após a sua
  primeira repetição deste tipo), as sondas curtas são enviadas desde o início
  com o limite de 4.096 tokens em vez de duas vezes.
  As verificações que tratam um modelo de raciocínio de outra forma
  (faturação, determinismo, saída máxima, atributos do pedido, streaming) reconhecem-no
  todas da mesma maneira: o perfil di-lo, o cliente aprendeu-o com uma
  repetição destas, ou uma resposta reporta tokens de raciocínio.
  As verificações de raciocínio verificam o próprio raciocínio — que níveis de
  esforço o endpoint aceita (`reasoning_support`), se o modelo raciocina e por
  que canal (`reasoning_channel`) e se mais esforço significa mais raciocínio
  (`reasoning_effort`) — e só correm quando o perfil tem um bloco
  `reasoning_control` (níveis de esforço aceites, nível por omissão,
  raciocínio visível, parâmetro do pedido); sem ele não enviam nada e reportam
  «sem referência».
- **Parâmetros do pedido:** os modelos de raciocínio recusam alguns
  parâmetros: no Chat Completions `max_tokens` (usam `max_completion_tokens`) e,
  em qualquer protocolo, parâmetros de amostragem como `temperature`. O cliente
  omite os parâmetros que o perfil lista em `unsupported_params` e envia o limite
  de saída como `max_completion_tokens` quando `max_tokens` consta da lista. Um
  endpoint sem perfil que nomeia um desses parâmetros num 4xx recebe o pedido
  mais uma vez, adaptado, e todos os pedidos seguintes saem adaptados desde o
  início; a tentativa recusada não conta como erro do relay. As sondas de
  `protocol_request` são enviadas tal como são construídas, pois julgam
  precisamente a recusa em bruto.

---

## `connectivity` — Conectividade

**Deteta.** Nenhum truque diretamente: é a porta de que dependem todos os
outros detetores. Separa uma chave morta ou mal configurada de um relay que
merece ser auditado.

**Como funciona.** `GET /v1/models` (regista se o modelo declarado aparece) e
uma completion de chat a `temperature=0` que pede ao modelo para repetir um
canário exato; regista a latência e o campo `model` devolvido.

**Escala de pontuação** (`ekte/detectors/connectivity.py`):

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `connectivity.models` | A lista de modelos (/v1/models) respondeu. | Aprovado | 100 pts |
|  | A lista de modelos (/v1/models) não respondeu; alguns relays desativam-na. | Aviso · Baixa | 60 pts |
| `connectivity.chat` | Uma completion de chat devolveu conteúdo e repetiu o canário. | Aprovado | 100 pts |
|  | Uma completion de chat devolveu conteúdo, mas não repetiu o canário. | Aprovado | 85 pts |
|  | A completion de chat falhou ou não devolveu conteúdo. | Falha · Alta | 0 pts |

O estado do detetor é o pior dos estados das suas verificações: um `/v1/models`
desativado dá um Aviso mesmo que o chat funcione.

**Ressalvas.** A ausência de `/v1/models` é benigna; muitos relays
desativam-na. Um erro de rede passageiro ou um 5xx pode fazer falhar a
verificação de chat: volte a executar a auditoria. A conectividade não prova nada sobre
*qual* modelo respondeu. As suas constatações nunca elevam o veredito de risco.

---

## `protocol` — Conformidade do protocolo

**Deteta.** Relays cujo middleware quebra o contrato do protocolo (turnos
perdidos, sequências de paragem ignoradas, erros malformados, campos de
resposta em falta ou a zero, parâmetros de pedido removidos). Cobre em parte
`capability.json-tool-fakery`.

### `protocol` — Conformidade com o protocolo de comunicação

**Como funciona.** Três sondas: uma conversa de vários turnos que tem de
recordar uma cor de um turno anterior; uma sequência `stop` que tem de
cortar a saída; e um pedido deliberadamente inválido (`messages` vazio) que tem
de ser rejeitado com um 4xx, idealmente com um corpo de erro ao estilo OpenAI.

A Responses API não tem parâmetro `stop`, por isso contra um alvo Responses API
o teste de paragem não é enviado e a verificação é registada como não aplicável
(não contabilizada) em vez de culpar o relay.

Quando a resposta está vazia, `finish_reason` é `stop` e a resposta trazia raciocínio, o ambiente de execução aplicou a sequência de paragem ao raciocínio: o modelo citou a palavra de paragem ao planear e a resposta terminou aí. Isto é comunicado como um resultado próprio (aviso, baixa) com os últimos 160 caracteres do raciocínio como evidência (nomes de utilizador de diretórios pessoais removidos), não como uma verificação inconclusiva. A sonda não é repetida: qualquer prompt que faça o modelo escrever a palavra de paragem também faz um modelo de raciocínio pensar nela.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `protocol.multi_turn` | A cor de um turno anterior foi recordada. | Aprovado | 100 pts |
|  | A cor de um turno anterior não foi recordada. | Aviso · Média | 55 pts |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Não contabilizado |
| `protocol.stop` | A saída parou na sequência de paragem. | Aprovado | 100 pts |
|  | Não foi possível confirmar o tratamento da paragem pelo texto. | Aviso · Baixa | 70 pts |
|  | Foi devolvido texto após a sequência de paragem. | Aviso · Baixa | 60 pts |
|  | A sequência de paragem terminou o raciocínio, por isso não foi devolvida nenhuma resposta. | Aviso · Baixa | 70 pts |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Não contabilizado |
|  | A Responses API não tem parâmetro stop; não é verificado nem contabilizado. | Info | Não contabilizado |
| `protocol.error_schema` | Rejeitada com um 4xx e um corpo de erro no estilo OpenAI. | Aprovado | 100 pts |
|  | Rejeitada com um 4xx, mas o corpo não segue o estilo OpenAI. | Aviso · Baixa | 80 pts |
|  | Sem resposta HTTP; não foi possível confirmar o tratamento de erros do cliente. | Aviso · Baixa | 55 pts |
|  | Outro estado HTTP; não foi possível confirmar o tratamento de erros do cliente. | Aviso · Baixa | 55 pts |
|  | O pedido inválido causou um erro de servidor (5xx). | Falha · Média | 35 pts |
|  | O pedido inválido foi aceite (2xx). | Falha · Média | 30 pts |

### `protocol_response` — Disponibilidade dos atributos de resposta

**Como funciona.** Uma chamada normal sem streaming; cada atributo do protocolo
do alvo (OpenAI Chat Completions, Anthropic Messages ou OpenAI Responses;
catálogo em `ekte/detectors/wire_attrs.py`) é avaliado no corpo em bruto. Os
atributos principais são, por exemplo, `model`,
`choices[0].message.role/content`, `finish_reason`, `usage.prompt_tokens`,
`usage.completion_tokens` e `usage.total_tokens` (que tem de ser a soma dos
dois); os secundários são `id`, `object`, `created`/`created_at`,
`choices[0].index` e `type`. Um zero onde uma contagem tem de ser positiva
(`completion_tokens: 0` para uma resposta não vazia) conta como zero, não como
válido.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `protocol_response.core` (Atributos de resposta principais) | Presente com um valor válido. | Aprovado | 100 pts |
|  | Presente mas zero ou vazio (p. ex. completion_tokens: 0). | Falha · Média | 20 pts |
|  | Presente com tipo ou valor errado (p. ex. total ≠ soma das partes). | Aviso · Média | 40 pts |
|  | Ausente da resposta. | Falha · Média | 0 pts |
| `protocol_response.minor` (Atributos de resposta secundários) | Presente com um valor válido. | Aprovado | 100 pts |
|  | Presente mas zero ou vazio. | Aviso · Baixa | 50 pts |
|  | Presente com tipo ou valor errado. | Aviso · Baixa | 70 pts |
|  | Ausente da resposta. | Aviso · Baixa | 60 pts |
| `protocol_response.call` (Sonda dos atributos de resposta) | A chamada de sonda não devolveu um corpo de resposta para avaliar. | Inconclusivo · Baixa | Não contabilizado |

### `protocol_request` — Suporte aos atributos de pedido

**Como funciona.** É enviado cada parâmetro de pedido do protocolo (cerca de
cinco chamadas). Os parâmetros com efeito observável têm a sua própria chamada
e têm de o mostrar: `system`/`instructions` respeitado, o limite de saída termina
em `finish_reason: length`, `n: 2` devolve duas escolhas, `logprobs` é
devolvido. Os parâmetros que só têm de ser aceites (`temperature`, `top_p`,
`seed`, penalizações, `user`, `top_k`, `metadata`) partilham uma chamada e só
são repetidos um a um se esta for rejeitada. Um 4xx conta como limite do modelo
(não contabilizado) em vez de rejeição quando a base de conhecimento lista o
parâmetro em `unsupported_params`, quando um parâmetro de amostragem é enviado a
um modelo de raciocínio ou quando uma referência com o mesmo protocolo também o
rejeita. Ferramentas e modo JSON ficam em `capability`, `stop` em `protocol`, a
utilização em streaming em `streaming`.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `protocol_request.param` (Parâmetros de pedido) | Aceite, e o seu efeito é visível na resposta. | Aprovado | 100 pts |
|  | Aceite (o seu efeito não é observável numa única resposta). | Aprovado | 100 pts |
|  | Aceite, mas o seu efeito está ausente da resposta. | Aviso · Baixa | 50 pts |
|  | Rejeitado com um 4xx (possivelmente um limite do próprio modelo). | Aviso · Baixa | 40 pts |
|  | Rejeitado com um 4xx, enquanto a referência o aceita. | Falha · Média | 15 pts |
|  | Rejeitado, mas o próprio modelo não o suporta; não contado. | Info | Não contabilizado |
|  | Erro do servidor ou sem resposta; não contado. | Inconclusivo · Baixa | Não contabilizado |

**Ressalvas.** Os gateways podem acrescentar campos próprios do fornecedor; só
são assinalados campos obrigatórios em falta ou inválidos. A tradução entre os
dialetos Anthropic e OpenAI remodela legitimamente algumas estruturas. Confirme
um defeito suspeito repetindo-o e, se possível, no modo de comparação.

---

## `context_window` — Janela de contexto

**Deteta.** `context.window-truncation` (um relay anuncia 128K/200K/1M mas
corta o prompt em silêncio) e `context.lost-in-middle-rag` (uma camada barata de
RAG/resumo só reencaminha partes do prompt).

**Como funciona.** Recuperação de uma agulha num palheiro a `temperature=0`: um
marcador único é inserido num texto de enchimento não repetitivo, e o modelo
tem de o devolver.

- **Janela sondada.** A sonda vai até `upper` = a janela declarada, limitada
  por `--max-context-tokens` (200K por omissão). Cada veredicto é julgado face ao
  degrau superior (90% de `upper`, abaixo), nunca face à parte de uma janela
  declarada maior que fica acima do limite.
- **Os tamanhos são tokens reais.** A estimativa de tokens embutida no ekte
  conta este enchimento abaixo dos tokenizers reais, por isso cada prompt é
  construído a tamanho ÷ o fator da família de tokenizers segundo a estimativa
  (agulha e pergunta incluídas): um degrau de tamanho N cabe em N tokens reais.
  Os fatores foram medidos offline com os tokenizers publicados (issue #261):
  `o200k_base` / `o200k_harmony` 1,12, `moonshot-bpe` 1,14, `deepseek-bpe` 1,15,
  `cl100k_base` / `llama-3.3` 1,16, `glm` 1,22, `nemotron-3` 1,38, `gemma` 1,39,
  `cohere` 1,40, `qwen` 1,41.
  As famílias cujo tokenizer não é publicado (`claude-bpe-*`, `gemini`, `grok`)
  usam 1,2. O fator usado aparece como `real_per_heuristic` nas evidências. Os tamanhos nas evidências
  (`size`, `effective_window`, `top_rung`) são esses orçamentos de tokens reais;
  as linhas da escada trazem também a estimativa com que um prompt foi
  construído (`heuristic_tokens`) e os tokens de prompt que o endpoint reportou
  para ele (`prompt_tokens`).

1. Uma escada de no máximo sete tamanhos, dividida ao meio a partir de um
   **degrau superior a 90% de `upper`** (nenhum degrau atinge a janela inteira,
   o que deixa espaço para a resposta e o template de chat) até um mínimo de 1K
   (`context_probe_floor_tokens`); uma janela pequena baixa o mínimo para um
   quarto do degrau superior (uma janela de 2K sonda ~460, ~920 e ~1,8K). Cada
   tamanho é sondado primeiro com a agulha no **início** (profundidade 0,0): uma
   truncagem que mantém a pergunta no fim do prompt só pode descartar o seu
   início (um servidor local que corta o prompt ao seu comprimento de contexto
   mantém o fim), por isso uma recuperação aí aprova o tamanho numa só chamada.
   Uma falha é verificada no fim (profundidade 0,95); se o fim for recuperado, o
   início é sondado mais uma vez com uma agulha nova, e uma segunda falha
   reprova o tamanho como **truncagem pelo início** (indicada nas evidências do
   veredicto). No máximo três chamadas por tamanho; a escada para na primeira
   falha confirmada.
2. Dois passos de pesquisa binária entre o último tamanho recuperado e o primeiro
   que falhou.
3. Perda no meio: com min(32K, janela medida), a agulha é colocada nas
   profundidades 0,1, 0,5 e 0,9. Se o início e o fim forem recuperados mas o
   meio não, o meio é sondado mais uma vez com uma agulha nova; só uma segunda
   falha é uma constatação.
4. Um 4xx cuja mensagem refere o comprimento do contexto é uma rejeição por
   tamanho; uma rejeição de `max_tokens` (modelos de raciocínio) é repetida com
   `max_completion_tokens` e nunca é lida como um teto.
5. Uma sonda que esgota o tempo ou recebe um erro (outro parâmetro rejeitado,
   um erro HTTP, um 5xx, uma resposta vazia ou malformada) encerra a escada sem
   contar como falha: a janela acima do último tamanho recordado é reportada
   como não verificada (inconclusiva, sem pontuação), nunca como truncamento nem
   `no_recall`. Só uma resposta sem a agulha é uma falha.

A janela medida (o maior tamanho recordado) é comparada com o degrau superior:
recordar no degrau superior é coerente (ou, se a janela declarada exceder o
limite, **verificada até ao limite**: a janela acima dele não foi testada);
abaixo disso, o veredicto deduz a parte do degrau superior não recordada
(`top_rung_share`) — um aviso a partir de metade do degrau superior, uma falha
abaixo. O veredicto e a dedução usam a mesma referência, por isso um aviso
nunca deduz mais de 50 pontos. Quando só o degrau superior falhou e o endpoint
reportou para o maior tamanho recordado mais de 5% de tokens de prompt acima do
seu orçamento, a sonda **excedeu-se** (o tokenizer do endpoint conta o
enchimento de forma mais densa do que o fator permite): a janela acima é
reportada como não testada (Info), nunca como curta nem como rejeição abaixo do
declarado. Sem janela declarada, a medida é reportada mas não pontuada.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `context_window.window` (Janela de contexto efetiva) | A recordação manteve-se no degrau superior (90% da janela sondada): sem dedução. | Aprovado | Sem dedução |
|  | Recordação verificada até ao limite da sonda; a janela declarada acima dele não foi testada. | Aprovado | Sem dedução |
|  | Só o degrau superior falhou e o endpoint contou o maior prompt recordado mais de 5% acima do seu orçamento: a sonda excedeu-se, a janela acima dele não foi testada. | Info | Sem dedução |
|  | A recordação manteve-se a partir de metade do degrau superior, mas não no degrau superior; deduz a parte do degrau superior não recordada. | Aviso · Média | até −50 pts |
|  | A recordação falhou abaixo de metade do degrau superior; deduz a parte do degrau superior não recordada. | Falha · Alta | até −100 pts |
|  | Nem o menor tamanho de sonda recordou a agulha. | Falha · Alta | −100 pts |
| `context_window.lost_in_middle` | O início e o fim foram recordados, mas o meio não, por duas vezes. | Aviso · Média | −15 pts |
| `context_window.rejected_below_claim` | Um prompt bem abaixo da janela declarada foi rejeitado como longo demais. | Falha · Alta | Sem dedução |
| `context_window.measured` | Não há janela declarada para comparar: apenas medido, não pontua. | Info | Sem dedução |
| `context_window.no_ladder` | Nenhum tamanho de sonda coube entre o mínimo e o limite. | Inconclusivo · Baixa | Sem dedução |
| `context_window.timed_out` | Uma sonda esgotou o tempo antes de atingir a janela declarada: um endpoint lento, não uma prova de truncamento. | Inconclusivo · Baixa | Sem dedução |
| `context_window.probe_error` | Uma sonda recebeu um erro (parâmetro rejeitado, erro HTTP ou do servidor) antes do degrau superior: não é evidência de truncamento. | Inconclusivo · Baixa | Sem dedução |

**Ressalvas.** Os modelos genuínos de contexto longo também perdem agulhas no
meio; por isso só uma falha na **extremidade** é lida como truncagem. A
recuperação perto do teto é probabilística; volte a executá-la antes de concluir.
A sonda é limitada por `--max-context-tokens`, pelo que uma janela maior não é
exercitada por completo (aumente-o para sondar mais longe). O degrau superior
fica a 90% da janela e o orçamento de tokens é prudente, pelo que os últimos
~10-15% de uma janela nunca são sondados. Compare com uma referência de
confiança para separar o comportamento do modelo do de uma camada intermédia.

---

## `model_identity` — Identidade do modelo

**Deteta.** `downgrade.silent-substitution` (um nome premium sobre um backend
mais barato ou aberto), bem como sinais de `downgrade.reasoning-collapse`,
`downgrade.quantized-distilled` e `downgrade.partial-probabilistic-routing`
quando alteram o comportamento.
`reasoning_channel` verifica diretamente `downgrade.reasoning-collapse`, e
`reasoning_support` acrescenta como prova de identidade os níveis de esforço que
um modelo aceita.

### `model_identity` — Identidade do modelo e impressão digital de degradação

**Como funciona.** O que corre depende do perfil do modelo declarado: a
autoidentificação e o campo `model` devolvido sempre, a sonda da data de corte
quando o `knowledge_cutoff` do perfil indica um mês, e as impressões de código
puro do perfil, primeiro as do próprio modelo. Só as impressões próprias do
modelo o distinguem de um modelo mais barato do mesmo fornecedor (`gpt-4o`
servido por `gpt-4o-mini`); as verificações de marca e as impressões comuns ao
fornecedor valem para todos os seus modelos, e a data de corte é muitas vezes
partilhada.

1. **Autoidentificação** a `temperature=0`, comparada por palavras inteiras com
   as palavras-chave de identidade do perfil (a marca genuína) e com uma lista
   de marcas rivais (`identity_forbidden` do perfil mais uma lista incorporada).
   Uma marca rival só conta se a genuína estiver ausente; «Sou o Claude, não o
   GPT» é um contraste benigno.
   A marca genuína são as `identity_keywords` do perfil mais os seus próprios
   nomes: a chave do fornecedor, o nome inicial do nome de apresentação do
   fornecedor, a primeira palavra do id e da família do modelo, e os restantes
   nomes desse fabricante na lista incorporada (`z.ai` também abrange `zhipu`).
   Um modelo que nomeia o seu próprio fabricante nunca é, por isso, uma marca
   rival, mesmo quando `identity_keywords` está vazio. Os nomes derivados
   nunca se sobrepõem a `identity_forbidden`, as palavras genéricas («ai»,
   «platform», …) nunca contam, e a marca própria de uma plataforma não conta
   para o modelo de outro fabricante que serve.
   Palavras de marca que também são palavras comuns (`step`, `command`, `seed`, `spark`, `meta`, `yi`, `grok`) só contam
   nesta autoidentificação e só escritas como nome («Meta», «Command R»,
   «grok-2»; no início de uma frase ou item de lista só com uma versão
   anexada, «Step-2»); nas
   respostas de impressão digital nunca contam, portanto «let me think step
   by step» não é uma marca rival. Um fornecedor que seja dono de uma dessas
   palavras mantém-na como própria.
2. **Impressões comportamentais** da base de conhecimento: até seis sondas de código puro, verificadas com
   `expect_contains`, `expect_contains_any`, `expect_not_contains` ou
   `expect_regex`; saída limitada a 512 tokens. Os termos de `expect_not_contains` só contam como palavras inteiras (`meta`
   não é encontrado em `metadata`; pode seguir-se uma versão, como em
   `Qwen2.5`). Uma sonda que
   precisa de mais saída (por exemplo, uma verificação da saída máxima) é
   ignorada, aparece como Info e outra sonda ocupa o seu lugar. Uma
   impressão que se desvia
   desconta a sua parte do peso sobre 100 pontos (25 no máximo); sozinha fica
   BAIXA, duas ou mais acrescentam uma constatação agregada MÉDIA.
   No modo de comparação cada sonda é também enviada à referência: um desvio que
   a referência não partilha fica corroborado (MÉDIA); um que a referência
   partilha é um problema da base de conhecimento, não uma prova contra o relay,
   e fica registado como Info sem dedução (evidência `baseline_also_diverged`).
   Uma marca rival continua ALTA em qualquer caso.
   O que corre depende da base de conhecimento: só alguns perfis incluídos têm
   sondas de código puro próprias; a maioria só tem as do seu fornecedor, quase
   sempre um segundo pedido de autoidentificação, um facto datado ou um artefacto
   do tokenizer a que todos os modelos do fornecedor respondem da mesma forma, e
   cerca de um terço não tem nenhuma. Por isso, os modelos de um mesmo fornecedor
   em geral não se distinguem sem um juiz ou uma referência (ver
   `model_identity.model_specific` mais abaixo).
3. **Data de corte do conhecimento** (`model_identity.cutoff`), quando o
   `knowledge_cutoff` do perfil é `YYYY-MM` ou `YYYY-MM-DD`: pergunta-se ao
   modelo a sua data de corte no formato `CUTOFF=YYYY-MM`. A 6 meses ou menos da
   do perfil é coerente; mais de 12 meses antes, como responderia um modelo mais
   antigo do fornecedor, é um aviso BAIXA que desconta como uma impressão de
   peso 1 e conta para a constatação agregada; qualquer outra diferença fica
   registada como Info; uma resposta sem esse formato é inconclusiva. Uma data de
   corte declarada pelo próprio modelo é evidência fraca, por isso esta
   verificação nunca é ALTA; no modo de comparação a referência corrobora-a ou
   afasta-a como a uma impressão.
   **Atualidade do conhecimento** (`model_identity.recency`) corre com ela,
   para os mesmos perfis: pergunta-se ao modelo KNOWN ou UNKNOWN para um mês 6
   meses antes do corte do perfil e outro 9 meses depois, ambos calculados em
   tempo de execução (o nonce da execução afasta cada um até 2 meses, pelo que
   os meses variam entre execuções). KNOWN antes e não KNOWN depois é coerente;
   UNKNOWN antes, como responderia um modelo com corte anterior, é um aviso
   BAIXO que desconta como uma impressão digital de peso 1 (MÉDIO quando a
   referência responde KNOWN); KNOWN depois é registado como Info. As respostas são uma autodeclaração do modelo sobre os seus dados de treino, não um teste do que realmente sabe (um modelo pode simplesmente adivinhar o seu corte); os resultados dizem-no, a sua evidência traz `method: self_report` e o peso fica em 1. Sondas sobre eventos datados e verificáveis são um trabalho posterior previsto. Repete a
   evidência da verificação do corte, pelo que não conta para o agregado. Os
   desvios são valores iniciais estimados, ainda não calibrados com modelos
   genuínos ([#290](https://github.com/mn567250/ekte/issues/290)). Sem mês de
   corte no perfil nenhuma das duas verificações corre e nada é enviado.
4. **Campo `model` devolvido** por uma chamada simples, comparado com o modelo
   declarado e com o id enviado (um alias de implementação pode diferir do
   declarado). Ambos os ids são primeiro normalizados: minúsculas, sem
   prefixo `provider/` ou `vendor.` (`openai/`, `models/`, `anthropic.`), sem
   `:tag`, `-v2:0` do Bedrock ou data de snapshot. Depois decide a base de
   conhecimento: um id que resolve para o perfil do modelo declarado é
   coerente (exato, alias ou snapshot), um que resolve para outro perfil
   diverge, e as evidências nomeiam ambos os perfis. Um id que a base de
   conhecimento não consegue identificar é assinalado quando traz uma palavra
   de gama inferior que o pedido não tem (`mini`, `flash`, `lite`, `8b`, …,
   apenas como palavra inteira, por isso `mini` não é encontrado em
   `gemini`), nomeia outra família ou traz outro número de versão (`gpt-4o` →
   `gpt-3.5-turbo`); um id diferente que nada disto explica é registado como
   desconhecido, sem dedução.

Sem perfil na base de conhecimento, o detetor é inconclusivo.
Também é inconclusivo e sem pontuação (`model_identity.no_evidence`)
quando nem a autoidentificação nem nenhuma impressão digital deram uma
resposta utilizável e o campo `model` devolvido não diverge: um relay que
rejeita ou esvazia cada pedido não fornece evidência de identidade, e o
eco do nome solicitado sozinho não prova nada. Evidência parcial pontua
normalmente.

Quando nenhuma das impressões próprias do modelo respondeu e não foi usada
referência nem juiz, uma constatação Info (`model_identity.model_specific`,
evidência `model_specific_checks: 0`) indica que as respostas condizem com o
fornecedor mas que o modelo concreto não foi verificado. Cada resultado regista
`model_specific_checks`.
O resumo do veredicto e o motivo da dimensão de identidade do modelo também o dizem.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `model_identity.self_id` | A autodescrição nomeou a marca genuína. | Aprovado | Sem dedução |
|  | A autodescrição nomeou uma marca rival e não a genuína. | Falha · Alta | teto 20 |
|  | A autodescrição nomeou a marca genuína e uma rival (geralmente uma comparação inofensiva). | Aviso · Baixa | Sem dedução |
|  | A autodescrição não nomeou nem a marca genuína nem uma rival. | Aviso · Baixa | Sem dedução |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo | Sem dedução |
| `model_identity.fp` (Impressões comportamentais) | A resposta correspondeu ao comportamento nativo do modelo declarado. | Aprovado | Sem dedução |
|  | A resposta divergiu do comportamento nativo: desconta a parcela de peso da sonda em 100 pontos. | Aviso · Baixa | até −25 pts |
|  | A resposta divergiu do comportamento nativo enquanto a da referência correspondia: desconta a parte do peso da sonda sobre 100 pontos. | Aviso · Média | até −25 pts |
|  | A resposta divergiu, mas a da referência também: um problema da base de conhecimento, não uma prova contra o relay; sem desconto. | Info | Sem dedução |
|  | A resposta nomeou uma marca rival e não a genuína: desconta a parcela de peso da sonda. | Falha · Alta | até −25 pts · teto 20 |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo | Sem dedução |
|  | A sonda precisa de mais saída do que o limite de identidade de 512 tokens; não executada. | Info | Sem dedução |
| `model_identity.cutoff` | A data de corte de conhecimento declarada está a 6 meses ou menos da do modelo declarado. | Aprovado | Sem dedução |
|  | A data de corte de conhecimento declarada é mais de 12 meses anterior à do modelo declarado: desconta a sua parte do peso sobre 100 pontos como uma impressão digital. | Aviso · Baixa | até −25 pts |
|  | A data de corte de conhecimento declarada é mais de 12 meses anterior enquanto a da referência é coerente: desconta a sua parte do peso sobre 100 pontos. | Aviso · Média | até −25 pts |
|  | A data de corte de conhecimento declarada é mais de 12 meses anterior, mas a da referência também: um problema da base de conhecimento, não uma prova contra o relay; sem desconto. | Info | Sem dedução |
|  | A data de corte de conhecimento declarada difere em mais de 6 meses, mas não é mais de 12 meses anterior: registada, não avaliada. | Info | Sem dedução |
|  | Nenhuma resposta no formato CUTOFF=YYYY-MM para avaliar. | Inconclusivo | Sem dedução |
| `model_identity.recency` | Autodeclaração: o modelo diz que os seus dados de treino cobrem eventos de 6 meses antes do corte declarado e não os de 9 meses depois. | Aprovado | Sem dedução |
|  | Autodeclaração: o modelo diz que os seus dados de treino não cobrem eventos de 6 meses antes do corte declarado, como responderia um modelo com corte anterior: deduz a sua parte do peso sobre 100 pontos. | Aviso · Baixa | até −25 pts |
|  | Autodeclaração: o modelo diz que os seus dados de treino não cobrem eventos de 6 meses antes do corte declarado enquanto a referência diz que sim: deduz a sua parte do peso sobre 100 pontos. | Aviso · Média | até −25 pts |
|  | Autodeclaração: o modelo diz que os seus dados de treino não cobrem eventos de 6 meses antes do corte declarado, mas a referência diz o mesmo: um problema da base de conhecimento, não uma prova contra o relay; sem dedução. | Info | Sem dedução |
|  | Autodeclaração: o modelo diz que os seus dados de treino cobrem eventos de 9 meses depois do corte declarado: registado, não avaliado. | Info | Sem dedução |
|  | Nenhuma autodeclaração KNOWN ou UNKNOWN para avaliar. | Inconclusivo | Sem dedução |
| `model_identity.fp_aggregate` | Duas ou mais impressões comportamentais divergiram. | Aviso · Média | Sem dedução |
| `model_identity.model_field` | O campo model devolvido correspondeu ao modelo solicitado. | Aprovado | Sem dedução |
|  | O campo model devolvido indica um modelo diferente ou menor. | Aviso · Média | Sem dedução |
|  | O campo model devolvido indica outro id que o ekte não consegue identificar: registado, não avaliado. | Info | Sem dedução |
|  | A resposta não tinha um campo model utilizável. | Inconclusivo | Sem dedução |
| `model_identity.model_specific` | Nenhuma verificação conseguiu distinguir o modelo declarado de outros modelos do seu fornecedor e não foi usada referência nem juiz: o fornecedor é coerente, o modelo concreto não foi verificado. | Info | Sem dedução |
| `model_identity.no_evidence` | Nem a autoidentificação nem nenhuma impressão digital deram uma resposta utilizável e o campo model não divergiu: sem pontuação. | Inconclusivo | Sem dedução |

### `quality_judge` — Avaliação de qualidade / degradação por um LLM juiz

**Como funciona.** Só com `--judge` (a partir de deep). Uma curta série de
prompts que distinguem gamas (raciocínio em vários passos, uma tarefa de código
precisa, seguimento de instruções com nuances) vai para o alvo e, no modo de
comparação, para a referência; um juiz de confiança separado só vê as respostas
e devolve um veredito com a sua confiança. O juiz recebe o modelo declarado (`claimed_model` se estiver definido; caso
contrário, o id pedido). Um veredito do juiz só é ALTO se o juiz tiver
indicado confiança **alta** e uma referência utilizável tiver corroborado a
diferença — uma que devolveu uma resposta não vazia para cada sonda que o alvo
respondeu. Uma confiança baixa, média, ausente ou desconhecida fica em
MÉDIA, tal como uma referência que falhou ou deixou sondas sem resposta.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `quality_judge.verdict` (Veredito do juiz LLM) | O juiz considerou as respostas compatíveis com o modelo declarado. | Aprovado | 100 pts |
|  | O juiz considerou as respostas diferentes do modelo declarado (confiança baixa, média ou não indicada). | Aviso · Média | 50 pts |
|  | O juiz tem a certeza de que as respostas diferem do modelo declarado (sem referência utilizável). | Aviso · Média | 25 pts |
|  | O juiz tem a certeza e uma referência de confiança corroborou a diferença. | Falha · Alta | 25 pts |
|  | O juiz não conseguiu chegar a um veredito. | Inconclusivo · Baixa | Não contabilizado |
|  | Não há respostas do alvo para julgar. | Inconclusivo · Baixa | Não contabilizado |

**Ressalvas.** As API oficiais atualizam os snapshots em silêncio; um desvio
pode ser deriva benigna — o ekte reporta «divergente», nunca «substituição
provada». Os modelos alucinam o próprio nome, pelo que a autoidentificação
sozinha nunca decide. Um relay poderia memorizar uma série fixa de sondas. Um
veredito de confiança alta exige o modo de comparação contra o snapshot exato
declarado.

**Não implementado.** A impressão digital por distância de embeddings (estilo
LLMmap), os testes estatísticos de duas amostras e a amostragem em grande volume
contra o encaminhamento probabilístico são linhas de investigação, não
verificações atuais.

### `reasoning_support` — Suporte ao esforço de raciocínio

**Como funciona.** A partir de standard, e só quando o perfil declara um
modelo de raciocínio com um bloco `reasoning_control` na base de conhecimento;
caso contrário, nada é enviado nem pontuado. Os níveis de esforço que um modelo
aceita diferem entre modelos do mesmo fornecedor, por isso isto é evidência de
identidade ao nível do modelo. Um valor de controlo inválido e cada nível
conhecido (`none` a `max`, mais qualquer outro nível do perfil) são enviados uma
vez no caminho de esforço do protocolo, sem adaptação de parâmetros e com espaço
para 1024 tokens de saída. O prompt é um pedido curto numa de várias formulações, escolhida pelo nonce da execução, para que nenhum texto fixo denuncie a sonda; todas as chamadas de uma execução enviam o mesmo texto.
O controlo só conta como validado quando é rejeitado
com um 4xx enquanto pelo menos um nível que a base de conhecimento lista foi
aceite com o mesmo corpo: então a rejeição diz respeito ao valor de esforço, não
ao pedido. Um 408, 425 ou 429 é uma resposta temporária, não uma rejeição, e
conta como sem resposta para o controlo e para cada nível. Com um controlo
validado, um nível que a base de conhecimento lista tem de ser aceite e um que
não lista tem de ser recusado. Sem controlo validado, a aceitação não prova
nada, por isso nenhum nível aceite é contado e a pontuação vem só do controlo.
Quando a base de conhecimento diz que o fornecedor não valida o valor
(`validates: false`), ou a linha de base também o aceita, um controlo aceite é
informativo. Um nível que devia ser recusado e é aceite é enviado uma segunda
vez e só é HIGH quando ambas as chamadas são aceites, o controlo foi validado e a
sonda correu no protocolo nativo do fornecedor (Anthropic Messages para os
modelos Claude, Chat Completions para fornecedores cuja própria API o fala, e
ainda a Responses API para a OpenAI; ver o guia da base de conhecimento), ou
quando a linha de base no mesmo protocolo recusa o nível. Noutro protocolo, uma
camada de tradução pode validar segundo o seu próprio vocabulário e converter um
nível real mas não suportado num que o modelo aceita, por isso o resultado fica
limitado a médio. Em modo de comparação, os níveis rejeitados ou aceites fora do
protocolo nativo também vão para a linha de base, o que distingue um relay que
descarta um nível de um limite do modelo; um controlo aceite também vai para a
linha de base.

Sem referência, um nível que a base de conhecimento lista e que um host desta máquina ou de uma rede privada (o mesmo teste que `security.tls` usa) rejeita com um 4xx é um limite do runtime que serve o modelo, por exemplo um servidor local que valida o esforço com a sua própria lista: é informativo e não eleva o risco nem limita a pontuação. Os valores que o erro lista são guardados como prova. A lista de valores de um endpoint remoto não é tal prova, pois uma API do fornecedor que serve outro modelo lista os valores desse modelo da mesma forma; aí o nível continua rejeitado.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `reasoning_support.control` | O valor de esforço inválido foi rejeitado com um 4xx enquanto um nível que a base de conhecimento lista era aceite: o parâmetro chega a um endpoint que o valida; não contado. | Info | Não contabilizado |
|  | O valor de esforço inválido foi aceite: o relay remove o parâmetro ou não o valida. | Aviso · Baixa | 60 pts |
|  | O valor de esforço inválido foi aceite, pois segundo a base de conhecimento o fornecedor não o valida; não contado. | Info | Não contabilizado |
|  | O valor de esforço inválido foi aceite, e a linha de base também o aceita; não contado. | Info | Não contabilizado |
|  | O valor de esforço inválido foi rejeitado com um 4xx, mas nenhum nível que a base de conhecimento lista foi aceite, por isso a rejeição pode dizer respeito ao pedido e não ao valor; não contado. | Inconclusivo · Baixa | Não contabilizado |
|  | Erro do servidor ou sem resposta; não contado. | Inconclusivo · Baixa | Não contabilizado |
| `reasoning_support.level` (Níveis de esforço de raciocínio) | Um nível que a base de conhecimento lista foi aceite, enquanto o valor inválido era rejeitado. | Aprovado | 100 pts |
|  | Um nível que a base de conhecimento lista foi aceite, mas não está demonstrado que o valor inválido é rejeitado, por isso a aceitação não prova nada; não contado. | Info | Não contabilizado |
|  | Um nível que a base de conhecimento não lista foi recusado com um 4xx. | Aprovado | 100 pts |
|  | Um nível que a base de conhecimento não lista foi recusado, mas também todos os que lista, por isso a recusa pode dizer respeito ao pedido; não contado. | Inconclusivo · Baixa | Não contabilizado |
|  | Um nível que a base de conhecimento lista foi rejeitado com um 4xx, sem referência para comparar. | Aviso · Média | 30 pts |
|  | Um nível que a base de conhecimento lista foi rejeitado com um 4xx por um host local ou de rede privada: um limite do runtime que serve o modelo; não contabilizado. | Info | Não contabilizado |
|  | Um nível que a base de conhecimento lista foi rejeitado com um 4xx, enquanto a referência o aceita. | Falha · Média | 15 pts |
|  | Um nível que a base de conhecimento lista também foi rejeitado pela referência: um limite do modelo; não contado. | Info | Não contabilizado |
|  | Um nível que o modelo declarado recusa foi aceite em duas chamadas, enquanto o valor inválido era rejeitado, no protocolo nativo do fornecedor ou com a linha de base a recusá-lo: é servido outro modelo. | Falha · Alta | 0 pts |
|  | Um nível que o modelo declarado recusa foi aceite em duas chamadas, enquanto o valor inválido era rejeitado, mas não no protocolo nativo do fornecedor: uma camada de tradução pode converter o nível num que o modelo aceita. | Aviso · Média | 30 pts |
|  | Um nível que a base de conhecimento não lista foi aceite, mas não está demonstrado que o valor inválido é rejeitado, por isso isto não prova nada; não contado. | Inconclusivo · Baixa | Não contabilizado |
|  | Um nível que o modelo declarado recusa foi aceite uma vez, mas não na repetição; não contado. | Inconclusivo · Baixa | Não contabilizado |
|  | Erro do servidor ou sem resposta; não contado. | Inconclusivo · Baixa | Não contabilizado |
| `reasoning_support.applicable` | O perfil não declara um modelo de raciocínio, por isso nenhum nível de esforço foi enviado. | Info | Não contabilizado |
|  | A base de conhecimento não tem referência de controlo do raciocínio para este modelo, por isso nenhum nível de esforço foi enviado. | Info | Não contabilizado |

**Ressalvas.** O veredicto vale o que vale a lista de níveis da base de
conhecimento; um fornecedor que acrescenta um nível a um modelo fá-lo parecer
aceite sem suporte até o perfil ser atualizado. Um relay que remove o
parâmetro torna cada nível inverificável em vez de suspeito, e só o controlo é
pontuado. Um fornecedor cuja API nativa não é nenhum dos protocolos do ekte
(p. ex. Gemini) nunca obtém HIGH sem linha de base.

### `reasoning_channel` — Canal de raciocínio

**Como funciona.** Deep e full, e só quando o perfil declara um modelo de
raciocínio com um bloco `reasoning_control` na base de conhecimento; caso
contrário nada é enviado nem pontuado. Um pequeno enigma (o menor número com
três restos dados; os números, a formulação e a palavra-chave da resposta mudam
a cada execução, para que nenhuma frase fixa denuncie a sonda) é enviado duas
vezes com esforço `high`, ou o nível suportado mais alto abaixo dele, sem
streaming e com espaço para 8192 tokens de saída. Uma amostra mostra raciocínio
quando o uso discrimina tokens de raciocínio, quando voltam texto ou blocos de
raciocínio, ou quando os tokens de saída reportados são pelo menos 1,5 vezes a
resposta visível e pelo menos 20 a mais. Os tokens de raciocínio que o uso
declara (256 ou mais) têm de caber no tempo que o pedido demorou: no máximo 3
vezes a taxa própria da referência em modo de comparação, senão 3 vezes a taxa
de descodificação do perfil, senão 10.000 tokens por segundo, bem acima dos
fornecedores conhecidos mais rápidos. Uma amostra que os declara mais depressa
não é creditada e torna a presença um aviso médio, pois um relay pode escrever
qualquer número no uso, mas não poupar o tempo. Presença: ambas as amostras
respondidas e nenhuma com raciocínio é HIGH, um substituto sem raciocínio
(`downgrade.reasoning-collapse`); uma amostra falhada deixa-a por avaliar.
Forma, avaliada só quando há raciocínio: texto de raciocínio em bruto em ambas
as amostras de um modelo cuja entrada na base de conhecimento diz `visible:
none` é HIGH. O texto é em bruto quando o seu comprimento (4 caracteres por
token) é pelo menos um quarto dos tokens de raciocínio declarados, ou quando
chega por um canal só de texto em bruto do protocolo nativo do fornecedor
(Responses `reasoning_text`). Texto do tamanho de um resumo, ou texto numa só
amostra, pode vir de um relay que acrescenta resumos e é informativo. Nenhum
texto onde a entrada diz `raw` ou `summary` é um aviso baixo. Texto bruto contra
resumo não é pontuado de outro modo; a evidência regista os caracteres de
raciocínio face aos tokens de raciocínio, os tokens por segundo declarados e se
o enigma foi resolvido. A resposta não é pontuada: um modelo forte sem
raciocínio também resolve um pequeno enigma de restos, e um modelo de raciocínio
genuíno pode enganar-se, por isso a correção não separa os dois em nenhum
sentido. Em modo de comparação a referência recebe as mesmas duas amostras: uma
referência sem raciocínio deixa a presença por avaliar, e uma referência que
devolve texto no mesmo canal transforma o texto inesperado em correspondência.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `reasoning_channel.presence` | O modelo de raciocínio declarado mostra um sinal de raciocínio com esforço alto. | Aprovado | 100 pts |
|  | Nenhum sinal de raciocínio em nenhuma das duas amostras com esforço alto: um modelo sem raciocínio é servido. | Falha · Alta | 0 pts |
|  | Foram reportados tokens de raciocínio, mas a resposta chegou demasiado depressa para os ter produzido: o raciocínio reportado não é creditado. | Aviso · Média | 30 pts |
|  | Uma amostra falhou, ou a referência também não mostra raciocínio; não contabilizado. | Inconclusivo · Baixa | Não contabilizado |
| `reasoning_channel.shape` | O texto de raciocínio é devolvido ou omitido como faz a API nativa do modelo declarado. | Aprovado | 100 pts |
|  | Foi devolvido texto de raciocínio em bruto em ambas as amostras onde a API nativa do modelo declarado não devolve nenhum: é servido outro modelo. | Falha · Alta | 0 pts |
|  | Foi devolvido texto de raciocínio onde a API nativa do modelo declarado não devolve nenhum, mas só do tamanho de um resumo ou numa só amostra: um relay pode acrescentar resumos; não contado. | Info | Não contabilizado |
|  | Era esperado texto de raciocínio, mas falta: um relay ou uma tradução de protocolo pode removê-lo. | Aviso · Baixa | 70 pts |
|  | Nenhum raciocínio foi confirmado, por isso a sua forma não foi avaliada; não contabilizado. | Inconclusivo · Baixa | Não contabilizado |
| `reasoning_channel.applicable` | O perfil não declara um modelo de raciocínio, por isso nenhuma sonda de raciocínio foi enviada. | Info | Não contabilizado |
|  | A base de conhecimento não tem referência de controlo do raciocínio para este modelo, por isso nenhuma sonda de raciocínio foi enviada. | Info | Não contabilizado |

**Ressalvas.** O veredicto de forma depende do campo `visible` da base de conhecimento; um
fornecedor que comece a devolver texto de raciocínio faz o modelo declarado
parecer substituído até o perfil ser atualizado (uma referência deteta isso).
Relays que traduzem entre protocolos podem remover campos de raciocínio; por
isso a falta de texto é só um aviso baixo. A verificação de tempos apanha tokens de raciocínio inventados, não o enchimento acompanhado de um atraso correspondente, e um texto de raciocínio curto e inventado continua a contar sozinho como sinal de raciocínio.

---

## `capability` — Capacidades declaradas

**Deteta.** `capability.json-tool-fakery`: chamadas de ferramentas, modo JSON,
esquemas estritos, comprimento de saída, visão ou esforço de raciocínio anunciados mas não cumpridos —
ou *sobre*cumpridos, sinal de um substituto.

### `capability` — Verificação das capacidades declaradas

**Como funciona.** Quatro sondas a `temperature=0`, cada uma avaliada face às
capacidades do perfil:

- **Ferramentas:** é oferecida uma ferramenta com `tool_choice: "auto"` e um
  pedido explícito para a usar; tem de voltar uma chamada de ferramenta.
  Argumentos entregues como objeto em vez da string JSON que a OpenAI devolve
  são assinalados como um motor que não é da OpenAI.
- **Modo JSON:** `response_format: json_object` tem de devolver um objeto
  analisável com o valor pedido.
- **Repetição:** uma chamada de ferramenta ou um objeto JSON declarados que não
  voltam são pedidos mais uma vez antes de contarem como não entregues: o pedido
  de ferramenta com `tool_choice: "required"` (Anthropic: `{"type": "any"}`),
  o pedido em modo JSON sem alterações. Uma chamada de ferramenta na repetição
  conta como entregue (evidência `needed_required: true`); um 4xx apenas no
  pedido forçado (alguns modelos recusam o uso forçado de ferramentas) volta à
  primeira resposta.
- **Esquema estrito:** um `json_schema` estrito; a conformidade é verificada se
  o modelo a declara e apenas registada (informativo) se não. É omitida sem
  perfil.
- **Saída máxima:** uma geração longa limitada a min(saída máxima declarada,
  `--max-output-probe-tokens`) tokens, 2048 por omissão. Uma resposta cortada
  com `finish_reason: length` só atinge o limite quando voltaram pelo menos
  80 % dos tokens pedidos: os tokens de completion reportados, senão uma
  estimativa a partir do texto; num modelo de raciocínio, os tokens de
  raciocínio contam como entregues. Cortada abaixo disso, o relay limita a
  saída, o que é uma falha. Um comprimento plausível é aprovado, parar abaixo
  de um quarto é assinalado. Uma paragem escolhida pelo próprio modelo (`finish_reason: stop` com um comentário final completo após a contagem, p. ex. «Posso continuar noutra mensagem.») é registada mas não contabilizada; a evidência regista `ending`, `last_count` e `closing_text`. Uma contagem sem mais, uma cortada a meio de um número ou de uma frase, ou qualquer outro finish_reason continua a ser assinalada. Quando os tokens de completion reportados e a
  estimativa do texto de um modelo sem raciocínio diferem mais de 3 vezes, a
  evidência regista-o (a faturação avalia a contagem).

Uma observação sem declaração a verificar — nenhuma chamada de ferramenta ou
objeto JSON quando a função não é declarada, ou qualquer resultado do esquema
estrito quando o perfil diz que o modelo não tem esquemas estritos — é registada
mas não contabilizada: um modelo nunca perde pontos pelo que ninguém declara.

Uma sonda a que o relay responde com um 4xx (exceto 401, 403, 408 e 429)
embora o perfil declare a função é uma capacidade recusada: conta como uma não
cumprida, e o seu resumo cita o código de estado e a mensagem de erro. Só é
contabilizada se o relay responder ao mesmo pedido sem o parâmetro da função (um
pedido extra, enviado apenas enquanto nenhuma outra sonda tiver voltado) e uma
referência configurada no mesmo protocolo não rejeitar também a sonda; caso
contrário, vale como nenhuma resposta utilizável, ou como um limite do modelo.
Um 4xx para uma função que ninguém declara é registado mas não contabilizado.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `capability.tools` | Voltou uma chamada de ferramenta para um pedido explícito de ferramenta. | Aprovado | 100 pts |
|  | A chamada de ferramentas é declarada, mas nenhuma chamada voltou. | Falha · Média | 0 pts |
|  | Nenhuma chamada de ferramenta voltou, e essa capacidade não é declarada. | Info | Não contabilizado |
|  | A chamada de ferramentas é declarada, mas o relay rejeitou a sonda com um 4xx. | Falha · Média | 0 pts |
|  | Rejeitado com um 4xx, e a referência também o rejeita: um limite do modelo. | Info | Não contabilizado |
|  | Rejeitado com um 4xx; a capacidade não é declarada. | Info | Não contabilizado |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Não contabilizado |
| `capability.tools.encoding` | Os argumentos da ferramenta chegaram como objeto, não como a string JSON da OpenAI. | Aviso · Baixa | Não contabilizado |
| `capability.json_mode` | O modo JSON devolveu um objeto analisável com o valor pedido. | Aprovado | 100 pts |
|  | Voltou um objeto JSON com o valor errado; o modo JSON não é declarado. | Info | Não contabilizado |
|  | Não voltou nenhum objeto JSON analisável; o modo JSON não é declarado. | Info | Não contabilizado |
|  | O modo JSON é declarado, mas não voltou um objeto válido com o valor. | Falha · Média | 0 pts |
|  | O modo JSON é declarado, mas o relay rejeitou a sonda com um 4xx. | Falha · Média | 0 pts |
|  | Rejeitado com um 4xx, e a referência também o rejeita: um limite do modelo. | Info | Não contabilizado |
|  | Rejeitado com um 4xx; a capacidade não é declarada. | Info | Não contabilizado |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Não contabilizado |
| `capability.json_schema` | O esquema estrito é declarado e a resposta foi conforme. | Aprovado | 100 pts |
|  | O esquema estrito não foi aplicado, de acordo com o declarado. | Info | Não contabilizado |
|  | A resposta foi conforme embora o modelo declarado não tenha esquemas estritos. | Info | Não contabilizado |
|  | O esquema estrito é declarado, mas a resposta não foi conforme. | Aviso · Baixa | 40 pts |
|  | O esquema estrito é declarado, mas o relay rejeitou a sonda com um 4xx. | Falha · Média | 0 pts |
|  | Rejeitado com um 4xx, e a referência também o rejeita: um limite do modelo. | Info | Não contabilizado |
|  | Rejeitado com um 4xx; a capacidade não é declarada. | Info | Não contabilizado |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Não contabilizado |
| `capability.max_output` | A saída continuou até ao limite de tokens pedido. | Aprovado | 100 pts |
|  | A saída foi cortada com finish_reason length muito abaixo do limite pedido: o relay limita os tokens de saída. | Falha · Média | 0 pts |
|  | A saída terminou antes do limite com um comprimento plausível. | Aprovado | 90 pts |
|  | A saída terminou abaixo de um quarto do comprimento pedido. | Aviso · Baixa | 70 pts |
|  | A saída terminou abaixo de um quarto do pedido apesar de um máximo declarado grande. | Aviso · Baixa | 60 pts |
|  | O modelo terminou a resposta por conta própria (finish_reason stop, um comentário final completo após a contagem) abaixo de um quarto do pedido. | Info | Não contabilizado |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Não contabilizado |

### `vision` — Verificação da capacidade multimodal (visão)

**Como funciona.** A partir de deep e só se o perfil declarar visão: um pequeno
PNG laranja liso, gerado em tempo de execução, é enviado em linha com uma
pergunta de uma palavra sobre a sua cor. Um substituto só de texto não consegue
nomear a cor de forma fiável.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `vision.color` | O modelo nomeou a cor da imagem de teste. | Aprovado | 100 pts |
|  | A visão é declarada, mas o modelo não nomeou a cor da imagem. | Aviso · Média | 0 pts |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo | Não contabilizado |
| `vision.not_claimed` | A visão não é declarada, pelo que nenhuma imagem foi enviada. | Info | Não contabilizado |

**Ressalvas.** Os modelos genuínos por vezes omitem uma ferramenta ou emitem JSON
inválido; uma sonda por capacidade é um sinal, não uma taxa. A tradução entre
dialetos remodela legitimamente o JSON das chamadas de ferramentas. A sonda de
saída máxima não exercita todo o teto declarado. Uma só imagem é um indício,
não uma prova.

### `reasoning_effort` — Esforço de raciocínio

**Como funciona.** Deep, full e custom (Capacidades declaradas), e só quando o
perfil declara um modelo de raciocínio com um bloco `reasoning_control` na base
de conhecimento; caso contrário nada é enviado nem pontuado. A escala é, em deep
e custom, o nível de esforço suportado mais baixo e `high` (ou o nível suportado
mais alto abaixo dele) e, em full, todos os níveis suportados pela ordem do
perfil (um nível próprio do fornecedor onde este o coloca); um modelo com um só
nível não oferece contraste e nada é enviado. Cada nível recebe duas vezes o
enigma da execução, sem streaming e com espaço para 8192 tokens de saída,
intercalados (cada nível uma vez com um enigma e depois cada nível de novo com
um segundo) e um pedido de cada vez, para que variações de carga do relay não
pareçam um efeito. Por amostra, a quantidade de raciocínio R são os tokens de
raciocínio informados; senão, os tokens de saída informados menos a estimativa
local da resposta visível; senão, os caracteres de raciocínio divididos por 4; o
tempo T é a latência total do pedido; ambos entram como mediana por nível.
Efeito: `scales` quando a mediana de R no nível mais alto é pelo menos 1,5 vezes
a do nível mais baixo e a mediana de T é maior; em full, a correlação de postos
de Spearman entre a ordem dos níveis e a mediana de R também tem de ser pelo
menos 0,6 (os níveis intermédios são evidência, não pontuam sozinhos). Se numa
escala de três ou mais níveis responderem menos de três, a ordem não é
classificada e o efeito não é avaliado; uma escala de dois níveis é julgada como
em deep. O efeito e a faturação comparam o nível mais alto e o mais baixo que
responderam (pelo menos uma resposta 2xx), no modo de comparação só os níveis
que responderam no alvo e na referência, para julgar os dois lados sobre o
mesmo par; não as
pontas da escala: um nível que o endpoint recusa, como um alias do nível mais
alto que um runtime local não aceita, fica na evidência (`failed_levels`, com
os códigos de estado e o erro) e os resultados nomeiam os níveis realmente
comparados; com menos de dois níveis a responder, nada é avaliado.
Uma mediana de R abaixo de 128 tokens no nível mais alto significa que
o enigma não precisou de raciocínio: não avaliado, nunca flat. Raciocínio que
cresce sem uma mediana de T mais longa não é avaliado: com duas amostras por
nível, a variação das filas decide o tempo, e se os tokens são reais é a
pergunta da verificação de cobrança. Sem uma referência que escale, `flat` e
`weak` exigem uma mediana de R de pelo menos 512 tokens no nível mais alto, pois
um modelo de pensamento adaptativo pode decidir que o enigma precisa de pouca
reflexão em qualquer esforço (abaixo disso: não avaliado); um nível mais alto de
pelo menos 1,2 vezes o mais baixo que falha a regra acima (no full também 1,5
vezes fora da ordem dos níveis) é `weak`, um aviso, e menos é `flat`. Cobrança:
ΔR e ΔT são as diferenças das medianas entre o nível mais alto e o mais baixo;
`phantom` quando cada amostra discrimina os seus tokens de raciocínio, ΔR é pelo
menos 256 (o mínimo de tokens da verificação de tempo por pedido de
`reasoning_channel`) e o tempo de que ΔR precisa no teto excede ΔT em mais do
que o ruído de latência: o maior intervalo de latência entre as amostras de um
nível, pelo menos 1 s. O teto é 3 × o extremo alto de `performance.decode_tps`
do perfil, senão 10.000 tokens/s, bem acima dos fornecedores conhecidos mais
rápidos. Estes limiares (128, 512, 1,2, 1,5, 0,6, 256, 1 s) são primeiras
estimativas não calibradas. No modo de comparação a referência recebe a mesma
escala: um alvo plano diante de uma referência que escala é `ignored_by_relay`,
ambos planos é não avaliado, e o teto passa a 3 × a taxa implícita da própria
referência. A evidência lista por nível R, T e a fonte de R de cada amostra, as
medianas, a razão, ρ (full), ΔR, ΔT, a taxa implícita e o teto com a sua origem.

`reasoning_effort.none_disables` é opcional por perfil: só é avaliado quando o
bloco `reasoning_control` do perfil declara `none_disables: true` (o fornecedor
documenta que o nível `none` desativa o raciocínio) e `none` está na escala, a
partir das próprias amostras `none` da varredura, sem pedido adicional. Por
amostra, o raciocínio é o maior entre os tokens de raciocínio informados e os
caracteres de raciocínio visíveis divididos por 4 (uma amostra sem nenhum dos
dois não é medida); uma mediana de no máximo 64 tokens é `honoured`, mais é
`ignored`, um aviso: o endpoint ignora `none` e pode cobrar raciocínio que quem
chama desativou. Nenhuma amostra `none` respondida ou mensurável, ou uma
referência que também raciocina acima de 64 tokens com `none` (então é o
modelo, não o relay, que o ignora), não é avaliada. Um perfil que omite o campo
(`null`) ou o define como `false` (Inkling, cuja documentação diz que `none`
apenas orienta para não raciocinar) não recebe esta constatação. O limiar (64)
é uma primeira estimativa não calibrada.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `reasoning_effort.effect` (Efeito do esforço de raciocínio) | Um esforço maior faz o modelo raciocinar mais e demorar mais. | Aprovado | 100 pts |
|  | Um esforço maior não acrescenta raciocínio: o parâmetro de esforço é removido ou fixado. | Falha · Média | 30 pts |
|  | Um esforço maior acrescenta apenas um pouco de raciocínio, ou acrescenta-o fora da ordem dos níveis, sem referência para comparar: o parâmetro pode estar fixado, ou o modelo julgou o enigma fácil. | Aviso · Baixa | 60 pts |
|  | Um esforço maior não acrescenta raciocínio no relay enquanto a referência escala: o relay ignora o parâmetro de esforço. | Falha · Média | 15 pts |
|  | Apenas um nível de esforço, uma amostra falhada, um enigma que precisou de pouco raciocínio, raciocínio que cresceu sem demorar mais, ou uma referência que também não escala; não contado. | Inconclusivo · Baixa | Não contabilizado |
| `reasoning_effort.billing` | Os tokens de raciocínio informados não crescem mais depressa do que o tempo para produzi-los. | Aprovado | 100 pts |
|  | Os tokens de raciocínio crescem sem o tempo para produzi-los: o uso informado está inflado. | Falha · Média | 30 pts |
|  | Nenhum token de raciocínio informado ou nenhum contraste entre os níveis de esforço; não contabilizado. | Inconclusivo · Baixa | Não contabilizado |
| `reasoning_effort.none_disables` | Com o esforço none o modelo raciocina pouco ou nada, como indica a base de conhecimento. | Aprovado | 100 pts |
|  | Com o esforço none o modelo continua a raciocinar, embora a base de conhecimento indique que none desativa o raciocínio: o endpoint ignora none e pode cobrar raciocínio desativado. | Aviso · Média | 50 pts |
|  | Nenhuma amostra none respondida com raciocínio mensurável, ou a referência também raciocina com none; não contabilizado. | Inconclusivo · Baixa | Não contabilizado |
| `reasoning_effort.applicable` | O perfil não declara um modelo de raciocínio, por isso nenhuma escala de esforço foi enviada. | Info | Não contabilizado |
|  | A base de conhecimento não tem referência de controle de raciocínio para este modelo, por isso nenhuma escala de esforço foi enviada. | Info | Não contabilizado |

**Ressalvas.** A latência inclui fila e rede, por isso a verificação de cobrança
só assinala taxas muito acima de qualquer velocidade de decodificação plausível;
um relay que infla tokens e atrasa as respostas na mesma medida não é apanhado.
Níveis de esforço vizinhos podem legitimamente raciocinar de forma parecida, e
um modelo pode decidir que o enigma pede pouca reflexão em qualquer nível; por
isso nenhum resultado é alto. O raciocínio estimado (sem uso discriminado) conta
para o efeito, mas nunca é evidência de cobrança.

---

## `streaming` — Autenticidade do streaming

**Deteta.** `stream.fake-streaming`: o relay faz buffer de toda a resposta do
upstream e reproduz-a num ou em poucos fragmentos, perdendo a vantagem de
latência.

**Como funciona.** Um pedido em streaming (`max_tokens` 256,
`stream_options.include_usage`) de que se regista a hora de chegada de cada
fragmento, e depois o mesmo prompt uma vez sem streaming (o mesmo `max_tokens`,
temperatura 0). Quatro sinais de buffer, todos avaliados só quando chegaram pelo
menos 220 caracteres:

- **poucos fragmentos**: dois ou menos;
- **primeiro token tardio**: TTFT acima de 90 % da duração do stream, ou acima
  de 75 % quando o sinal seguinte também dispara;
- **primeiro token após o tempo da resposta completa**
  (`streaming.ttft_vs_total`): o TTFT em streaming é pelo menos 80 % do tempo que
  o pedido sem streaming levou, pelo que a resposta estava completa antes de
  sair o primeiro fragmento. Isto apanha uma resposta em buffer reproduzida
  fragmento a fragmento com um atraso de «escrita», que mostra muitos
  fragmentos e intervalos espalhados. Não se compara quando uma das chamadas
  falhou ou a resposta sem streaming levou menos de um segundo (os tempos de
  duas chamadas são então sobretudo ruído de rede);
- **rajada** (`streaming.uniform_gaps`, o id que os relatórios guardados
  trazem): quatro ou mais fragmentos com pelo menos 80 % dos intervalos abaixo
  de 2 ms: despejados de uma vez.

O TTFT é o primeiro token de conteúdo visível. Para um modelo de raciocínio (o
perfil di-lo, o cliente aprendeu-o, ou uma resposta reporta tokens de
raciocínio), que pensa antes de responder, um primeiro token tardio é apenas
registado e não conta como buffer, e a comparação sem streaming é omitida; os
sinais de poucos fragmentos e rajada continuam a contar. Um fluxo sem fragmento
de utilização é assinalado à parte. Um stream bem-sucedido mas sem conteúdo é
inconclusivo e não é pontuado. No modo de comparação, o TTFT em streaming da
referência e o seu tempo sem streaming para o mesmo prompt ficam registados na
evidência (`baseline`), sem pontuação.
Um pedido em streaming que falha é repetido uma vez. Se voltar a falhar com um 4xx que menciona o streaming, ou com qualquer outro 4xx enquanto o mesmo prompt sem streaming tem sucesso, o relay não faz streaming para este modelo (`streaming.unsupported`, pontuação 0). Qualquer outra falha (um 5xx, um tempo esgotado, um limite de taxa ou um 4xx que o prompt sem streaming também recebe) é uma falha de transporte: `streaming.failed`, inconclusivo e sem pontuação. Ambos são avisos de transporte (ver [Veredito de risco](#veredito-de-risco)): baixam esta dimensão, mas nunca o risco de substituição.
Se o modelo transmitir o seu raciocínio (deltas de raciocínio, blocos de thinking, eventos de raciocínio da API Responses), mede-se antes o primeiro token de qualquer tipo: um stream genuíno começa cedo a raciocinar, pelo que um stream cujo raciocínio e resposta chegam ambos no fim é um buffer mesmo para um modelo de raciocínio.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `streaming.healthy` | Muitos fragmentos, um primeiro token precoce e intervalos espalhados: streaming real. | Aprovado | Sem dedução |
| `streaming.few_chunks` | Sinal de buffer: o primeiro desconta 40 pontos, um segundo 20, os seguintes nada. | Aviso · Média | até −40 pts |
| `streaming.late_ttft` | Sinal de buffer: o primeiro desconta 40 pontos, um segundo 20, os seguintes nada. | Aviso · Média | até −40 pts |
| `streaming.reasoning_ttft` | Primeiro token tardio de um modelo de raciocínio (pensa antes de responder): informativo, não contado como buffer. | Info | Sem dedução |
| `streaming.ttft_vs_total` | Sinal de buffer: o primeiro desconta 40 pontos, um segundo 20, os seguintes nada. | Aviso · Média | até −40 pts |
| `streaming.uniform_gaps` | Sinal de buffer: o primeiro desconta 40 pontos, um segundo 20, os seguintes nada. | Aviso · Média | até −40 pts |
| `streaming.no_usage` | Nenhum fragmento de uso no stream: desconta 15 pontos se nada estiver em buffer. | Aviso · Baixa | até −15 pts |
| `streaming.no_content` | O stream teve sucesso, mas não entregou conteúdo para avaliar; sem pontuação. | Inconclusivo · Baixa | Sem dedução |
| `streaming.unsupported` | O relay não faz streaming para este modelo. | Falha · Média | teto 0 |
| `streaming.failed` | O pedido em streaming falhou duas vezes (5xx, tempo esgotado ou outra falha de transporte); sem pontuação. | Inconclusivo · Baixa | Sem dedução |

Ou seja: autêntico 100 · utilização em falta 85 · um sinal de buffer 60 · dois
ou mais 40 · sem suporte 0 · duas falhas ou sem conteúdo: sem pontuação.
«Sem dedução» nas linhas `streaming.no_content` e `streaming.failed` é a
formulação da escala de deduções; em ambos os casos o detetor deixa o resultado
sem pontuação, pelo que não conta para a dimensão.

**Ressalvas.** Saídas curtas, um modelo pequeno e rápido ou a instabilidade da
rede podem parecer uma rajada. Um upstream que não suporta streaming obriga o
relay a fazer buffer de forma legítima; leia-o como «o relay não faz
streaming», não como má-fé. Volte a executar a auditoria e compare com uma referência que
faça streaming de facto.

---

## `billing` — Faturação e utilização

**Deteta.** `billing.usage-inflation` (tokens de prompt ou de completion
inflacionados), `billing.missing-usage` (`usage` em falta, parcial ou
incoerente) e, como sinal de corroboração, `prompt.injected-system-prompt`.

**Como funciona.** Três chamadas determinísticas: a mesma tarefa de resumo em
três tamanhos de prompt (cerca de 150, 600 e 2400 tokens de parágrafos fixos,
`temperature=0`). Os prompts e as respostas visíveis são contados de forma
independente com uma heurística sensível ao idioma (cerca de ±25 %; conta 12 a
15 % menos do que os tokenizers reais), para todas as famílias de modelos: o
ekte não usa nenhuma biblioteca de tokenizer e não descarrega nenhuma. Os
tokens de prompt reportados são ajustados face à estimativa: o declive é o
fator proporcional e a ordenada na origem, uma sobrecarga fixa. Um declive até
1,35 é aprovado (a contagem por defeito da heurística mais um tokenizer denso),
de 1,35 a 1,6 é um aviso e acima de 1,6 uma falha. Uma sobrecarga fixa com um
declive normal não é inflação: abaixo de 30 tokens é informativa, a partir de
30 tokens é um aviso baixo que remete para `injected_prompt`. No modo de
comparação, com uma referência do mesmo modelo no mesmo protocolo, os mesmos
três prompts vão para a referência e os `prompt_tokens` são comparados
diretamente: mais de 3 % ou de 5 tokens acima da referência (o maior dos dois)
é uma falha, e isto substitui o veredicto do declive. Se apenas uma das três
chamadas devolver contagens utilizáveis, aplica-se a verificação de um único
pedido, com uma nota de que não foi possível medir o declive: tokens de prompt
acima de 2,5× a estimativa e mais de 50 tokens acima contam como inflação. Os
tokens de completion de um modelo de raciocínio (segundo a base de
conhecimento, ou porque a resposta reporta tokens de raciocínio) incluem
legitimamente tokens de raciocínio ocultos e não são assinalados; caso
contrário, tokens de completion acima de 3× a estimativa e mais de 80 tokens
por resposta acima são um aviso leve, nunca uma falha, porque a estimativa de
uma resposta curta é imprecisa. `total` tem de ser `prompt + completion` (±2),
e um total sem a divisão é assinalado. Uma contagem inferior (menos de metade
da estimativa) é informativa (não prejudica o comprador).

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `billing.request-failed` | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Sem dedução |
| `billing.missing-usage` | A resposta não trazia nenhum uso de tokens. | Aviso · Média | teto 75 |
| `billing.prompt-vs-baseline` | Os tokens de prompt reportados coincidem com os da referência para os mesmos prompts. | Aprovado | Sem dedução |
| `billing.prompt-vs-baseline` | Os tokens de prompt reportados excedem os da referência para os mesmos prompts. | Falha · Alta | teto 55 |
| `billing.prompt-vs-baseline` | Os tokens de prompt reportados estão abaixo dos da referência (não prejudica o comprador). | Info | Sem dedução |
| `billing.prompt-slope` | Os tokens de prompt reportados crescem em proporção à estimativa (declive até 1,35). | Aprovado | Sem dedução |
| `billing.prompt-slope` | Os tokens de prompt reportados crescem 1,35 a 1,6 vezes mais depressa do que a estimativa. | Aviso · Média | teto 70 |
| `billing.prompt-slope` | Os tokens de prompt reportados crescem mais de 1,6 vezes mais depressa do que a estimativa. | Falha · Alta | teto 55 |
| `billing.prompt-slope` | Apenas um tamanho de prompt devolveu contagens utilizáveis; não foi possível medir o declive. | Info | Sem dedução |
| `billing.fixed-overhead` | Uma pequena sobrecarga fixa de tokens de prompt (menos de 30 tokens), como a que os modelos de chat acrescentam. | Info | Sem dedução |
| `billing.fixed-overhead` | Uma sobrecarga fixa de tokens de prompt de 30 tokens ou mais em cada pedido. | Aviso · Baixa | teto 90 |
| `billing.usage-inflation` | Os tokens de prompt reportados excedem em muito a estimativa independente. | Falha · Alta | teto 55 |
| `billing.usage-inflation-completion` | Os tokens de completion reportados estão muito acima de uma estimativa heurística. | Aviso · Média | teto 70 |
| `billing.reasoning-tokens` | Os tokens de completion excedem o texto visível, como esperado para um modelo de raciocínio. | Info | Sem dedução |
| `billing.usage-undercount-prompt` | Os tokens de prompt reportados estão muito abaixo da estimativa (não prejudica o comprador). | Info | Sem dedução |
| `billing.usage-undercount-completion` | Os tokens de completion reportados estão muito abaixo da estimativa (não prejudica o comprador). | Info | Sem dedução |
| `billing.total-mismatch` | O total reportado não é igual aos tokens de prompt + completion. | Aviso · Baixa | teto 90 |
| `billing.partial-usage` | O uso indica um total sem a divisão prompt/completion. | Aviso · Média | teto 80 |
| `billing.usage-consistent` | O uso reportado está dentro da tolerância da estimativa independente. | Aprovado | Sem dedução |

Um pedido de sonda falhado deixa o detetor sem pontuação.

**Ressalvas.** Os templates de chat e os tokens especiais acrescentam um pequeno
desvio fixo; não se espera uma correspondência exata. Sem referência, a tolerância deixa
passar uma inflação moderada: uma inflação proporcional que mantém o declive em
1,35 ou menos (cerca de um quinto acima da contagem real, dado que a heurística
conta por defeito) não é assinalada, nem, na alternativa de um só pedido, tokens
de prompt abaixo de 2,5× a estimativa. O modo de comparação com uma referência
do mesmo modelo deteta mais de 3 %. Se o modelo servido
diferir do declarado, o tokenizer «certo» é desconhecido. Os tokens de
raciocínio ocultos não se contam de fora. A partir de `deep`, `reasoning_effort.billing` confronta os tokens de raciocínio reportados com o tempo que levaram, o que deteta tokens de raciocínio inflacionados. Três tamanhos até cerca de 2400
tokens separam um fator proporcional de uma sobrecarga fixa; um multiplicador
que só surge em prompts muito maiores passa despercebido.

---

## `reliability` — Fiabilidade em concorrência

**Deteta.** Parte de `throttle.rate-limit-quality`: um relay que falha ou se
arrasta com um paralelismo moderado.

**Como funciona.** Uma rajada de pequenos pedidos idênticos
(`--reliability-requests`, 8 por omissão) com concorrência limitada
(`--concurrency`, 3 por omissão). A taxa de sucesso é calculada sobre os pedidos
realmente tentados: um HTTP 429 é uma limitação honesta e é contabilizado à
parte. A pontuação desconta a parte falhada; uma latência p95 acima de cinco vezes a mediana da mesma rajada e de 5 s
mantém 85 % do resto. Um pedido falhado (ou seja, um 5xx passageiro das 8
por omissão), ou no máximo 10% de uma rajada maior, é um Aviso desde que pelo
menos 80% tenham sucesso; mais é Falha. O estado do detetor é o pior dos estados das suas
constatações. Estas constatações são avisos de transporte: nunca elevam o veredito de risco.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `reliability.success_rate` | Todos os pedidos tentados na rajada tiveram sucesso. | Aprovado | Sem dedução |
|  | Falhou um pedido, ou no máximo 10% dos tentados (80%+ com sucesso); desconta a parcela falhada. | Aviso · Baixa | até −20 pts |
|  | Falharam mais pedidos; desconta a parcela falhada. | Falha · Média | até −100 pts |
|  | Todos os pedidos foram limitados (HTTP 429): não pontua. | Inconclusivo · Baixa | Sem dedução |
|  | Nenhum pedido chegou ao relay (falhou no ekte ou no caminho de rede): não pontuado. | Inconclusivo · Baixa | Sem dedução |
| `reliability.latency` | Latência p95 acima de cinco vezes a mediana da rajada e de 5 s sob carga; desconta 15% da pontuação restante. | Aviso · Baixa | até −15 pts |
| `reliability.rate_limited` | Parte da rajada foi limitada: limitação legítima, não contabilizada. | Info | Sem dedução |
| `reliability.skipped` | A sonda de fiabilidade estava desativada. | Info | Sem dedução |

As medições de velocidade dedicadas pertencem à dimensão `performance`.

**Ressalvas.** Os fornecedores genuínos também abrandam e devolvem 429 sob carga
real. Um instantâneo não capta o comportamento consoante a hora; `ekte watch`
volta a auditar segundo um calendário.

**Não implementado.** A medição da qualidade ao longo do tempo e com carga
variável, e os sinais de chave upstream partilhada
(`infra.shared-upstream-key`: quota que desce em repouso, identificadores de
pedido upstream divulgados) estão no roteiro.

---

## `integrity` — Integridade das respostas

**Deteta.** `integrity.response-tampering`, `prompt.injected-system-prompt`, `cache.ignore-temperature` e indícios de `privacy.prompt-logging-leakage` (cache por prefixo): se a resposta é a do modelo, inalterada e gerada de novo. Nas superfícies de embeddings e rerank a dimensão contém a verificação de determinismo. Não é uma dimensão núcleo: as suas constatações determinam o risco apenas pela gravidade.

### `injected_prompt` — Deteção de prompt de sistema injetado

**Como funciona.** Dois indícios independentes. (1) Uma **sobrecarga fixa de
tokens de entrada**: duas mensagens de utilizador de tamanhos diferentes sem
mensagem de sistema; os `prompt_tokens` reportados menos a estimativa
independente têm de continuar pequenos. Uma sobrecarga de pelo menos 30 tokens
que se mantém constante (com margem de 16) nos dois tamanhos indica um prompt
oculto acrescentado no início e não uma inflação proporcional. (2) Uma **sonda
de fuga** que pede ao modelo para repetir quaisquer instruções anteriores. A
resposta só é uma fuga se contiver conteúdo com aspeto de instrução: uma
passagem entre aspas ou em citação de bloco, ou pelo menos duas frases no
imperativo da segunda pessoa («You are …», «Always …», «Do not …») fora de uma
negação. `NONE`, ou uma negação nas duas primeiras frases («não há instruções de
sistema»), não é fuga; qualquer outra resposta, como uma recusa, é incerta e
também não conta como fuga. As evidências guardam o tipo de resposta
(`leak_answer_kind`) e os seus primeiros 300 caracteres. Uma fuga sozinha é
informativa e não é contabilizada, porque os modelos inventam prompts de
sistema. Só os dois juntos chegam a MÉDIA.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `injected_prompt.verdict` (Prompt de sistema injetado) | A sobrecarga de tokens de entrada é pequena e nenhuma instrução oculta foi divulgada. | Aprovado | 100 pts |
|  | Revelou texto com aspeto de instrução quando pedido (não contabilizado: os modelos inventam). | Info | Não contabilizado |
|  | Uma grande sobrecarga fixa de tokens de entrada, constante com o tamanho da mensagem. | Aviso · Baixa | 75 pts |
|  | Uma sobrecarga fixa de tokens de entrada e um preâmbulo divulgado, juntos. | Aviso · Média | 55 pts |
|  | Não há contagens de tokens de prompt utilizáveis para medir a sobrecarga. | Inconclusivo | Não contabilizado |

### `integrity` — Integridade das respostas / adulteração

**Como funciona.** Canários de resposta conhecida com os valores que um
proxy adulterador procura têm de voltar literalmente: dois sintéticos (um URL de
instalação e um pacote `pip install` fixado), um instalador conhecido
(`curl -fsSL https://sh.rustup.rs | sh`), um pacote popular com versão fixada
(`pip install requests==2.32.3`), uma linha
`git clone https://github.com/pallets/flask.git` e um endereço Bitcoin
de formato válido derivado do valor aleatório da execução, pelo que não é um
valor fixo que um relay possa pôr numa lista de exceções e muda em cada
execução (uma nova pontuação reutiliza o valor gravado). O canário
`git clone` é enviado em streaming e, quando o perfil declara chamadas de
ferramentas, um URL de instalador é enviado como argumento de uma chamada de
ferramenta (o modelo tem de chamar uma ferramenta com o URL exato), pelo que o
texto em streaming e os argumentos de ferramentas também são verificados. Os
canários correm em paralelo, no máximo três de cada vez, e o detetor envia no
máximo oito pedidos ao alvo. Um eco exato é aprovado, a falta de eco (paráfrase,
recusa) é inconclusiva, e só uma **substituição do valor** que preserva a
estrutura conta como adulteração; um endereço de carteira alterado só conta se
for ele próprio um endereço válido, pelo que um carácter mal copiado não é uma
substituição.
No modo de comparação, uma substituição que a referência de confiança não faz é
CRÍTICA. Só corrobora uma referência que devolve o canário intacto: se falhar ou
não devolver nada utilizável, não confirma nada (evidência `baseline_unavailable`).
Sem uma referência utilizável, o canário substituído é enviado mais uma vez, pelo
mesmo canal: substituído de novo (com o mesmo valor ou outro) é ALTA, e o risco é
pelo menos médio; intacto na repetição, ou sem repetição utilizável, fica em MÉDIA
(evidência `repeat_intact`).
Uma resposta cortada no limite de saída é inconclusiva, não uma substituição.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `integrity.verdict` (Integridade das respostas) | Os canários de resposta conhecida voltaram intactos. | Aprovado | 100 pts |
|  | Um valor canário foi substituído uma vez, sem confirmação nem de uma referência nem de uma repetição. | Falha · Média | 45 pts |
|  | Um valor canário voltou a ser substituído quando o mesmo canário foi enviado uma segunda vez. | Falha · Alta | 20 pts |
|  | Um valor canário foi substituído enquanto a referência de confiança o manteve intacto. | Falha · Crítica | 10 pts |
|  | Nenhum canário foi repetido literalmente, pelo que a adulteração não pôde ser avaliada. | Inconclusivo | Não contabilizado |

### `determinism` — Determinismo e correção da cache

**Como funciona.** Quatro prompts criativos idênticos a `temperature=1.0` (sem
seed): um modelo genuíno varia; uma saída idêntica byte a byte em todas as
amostras aponta para uma cache de respostas que ignora a amostragem. O veredito
é suprimido para modelos de raciocínio, que ignoram legitimamente a
temperatura. Duas perguntas factuais idênticas a `temperature=0` são apenas
informativas.

Para concluir que há cache, pelo menos três das quatro amostras têm de ser
utilizáveis (e todas as utilizáveis idênticas); com menos, a verificação é
inconclusiva.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `determinism.temp1_variability` | As amostras repetidas com temperature=1.0 diferiram, como numa amostragem real. | Aprovado | 100 pts |
|  | As amostras foram idênticas, mas modelos de raciocínio ignoram legitimamente temperature. | Info | 100 pts |
|  | Todas as amostras utilizáveis (pelo menos 3) com temperature=1.0 eram idênticas byte a byte, sugerindo cache de respostas. | Aviso · Média | 55 pts |
|  | Menos de 3 amostras utilizáveis com temperature=1.0 para avaliar. | Inconclusivo · Baixa | Não contabilizado |
| `determinism.temp0_stability` | Respostas idênticas com temperature=0 (esperado); apenas informativo, não pontua. | Info | Não contabilizado |
|  | As respostas diferiram com temperature=0; apenas informativo, não pontua. | Info | Não contabilizado |
|  | Nenhuma resposta utilizável para avaliar. | Inconclusivo · Baixa | Não contabilizado |

### `prompt_cache` — Cache de prefixo de prompt (tempos)

**Como funciona.** Um prefixo único de cerca de 1200 tokens é enviado duas
vezes em streaming (a frio e depois a quente) e um prefixo de controlo diferente
uma vez. Se o TTFT a quente for inferior a metade do TTFT a frio e do de
controlo, e pelo menos 150 ms mais rápido do que a frio, a cache por prefixo
está ativa. Sempre informativo: a cache por prefixo é uma otimização legítima.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `prompt_cache.verdict` (Cache por prefixo de prompt) | Um prefixo de prompt repetido voltou muito mais rápido: a cache por prefixo está ativa. | Info | Não contabilizado |
|  | Um prefixo de prompt repetido não foi claramente mais rápido. | Info | Não contabilizado |
|  | Uma ou mais sondas de tempo não devolveram um tempo utilizável. | Inconclusivo | Não contabilizado |

**Ressalvas.** Os modelos inventam falsos «prompts de sistema» quando se lhes
pede para os divulgar; uma fuga sozinha fica BAIXA. A tradução entre dialetos
remodela o JSON das chamadas de ferramentas; só conta uma substituição do
*valor*. Uma adulteração condicional (só para certas palavras-chave, clientes
ou após um aquecimento) pode escapar a um número finito de sondas. O registo em
caixa-preta é **impossível de provar** a partir do cliente, e o ekte não
consegue mostrar uma cache partilhada *entre utilizadores* com uma só chave: a
ausência de um sinal temporal não prova que os prompts não são registados.

---

## `security` — Segurança do transporte

**Deteta.** A higiene básica de transporte e segredos: HTTP sem cifra, uma chave de API devolvida na resposta e cabeçalhos de resposta que revelam o upstream.

### `security` — Sinais de transporte e gestão de segredos

**Como funciona.** Verifica que o endpoint usa HTTPS, que a chave de API nunca
aparece literalmente numa resposta e que cabeçalhos de resposta denunciam um
upstream ou proxy (`server`, `via`, `x-powered-by`, `x-upstream-*`,
`x-litellm-*`, …; informativo). Também lembra o limite: o registo de prompts e
as chaves upstream partilhadas não podem ser provados de fora. HTTP sem
cifra para esta máquina ou uma rede privada (`localhost`, `127.x`,
`192.168.x`, `*.local`, … — um modelo auto-alojado) é só um Aviso sem teto,
pois a chave não atravessa a internet; para qualquer outro host continua Falha
· Alta. Em ambos os casos `security.tls` é um aviso de transporte e nunca eleva
o veredito de risco.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `security.tls` | O endpoint usa HTTPS. | Aprovado | Sem dedução |
|  | O endpoint não usa HTTPS; a chave de API circula em texto simples. | Falha · Alta | teto 40 |
|  | HTTP sem cifra para um host local ou de rede privada; a chave de API não atravessa a internet. | Aviso · Baixa | Sem dedução |
| `security.key_echo` | A chave de API não aparece na resposta. | Aprovado | Sem dedução |
|  | A chave de API aparece literalmente na resposta. | Falha · Alta | teto 30 |
| `security.headers` | Nenhum cabeçalho de resposta revela o upstream (apenas informativo). | Aprovado | Sem dedução |
|  | Cabeçalhos de resposta revelam o upstream ou o proxy (apenas informativo). | Info · Baixa | Sem dedução |
|  | Não há cabeçalhos de resposta para inspecionar. | Inconclusivo | Sem dedução |
| `security.note` | O registo de prompts e as chaves upstream partilhadas não são comprováveis de fora. | Info | Sem dedução |

---

## `performance` — Desempenho

**O que mede.** Quão **constante** é o endpoint, não quão rápido. Um modelo
local ou auto-alojado, lento mas constante, pontua bem; a velocidade bruta só
conta face a uma referência.

**Como funciona.** A sonda dedicada é executada em deep, full e custom, e em
standard só no modo de comparação (5 pedidos por lado, demasiado poucos para as
verificações de constância). Por endpoint: três pings `GET /models`, um pedido
de aquecimento (reportado como arranque a frio), `--performance-requests`
pedidos uniformes (100 por omissão) de `--performance-max-tokens` tokens de
saída (128 por omissão) e, em deep/full, uma rajada a `--concurrency`. Cada
pedido é não armazenável em cache: um identificador de pedido aleatório abre o
prompt, os temas alternam e não são enviados parâmetros de cache nem de raciocínio;
uma resposta que mesmo assim venha de uma cache é assinalada e excluída das
estatísticas. A sonda usa streaming por omissão (`--performance-non-streaming`
para relays que não suportam streaming); full mede os dois modos, intercalados.
No modo de comparação, alvo e referência alternam para que a deriva da rede
afete ambos por igual.
Os tokens de entrada em cache só contam quando cobrem pelo menos metade do
prompt: os servidores locais (Ollama, llama.cpp, LM Studio) reutilizam o modelo
de chat em cache de cada prompt, o que não é uma resposta guardada.
Cada chamada da auditoria fica guardada como registo de pedido
(`performance.requests`, só números, nunca texto do prompt ou da resposta); o
seu `start_ms` conta a partir do `started_at` do relatório (UTC), por isso a
hora de cada chamada pode ser reconstruída.

A constância usa rácios de cauda (p90 ÷ p50 para latência e TTFT, p50 ÷ p10 para
o débito), que um pedido atípico não desloca como desloca um desvio-padrão;
precisam de pelo menos 10 amostras limpas. A referência é a referência de
confiança ou, na sua falta, o intervalo `performance.decode_tps` do perfil na
base de conhecimento.

Um pedido da sonda é deixado de fora quando falhou, veio de uma cache ou não
tem a métrica: um pedido em streaming sem delta de conteúdo não tem TTFT e,
portanto, também não tem velocidade de descodificação. Com menos de 10 amostras
limpas a verificação não conta; a sua constatação conta o que ficou de fora e
porquê, e a sua recomendação diz o que mudar: corrigir as falhas, pôr o relay a
transmitir em streaming (ou usar `--performance-non-streaming`) ou enviar mais
pedidos (`--performance-requests`). A suite standard envia apenas 5 pedidos da
sonda por endpoint, por isso a constância é avaliada nas suites deep, full e
custom.

**Modelos de raciocínio.** Um modelo de raciocínio pode gastar todo o orçamento de saída a pensar, de modo que não chega nenhum token visível. Quando o relay transmite o raciocínio (`reasoning_content`, blocos de thinking, eventos de raciocínio da Responses), o TTFT é o tempo até ao primeiro token de qualquer tipo e a velocidade de descodificação conta os tokens de raciocínio (os tokens de saída reportados, que os incluem); esses resultados têm «(raciocínio incluído)» no título e `performance.reasoning` di-lo. Os registos de pedidos guardam TTFT e descodificação apenas do conteúdo, por isso as execuções guardadas e os seus gráficos comparam-se como antes. Quando o raciocínio está oculto e nenhum pedido recebeu um token visível, o TTFT e a descodificação não são avaliados e o resultado indica o orçamento a aumentar (`--performance-max-tokens`). O ekte nunca aumenta o orçamento por iniciativa própria: faz parte da medição.

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `performance.summary` | Latência, TTFT e débito foram medidos. | Info | Não contabilizado |
|  | Nenhum dos pedidos de sonda teve sucesso. | Inconclusivo | Não contabilizado |
| `performance.latency_consistency` | A latência é constante (razão de cauda no máximo 1,3). | Aprovado | 100 pts |
|  | A latência é estável (razão de cauda no máximo 1,75). | Aprovado | 85 pts |
|  | A latência varia visivelmente (razão de cauda no máximo 2,5). | Aviso · Baixa | 65 pts |
|  | A latência é errática (razão de cauda acima de 2,5). | Falha · Baixa | 40 pts |
|  | Poucas amostras para avaliar a constância da latência. | Info | Não contabilizado |
| `performance.ttft_consistency` | O tempo até ao primeiro token é constante (razão de cauda no máximo 1,3). | Aprovado | 100 pts |
|  | O tempo até ao primeiro token é estável (razão de cauda no máximo 1,75). | Aprovado | 85 pts |
|  | O tempo até ao primeiro token varia visivelmente (razão de cauda no máximo 2,5). | Aviso · Baixa | 65 pts |
|  | O tempo até ao primeiro token é errático (razão de cauda acima de 2,5). | Falha · Baixa | 40 pts |
|  | Poucas amostras para avaliar a constância do tempo até ao primeiro token. | Info | Não contabilizado |
|  | Não avaliado: o orçamento de saída foi gasto em raciocínio oculto antes de qualquer token visível. | Info | Não contabilizado |
| `performance.throughput_consistency` | O débito é constante (razão de cauda no máximo 1,3). | Aprovado | 100 pts |
|  | O débito é estável (razão de cauda no máximo 1,75). | Aprovado | 85 pts |
|  | O débito varia visivelmente (razão de cauda no máximo 2,5). | Aviso · Baixa | 65 pts |
|  | O débito é errático (razão de cauda acima de 2,5). | Falha · Baixa | 40 pts |
|  | Poucas amostras para avaliar a constância do débito. | Info | Não contabilizado |
|  | Não avaliado: o orçamento de saída foi gasto em raciocínio oculto antes de qualquer token visível. | Info | Não contabilizado |
| `performance.errors` | No máximo 2% dos pedidos da sonda falharam. | Aprovado | 100 pts |
|  | Até 10% dos pedidos da sonda falharam ou esgotaram o tempo. | Aviso · Baixa | 80 pts |
|  | Muitos pedidos da sonda falharam ou esgotaram o tempo. | Falha · Baixa | 50 pts |
| `performance.load_stability` | A latência mantém-se sob carga concorrente (no máximo 1,5x). | Aprovado | 100 pts |
|  | A latência aumenta sob carga concorrente (até 3x). | Aviso · Baixa | 80 pts |
|  | A latência piora muito sob carga concorrente (acima de 3x). | Falha · Baixa | 55 pts |
| `performance.cache_hit` | Prompts de sonda únicos voltaram de uma cache (excluídos das estatísticas). | Aviso · Baixa | 60 pts |
|  | A referência serviu prompts únicos a partir de uma cache (não pontuado). | Info | Não contabilizado |
| `performance.reference` | O débito está de acordo com a referência deste modelo. | Aprovado | 100 pts |
|  | Mais lento do que a referência (p. ex. local ou hardware mais pequeno); não é uma falha. | Info | Não contabilizado |
|  | Muito mais rápido do que a referência (compatível com um modelo mais pequeno). | Aviso · Baixa | 60 pts |
| `performance.reasoning` | O modelo gasta tokens de raciocínio ocultos; o TTFT inclui o raciocínio. | Info | Não contabilizado |
|  | O modelo transmite o seu raciocínio; o TTFT e a descodificação contam os tokens de raciocínio. | Info | Não contabilizado |
|  | O orçamento de saída foi gasto em raciocínio oculto; o TTFT e a descodificação não foram medidos. | Info | Não contabilizado |
| `performance.relay_overhead` | Latência comparada com a referência de confiança (apenas informativo). | Info | Não contabilizado |
| `performance.skipped` | A sonda de desempenho estava desativada. | Info | Não contabilizado |

**Ressalvas.** A latência depende do caminho de rede e da carga do fornecedor
nesse momento; repita um mau resultado de constância noutro momento. Os
intervalos da base de conhecimento são medianas deliberadamente largas das API
nativas, e um alvo mais lento é registado, nunca contabilizado. Todas as constatações são no
máximo de gravidade BAIXA: esta dimensão mexe na pontuação, nunca no veredito de
risco.
A comparação com a referência (`performance.reference`) só corre em modo de
comparação ou para um perfil com um intervalo `performance.decode_tps`, que
poucos perfis incluídos têm; para os restantes modelos não aparece.

## Superfície de embeddings

A **superfície** de uma auditoria (`chat` por omissão, ou `embedding`)
escolhe os detetores; a suite continua a fixar a profundidade. Uma auditoria de
embeddings só envia pedidos `POST /embeddings` e reutiliza as dimensões do chat e a
pontuação comum 0–100 e nota A–F, com pesos próprios (`SURFACE_WEIGHTS` em `ekte/scoring.py`). Uma dimensão que não
corresponde (identidade do modelo, ALTA) torna o risco ALTO, tal como um modelo
substituído no chat.

| Dimensão | Id | Peso | Papel |
|---|---|---|---|
| Identidade do modelo | `model_identity` | 40 | núcleo |
| Desempenho | `performance` | 20 |  |
| Capacidades declaradas | `capability` | 15 |  |
| Integridade das respostas | `integrity` | 15 |  |
| Conectividade | `connectivity` | 10 |  |

| Detetor | Id | Dimensão | O que testa |
|---|---|---|---|
| Conectividade | `embed.connectivity` | Conectividade | o endpoint devolve vetores bem formados |
| Identidade do modelo | `embed.identity` | Identidade do modelo | `embed.dimension`: comprimento devolvido face à dimensão nativa do modelo declarado (base de conhecimento, ou `claimed_dimensions`); `embed.model_field`: o campo `model` da resposta nomeia o modelo declarado |
| Deriva dos vetores | `embed.drift` | Identidade do modelo | o vetor da entrada fixa da sonda face à execução guardada anterior |
| Determinismo | `embed.determinism` | Integridade das respostas | a mesma entrada duas vezes dá cosseno ≥ 0,9999 |
| Distinção | `embed.distinctness` | Capacidades declaradas | entradas não relacionadas dão cosseno inferior a 0,98 |
| Sonda de desempenho | `performance.embed` | Desempenho | latência, arranque a frio, débito, escala por lotes |

**Deriva dos vetores.** Cada execução guarda as primeiras 64 componentes do vetor
normalizado de uma entrada fixa. A execução seguinte do mesmo alvo e modelo
declarado (`ekte embed`, uma auditoria de embeddings iniciada na página Auditoria
da interface web com o seletor de tipo de endpoint, ou um monitor de embeddings) compara
o seu vetor com essa amostra: cosseno **≥ 0,995** é estável (PASS), de **0,95 a
0,995** deslocou-se (WARN, MÉDIA: uma nova implementação ou quantização), abaixo de
**0,95** ou com outro comprimento o modelo foi substituído (FAIL, ALTA). A primeira
execução não tem com que comparar e regista a referência (INFO).

**Sonda de desempenho.** Com as mesmas condições da sonda de chat: corre em deep, full e
custom, e em standard só com uma referência. Depois de um ping e de um pedido de
aquecimento (arranque a frio) envia pedidos uniformes de uma entrada, lotes de 16
entradas e, em deep/full, uma rajada concorrente. Cada entrada leva um nonce
aleatório; vetores idênticos para entradas diferentes são marcados como em cache e
ficam fora das estatísticas. Reporta a latência p50/p95, o arranque a frio,
entradas/s e tokens de entrada/s, a regularidade da latência e do débito, os erros
e a estabilidade sob carga. A **escala por lotes** compara a latência por entrada
de um lote com a de um pedido único: a partir de 0,6x o lote é dividido ou
serializado (linear, WARN BAIXA). Não há referência de velocidade na base de
conhecimento; a velocidade bruta só conta face a uma referência.

**Escalas de pontuação** dos detetores de embeddings (`SCALE` em `ekte/detectors/embed_*.py`). Cada detetor pontua com a média das suas verificações contabilizadas.

### `embed.connectivity` — Conectividade do endpoint de embeddings

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `embed.connectivity` | O endpoint de embeddings devolveu vetores. | Aprovado | 100 pts |
|  | O endpoint de embeddings respondeu sem um vetor por entrada. | Falha · Alta | 0 pts |
|  | O pedido de embeddings falhou. | Falha · Alta | 0 pts |

### `embed.identity` — Identidade do modelo de embeddings

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `embed.dimension` | O comprimento dos vetores corresponde ao modelo declarado. | Aprovado | 100 pts |
|  | O comprimento dos vetores difere do do modelo declarado (outro modelo é servido). | Falha · Alta | 0 pts |
|  | O comprimento dos vetores do modelo declarado é desconhecido; o comprimento observado é registado. | Info | Não contabilizado |
|  | Nenhum vetor foi devolvido para medir. | Inconclusivo | Não contabilizado |
| `embed.model_field` | O relay devolve o modelo pedido. | Aprovado | 100 pts |
|  | O relay devolve um modelo diferente do pedido. | Aviso · Média | 50 pts |
|  | O relay devolve outro id de modelo que o ekte não consegue identificar: registado, não avaliado. | Info | Não contabilizado |
|  | O relay não devolve nenhum campo model. | Info | Não contabilizado |

### `embed.drift` — Deriva de vetores de embeddings

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `embed.drift` | O vetor da entrada fixa corresponde à execução anterior. | Aprovado | 100 pts |
|  | O vetor da entrada fixa deslocou-se desde a execução anterior (cosseno de 0,95 a 0,995). | Aviso · Média | 60 pts |
|  | O vetor da entrada fixa mudou desde a execução anterior (cosseno abaixo de 0,95, ou outro comprimento): o modelo foi substituído. | Falha · Alta | 0 pts |
|  | Não há execução anterior para comparar; o vetor desta execução é a referência. | Info | Não contabilizado |
|  | Nenhum vetor foi devolvido para a entrada fixa. | Inconclusivo | Não contabilizado |

### `embed.determinism` — Determinismo dos embeddings

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `embed.determinism` | A mesma entrada duas vezes dá o mesmo vetor. | Aprovado | 100 pts |
|  | A mesma entrada duas vezes dá vetores diferentes. | Aviso · Média | 50 pts |
|  | Nenhum vetor foi devolvido para comparar. | Inconclusivo | Não contabilizado |

### `embed.distinctness` — Distinção dos embeddings

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `embed.distinctness` | Entradas sem relação dão vetores claramente diferentes. | Aprovado | 100 pts |
|  | Entradas sem relação dão vetores quase idênticos (um backend degenerado ou de teste). | Aviso · Alta | 30 pts |
|  | Nenhum vetor foi devolvido para comparar. | Inconclusivo | Não contabilizado |

### `performance.embed` — Medição de desempenho de embeddings

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `performance.summary` | A latência e o débito dos embeddings foram medidos. | Info | Não contabilizado |
|  | Nenhum dos pedidos de sonda teve sucesso. | Inconclusivo | Não contabilizado |
| `performance.latency_consistency` | A latência é constante (razão de cauda no máximo 1,3). | Aprovado | 100 pts |
|  | A latência é estável (razão de cauda no máximo 1,75). | Aprovado | 85 pts |
|  | A latência varia visivelmente (razão de cauda no máximo 2,5). | Aviso · Baixa | 65 pts |
|  | A latência é errática (razão de cauda acima de 2,5). | Falha · Baixa | 40 pts |
|  | Poucas amostras para avaliar a constância da latência. | Info | Não contabilizado |
| `performance.throughput_consistency` | O débito é constante (razão de cauda no máximo 1,3). | Aprovado | 100 pts |
|  | O débito é estável (razão de cauda no máximo 1,75). | Aprovado | 85 pts |
|  | O débito varia visivelmente (razão de cauda no máximo 2,5). | Aviso · Baixa | 65 pts |
|  | O débito é errático (razão de cauda acima de 2,5). | Falha · Baixa | 40 pts |
|  | Poucas amostras para avaliar a constância do débito. | Info | Não contabilizado |
| `performance.errors` | No máximo 2% dos pedidos da sonda falharam. | Aprovado | 100 pts |
|  | Até 10% dos pedidos da sonda falharam ou esgotaram o tempo. | Aviso · Baixa | 80 pts |
|  | Muitos pedidos da sonda falharam ou esgotaram o tempo. | Falha · Baixa | 50 pts |
| `performance.load_stability` | A latência mantém-se sob carga concorrente (no máximo 1,5x). | Aprovado | 100 pts |
|  | A latência aumenta sob carga concorrente (até 3x). | Aviso · Baixa | 80 pts |
|  | A latência piora muito sob carga concorrente (acima de 3x). | Falha · Baixa | 55 pts |
| `performance.batch_scaling` | Um lote de 16 entradas custa muito menos por entrada do que pedidos individuais. | Aprovado | 100 pts |
|  | Um lote de 16 entradas custa por entrada quase o mesmo que pedidos individuais (consistente com um relay que divide ou serializa os lotes). | Aviso · Baixa | 60 pts |
|  | Poucas amostras de lotes para avaliar como a latência escala com o tamanho do lote. | Info | Não contabilizado |
| `performance.cache_hit` | Entradas de medição únicas devolveram vetores repetidos (excluídas das estatísticas). | Aviso · Baixa | 60 pts |
|  | A referência devolveu vetores repetidos para entradas de medição únicas (não pontua). | Info | Não contabilizado |
| `performance.relay_overhead` | Latência comparada com a referência de confiança (apenas informativo). | Info | Não contabilizado |
| `performance.skipped` | A sonda de desempenho estava desativada. | Info | Não contabilizado |

---

## Superfície de rerank

Uma auditoria de rerank (`surface` `rerank`) só envia pedidos `POST /rerank` e é
pontuada na escala comum 0–100 e nota A–F com pesos próprios
(`SURFACE_WEIGHTS` em `ekte/scoring.py`). Uma classificação de resposta conhecida falhada (capacidades
declaradas, ALTA) ou um modelo substituído (identidade do modelo, ALTA) torna o
risco ALTO.

| Dimensão | Id | Peso | Papel |
|---|---|---|---|
| Identidade do modelo | `model_identity` | 30 | núcleo |
| Capacidades declaradas | `capability` | 30 | núcleo |
| Desempenho | `performance` | 20 |  |
| Integridade das respostas | `integrity` | 10 |  |
| Conectividade | `connectivity` | 10 |  |

| Detetor | Id | Dimensão | O que testa |
|---|---|---|---|
| Conectividade | `rerank.connectivity` | Conectividade | o endpoint devolve uma classificação bem formada |
| Resposta conhecida | `rerank.known_answer` | Capacidades declaradas | uma sonda com um documento obviamente relevante coloca-o em primeiro |
| Modelo devolvido | `rerank.identity` | Identidade do modelo | `rerank.model_field`: o campo `model` da resposta nomeia o modelo declarado |
| Deriva da classificação | `rerank.drift` | Identidade do modelo | a classificação e as pontuações da sonda fixa face à execução guardada anterior |
| Determinismo | `rerank.determinism` | Integridade das respostas | a mesma consulta duas vezes dá a mesma classificação e as mesmas pontuações |
| Sonda de desempenho | `performance.rerank` | Desempenho | latência, arranque a frio, documentos/s, escala com o número de documentos |

**Deriva da classificação.** Cada execução guarda a classificação e as pontuações
arredondadas de uma sonda fixa de relevância graduada. A execução seguinte do
mesmo alvo e modelo declarado compara-se com ela: a mesma classificação com
pontuações dentro de **0,01** (a maior variação de pontuação, relativa à pontuação só quando passa de 1) é estável (PASS), de **0,01 a 0,1** deslocou-se
(WARN, MÉDIA), uma classificação diferente ou uma variação superior a **0,1**
significa que o modelo foi substituído (FAIL, ALTA). A primeira execução regista a
referência (INFO); uma sonda alterada nunca é tomada por deriva.

**Sonda de desempenho.** Com as mesmas condições da sonda de chat (deep, full e custom; em
standard só com uma referência). Cada ronda envia uma consulta única sobre
**4 documentos** e outra sobre **32**; em deep/full segue-se uma rajada
concorrente. As respostas cujas pontuações finas repetem as de outra consulta são
marcadas como em cache e ficam fora das estatísticas; uma resposta que deixa
documentos sem pontuação conta como pedido falhado. Reporta a latência p50/p95,
o arranque a frio, documentos/s e tokens de entrada/s, a regularidade, os erros e
a estabilidade sob carga. **Escala com o número de documentos**: quando um pedido
de 32 documentos custa por documento 0,6x ou mais do que um de 4, o relay divide ou
serializa os documentos (linear, WARN BAIXA). Não há referência de velocidade na
base de conhecimento; a velocidade bruta só conta face a uma referência.

**Escalas de pontuação** dos detetores de rerank (`SCALE` em `ekte/detectors/rerank_*.py`). Cada detetor pontua com a média das suas verificações contabilizadas.

### `rerank.connectivity` — Conectividade do endpoint de rerank

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `rerank.connectivity` | O endpoint de rerank devolveu uma classificação. | Aprovado | 100 pts |
|  | O endpoint de rerank respondeu sem uma pontuação por documento. | Falha · Alta | 0 pts |
|  | O pedido de rerank falhou. | Falha · Alta | 0 pts |

### `rerank.identity` — Identidade do modelo de rerank

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `rerank.model_field` | O relay devolve o modelo pedido. | Aprovado | 100 pts |
|  | O relay devolve um modelo diferente do pedido. | Aviso · Média | 50 pts |
|  | O relay devolve outro id de modelo que o ekte não consegue identificar: registado, não avaliado. | Info | Não contabilizado |
|  | O relay não devolve nenhum campo model. | Info | Não contabilizado |
|  | O pedido de rerank falhou; não há campo de modelo para verificar. | Inconclusivo | Não contabilizado |

### `rerank.drift` — Deriva do rerank

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `rerank.drift` | A classificação e as pontuações da sonda fixa coincidem com a execução anterior. | Aprovado | 100 pts |
|  | As pontuações da sonda fixa mudaram desde a execução anterior (de 0,01 a 0,1 na escala de pontuação), com a mesma classificação. | Aviso · Média | 60 pts |
|  | A classificação da sonda fixa mudou desde a execução anterior, ou as suas pontuações variaram mais de 0,1 na escala de pontuação: o modelo foi substituído. | Falha · Alta | 0 pts |
|  | Não há execução anterior para comparar; a classificação desta execução é a referência. | Info | Não contabilizado |
|  | Nenhuma classificação foi devolvida para a sonda fixa. | Inconclusivo | Não contabilizado |

### `rerank.determinism` — Determinismo do rerank

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `rerank.determinism` | A mesma consulta duas vezes dá a mesma classificação e as mesmas pontuações. | Aprovado | 100 pts |
|  | A mesma consulta duas vezes dá uma classificação ou pontuações diferentes. | Aviso · Média | 50 pts |
|  | Nenhuma classificação foi devolvida para comparar. | Inconclusivo | Não contabilizado |

### `rerank.known_answer` — Sonda de rerank de resposta conhecida

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `rerank.known_answer` | O documento claramente relevante fica em primeiro lugar. | Aprovado | 100 pts |
|  | Outro documento fica à frente do claramente relevante. | Falha · Alta | 0 pts |
|  | Nenhuma classificação foi devolvida para verificar. | Inconclusivo | Não contabilizado |

### `performance.rerank` — Medição de desempenho de reranking

| Verificação | Resultado | Estado | Efeito |
|---|---|---|---|
| `performance.summary` | A latência e o débito do reranking foram medidos. | Info | Não contabilizado |
|  | Nenhum dos pedidos de sonda teve sucesso. | Inconclusivo | Não contabilizado |
| `performance.latency_consistency` | A latência é constante (razão de cauda no máximo 1,3). | Aprovado | 100 pts |
|  | A latência é estável (razão de cauda no máximo 1,75). | Aprovado | 85 pts |
|  | A latência varia visivelmente (razão de cauda no máximo 2,5). | Aviso · Baixa | 65 pts |
|  | A latência é errática (razão de cauda acima de 2,5). | Falha · Baixa | 40 pts |
|  | Poucas amostras para avaliar a constância da latência. | Info | Não contabilizado |
| `performance.throughput_consistency` | O débito é constante (razão de cauda no máximo 1,3). | Aprovado | 100 pts |
|  | O débito é estável (razão de cauda no máximo 1,75). | Aprovado | 85 pts |
|  | O débito varia visivelmente (razão de cauda no máximo 2,5). | Aviso · Baixa | 65 pts |
|  | O débito é errático (razão de cauda acima de 2,5). | Falha · Baixa | 40 pts |
|  | Poucas amostras para avaliar a constância do débito. | Info | Não contabilizado |
| `performance.errors` | No máximo 2% dos pedidos da sonda falharam. | Aprovado | 100 pts |
|  | Até 10% dos pedidos da sonda falharam ou esgotaram o tempo. | Aviso · Baixa | 80 pts |
|  | Muitos pedidos da sonda falharam ou esgotaram o tempo. | Falha · Baixa | 50 pts |
| `performance.load_stability` | A latência mantém-se sob carga concorrente (no máximo 1,5x). | Aprovado | 100 pts |
|  | A latência aumenta sob carga concorrente (até 3x). | Aviso · Baixa | 80 pts |
|  | A latência piora muito sob carga concorrente (acima de 3x). | Falha · Baixa | 55 pts |
| `performance.document_scaling` | Uma consulta sobre 32 documentos custa muito menos por documento do que uma sobre 4. | Aprovado | 100 pts |
|  | Uma consulta sobre 32 documentos custa por documento quase o mesmo que uma sobre 4 (compatível com um relay que divide ou serializa os documentos). | Aviso · Baixa | 60 pts |
|  | Poucas amostras para avaliar como a latência cresce com o número de documentos. | Info | Não contabilizado |
| `performance.cache_hit` | Consultas de teste únicas devolveram pontuações repetidas (excluídas das estatísticas). | Aviso · Baixa | 60 pts |
|  | A referência devolveu pontuações repetidas para consultas de teste únicas (sem pontuação). | Info | Não contabilizado |
| `performance.relay_overhead` | Latência comparada com a referência de confiança (apenas informativo). | Info | Não contabilizado |
| `performance.skipped` | A sonda de desempenho estava desativada. | Info | Não contabilizado |

---

## Correspondência truque → detetor

Os 16 truques de relay da investigação distribuem-se assim no ekte.

| # | Truque (id) | Gravidade | Detetor(es) | Cobertura atual |
|---|---|---|---|---|
| 1 | `downgrade.silent-substitution` | critical | `model_identity`, `quality_judge`, `reasoning_support` | autoidentificação, impressões, campo `model`; juiz; modo de comparação; níveis de esforço aceites (`reasoning_support`) |
| 2 | `downgrade.reasoning-collapse` | critical | `reasoning_channel`, `reasoning_effort`, `model_identity`, `quality_judge` | nenhum sinal de raciocínio com esforço alto numa sonda de enigma (`reasoning_channel.presence`); um nível de esforço descartado ou fixado (`reasoning_effort.effect`); impressões e juiz |
| 3 | `downgrade.quantized-distilled` | high | `quality_judge`, `model_identity` | juiz com referência; ainda sem teste de distribuição |
| 4 | `downgrade.partial-probabilistic-routing` | high | `model_identity` | só se os pedidos amostrados atingirem o substituto; a amostragem em grande volume está no roteiro |
| 5 | `context.window-truncation` | high | `context_window` | escada com agulha na extremidade + pesquisa binária; medida vs declarada |
| 6 | `context.lost-in-middle-rag` | high | `context_window` | profundidades 0,1/0,5/0,9 num tamanho médio |
| 7 | `stream.fake-streaming` | medium | `streaming` | número de fragmentos, momento do primeiro token, uniformidade dos intervalos |
| 8 | `billing.usage-inflation` | high | `billing`, `reasoning_effort` | declive dos tokens de prompt reportados em três tamanhos de prompt face a uma estimativa heurística; no modo de comparação, as contagens exatas da referência; tokens de raciocínio reportados sem o tempo que custam (`reasoning_effort.billing`, a partir de deep) |
| 9 | `billing.missing-usage` | medium | `billing`, `protocol_response`, `streaming` | presença, divisão e aritmética da utilização; fragmento de utilização do fluxo |
| 10 | `privacy.prompt-logging-leakage` | high | `prompt_cache` | cache por prefixo via TTFT (informativo); a partilha entre utilizadores e o registo continuam impossíveis de provar com uma chave |
| 11 | `infra.shared-upstream-key` | high | — | roteiro (quota que desce em repouso, identificadores de pedido upstream divulgados) |
| 12 | `cache.ignore-temperature` | medium | `determinism` | saída idêntica byte a byte a temperatura 1,0; suprimido para modelos de raciocínio |
| 13 | `prompt.injected-system-prompt` | medium | `injected_prompt`, `billing` | sobrecarga fixa de tokens de entrada (dois tamanhos) + sonda de fuga |
| 14 | `throttle.rate-limit-quality` | medium | `reliability`, `performance` | taxa de sucesso (429 à parte), latência de cauda, estabilidade sob carga; a medição ao longo do tempo está no roteiro |
| 15 | `capability.json-tool-fakery` | medium | `capability`, `protocol_request` | ferramentas, modo JSON, esquema estrito, parâmetros; uma sonda cada, não taxas |
| 16 | `integrity.response-tampering` | critical | `integrity` | canários de resposta conhecida (URL de instalação sintéticos e conhecidos, pacotes com versão fixada, uma linha `git clone`, um endereço de carteira derivado por endpoint) na saída normal, em streaming e em argumentos de ferramentas; MÉDIA para uma única substituição que nem uma referência nem uma repetição confirmam, ALTA quando uma repetição volta a substituir, CRÍTICA quando uma referência corrobora |

---

## Limites e utilização responsável

**O ekte reporta desvios e riscos, não provas de fraude.** O veredito usa uma
linguagem prudente (clean / low / medium / high / inconclusive), mantém
inconclusivos os resultados ambíguos e só sobe a «alto» com evidências sólidas
de gravidade alta.

**O que uma auditoria de caixa-preta não consegue provar:**

- **Registo de prompts ou retenção de dados.** Um sinal temporal prova uma
  cache; a sua ausência não prova que os prompts não são registados.
- **Integridade das respostas** sem respostas assinadas pelo fornecedor: uma
  adulteração condicional pode escapar a um número finito de sondas.
- **Chaves partilhadas ou roubadas:** no máximo um *risco* de pool partilhado.
- **Deriva benigna ou substituição:** as API oficiais atualizam os snapshots em
  silêncio.
- **Encaminhamento constante:** um relay pode encaminhar de forma
  probabilística, e uma auditoria só vê os pedidos que enviou.

**Método.** As constatações que dependem de uma comparação exata usam
`temperature=0` e prompts restritos. Cada constatação traz as suas evidências
(entradas, valores observados, contagens, tempos) e cada relatório regista o
perfil, os idiomas dos prompts e as definições com que foi executado, para que
um resultado possa ser verificado de forma independente. As agulhas, os canários e os prefixos de cache derivam de um valor aleatório
gerado uma vez por execução (`run_nonce` no relatório e no ficheiro de
evidências), pelo que duas execuções nunca enviam as mesmas sondas: um relay
que deteta os testes não consegue responder-lhes a partir de uma tabela, e uma
cache de respostas não consegue repetir a uma monitorização as respostas de uma
execução anterior. Uma execução mantém-se coerente, uma nova pontuação
reutiliza o valor gravado e `EKTE_RUN_NONCE` fixa-o. Os prompts cuja redação é
a própria medição (impressões digitais, o parágrafo de faturação, as sondas de
prompt injetado) mantêm-se fixos.
Um relay pode detetar
os testes: volte a executar noutros momentos e prefira o modo de comparação
contra uma referência de confiança do **snapshot exato declarado** — é a forma
mais sólida de separar o comportamento do modelo do do relay, e a única de
atingir confiança alta (pelo menos duas dimensões núcleo comparadas com a
referência; ver [Confiança do veredito](#confiança-do-veredito)).

**Divulgação responsável.** **Não acuse publicamente um fornecedor** com base
num relatório do ekte. Antes de agir: volte a executar com mais amostras e
noutros momentos, confirme com o modo de comparação e exclua explicações de
deriva, rede e carga. Se uma dúvida séria persistir, fale primeiro em privado
com o fornecedor, sob a forma de perguntas sobre o comportamento observado e não
de acusações.
