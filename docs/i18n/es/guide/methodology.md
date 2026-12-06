# ekte — Metodología

> [🇬🇧 English](../../../guide/methodology.md) · [🇨🇳 中文](../../zh-CN/guide/methodology.md) · [🇫🇷 Français](../../fr/guide/methodology.md) · **🇪🇸 Español** · [🇵🇹 Português](../../pt/guide/methodology.md) · [🇮🇹 Italiano](../../it/guide/methodology.md) · [🇩🇪 Deutsch](../../de/guide/methodology.md) · [🇳🇴 Norsk](../../nb/guide/methodology.md)

Este documento explica cómo llega **ekte** a su veredicto: qué sondas de caja
negra envía cada detector, cómo sus resultados se convierten en puntos, cómo
los puntos se convierten en puntuaciones de dimensión y en una puntuación
global, y cómo se decide el veredicto de riesgo. Describe la implementación
actual; cada tabla de puntuación de abajo es la escala publicada del detector
(`SCALE` en `ekte/detectors/*.py`), con la misma redacción que la interfaz web
muestra en **Escala de puntuación**.

> ekte aporta **evidencia de caja negra de desviaciones y riesgos, no una
> prueba criptográfica de fraude.** Consulta [Límites y uso responsable](#límites-y-uso-responsable).

---

## Postura de base

Un relay puede, por motivos legítimos, desviarse, actualizar sus snapshots,
compartir capacidad o almacenar en búfer un upstream que no sabe hacer
streaming. Por eso ekte trata cada señal aislada como un *indicador de riesgo*,
nunca como un veredicto: los hallazgos se basan en evidencia, se formulan con
cautela, y un resultado ambiguo queda **no concluyente** en lugar de forzarse a
correcto o fallo. El veredicto de riesgo solo llega a «alto» con evidencia
sólida de gravedad alta, y la confirmación más fuerte es siempre el **modo
comparación** (`ekte compare`): ejecutar las mismas sondas, al mismo tiempo,
contra una *referencia de confianza del modelo declarado*.

## Cómo puntúa ekte

### Puntuación del detector

Cada detector publica su **escala de puntuación** (`DetectorResult.scoring`,
construida con `ekte/detectors/scale.py`): cada resultado posible de cada una de
sus comprobaciones, con estado, gravedad y efecto en la puntuación. Cada
hallazgo registra el `outcome` alcanzado, así que informe y comportamiento no
pueden divergir. Una escala usa uno de dos métodos:

- **Media de las comprobaciones** (`Scale`, método `mean_of_checks`): cada
  comprobación da puntos; la puntuación del detector es la media de las
  comprobaciones que computan. Un resultado marcado **No computa**
  (normalmente una comprobación no concluyente) ni sube ni baja la puntuación.
- **Deducciones** (`DeductionScale`, método `deductions`): la puntuación parte
  de 100, los hallazgos restan puntos (`Finding.deduction`) y/o la limitan
  (`Finding.cap`); gana el tope más bajo.

Una comprobación *parametrizada* aplica un mismo conjunto de filas a muchos
sujetos (por ejemplo, cada atributo de la respuesta): cada sujeto se puntúa por
separado, la escala se publica una vez por comprobación y los informes listan
los sujetos bajo su comprobación.

### Puntuación y estado de una dimensión

ekte puntúa once dimensiones. La puntuación de una dimensión es la **media con
igual peso de las puntuaciones de sus detectores**: un detector con muchas
comprobaciones no pesa más que uno con pocas, y un detector sin puntuación
numérica queda fuera. Un detector con un hallazgo de gravedad ALTA/CRÍTICA
**limita** la dimensión a su propia puntuación, para que los detectores que
pasan no diluyan un fallo en la media: un detector de manipulación con 10 junto
a tres detectores de integridad limpios da a la integridad de las respuestas
10, no 77,5 (cuenta el detector más bajo de este tipo). Los avisos de
transporte (véase [Veredicto de riesgo](#veredicto-de-riesgo)) y la dimensión
de conectividad no limitan nada. Su estado es el peor estado que concluyeron sus
detectores, salvo que un hallazgo de gravedad ALTA/CRÍTICA impone **Fallo** y
un hallazgo de gravedad MEDIA eleva **Correcto** a **Advertencia**, sea cual sea
la puntuación. Cada informe registra este cálculo por dimensión
(`DimensionScore.breakdown`: la puntuación de cada detector, si computó, el
límite de la puntuación con el detector y los hallazgos que lo causaron, y
cualquier cambio de estado con los hallazgos que lo causaron) y lo muestra en
**Dimension details** (Markdown/HTML/PDF) y en las filas desplegables de
**Comprobaciones por dimensión** de la interfaz web. Un detector que falla
internamente aparece con estado **Error** y nunca interrumpe la auditoría.

### Puntuación global, nota y pesos

La **puntuación de salud global** es la media ponderada de las dimensiones que
produjeron una puntuación (`DIMENSION_WEIGHTS` en `ekte/scoring.py`). Una
dimensión que no se ejecutó (fuera de la suite, o no seleccionada en una
ejecución `custom`) sale del cálculo y los pesos restantes se renormalizan. El
[nivel de riesgo](#veredicto-de-riesgo) **limita** después la puntuación
(`RISK_SCORE_CAPS` en `ekte/scoring.py`): como máximo **49** con `high` y **69**
con `medium`; `low`, `clean` e `inconclusive` la dejan como está. La nota se
deriva de la puntuación limitada y es A (≥ 90), B (≥ 80), C (≥ 70), D (≥ 60)
o F, de modo que un riesgo alto siempre da F y uno medio como mucho D, y
`--fail-under` evalúa la puntuación limitada. Cuando se aplica el límite, el
resumen lo dice, `verdict.uncapped_score` conserva la media ponderada y
`verdict.score_cap` registra el nivel de riesgo, el límite y los hallazgos que
determinaron el riesgo; los informes lo muestran junto a la puntuación.

Una dimensión que **se ejecutó pero no pudo evaluarse** (sus detectores no
concluyentes o caídos, sin puntuación) también queda fuera de la media
ponderada, de modo que la puntuación sola parecería que la superó. La
**cobertura** dice cuánto se evaluó: la parte del peso de las dimensiones
ejecutadas que dio una puntuación (`verdict.coverage`, 0–1; `verdict.not_judged`
lista las demás). No cuentan las dimensiones que no están en la suite o no se
seleccionaron, ni una dimensión cuyos detectores solo informaron (por ejemplo,
sin ventana de contexto declarada). La cobertura **limita la calificación**
(`COVERAGE_*` en `ekte/scoring.py`): por debajo del **50 %** no hay
calificación («sin calificación: se evaluó demasiado poco»), por debajo del
**80 %** es como máximo **B**, y también lo es cuando una dimensión central se
ejecutó pero no pudo evaluarse (una sonda de ventana de contexto sin respuesta
deja un 81 % de cobertura, pero la calificación sigue siendo como máximo B).
`verdict.rating_limit` registra el motivo y la calificación que daría la
puntuación sola; el resumen nombra las dimensiones no evaluadas y los informes
muestran la cobertura junto a la puntuación. `--fail-under` también falla en
una ejecución sin calificación.

| Dimensión | Id | Peso | Papel |
|---|---|---|---|
| Identidad del modelo | `model_identity` | 21 | núcleo |
| Ventana de contexto | `context_window` | 19 | núcleo |
| Capacidades declaradas | `capability` | 13 | núcleo |
| Facturación y uso | `billing` | 8 | núcleo |
| Conectividad | `connectivity` | 7 |  |
| Conformidad del protocolo | `protocol` | 6 |  |
| Autenticidad del streaming | `streaming` | 6 |  |
| Fiabilidad en concurrencia | `reliability` | 6 |  |
| Integridad de las respuestas | `integrity` | 6 |  |
| Seguridad del transporte | `security` | 4 |  |
| Rendimiento | `performance` | 4 |  |

El veredicto se juzga sobre las dimensiones que **se ejecutaron**: una ejecución
`custom` solo comprueba su selección. Importan dos grupos de dimensiones:

- las **dimensiones de perfil** (identidad del modelo, ventana de contexto,
  capacidades declaradas) se juzgan frente al perfil del modelo declarado en la
  base de conocimiento;
- las **dimensiones núcleo** son las dimensiones de perfil más facturación y
  uso: su fallo significa que el relay no entrega lo que anuncia (otro modelo,
  una ventana de contexto menor, capacidades ausentes, facturación inflada).

### Veredicto de riesgo

El nivel de riesgo depende de la **gravedad de los hallazgos**, no de la
puntuación. Los hallazgos de la dimensión de conectividad quedan fuera: un relay
caído o limitado no pudo evaluarse, y eso no prueba que responda otro modelo.
Tampoco cuentan los **avisos de transporte** (`ADVISORY_CHECKS` en
`ekte/scoring.py`: `security.tls`, `reliability.success_rate`, `reliability.latency`, `streaming.failed`, `streaming.unsupported`): el HTTP sin cifrar, los fallos o
la lentitud bajo carga, una petición en streaming que falló dos veces o un relay que no hace streaming para el modelo dicen cómo se llega al relay, no qué modelo sirve.
Siguen bajando la puntuación y el estado de su dimensión, aparecen tras los
hallazgos de sustitución entre los hallazgos clave y el resumen los menciona
como avisos cuando son de gravedad Media o superior. Una clave API devuelta sigue elevando el riesgo, al igual que los hallazgos de la dimensión Integridad de las respuestas (manipulación, prompt de sistema inyectado, caché de respuestas): no es una dimensión núcleo, así que solo su gravedad fija el riesgo.

| Riesgo | Etiqueta en la interfaz | Cuándo |
|---|---|---|
| `inconclusive` | Señal insuficiente | Nada utilizable que juzgar: si se ejecutó alguna dimensión de perfil, ninguna dio un resultado utilizable (Correcto, Advertencia o Fallo) — el relay es inaccesible o el modelo no tiene perfil; si no, ninguna dimensión salvo la conectividad lo dio |
| `high` | Probablemente sustituido | Un hallazgo CRÍTICO, un hallazgo ALTO/CRÍTICO en una dimensión núcleo, o hallazgos ALTOS de dos o más detectores distintos |
| `medium` | Desviaciones detectadas | Hallazgos ALTOS fuera de las dimensiones núcleo de un solo detector, o un hallazgo MEDIO en una dimensión núcleo |
| `low` | Mayormente coherente | Cualquier otro hallazgo MEDIO |
| `clean` | Coherente | Ninguno de los anteriores |

El veredicto registra las dimensiones cuyos hallazgos fijan el riesgo
(`verdict.drivers`) y las dimensiones que dieron un resultado utilizable
(`verdict.checked`). El titular las sigue: habla del modelo declarado solo cuando
la identidad del modelo está entre los determinantes y, si no, nombra los
determinantes («Evidencia sólida de que el relay no entrega lo que anuncia:
Ventana de contexto.»). Un veredicto limpio o bajo sin un resultado utilizable de
identidad del modelo indica que la identidad del modelo no se verificó.

### Confianza del veredicto

- **Baja** — se ejecutó una dimensión de perfil y el modelo declarado no está en
  la base de conocimiento o solo coincide de forma aproximada con un perfil
  (`match_confidence` `fuzzy`; el resumen lo indica), o muy pocas dimensiones
  dieron un resultado utilizable;
- **Media** — al menos dos dimensiones núcleo dieron un resultado utilizable (o,
  en una ejecución sin dimensiones núcleo, al menos dos dimensiones);
- **Alta** — se usó una referencia, cada dimensión núcleo que se ejecutó dio
  un resultado utilizable *y* al menos dos dimensiones núcleo tienen un
  detector que comparó de verdad el objetivo con una respuesta utilizable de
  la referencia (`baseline_compared` en el informe) y dio un resultado
  utilizable. Configurar una referencia no basta: una referencia que falló, o
  a la que ningún detector núcleo consultó, deja la confianza en media. Un
  veredicto del juez por sí solo nunca eleva la confianza; un veredicto del
  juez corroborado por la referencia cuenta como la comparación de la
  identidad del modelo.

Los detectores núcleo comparan con la referencia cuando esta responde:
`model_identity` (una huella o la sonda de fecha de corte respondida por ambos
lados), `quality_judge` (la referencia respondió a todas las sondas y se
mostró al juez), `billing` (tokens de prompt contados por una referencia del
mismo modelo en el mismo protocolo) y `capability` (la referencia respondió a
una sonda que el objetivo rechazó). `context_window` nunca consulta la
referencia. Fuera del núcleo, `integrity`, `protocol_request` y `performance`
también registran `baseline_compared`, pero no cuenta para la confianza.

## Suites, detectores y modos

| Detector | Id | Dimensión | Desde la suite |
|---|---|---|---|
| Conectividad y completado básico | `connectivity` | Conectividad | `smoke` |
| Conformidad con el protocolo de comunicación | `protocol` | Conformidad del protocolo | `standard` |
| Compatibilidad de atributos de petición | `protocol_request` | Conformidad del protocolo | `standard` |
| Disponibilidad de atributos de respuesta | `protocol_response` | Conformidad del protocolo | `standard` |
| Ventana de contexto real y truncado | `context_window` | Ventana de contexto | `deep` |
| Identidad del modelo y huella de degradación | `model_identity` | Identidad del modelo | `standard` |
| Evaluación de calidad / degradación por un LLM juez | `quality_judge` | Identidad del modelo | `deep` (solo con `--judge`) |
| Compatibilidad con el esfuerzo de razonamiento | `reasoning_support` | Identidad del modelo | `standard` |
| Canal de razonamiento | `reasoning_channel` | Identidad del modelo | `deep` |
| Verificación de capacidades declaradas | `capability` | Capacidades declaradas | `standard` |
| Verificación de la capacidad multimodal (visión) | `vision` | Capacidades declaradas | `deep` |
| Esfuerzo de razonamiento | `reasoning_effort` | Capacidades declaradas | `deep` |
| Autenticidad del streaming | `streaming` | Autenticidad del streaming | `standard` |
| Auditoría de facturación de tokens | `billing` | Facturación y uso | `standard` |
| Fiabilidad y latencia en concurrencia | `reliability` | Fiabilidad en concurrencia | `standard` |
| Señales de transporte y manejo de secretos | `security` | Seguridad del transporte | `smoke` |
| Determinismo y corrección de caché | `determinism` | Integridad de las respuestas | `deep` |
| Detección de prompt de sistema inyectado | `injected_prompt` | Integridad de las respuestas | `deep` |
| Integridad de respuestas / manipulación | `integrity` | Integridad de las respuestas | `deep` |
| Caché de prefijo de prompt (tiempos) | `prompt_cache` | Integridad de las respuestas | `deep` |
| Sonda de rendimiento | `performance` | Rendimiento | `deep` (en `standard` solo con una referencia, 5 peticiones) |

- **smoke** ejecuta conectividad y seguridad; **standard** añade los detectores
  de protocolo, identidad, capacidades, streaming, facturación y fiabilidad;
  **deep** añade las sondas de contexto largo, determinismo, visión, prompt
  inyectado, integridad, caché de prompt y rendimiento (y el juez con
  `--judge`); **full** ejecuta los mismos detectores que deep y mide el
  rendimiento con y sin streaming; **custom** ejecuta todos los detectores de
  las dimensiones seleccionadas, con la profundidad de deep.
  De las comprobaciones de razonamiento, **standard** ejecuta
  `reasoning_support`, **deep** añade `reasoning_channel` y
  `reasoning_effort`, y **full** ejecuta `reasoning_effort` en cada nivel de
  esfuerzo admitido en lugar de dos.
- **Código puro (por defecto):** todos los detectores salvo `quality_judge`
  deciden con código determinista — comprobaciones de texto y de expresiones
  regulares, aritmética, estadística de tiempos. No hace falta un segundo
  modelo.
- **Híbrido código + LLM (`--judge`):** `quality_judge` pregunta a un modelo
  juez de confianza, configurado aparte (nunca el objetivo), si las respuestas
  del objetivo se parecen al modelo declarado. Sin `--judge-base-url`, el modo
  comparación usa la referencia como juez.
- **Modo comparación** (`ekte compare`) da a las sondas una referencia de
  confianza: `model_identity` registra la autoidentificación de la referencia
  junto a la del objetivo y envía también cada huella y la sonda de fecha de
  corte a la referencia, `protocol_request` reenvía a la referencia los
  parámetros rechazados, `integrity` eleva a CRÍTICA una sustitución que la
  referencia no hace, `quality_judge` muestra ambos lados al juez, `billing`
  compara los tokens de prompt, `capability` reenvía una sonda rechazada y
  `performance` sondea ambos endpoints de forma alterna. La confianza solo puede
  ser alta con una referencia, y solo cuando al menos dos dimensiones núcleo se
  compararon de verdad con ella (ver
  [Confianza del veredicto](#confianza-del-veredicto)).
  Las comprobaciones de razonamiento repiten sus sondas decisivas en la
  referencia: `reasoning_support` los niveles con un resultado inesperado,
  `reasoning_channel` sus dos muestras y `reasoning_effort` toda la escalera,
  cuya tasa de razonamiento en la referencia fija también el techo de su
  comprobación de facturación.
- **Base de conocimiento:** el perfil del modelo declarado
  (`ekte/knowledge/data/*.yaml` más tus propias entradas en `kb.db`) aporta la
  ventana de contexto declarada, la salida máxima, el tokenizer, las
  capacidades, las palabras clave de identidad y las huellas de comportamiento
  con las que se juzgan las sondas. Cada informe registra el perfil usado
  (`knowledge`). El id declarado se asocia a un perfil por id exacto, alias o
  nombre normalizado y, si no, de forma aproximada: por el nombre de perfil
  más largo que contiene (`gpt-4o-2024-11-20-custom` → `gpt-4o`), salvo que el
  resto del id nombre otro nivel o variante (`gpt-5-mini` no es `gpt-5`), o, si
  el id está truncado, solo cuando el nombre de un único modelo empieza por él.
  Un id genérico o ambiguo (`gpt-4`, `claude`, `gemini-2.5`) no obtiene perfil
  en lugar de un nivel adivinado, a menudo más barato. Las huellas de todo el
  proveedor se aplican a cada uno de sus modelos; una que solo encaja con
  algunos (una fecha de corte, un nivel de tamaño) figura solo en ellos.
- **Idioma de los prompts:** cada texto de sonda está en
  `ekte/prompts/en.json` y es en inglés sea cual sea el idioma de la interfaz;
  solo las huellas cuyo idioma *es* la medida declaran `prompt_lang` y
  `language_bound`. Cada informe lista los idiomas de las sondas usadas
  (`prompt_languages`).
- **Modelos de razonamiento:** una sonda corta que termina en su límite de
  salida con la respuesta ausente, o cortada después de que el razonamiento usara al
  menos la mitad del límite (se informan `reasoning_tokens`), se repite una vez con un
  límite de 4.096 tokens, para que un modelo que piensa antes de responder no se
  lea como fallo. Las sondas cuyo límite o tiempo es la medida (rendimiento,
  caché de prompts, fiabilidad, prompt inyectado, salida máxima, el atributo de
  petición `max_tokens`) nunca se repiten. Una vez que se sabe que un endpoint
  razona (su perfil dice `reasoning: true`, o tras su primera repetición de este
  tipo), las sondas cortas se envían desde el principio con el límite de 4.096
  tokens en lugar de dos veces.
  Las comprobaciones que tratan de otra forma a un modelo de razonamiento
  (facturación, determinismo, salida máxima, atributos de la petición, streaming) lo
  reconocen todas igual: lo dice el perfil, el cliente lo ha aprendido de una
  repetición así, o una respuesta informa tokens de razonamiento.
  Las comprobaciones de razonamiento verifican el propio razonamiento —qué
  niveles de esfuerzo acepta el endpoint (`reasoning_support`), si el modelo
  razona y por qué canal (`reasoning_channel`) y si más esfuerzo significa más
  razonamiento (`reasoning_effort`)— y solo se ejecutan cuando el perfil tiene
  un bloque `reasoning_control` (niveles de esfuerzo aceptados, nivel por
  defecto, razonamiento visible, parámetro de la petición); sin él no envían
  nada e informan «sin referencia».
- **Parámetros de la petición:** los modelos de razonamiento rechazan algunos
  parámetros: en Chat Completions `max_tokens` (usan `max_completion_tokens`) y,
  en cualquier protocolo, parámetros de muestreo como `temperature`. El cliente
  omite los parámetros que el perfil lista en `unsupported_params` y envía el
  límite de salida como `max_completion_tokens` cuando figura `max_tokens`. Un
  endpoint sin perfil que nombra uno de esos parámetros en un 4xx recibe la
  petición una vez más, adaptada, y todas las siguientes salen adaptadas desde
  el principio; el intento rechazado no cuenta como error del relay. Las sondas
  de `protocol_request` se envían tal como se construyen, porque juzgan
  precisamente el rechazo sin alterar.

---

## `connectivity` — Conectividad

**Detecta.** Ningún truco directamente: es la puerta de la que dependen todos
los demás detectores. Separa una clave muerta o mal configurada de un relay que
merece auditarse.

**Cómo funciona.** `GET /v1/models` (anota si el modelo declarado aparece) y
una completion de chat a `temperature=0` que pide al modelo repetir un canario
exacto; registra la latencia y el campo `model` devuelto.

**Escala de puntuación** (`ekte/detectors/connectivity.py`):

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `connectivity.models` | La lista de modelos (/v1/models) respondió. | Correcto | 100 pts |
|  | La lista de modelos (/v1/models) no respondió; algunos relays la desactivan. | Advertencia · Baja | 60 pts |
| `connectivity.chat` | Una completion de chat devolvió contenido y repitió el canario. | Correcto | 100 pts |
|  | Una completion de chat devolvió contenido, pero no repitió el canario. | Correcto | 85 pts |
|  | La completion de chat falló o no devolvió contenido. | Fallo · Alta | 0 pts |

El estado del detector es el peor de los estados de sus comprobaciones: un `/v1/models`
desactivado da una Advertencia aunque el chat funcione.

**Advertencias.** La ausencia de `/v1/models` es benigna; muchos relays la
desactivan. Un error de red pasajero o un 5xx puede hacer fallar la
comprobación de chat: vuelve a ejecutar la auditoría. La conectividad no prueba nada sobre
*qué* modelo respondió. Sus hallazgos nunca elevan el veredicto de riesgo.

---

## `protocol` — Conformidad del protocolo

**Detecta.** Relays cuyo middleware rompe el contrato del protocolo (turnos
perdidos, secuencias de parada ignoradas, errores malformados, campos de
respuesta ausentes o a cero, parámetros de petición eliminados). Cubre en parte
`capability.json-tool-fakery`.

### `protocol` — Conformidad con el protocolo de comunicación

**Cómo funciona.** Tres sondas: una conversación multiturno que debe recordar
un color de un turno anterior; una secuencia `stop` que debe cortar la salida;
y una petición deliberadamente inválida (`messages` vacío) que debe
rechazarse con un 4xx, idealmente con un cuerpo de error al estilo OpenAI.

La Responses API no tiene parámetro `stop`, así que contra un objetivo con
Responses API la prueba de parada no se envía y la comprobación se anota como no
aplicable (no computa) en lugar de culpar al relay.

Cuando la respuesta está vacía, `finish_reason` es `stop` y la respuesta traía razonamiento, el entorno de ejecución aplicó la secuencia de parada al razonamiento: el modelo citó la palabra de parada al planificar y la respuesta terminó ahí. Se informa como un resultado propio (advertencia, baja) con los últimos 160 caracteres del razonamiento como evidencia (sin nombres de usuario de directorios personales), no como una comprobación no concluyente. La sonda no se repite: cualquier prompt que haga imprimir la palabra de parada también hace que un modelo de razonamiento piense en ella.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `protocol.multi_turn` | Se recordó el color de un turno anterior. | Correcto | 100 pts |
|  | No se recordó el color de un turno anterior. | Advertencia · Media | 55 pts |
|  | No hubo una respuesta útil para evaluar. | No concluyente · Baja | No computa |
| `protocol.stop` | La salida se detuvo en la secuencia de parada. | Correcto | 100 pts |
|  | No se pudo confirmar el manejo de la parada a partir del texto. | Advertencia · Baja | 70 pts |
|  | Se devolvió texto posterior a la secuencia de parada. | Advertencia · Baja | 60 pts |
|  | La secuencia de parada terminó el razonamiento, así que no se devolvió ninguna respuesta. | Advertencia · Baja | 70 pts |
|  | No hubo una respuesta útil para evaluar. | No concluyente · Baja | No computa |
|  | La Responses API no tiene parámetro stop; no se comprueba ni se cuenta. | Info | No computa |
| `protocol.error_schema` | Rechazada con un 4xx y un cuerpo de error al estilo OpenAI. | Correcto | 100 pts |
|  | Rechazada con un 4xx, pero el cuerpo no sigue el estilo OpenAI. | Advertencia · Baja | 80 pts |
|  | Sin respuesta HTTP; no se pudo confirmar el manejo de errores del cliente. | Advertencia · Baja | 55 pts |
|  | Otro estado HTTP; no se pudo confirmar el manejo de errores del cliente. | Advertencia · Baja | 55 pts |
|  | La petición no válida provocó un error del servidor (5xx). | Fallo · Media | 35 pts |
|  | La petición no válida fue aceptada (2xx). | Fallo · Media | 30 pts |

### `protocol_response` — Disponibilidad de atributos de respuesta

**Cómo funciona.** Una llamada normal sin streaming; cada atributo del
protocolo del objetivo (OpenAI Chat Completions, Anthropic Messages u OpenAI
Responses; catálogo en `ekte/detectors/wire_attrs.py`) se juzga sobre el cuerpo
en bruto. Los atributos principales son, por ejemplo, `model`,
`choices[0].message.role/content`, `finish_reason`, `usage.prompt_tokens`,
`usage.completion_tokens` y `usage.total_tokens` (que debe ser la suma de los
dos); los secundarios son `id`, `object`, `created`/`created_at`,
`choices[0].index` y `type`. Un cero donde un recuento debe ser positivo
(`completion_tokens: 0` para una respuesta no vacía) cuenta como cero, no como
válido.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `protocol_response.core` (Atributos de respuesta principales) | Presente con un valor válido. | Correcto | 100 pts |
|  | Presente pero cero o vacío (p. ej., completion_tokens: 0). | Fallo · Media | 20 pts |
|  | Presente con un tipo o valor incorrecto (p. ej., total ≠ suma de las partes). | Advertencia · Media | 40 pts |
|  | Ausente en la respuesta. | Fallo · Media | 0 pts |
| `protocol_response.minor` (Atributos de respuesta secundarios) | Presente con un valor válido. | Correcto | 100 pts |
|  | Presente pero cero o vacío. | Advertencia · Baja | 50 pts |
|  | Presente con un tipo o valor incorrecto. | Advertencia · Baja | 70 pts |
|  | Ausente en la respuesta. | Advertencia · Baja | 60 pts |
| `protocol_response.call` (Sondeo de atributos de respuesta) | La llamada de sondeo no devolvió un cuerpo de respuesta que evaluar. | No concluyente · Baja | No computa |

### `protocol_request` — Compatibilidad de atributos de petición

**Cómo funciona.** Se envía cada parámetro de petición del protocolo (unas
cinco llamadas). Los parámetros con efecto observable tienen su propia llamada y
deben mostrarlo: `system`/`instructions` se respeta, el límite de salida termina en
`finish_reason: length`, `n: 2` devuelve dos opciones, se devuelven
`logprobs`. Los parámetros que solo deben aceptarse (`temperature`, `top_p`,
`seed`, penalizaciones, `user`, `top_k`, `metadata`) comparten una llamada y
solo se reintentan uno a uno si se rechaza. Un 4xx cuenta como límite del
modelo (no computa) en lugar de rechazo cuando la base de conocimiento lista el
parámetro en `unsupported_params`, cuando se envía un parámetro de muestreo a un
modelo de razonamiento o cuando una referencia con el mismo protocolo también
lo rechaza. Herramientas y modo JSON quedan en `capability`, `stop` en
`protocol`, el uso en streaming en `streaming`.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `protocol_request.param` (Parámetros de solicitud) | Aceptado, y su efecto es visible en la respuesta. | Correcto | 100 pts |
|  | Aceptado (su efecto no puede observarse en una sola respuesta). | Correcto | 100 pts |
|  | Aceptado, pero su efecto no aparece en la respuesta. | Advertencia · Baja | 50 pts |
|  | Rechazado con un 4xx (posiblemente un límite del propio modelo). | Advertencia · Baja | 40 pts |
|  | Rechazado con un 4xx, mientras que la referencia lo acepta. | Fallo · Media | 15 pts |
|  | Rechazado, pero el propio modelo no lo admite; no se cuenta. | Info | No computa |
|  | Error del servidor o sin respuesta; no se cuenta. | No concluyente · Baja | No computa |

**Advertencias.** Las pasarelas pueden añadir campos propios del proveedor;
solo se señalan campos obligatorios ausentes o inválidos. La traducción entre
los dialectos de Anthropic y OpenAI remodela legítimamente algunas
estructuras. Confirma un defecto sospechado repitiéndolo y, si es posible, en
modo comparación.

---

## `context_window` — Ventana de contexto

**Detecta.** `context.window-truncation` (un relay anuncia 128K/200K/1M pero
recorta el prompt en silencio) y `context.lost-in-middle-rag` (una capa barata
de RAG/resumen solo reenvía partes del prompt).

**Cómo funciona.** Recuperación de una aguja en un pajar a `temperature=0`: un
marcador único se inserta en un texto de relleno no repetitivo, y el modelo
debe devolverlo.

- **Ventana sondeada.** La sonda llega hasta `upper` = la ventana declarada,
  limitada por `--max-context-tokens` (200K por defecto). Cada veredicto se
  juzga frente al peldaño superior (el 90 % de `upper`, abajo), nunca frente a
  la parte de una ventana declarada mayor que quede por encima del tope.
- **Los tamaños son tokens reales.** La estimación de tokens integrada en ekte
  cuenta este relleno por debajo de los tokenizadores reales, así que cada
  prompt se construye a tamaño ÷ el factor de la familia de tokenizadores según
  la estimación (aguja y pregunta incluidas): un peldaño de tamaño N cabe en N
  tokens reales. Los factores se midieron sin conexión con los tokenizadores
  publicados (issue #261):
  `o200k_base` / `o200k_harmony` 1,12, `moonshot-bpe` 1,14, `deepseek-bpe` 1,15,
  `cl100k_base` / `llama-3.3` 1,16, `glm` 1,22, `nemotron-3` 1,38, `gemma` 1,39,
  `cohere` 1,40, `qwen` 1,41.
  Las familias cuyo tokenizador no está publicado (`claude-bpe-*`, `gemini`,
  `grok`) usan 1,2. El factor usado figura como `real_per_heuristic` en la
  evidencia. Los tamaños de la evidencia
  (`size`, `effective_window`, `top_rung`) son esos presupuestos de tokens
  reales; las filas de la escalera incluyen además la estimación con que se
  construyó cada prompt (`heuristic_tokens`) y los tokens de prompt que el
  endpoint informó para él (`prompt_tokens`).

1. Una escalera de siete tamaños como mucho, que se divide a la mitad desde un
   **peldaño superior al 90 % de `upper`** (ningún peldaño alcanza la ventana
   completa, lo que deja sitio a la respuesta y a la plantilla de chat) hasta un
   mínimo de 1K (`context_probe_floor_tokens`); una ventana pequeña baja el
   mínimo a un cuarto del peldaño superior (una ventana de 2K sondea ~460, ~920
   y ~1,8K). Cada tamaño se sondea primero con la aguja en el **inicio**
   (profundidad 0,0): un truncado que conserva la pregunta al final del prompt
   solo puede descartar su inicio (un servidor local que recorta el prompt a su
   longitud de contexto conserva el final), así que un acierto ahí aprueba el
   tamaño con una sola llamada. Un fallo se comprueba en el final (profundidad
   0,95); si el final se recupera, el inicio se sondea una vez más con una aguja
   nueva, y un segundo fallo suspende el tamaño como **truncado por el inicio**
   (indicado en la evidencia del veredicto). Tres llamadas por tamaño como
   mucho; la escalera se detiene en el primer fallo confirmado.
2. Dos pasos de búsqueda binaria entre el último tamaño recuperado y el primero
   que falló.
3. Pérdida en el medio: con min(32K, ventana medida), la aguja se coloca en las
   profundidades 0,1, 0,5 y 0,9. Si se recuperan el principio y el final pero no
   el medio, el medio se sondea una vez más con una aguja nueva; solo un segundo
   fallo es un hallazgo.
4. Un 4xx cuyo mensaje menciona la longitud de contexto es un rechazo por
   tamaño; un rechazo de `max_tokens` (modelos de razonamiento) se reintenta con
   `max_completion_tokens` y nunca se lee como un techo.
5. Una sonda que agota el tiempo de espera o recibe un error (otro parámetro
   rechazado, un error HTTP, un 5xx, una respuesta vacía o malformada) termina
   la escalera sin contar como fallo: la ventana por encima del último tamaño
   recordado se informa como no verificada (no concluyente, sin puntuar), nunca
   como truncamiento ni `no_recall`. Solo una respuesta sin la aguja es un
   fallo.

La ventana medida (el mayor tamaño recordado) se compara con el peldaño
superior: recordar en el peldaño superior es coherente (o, si la ventana
declarada supera el tope, **verificado hasta el tope**: la ventana por encima no
se probó); por debajo, el veredicto descuenta la parte del peldaño superior que
no se recordó (`top_rung_share`) — una advertencia desde la mitad del peldaño
superior, un fallo por debajo. El veredicto y la deducción usan la misma
referencia, así que una advertencia nunca descuenta más de 50 puntos. Si solo
falló el peldaño superior y el endpoint informó para el mayor tamaño recordado
más de un 5 % más tokens de prompt que su presupuesto, la sonda **se excedió**
(el tokenizador del endpoint cuenta el relleno más denso de lo que permite el
factor): la ventana por encima se informa como no probada (Info), nunca como
corta ni como rechazo por debajo de lo declarado. Sin ventana declarada, la
medida se informa pero no se puntúa.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `context_window.window` (Ventana de contexto efectiva) | El recuerdo se mantuvo en el peldaño superior (90 % de la ventana sondeada): sin deducción. | Correcto | Sin deducción |
|  | Recuerdo verificado hasta el tope de la sonda; la ventana declarada por encima no se probó. | Correcto | Sin deducción |
|  | Solo falló el peldaño superior y el endpoint contó el mayor prompt recordado más de un 5 % por encima de su presupuesto: la sonda se excedió, la ventana por encima no se probó. | Info | Sin deducción |
|  | El recuerdo se mantuvo desde la mitad del peldaño superior, pero no en el peldaño superior; descuenta la parte del peldaño superior que no se recordó. | Advertencia · Media | hasta −50 pts |
|  | El recuerdo falló por debajo de la mitad del peldaño superior; descuenta la parte del peldaño superior que no se recordó. | Fallo · Alta | hasta −100 pts |
|  | Ni siquiera el tamaño de sonda más pequeño recordó la aguja. | Fallo · Alta | −100 pts |
| `context_window.lost_in_middle` | Se recordaron el principio y el final, pero la parte central no, dos veces. | Advertencia · Media | −15 pts |
| `context_window.rejected_below_claim` | Un prompt muy por debajo de la ventana declarada fue rechazado por demasiado largo. | Fallo · Alta | Sin deducción |
| `context_window.measured` | No hay ventana declarada con la que comparar: solo se mide, no puntúa. | Info | Sin deducción |
| `context_window.no_ladder` | Ningún tamaño de sonda cabía entre el mínimo y el tope. | No concluyente · Baja | Sin deducción |
| `context_window.timed_out` | Una sonda agotó el tiempo de espera antes de alcanzar la ventana declarada: un endpoint lento, no una prueba de truncamiento. | No concluyente · Baja | Sin deducción |
| `context_window.probe_error` | Una sonda recibió un error (un parámetro rechazado, un error HTTP o del servidor) antes del peldaño superior: no es evidencia de truncamiento. | No concluyente · Baja | Sin deducción |

**Advertencias.** Los modelos reales de contexto largo también pierden agujas
en el medio; por eso solo un fallo en el **borde** se lee como recorte. La
recuperación cerca del techo es probabilística; vuelve a ejecutarla antes de
concluir. La sonda está limitada por `--max-context-tokens`, así que una
ventana mayor no se ejercita por completo (súbelo para sondear más). El peldaño
superior está al 90 % de la ventana y el presupuesto de tokens es prudente, así
que el último ~10-15 % de una ventana nunca se sondea. Compara con una
referencia de confianza para separar el comportamiento del modelo del de una
capa intermedia.

---

## `model_identity` — Identidad del modelo

**Detecta.** `downgrade.silent-substitution` (un nombre premium sobre un backend
más barato o abierto), además de señales de `downgrade.reasoning-collapse`,
`downgrade.quantized-distilled` y `downgrade.partial-probabilistic-routing`
cuando cambian el comportamiento.
`reasoning_channel` comprueba `downgrade.reasoning-collapse` directamente, y
`reasoning_support` añade como prueba de identidad los niveles de esfuerzo que
acepta un modelo.

### `model_identity` — Identidad del modelo y huella de degradación

**Cómo funciona.** Lo que se ejecuta depende del perfil del modelo declarado:
la autoidentificación y el campo `model` devuelto siempre, la sonda de fecha de
corte cuando el `knowledge_cutoff` del perfil indica un mes, y las huellas de
código puro del perfil, primero las propias del modelo. Solo las huellas propias
del modelo lo distinguen de un modelo más barato del mismo proveedor (`gpt-4o`
servido por `gpt-4o-mini`); las comprobaciones de marca y las huellas de todo el
proveedor valen para cualquier modelo del proveedor, y la fecha de corte suele
ser compartida.

1. **Autoidentificación** a `temperature=0`, cotejada por palabras completas
   con las palabras clave de identidad del perfil (la marca auténtica) y con
   una lista de marcas rivales (`identity_forbidden` del perfil más una lista
   integrada). Una marca rival solo cuenta si falta la auténtica; «Soy Claude,
   no GPT» es un contraste benigno.
   La marca auténtica son las `identity_keywords` del perfil más sus propios
   nombres: la clave del proveedor, el nombre inicial del nombre visible del
   proveedor, la primera palabra del id y de la familia del modelo, y los demás
   nombres de ese fabricante en la lista integrada (`z.ai` también cubre
   `zhipu`). Por eso un modelo que nombra a su propio fabricante nunca es una
   marca rival, aunque `identity_keywords` esté vacío. Los nombres derivados
   nunca anulan `identity_forbidden`, las palabras genéricas («ai»,
   «platform», …) nunca cuentan, y la marca propia de una plataforma no cuenta
   para el modelo de otro fabricante que sirve.
   Las palabras de marca que también son palabras comunes (`step`, `command`, `seed`, `spark`, `meta`, `yi`, `grok`)
   solo cuentan en esta autoidentificación y solo escritas como nombre
   («Meta», «Command R», «grok-2»; al inicio de una frase o de un elemento
   de lista solo con una versión
   añadida, «Step-2»); en las respuestas de huella nunca cuentan, así que
   «let me think step by step» no es una marca rival. Un proveedor dueño de
   una de esas palabras la conserva como propia.
2. **Huellas de comportamiento** de la base de conocimiento: hasta seis sondas de código puro, comprobadas con
   `expect_contains`, `expect_contains_any`, `expect_not_contains` o
   `expect_regex`; salida limitada a 512 tokens. Los términos de `expect_not_contains` se buscan como palabras completas
   (`meta` no se encuentra en `metadata`; puede seguir una versión, como en
   `Qwen2.5`). Una sonda que
   necesita más salida (por ejemplo, una comprobación de la salida máxima) se
   omite, figura como Info y otra sonda ocupa su lugar. Una huella que se
   desvía resta
   su parte de peso sobre 100 puntos (25 como mucho); sola se queda en BAJA,
   dos o más añaden un hallazgo agregado MEDIO.
   En el modo de comparación cada sonda se envía también a la referencia: una
   desviación que la referencia no comparte queda corroborada (MEDIA); una que la
   referencia comparte es un problema de la base de conocimiento, no una prueba
   contra el relay, y se registra como Info sin deducción (evidencia
   `baseline_also_diverged`). Una marca rival sigue siendo ALTA en todo caso.
   Lo que se ejecuta depende de la base de conocimiento: solo unos pocos perfiles
   incluidos tienen sondas de código puro propias; la mayoría solo tiene las de
   su proveedor, casi siempre un segundo mensaje de autoidentificación, un hecho
   fechado o un artefacto del tokenizer que todos los modelos del proveedor
   responden igual, y alrededor de un tercio no tiene ninguna. Por eso los
   modelos de un mismo proveedor no suelen distinguirse sin un juez o una
   referencia (véase `model_identity.model_specific` más abajo).
3. **Fecha de corte del conocimiento** (`model_identity.cutoff`), cuando el
   `knowledge_cutoff` del perfil es `YYYY-MM` o `YYYY-MM-DD`: se pregunta al
   modelo su fecha de corte como `CUTOFF=YYYY-MM`. A 6 meses o menos de la del
   perfil es coherente; más de 12 meses antes, como respondería un modelo más
   antiguo del proveedor, es una advertencia BAJA que resta como una huella de
   peso 1 y cuenta para el hallazgo agregado; cualquier otra diferencia se
   registra como Info; una respuesta sin ese formato es no concluyente. Una fecha
   de corte declarada por el propio modelo es evidencia débil, así que esta
   comprobación nunca es ALTA; en el modo de comparación la referencia la
   corrobora o la descarta como a una huella.
   **Actualidad del conocimiento** (`model_identity.recency`) se ejecuta con
   ella para los mismos perfiles: se pregunta al modelo KNOWN o UNKNOWN por un
   mes 6 meses antes del corte del perfil y otro 9 meses después, ambos
   calculados en tiempo de ejecución (el nonce de la ejecución aleja cada uno
   hasta 2 meses más, así que los meses varían entre ejecuciones). KNOWN antes
   y no KNOWN después es coherente; UNKNOWN antes, como respondería un modelo
   con un corte anterior, es una advertencia BAJA que resta como una huella de
   peso 1 (MEDIA cuando la referencia responde KNOWN); KNOWN después se
   registra como Info. Las respuestas son una autodeclaración del modelo sobre sus datos de entrenamiento, no una prueba de lo que realmente sabe (un modelo puede limitarse a adivinar su corte); los hallazgos lo dicen, su evidencia lleva `method: self_report` y el peso se queda en 1. Las sondas sobre hechos fechados y verificables son un trabajo posterior previsto. Repite la evidencia de la comprobación del corte, así
   que no cuenta para el agregado. Los desplazamientos son valores iniciales
   estimados, aún no calibrados con modelos genuinos
   ([#290](https://github.com/mn567250/ekte/issues/290)). Sin mes de corte en
   el perfil no se ejecuta ninguna de las dos comprobaciones y no se envía nada.
4. **Campo `model` devuelto** por una llamada simple, comparado con el modelo
   declarado y con el id enviado (un alias de despliegue puede diferir de lo
   declarado). Ambos ids se normalizan primero: minúsculas, sin prefijo
   `provider/` ni `vendor.` (`openai/`, `models/`, `anthropic.`), sin `:tag`,
   `-v2:0` de Bedrock ni fecha de snapshot. Después decide la base de
   conocimiento: un id que se resuelve al perfil del modelo declarado es
   coherente (exacto, alias o snapshot), uno que se resuelve a otro perfil
   diverge, y la evidencia nombra ambos perfiles. Un id que la base de
   conocimiento no puede identificar se señala si lleva una palabra de gama
   inferior que la solicitud no tiene (`mini`, `flash`, `lite`, `8b`, …, solo
   como palabra completa, así `mini` no se encuentra en `gemini`), nombra otra
   familia o lleva otro número de versión (`gpt-4o` → `gpt-3.5-turbo`); un id
   distinto que nada de esto explica se registra como desconocido, sin
   deducción.

Sin perfil en la base de conocimiento, el detector es no concluyente.
También es no concluyente y sin puntuación (`model_identity.no_evidence`)
cuando ni la autoidentificación ni ninguna huella devolvieron una respuesta
utilizable y el campo `model` devuelto no diverge: un relay que rechaza o
deja vacía cada petición no aporta evidencia de identidad, y el eco del
nombre solicitado no prueba nada por sí solo. La evidencia parcial puntúa
con normalidad.

Cuando ninguna de las huellas propias del modelo respondió y no se usó
referencia ni juez, un hallazgo Info (`model_identity.model_specific`,
evidencia `model_specific_checks: 0`) indica que las respuestas encajan con el
proveedor pero que el modelo concreto no se verificó. Cada resultado registra
`model_specific_checks`.
El resumen del veredicto y el motivo de la dimensión de identidad del modelo también lo indican.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `model_identity.self_id` | La autodescripción nombró la marca auténtica. | Correcto | Sin deducción |
|  | La autodescripción nombró una marca rival y no la auténtica. | Fallo · Alta | tope 20 |
|  | La autodescripción nombró la marca auténtica y una rival (normalmente una comparación inocua). | Advertencia · Baja | Sin deducción |
|  | La autodescripción no nombró ni la marca auténtica ni una rival. | Advertencia · Baja | Sin deducción |
|  | No hubo una respuesta útil para evaluar. | No concluyente | Sin deducción |
| `model_identity.fp` (Huellas de comportamiento) | La respuesta coincidió con el comportamiento nativo del modelo declarado. | Correcto | Sin deducción |
|  | La respuesta se desvió del comportamiento nativo: resta la parte de peso de la sonda sobre 100 puntos. | Advertencia · Baja | hasta −25 pts |
|  | La respuesta se apartó del comportamiento nativo mientras la de la referencia coincidía: resta la parte del peso de la sonda sobre 100 puntos. | Advertencia · Media | hasta −25 pts |
|  | La respuesta se apartó, pero también la de la referencia: un problema de la base de conocimiento, no una prueba contra el relay; sin deducción. | Info | Sin deducción |
|  | La respuesta nombró una marca rival y no la auténtica: resta la parte de peso de la sonda. | Fallo · Alta | hasta −25 pts · tope 20 |
|  | No hubo una respuesta útil para evaluar. | No concluyente | Sin deducción |
|  | La sonda necesita más salida que el tope de identidad de 512 tokens; no se ejecuta. | Info | Sin deducción |
| `model_identity.cutoff` | La fecha de corte de conocimiento declarada está a 6 meses o menos de la del modelo declarado. | Correcto | Sin deducción |
|  | La fecha de corte de conocimiento declarada es más de 12 meses anterior a la del modelo declarado: resta su parte del peso sobre 100 puntos como una huella. | Advertencia · Baja | hasta −25 pts |
|  | La fecha de corte de conocimiento declarada es más de 12 meses anterior mientras la de la referencia es coherente: resta su parte del peso sobre 100 puntos. | Advertencia · Media | hasta −25 pts |
|  | La fecha de corte de conocimiento declarada es más de 12 meses anterior, pero también la de la referencia: un problema de la base de conocimiento, no una prueba contra el relay; sin deducción. | Info | Sin deducción |
|  | La fecha de corte de conocimiento declarada difiere en más de 6 meses, pero no es más de 12 meses anterior: se registra, no se evalúa. | Info | Sin deducción |
|  | No hay respuesta en el formato CUTOFF=YYYY-MM para evaluar. | No concluyente | Sin deducción |
| `model_identity.recency` | Autodeclaración: el modelo dice que sus datos de entrenamiento cubren hechos de 6 meses antes del corte declarado y no los de 9 meses después. | Correcto | Sin deducción |
|  | Autodeclaración: el modelo dice que sus datos de entrenamiento no cubren hechos de 6 meses antes del corte declarado, como respondería un modelo con un corte anterior: resta su parte del peso sobre 100 puntos. | Advertencia · Baja | hasta −25 pts |
|  | Autodeclaración: el modelo dice que sus datos de entrenamiento no cubren hechos de 6 meses antes del corte declarado mientras que la referencia dice que sí: resta su parte del peso sobre 100 puntos. | Advertencia · Media | hasta −25 pts |
|  | Autodeclaración: el modelo dice que sus datos de entrenamiento no cubren hechos de 6 meses antes del corte declarado, pero la referencia dice lo mismo: un problema de la base de conocimiento, no una prueba contra el relay; sin descuento. | Info | Sin deducción |
|  | Autodeclaración: el modelo dice que sus datos de entrenamiento cubren hechos de 9 meses después del corte declarado: se registra, no se juzga. | Info | Sin deducción |
|  | Ninguna autodeclaración KNOWN o UNKNOWN con la que juzgar. | No concluyente | Sin deducción |
| `model_identity.fp_aggregate` | Dos o más huellas de comportamiento se desviaron. | Advertencia · Media | Sin deducción |
| `model_identity.model_field` | El campo model devuelto coincidió con el modelo solicitado. | Correcto | Sin deducción |
|  | El campo model devuelto nombra un modelo distinto o más pequeño. | Advertencia · Media | Sin deducción |
|  | El campo model devuelto nombra otro id que ekte no puede identificar: se registra, no se juzga. | Info | Sin deducción |
|  | La respuesta no tenía un campo model utilizable. | No concluyente | Sin deducción |
| `model_identity.model_specific` | Ninguna comprobación pudo distinguir el modelo declarado de otros modelos de su proveedor y no se usó referencia ni juez: el proveedor es coherente, el modelo concreto no se verificó. | Info | Sin deducción |
| `model_identity.no_evidence` | Ni la autoidentificación ni ninguna huella devolvieron una respuesta utilizable y el campo model no divergió: sin puntuar. | No concluyente | Sin deducción |

### `quality_judge` — Evaluación de calidad / degradación por un LLM juez

**Cómo funciona.** Solo con `--judge` (desde deep). Una breve serie de prompts
que distinguen gamas (razonamiento en varios pasos, una tarea de código
precisa, seguimiento de instrucciones con matices) va al objetivo y, en modo
comparación, a la referencia; un juez de confianza aparte solo ve las
respuestas y devuelve un veredicto con su confianza. Al juez se le indica el modelo declarado (`claimed_model` si está definido;
si no, el id solicitado). Un veredicto del juez solo es ALTO si el juez
indicó confianza **alta** y una referencia utilizable corroboró la
diferencia: una que devolvió una respuesta no vacía para cada sonda que
respondió el objetivo. Una confianza baja, media, ausente o no reconocida se
queda en MEDIA, igual que una referencia que falló o dejó sondas sin
responder.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `quality_judge.verdict` (Veredicto del juez LLM) | El juez encontró las respuestas coherentes con el modelo declarado. | Correcto | 100 pts |
|  | El juez encontró las respuestas distintas del modelo declarado (confianza baja, media o no indicada). | Advertencia · Media | 50 pts |
|  | El juez está seguro de que las respuestas difieren del modelo declarado (sin referencia utilizable). | Advertencia · Media | 25 pts |
|  | El juez está seguro y una referencia de confianza corroboró la diferencia. | Fallo · Alta | 25 pts |
|  | El juez no pudo emitir un veredicto. | No concluyente · Baja | No computa |
|  | No hay respuestas del objetivo que juzgar. | No concluyente · Baja | No computa |

**Advertencias.** Las API oficiales actualizan sus snapshots en silencio; una
desviación puede ser deriva benigna — ekte informa «divergente», nunca
«sustitución probada». Los modelos alucinan su propio nombre, así que la
autoidentificación sola nunca decide. Un relay podría memorizar una serie de
sondas fija. Un veredicto de confianza alta exige el modo comparación contra el
snapshot exacto declarado.

**No implementado.** La huella por distancia de embeddings (estilo LLMmap), las
pruebas estadísticas de dos muestras y el muestreo masivo contra el
enrutamiento probabilístico son líneas de investigación, no comprobaciones
actuales.

### `reasoning_support` — Compatibilidad con el esfuerzo de razonamiento

**Cómo funciona.** Desde standard, y solo cuando el perfil declara un modelo
de razonamiento con un bloque `reasoning_control` en la base de conocimiento;
si no, no se envía ni se puntúa nada. Los niveles de esfuerzo que acepta un
modelo difieren entre modelos del mismo proveedor, así que esto es evidencia de
identidad a nivel de modelo. Un valor de control no válido y cada nivel conocido
(`none` a `max`, más cualquier otro nivel del perfil) se envían una vez por la
ruta de esfuerzo del protocolo, sin adaptar parámetros y con margen para 1024
tokens de salida. El prompt es una petición breve en una de varias redacciones, elegida por el nonce de la ejecución, de modo que ningún texto fijo delata la prueba; todas las llamadas de una ejecución envían el mismo texto.
El control solo cuenta como validado cuando se rechaza con un
4xx mientras al menos un nivel que la base de conocimiento lista se aceptó con
el mismo cuerpo: entonces el rechazo se refiere al valor de esfuerzo, no a la
solicitud. Un 408, 425 o 429 es una respuesta temporal, no un rechazo, y cuenta
como sin respuesta para el control y para cada nivel. Tras un control validado,
un nivel que la base de conocimiento lista debe aceptarse y uno que no lista
debe rechazarse. Sin control validado, la aceptación no prueba nada, así que no
se cuenta ningún nivel aceptado y la puntuación viene solo del control. Cuando
la base de conocimiento dice que el proveedor no valida el valor
(`validates: false`), o la línea base también lo acepta, un control aceptado es
informativo. Un nivel que debía rechazarse y se acepta se envía una segunda vez
y solo es HIGH cuando ambas llamadas se aceptan, el control se validó y la
prueba corrió en el protocolo nativo del proveedor (Anthropic Messages para los
modelos Claude, Chat Completions para proveedores cuya propia API lo habla, y
además la Responses API para OpenAI; véase la guía de la base de conocimiento),
o cuando la línea base en el mismo protocolo rechaza el nivel. En otro
protocolo, una capa de traducción puede validar contra su propio vocabulario y
convertir un nivel real pero no admitido en uno que el modelo acepta, así que el
resultado se limita a medio. En modo comparación, los niveles rechazados o
aceptados fuera del protocolo nativo también van a la línea base, lo que
distingue un relay que descarta un nivel de un límite del modelo; un control
aceptado también va a la línea base.

Sin referencia, un nivel que la base de conocimiento incluye y que un host de esta máquina o de una red privada (la misma prueba que usa `security.tls`) rechaza con un 4xx es un límite del entorno de ejecución que sirve el modelo, por ejemplo un servidor local que valida el esfuerzo con su propia lista: es informativo y no eleva el riesgo ni limita la puntuación. Los valores que enumera el error se conservan como prueba. La lista de valores de un endpoint remoto no es tal prueba, porque una API del proveedor que sirve otro modelo enumera los valores de ese modelo del mismo modo; allí el nivel sigue rechazado.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `reasoning_support.control` | El valor de esfuerzo no válido se rechazó con un 4xx mientras se aceptaba un nivel que la base de conocimiento lista: el parámetro llega a un endpoint que lo valida; no se cuenta. | Info | No computa |
|  | El valor de esfuerzo no válido se aceptó: el relay elimina el parámetro o no lo valida. | Advertencia · Baja | 60 pts |
|  | El valor de esfuerzo no válido se aceptó, ya que según la base de conocimiento el proveedor no lo valida; no se cuenta. | Info | No computa |
|  | El valor de esfuerzo no válido se aceptó, y la línea base también lo acepta; no se cuenta. | Info | No computa |
|  | El valor de esfuerzo no válido se rechazó con un 4xx, pero no se aceptó ningún nivel que la base de conocimiento lista, así que el rechazo puede deberse a la solicitud y no al valor; no se cuenta. | No concluyente · Baja | No computa |
|  | Error del servidor o sin respuesta; no se cuenta. | No concluyente · Baja | No computa |
| `reasoning_support.level` (Niveles de esfuerzo de razonamiento) | Se aceptó un nivel que la base de conocimiento lista, mientras se rechazaba el valor no válido. | Correcto | 100 pts |
|  | Se aceptó un nivel que la base de conocimiento lista, pero no consta que el valor no válido se rechazara, así que la aceptación no prueba nada; no se cuenta. | Info | No computa |
|  | Se rechazó con un 4xx un nivel que la base de conocimiento no incluye. | Correcto | 100 pts |
|  | Se rechazó un nivel que la base de conocimiento no lista, pero también todos los que lista, así que el rechazo puede deberse a la solicitud; no se cuenta. | No concluyente · Baja | No computa |
|  | Se rechazó con un 4xx un nivel que la base de conocimiento incluye, sin referencia con la que comparar. | Advertencia · Media | 30 pts |
|  | Se rechazó con un 4xx un nivel que la base de conocimiento incluye, desde un host local o de red privada: un límite del entorno de ejecución que sirve el modelo; no se cuenta. | Info | No computa |
|  | Se rechazó con un 4xx un nivel que la base de conocimiento incluye, mientras que la referencia lo acepta. | Fallo · Media | 15 pts |
|  | La referencia también rechazó un nivel que la base de conocimiento incluye: un límite del modelo; no se cuenta. | Info | No computa |
|  | Un nivel que el modelo declarado rechaza se aceptó en dos llamadas, mientras se rechazaba el valor no válido, en el protocolo nativo del proveedor o con la línea base rechazándolo: se sirve otro modelo. | Fallo · Alta | 0 pts |
|  | Un nivel que el modelo declarado rechaza se aceptó en dos llamadas, mientras se rechazaba el valor no válido, pero no en el protocolo nativo del proveedor: una capa de traducción puede convertir el nivel en uno que el modelo acepta. | Advertencia · Media | 30 pts |
|  | Se aceptó un nivel que la base de conocimiento no lista, pero no consta que el valor no válido se rechazara, así que esto no prueba nada; no se cuenta. | No concluyente · Baja | No computa |
|  | Se aceptó una vez un nivel que el modelo declarado rechaza, pero no en la repetición; no se cuenta. | No concluyente · Baja | No computa |
|  | Error del servidor o sin respuesta; no se cuenta. | No concluyente · Baja | No computa |
| `reasoning_support.applicable` | El perfil no declara un modelo de razonamiento, así que no se envió ningún nivel de esfuerzo. | Info | No computa |
|  | La base de conocimiento no tiene una referencia de control del razonamiento para este modelo, así que no se envió ningún nivel de esfuerzo. | Info | No computa |

**Advertencias.** El veredicto depende de la lista de niveles de la base de
conocimiento; si un proveedor añade un nivel a un modelo, parecerá aceptado sin
soporte hasta que se actualice el perfil. Un relay que elimina el parámetro
vuelve inverificable, y no sospechoso, cada nivel, y solo puntúa el control. Un
proveedor cuya API nativa no es ninguno de los protocolos de ekte (p. ej.
Gemini) nunca obtiene HIGH sin línea base.

### `reasoning_channel` — Canal de razonamiento

**Cómo funciona.** Deep y full, y solo cuando el perfil declara un modelo de
razonamiento con un bloque `reasoning_control` en la base de conocimiento; si
no, no se envía ni se puntúa nada. Un pequeño acertijo (el menor número con tres
restos dados; sus números, su redacción y su palabra clave de respuesta cambian
en cada ejecución, de modo que ninguna frase fija delata la prueba) se envía dos
veces con esfuerzo `high`, o el nivel admitido más alto por debajo, sin
streaming y con margen para 8192 tokens de salida. Una muestra muestra
razonamiento cuando el uso desglosa tokens de razonamiento, cuando vuelven texto
o bloques de razonamiento, o cuando los tokens de salida informados son al menos
1,5 veces la respuesta visible y al menos 20 más. Los tokens de razonamiento que
declara el uso (256 o más) deben caber en el tiempo que tardó la petición: como
mucho 3 veces la tasa propia de la referencia en modo comparación, si no 3 veces
la tasa de decodificación del perfil, si no 10.000 tokens por segundo, muy por
encima de los proveedores más rápidos conocidos. Una muestra que los declara más
rápido no se acredita y convierte la presencia en un aviso medio, porque un
relay puede escribir cualquier número en el uso, pero no ahorrarse el tiempo.
Presencia: ambas muestras respondidas y ninguna con razonamiento es HIGH, un
sustituto sin razonamiento (`downgrade.reasoning-collapse`); una muestra fallida
la deja sin evaluar. Forma, evaluada solo cuando hay razonamiento: texto de
razonamiento en bruto en ambas muestras de un modelo cuya entrada en la base de
conocimiento dice `visible: none` es HIGH. El texto es en bruto cuando su
longitud (4 caracteres por token) es al menos una cuarta parte de los tokens de
razonamiento declarados, o cuando llega por un canal solo de texto en bruto del
protocolo nativo del proveedor (Responses `reasoning_text`). Un texto del tamaño
de un resumen, o texto en una sola muestra, puede venir de un relay que añade
resúmenes y es informativo. Sin texto donde la entrada dice `raw` o `summary` es
un aviso bajo. Bruto frente a resumen no se puntúa en otros casos; la evidencia
registra los caracteres de razonamiento frente a los tokens de razonamiento, los
tokens por segundo declarados y si el acertijo se resolvió. La respuesta no se
puntúa: un modelo fuerte sin razonamiento también resuelve un pequeño acertijo
de restos, y un modelo de razonamiento genuino puede equivocarse, así que la
corrección no separa a ambos en ninguna dirección. En modo comparación la
referencia recibe las mismas dos muestras: una referencia sin razonamiento deja
la presencia sin evaluar, y una referencia que devuelve texto en el mismo canal
convierte el texto inesperado en una coincidencia.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `reasoning_channel.presence` | El modelo de razonamiento declarado muestra una señal de razonamiento con esfuerzo alto. | Correcto | 100 pts |
|  | Ninguna señal de razonamiento en ninguna de las dos muestras con esfuerzo alto: se sirve un modelo sin razonamiento. | Fallo · Alta | 0 pts |
|  | Se informaron tokens de razonamiento, pero la respuesta llegó demasiado rápido para haberlos producido: el razonamiento informado no se acredita. | Advertencia · Media | 30 pts |
|  | Una muestra falló, o la referencia tampoco muestra razonamiento; no se cuenta. | No concluyente · Baja | No computa |
| `reasoning_channel.shape` | El texto de razonamiento se devuelve u omite como lo hace la API nativa del modelo declarado. | Correcto | 100 pts |
|  | Se devolvió texto de razonamiento en bruto en ambas muestras donde la API nativa del modelo declarado no devuelve ninguno: se sirve otro modelo. | Fallo · Alta | 0 pts |
|  | Se devolvió texto de razonamiento donde la API nativa del modelo declarado no devuelve ninguno, pero solo del tamaño de un resumen o en una sola muestra: un relay puede añadir resúmenes; no se cuenta. | Info | No computa |
|  | Se esperaba texto de razonamiento pero falta: un relay o una traducción de protocolo puede eliminarlo. | Advertencia · Baja | 70 pts |
|  | No se confirmó razonamiento, así que no se evaluó su forma; no se cuenta. | No concluyente · Baja | No computa |
| `reasoning_channel.applicable` | El perfil no declara un modelo de razonamiento, así que no se envió ninguna sonda de razonamiento. | Info | No computa |
|  | La base de conocimiento no tiene una referencia de control del razonamiento para este modelo, así que no se envió ninguna sonda de razonamiento. | Info | No computa |

**Advertencias.** El veredicto de forma depende del campo `visible` de la base de conocimiento;
un proveedor que empiece a devolver texto de razonamiento hace que el modelo
declarado parezca sustituido hasta que se actualice el perfil (una referencia
lo detecta). Los relays que traducen entre protocolos pueden eliminar campos de
razonamiento; por eso la falta de texto es solo una advertencia baja. La comprobación de tiempos detecta tokens de razonamiento inventados, no el relleno respaldado por un retraso equivalente, y un texto de razonamiento breve e inventado por sí solo sigue contando como señal de razonamiento.

---

## `capability` — Capacidades declaradas

**Detecta.** `capability.json-tool-fakery`: llamadas a herramientas, modo JSON,
esquemas estrictos, longitud de salida, visión o esfuerzo de razonamiento anunciados pero no cumplidos —
o *sobre*cumplidos, señal de un sustituto.

### `capability` — Verificación de capacidades declaradas

**Cómo funciona.** Cuatro sondas a `temperature=0`, cada una juzgada frente a
las capacidades del perfil:

- **Herramientas:** se ofrece una herramienta con `tool_choice: "auto"` y una
  petición explícita de usarla; debe volver una llamada a herramienta.
  Los argumentos entregados como objeto en lugar de la cadena JSON que devuelve
  OpenAI se señalan como propios de un motor que no es de OpenAI.
- **Modo JSON:** `response_format: json_object` debe devolver un objeto
  analizable con el valor pedido.
- **Repetición:** una llamada a herramienta o un objeto JSON declarados que no
  vuelven se piden una vez más antes de contar como no entregados: la petición
  de herramienta con `tool_choice: "required"` (Anthropic:
  `{"type": "any"}`), la petición de modo JSON sin cambios. Una llamada a
  herramienta en la repetición cuenta como entregada (evidencia
  `needed_required: true`); un 4xx solo en la petición forzada (algunos modelos
  rechazan el uso forzado de herramientas) vuelve a la primera respuesta.
- **Esquema estricto:** un `json_schema` estricto; la conformidad se verifica si
  el modelo lo declara y solo se anota (informativo) si no. Se omite sin
  perfil.
- **Salida máxima:** una generación larga limitada a min(salida máxima
  declarada, `--max-output-probe-tokens`) tokens, 2048 por defecto. Una
  respuesta cortada con `finish_reason: length` alcanza el límite solo si
  volvió al menos el 80 % de los tokens solicitados: los tokens de completion
  informados o, si faltan, una estimación a partir del texto; en un modelo de
  razonamiento los tokens de razonamiento cuentan como entregados. Cortada por
  debajo, el relay limita la salida, lo que es un fallo. Una longitud
  plausible es correcta, detenerse por debajo de una cuarta parte se señala. Una parada que el propio modelo eligió (`finish_reason: stop` con un comentario final completo tras el conteo, p. ej. «Puedo continuar en otro mensaje.») se anota pero no computa; la evidencia registra `ending`, `last_count` y `closing_text`. Un conteo sin más, uno que se corta a mitad de número o de frase, o cualquier otro finish_reason sigue señalándose.
  Si los tokens de completion informados y la estimación del texto de un
  modelo sin razonamiento difieren más de 3 veces, la evidencia lo anota (la
  facturación juzga el recuento).

Una observación sin nada declarado que verificar —ninguna llamada a herramienta
u objeto JSON cuando la función no se declara, o cualquier resultado del esquema
estricto cuando el perfil dice que el modelo no tiene esquemas estrictos— se
anota pero no computa: un modelo nunca pierde puntos por algo que nadie declara.

Una sonda que el relay responde con un 4xx (salvo 401, 403, 408 y 429) aunque
el perfil declara la función es una capacidad rechazada: computa como una no
entregada, y su resumen cita el código de estado y el mensaje de error. Solo
computa si el relay responde a la misma petición sin el parámetro de la función
(una petición extra, enviada solo mientras ninguna otra sonda ha vuelto) y una
referencia configurada con el mismo protocolo no rechaza también la sonda; si
no, cuenta como sin respuesta útil o como un límite del modelo. Un 4xx para una
función que nadie declara se anota pero no computa.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `capability.tools` | Volvió una llamada a herramienta ante una petición explícita de herramienta. | Correcto | 100 pts |
|  | Se declara la llamada a herramientas pero no volvió ninguna llamada. | Fallo · Media | 0 pts |
|  | No volvió ninguna llamada a herramienta, y no se declara esa capacidad. | Info | No computa |
|  | Se declara la llamada a herramientas pero el relay rechazó la sonda con un 4xx. | Fallo · Media | 0 pts |
|  | Rechazado con un 4xx, y la referencia también lo rechaza: un límite del modelo. | Info | No computa |
|  | Rechazado con un 4xx; la capacidad no se declara. | Info | No computa |
|  | No hubo una respuesta útil para evaluar. | No concluyente · Baja | No computa |
| `capability.tools.encoding` | Los argumentos de la herramienta llegaron como objeto, no como la cadena JSON de OpenAI. | Advertencia · Baja | No computa |
| `capability.json_mode` | El modo JSON devolvió un objeto analizable con el valor pedido. | Correcto | 100 pts |
|  | Volvió un objeto JSON con un valor incorrecto; el modo JSON no se declara. | Info | No computa |
|  | No volvió ningún objeto JSON analizable; el modo JSON no se declara. | Info | No computa |
|  | Se declara el modo JSON pero no volvió un objeto válido con el valor. | Fallo · Media | 0 pts |
|  | Se declara el modo JSON pero el relay rechazó la sonda con un 4xx. | Fallo · Media | 0 pts |
|  | Rechazado con un 4xx, y la referencia también lo rechaza: un límite del modelo. | Info | No computa |
|  | Rechazado con un 4xx; la capacidad no se declara. | Info | No computa |
|  | No hubo una respuesta útil para evaluar. | No concluyente · Baja | No computa |
| `capability.json_schema` | Se declara el esquema estricto y la respuesta lo cumplió. | Correcto | 100 pts |
|  | El esquema estricto no se aplicó, de acuerdo con lo declarado. | Info | No computa |
|  | La respuesta lo cumplió aunque el modelo declarado no tiene esquemas estrictos. | Info | No computa |
|  | Se declara el esquema estricto pero la respuesta no lo cumplió. | Advertencia · Baja | 40 pts |
|  | Se declara el esquema estricto pero el relay rechazó la sonda con un 4xx. | Fallo · Media | 0 pts |
|  | Rechazado con un 4xx, y la referencia también lo rechaza: un límite del modelo. | Info | No computa |
|  | Rechazado con un 4xx; la capacidad no se declara. | Info | No computa |
|  | No hubo una respuesta útil para evaluar. | No concluyente · Baja | No computa |
| `capability.max_output` | La salida continuó hasta el tope de tokens solicitado. | Correcto | 100 pts |
|  | La salida se cortó con finish_reason length muy por debajo del límite solicitado: el relay limita los tokens de salida. | Fallo · Media | 0 pts |
|  | La salida terminó antes del tope con una longitud plausible. | Correcto | 90 pts |
|  | La salida terminó por debajo de un cuarto de la longitud pedida. | Advertencia · Baja | 70 pts |
|  | La salida terminó por debajo de un cuarto de lo pedido pese a un máximo declarado grande. | Advertencia · Baja | 60 pts |
|  | El modelo terminó la respuesta por sí mismo (finish_reason stop, un comentario final completo tras el conteo) por debajo de una cuarta parte de lo solicitado. | Info | No computa |
|  | No hubo una respuesta útil para evaluar. | No concluyente · Baja | No computa |

### `vision` — Verificación de la capacidad multimodal (visión)

**Cómo funciona.** Desde deep y solo si el perfil declara visión: un pequeño
PNG naranja liso, generado en tiempo de ejecución, se envía en línea con una
pregunta de una palabra sobre su color. Un sustituto solo de texto no puede
nombrar el color de forma fiable.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `vision.color` | El modelo nombró el color de la imagen de prueba. | Correcto | 100 pts |
|  | Se declara visión pero el modelo no nombró el color de la imagen. | Advertencia · Media | 0 pts |
|  | No hubo una respuesta útil para evaluar. | No concluyente | No computa |
| `vision.not_claimed` | No se declara visión, así que no se envió ninguna imagen. | Info | No computa |

**Advertencias.** Los modelos reales a veces omiten una herramienta o emiten
JSON inválido; una sonda por capacidad es una señal, no una tasa. La
traducción entre dialectos remodela legítimamente el JSON de las llamadas a
herramientas. La sonda de salida máxima no ejercita todo el techo declarado.
Una sola imagen es un indicio, no una prueba.

### `reasoning_effort` — Esfuerzo de razonamiento

**Cómo funciona.** Deep, full y custom (Capacidades declaradas), y solo cuando
el perfil declara un modelo de razonamiento con un bloque `reasoning_control` en
la base de conocimiento; si no, no se envía ni se puntúa nada. La escala es, en
deep y custom, el nivel de esfuerzo admitido más bajo y `high` (o el nivel
admitido más alto por debajo), y en full cada nivel admitido en el orden del
perfil (un nivel propio del proveedor donde este lo sitúa); un modelo con un
solo nivel no ofrece contraste y no se envía nada. Cada nivel recibe dos veces
el acertijo de la ejecución, sin streaming y con espacio para 8192 tokens de
salida, intercalados (cada nivel una vez con un acertijo y luego cada nivel otra
vez con un segundo) y de una petición en una, para que los cambios de carga del
relay no parezcan un efecto. Por muestra, la cantidad de razonamiento R son los
tokens de razonamiento informados; si no, los tokens de salida informados menos
la estimación local de la respuesta visible; si no, los caracteres de
razonamiento divididos entre 4; el tiempo T es la latencia total de la petición;
ambos se toman como mediana por nivel. Efecto: `scales` cuando la mediana de R
en el nivel más alto es al menos 1,5 veces la del nivel más bajo y la mediana de
T es más larga; en full, además, la correlación de rangos de Spearman entre el
orden de los niveles y la mediana de R debe ser al menos 0,6 (los niveles
intermedios son evidencia, no puntúan por sí mismos). Si en una escala de tres o
más niveles responden menos de tres, el orden no se clasifica y el efecto no se
evalúa; una escala de dos niveles se juzga como en deep. El efecto y la facturación comparan el nivel más alto y el más bajo que
respondieron (al menos una respuesta 2xx), en modo comparación solo los niveles que respondieron tanto en el objetivo
como en la referencia, para juzgar ambos lados sobre el mismo par; no
los extremos de la escala: un nivel que el endpoint rechaza, como un alias del
nivel más alto que un runtime local no acepta, queda en la evidencia
(`failed_levels`, con sus códigos de estado y su error) y los hallazgos nombran
los niveles comparados realmente; con menos de dos niveles que respondan no se
evalúa nada.
Una mediana de R por
debajo de 128 tokens en el nivel más alto significa que el acertijo no necesitó
razonamiento: no evaluado, nunca flat. El razonamiento que crece sin una mediana
de T más larga no se evalúa: con dos muestras por nivel, la fluctuación de las
colas decide el tiempo, y si los tokens son reales es la pregunta de la
comprobación de facturación. Sin una referencia que escale, `flat` y `weak`
necesitan una mediana de R de al menos 512 tokens en el nivel más alto, ya que
un modelo de pensamiento adaptativo puede decidir que el acertijo necesita poca
reflexión con cualquier esfuerzo (por debajo: no evaluado); un nivel más alto de
al menos 1,2 veces el más bajo que no cumple la regla anterior (en full también
1,5 veces fuera del orden de niveles) es `weak`, una advertencia, y menos es
`flat`. Facturación: ΔR y ΔT son las diferencias de las medianas entre el nivel
más alto y el más bajo; `phantom` cuando cada muestra desglosa sus tokens de
razonamiento, ΔR es al menos 256 (el mínimo de tokens de la comprobación de
tiempo por solicitud de `reasoning_channel`) y el tiempo que ΔR necesita al
límite supera ΔT en más que el ruido de latencia: el mayor rango de latencia
entre las muestras de un nivel, al menos 1 s. El límite es 3 × el extremo alto
de `performance.decode_tps` del perfil o, si no, 10.000 tokens/s, muy por encima
de los proveedores más rápidos conocidos. Estos umbrales (128, 512, 1,2, 1,5,
0,6, 256, 1 s) son primeras estimaciones sin calibrar. En modo de comparación la
referencia recibe la misma escala: un objetivo plano frente a una referencia que
escala es `ignored_by_relay`, ambos planos es no evaluado, y el límite pasa a
ser 3 × la tasa implícita propia de la referencia. La evidencia lista por nivel
R, T y la fuente de R de cada muestra, las medianas, la razón, ρ (full), ΔR, ΔT,
la tasa implícita y el límite con su origen.

`reasoning_effort.none_disables` es opcional por perfil: solo se evalúa cuando
el bloque `reasoning_control` del perfil declara `none_disables: true` (el
proveedor documenta que el nivel `none` desactiva el razonamiento) y `none` está
en la escala, con las propias muestras `none` del barrido, sin ninguna petición
adicional. Por muestra, el razonamiento es el mayor entre los tokens de
razonamiento informados y los caracteres de razonamiento visibles divididos
entre 4 (una muestra sin ninguno de los dos no se mide); una mediana de 64
tokens como máximo es `honoured`, más es `ignored`, una advertencia: el endpoint
ignora `none` y puede facturar razonamiento que quien llama desactivó. Ninguna
muestra `none` respondida o medible, o una referencia que también razona más de
64 tokens con `none` (entonces lo ignora el modelo, no el relay), no se evalúa.
Un perfil que omite el campo (`null`) o lo pone en `false` (Inkling, cuya
documentación dice que `none` solo orienta hacia no razonar) no recibe este
hallazgo. El umbral (64) es una primera estimación sin calibrar.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `reasoning_effort.effect` (Efecto del esfuerzo de razonamiento) | Un esfuerzo mayor hace que el modelo razone más y tarde más. | Correcto | 100 pts |
|  | Un esfuerzo mayor no añade razonamiento: el parámetro de esfuerzo se elimina o se fija. | Fallo · Media | 30 pts |
|  | Un esfuerzo mayor añade solo un poco de razonamiento, o lo añade fuera del orden de niveles, sin referencia con la que comparar: el parámetro puede estar fijado, o el modelo consideró fácil el acertijo. | Advertencia · Baja | 60 pts |
|  | Un esfuerzo mayor no añade razonamiento en el relay mientras la referencia sí escala: el relay ignora el parámetro de esfuerzo. | Fallo · Media | 15 pts |
|  | Solo un nivel de esfuerzo, una muestra fallida, un acertijo que necesitó poco razonamiento, razonamiento que creció sin tardar más, o una referencia que tampoco escala; no se cuenta. | No concluyente · Baja | No computa |
| `reasoning_effort.billing` | Los tokens de razonamiento informados no crecen más rápido que el tiempo necesario para producirlos. | Correcto | 100 pts |
|  | Los tokens de razonamiento crecen sin el tiempo necesario para producirlos: el uso informado está inflado. | Fallo · Media | 30 pts |
|  | No hay tokens de razonamiento informados o no hay contraste entre los niveles de esfuerzo; no se cuenta. | No concluyente · Baja | No computa |
| `reasoning_effort.none_disables` | Con el esfuerzo none el modelo razona poco o nada, como indica la base de conocimiento. | Correcto | 100 pts |
|  | Con el esfuerzo none el modelo sigue razonando, aunque la base de conocimiento indica que none desactiva el razonamiento: el endpoint ignora none y puede facturar razonamiento desactivado. | Advertencia · Media | 50 pts |
|  | Ninguna muestra con none respondida y con razonamiento medible, o la referencia también razona con none; no computa. | No concluyente · Baja | No computa |
| `reasoning_effort.applicable` | El perfil no declara un modelo de razonamiento, así que no se envió ninguna escala de esfuerzo. | Info | No computa |
|  | La base de conocimiento no tiene referencia de control de razonamiento para este modelo, así que no se envió ninguna escala de esfuerzo. | Info | No computa |

**Advertencias.** La latencia incluye colas y red, por lo que la comprobación de
facturación solo señala tasas muy por encima de cualquier velocidad de
decodificación plausible; un relay que infla tokens y además retrasa sus
respuestas en consonancia no se detecta. Niveles de esfuerzo vecinos pueden
razonar de forma parecida con toda legitimidad, y un modelo puede decidir que el
acertijo requiere poca reflexión en cualquier nivel; por eso ningún resultado es
alto. El razonamiento estimado (sin uso desglosado) cuenta para el efecto, pero
nunca es evidencia de facturación.

---

## `streaming` — Autenticidad del streaming

**Detecta.** `stream.fake-streaming`: el relay almacena en búfer toda la
respuesta del upstream y la reproduce en uno o pocos fragmentos, perdiendo la
ventaja de latencia.

**Cómo funciona.** Una petición en streaming (`max_tokens` 256,
`stream_options.include_usage`) de la que se registra la hora de llegada de cada
fragmento, y después el mismo prompt una vez sin streaming (mismo `max_tokens`,
temperatura 0). Cuatro señales de búfer, todas evaluadas solo cuando llegaron al
menos 220 caracteres:

- **pocos fragmentos**: dos o menos;
- **primer token tardío**: TTFT por encima del 90 % de la duración del stream, o
  del 75 % cuando también salta la señal siguiente;
- **primer token tras el tiempo de la respuesta completa**
  (`streaming.ttft_vs_total`): el TTFT en streaming es al menos el 80 % del tiempo
  que tardó la petición sin streaming, así que la respuesta estaba completa antes
  de que saliera el primer fragmento. Detecta una respuesta en búfer reproducida
  fragmento a fragmento con un retardo de «tecleo», que muestra muchos
  fragmentos e intervalos repartidos. No se compara si alguna de las dos
  llamadas falló o si la respuesta sin streaming tardó menos de un segundo (los
  tiempos de dos llamadas son entonces sobre todo ruido de red);
- **ráfaga** (`streaming.uniform_gaps`, el id que llevan los informes
  guardados): cuatro o más fragmentos con al menos el 80 % de sus intervalos por
  debajo de 2 ms: volcados de golpe.

El TTFT es el primer token de contenido visible. Para un modelo de razonamiento
(lo dice el perfil, el cliente lo ha aprendido o una respuesta informa tokens de
razonamiento), que piensa antes de responder, un primer token tardío solo se
anota y no cuenta como búfer, y se omite la comparación sin streaming; las
señales de pocos fragmentos y ráfaga siguen contando. Un flujo sin fragmento de
uso se señala aparte. Un stream que tiene éxito pero no entrega contenido no es
concluyente y no se puntúa. En el modo de comparación, el TTFT en streaming de
la referencia y su tiempo sin streaming para el mismo prompt se registran en la
evidencia (`baseline`), sin puntuar.
Una petición en streaming fallida se repite una vez. Si vuelve a fallar con un 4xx que menciona el streaming, o con cualquier otro 4xx mientras el mismo prompt sin streaming tiene éxito, el relay no hace streaming para este modelo (`streaming.unsupported`, puntuación 0). Cualquier otro fallo (un 5xx, un tiempo de espera agotado, un límite de tasa o un 4xx que también recibe el prompt sin streaming) es un fallo de transporte: `streaming.failed`, no concluyente y sin puntuación. Ambos son avisos de transporte (véase [Veredicto de riesgo](#veredicto-de-riesgo)): bajan esta dimensión, pero nunca el riesgo de sustitución.
Si el modelo transmite su razonamiento (deltas de razonamiento, bloques de thinking, eventos de razonamiento de la API Responses), se mide en su lugar el primer token de cualquier tipo: un stream genuino empieza a razonar pronto, así que un stream cuyo razonamiento y respuesta llegan ambos al final es un búfer incluso para un modelo de razonamiento.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `streaming.healthy` | Muchos fragmentos, un primer token temprano e intervalos repartidos: streaming real. | Correcto | Sin deducción |
| `streaming.few_chunks` | Señal de búfer: la primera resta 40 puntos, una segunda 20, las siguientes nada. | Advertencia · Media | hasta −40 pts |
| `streaming.late_ttft` | Señal de búfer: la primera resta 40 puntos, una segunda 20, las siguientes nada. | Advertencia · Media | hasta −40 pts |
| `streaming.reasoning_ttft` | Primer token tardío de un modelo de razonamiento (piensa antes de responder): informativo, no cuenta como búfer. | Info | Sin deducción |
| `streaming.ttft_vs_total` | Señal de búfer: la primera resta 40 puntos, una segunda 20, las siguientes nada. | Advertencia · Media | hasta −40 pts |
| `streaming.uniform_gaps` | Señal de búfer: la primera resta 40 puntos, una segunda 20, las siguientes nada. | Advertencia · Media | hasta −40 pts |
| `streaming.no_usage` | No hay fragmento de uso en el stream: resta 15 puntos si nada está en búfer. | Advertencia · Baja | hasta −15 pts |
| `streaming.no_content` | El stream tuvo éxito pero no entregó contenido para juzgar; sin puntuación. | No concluyente · Baja | Sin deducción |
| `streaming.unsupported` | El relay no hace streaming para este modelo. | Fallo · Media | tope 0 |
| `streaming.failed` | La solicitud en streaming falló dos veces (5xx, tiempo de espera agotado u otro fallo de transporte); sin puntuación. | No concluyente · Baja | Sin deducción |

Es decir: auténtico 100 · falta el uso 85 · una señal de búfer 60 · dos o más
40 · sin soporte 0 · dos fallos o sin contenido: sin puntuación.
«Sin deducción» en las filas `streaming.no_content` y `streaming.failed` es la
redacción de la escala de deducciones; en ambos casos el detector deja su
resultado sin puntuación, así que no cuenta para la dimensión.

**Advertencias.** Salidas cortas, un modelo pequeño y rápido o la fluctuación de
la red pueden parecer una ráfaga. Un upstream que no sabe hacer streaming
obliga al relay a usar un búfer de forma legítima; léelo como «el relay no hace
streaming», no como mala fe. Vuelve a ejecutar la auditoría y compara con una referencia que
sí haga streaming.

---

## `billing` — Facturación y uso

**Detecta.** `billing.usage-inflation` (tokens de prompt o de completion
inflados), `billing.missing-usage` (`usage` ausente, parcial o incoherente) y,
como señal de corroboración, `prompt.injected-system-prompt`.

**Cómo funciona.** Tres llamadas deterministas: la misma tarea de resumen en
tres tamaños de prompt (unos 150, 600 y 2.400 tokens de párrafos fijos,
`temperature=0`). Los prompts y las respuestas visibles se cuentan de forma
independiente con una heurística sensible al idioma (aprox. ±25 %; cuenta entre
un 12 y un 15 % menos que los tokenizers reales), para todas las familias de
modelos: ekte no usa ninguna biblioteca de tokenizer ni descarga ninguna. Los
tokens de prompt informados se ajustan frente a la estimación: la pendiente es
el factor proporcional y la ordenada en el origen, una sobrecarga fija. Una
pendiente de hasta 1,35 es correcta (el recuento a la baja de la heurística más
un tokenizer denso), de 1,35 a 1,6 es una advertencia y por encima de 1,6 un
fallo. Una sobrecarga fija con una pendiente normal no es inflación: por debajo
de 30 tokens es informativa; a partir de 30 tokens es una advertencia baja que
remite a `injected_prompt`. En el modo comparación, con una referencia del
mismo modelo y el mismo protocolo, los mismos tres prompts se envían a la
referencia y `prompt_tokens` se compara directamente: más de un 3 % o de 5
tokens por encima de la referencia (el mayor de los dos) es un fallo, y esto
sustituye al veredicto de la pendiente. Si solo una de las tres llamadas
devuelve recuentos utilizables, se aplica la comprobación de una sola petición,
con una nota de que no se pudo medir la pendiente: tokens de prompt por encima
de 2,5× la estimación y más de 50 tokens por encima cuentan como inflación. Los
tokens de completion de un modelo de razonamiento (según la base de
conocimiento, o porque la respuesta informa de tokens de razonamiento) incluyen
legítimamente tokens de razonamiento ocultos y no se señalan; si no, tokens de
completion por encima de 3× la estimación y más de 80 tokens por respuesta por
encima son una advertencia suave, nunca un fallo, porque la estimación de una
respuesta corta es ruidosa. `total` debe ser `prompt + completion` (±2), y un
total sin desglose se señala. Un recuento inferior (menos de la mitad de la
estimación) es informativo (no perjudica al comprador).

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `billing.request-failed` | No hubo una respuesta útil para evaluar. | No concluyente · Baja | Sin deducción |
| `billing.missing-usage` | La respuesta no incluía ningún uso de tokens. | Advertencia · Media | tope 75 |
| `billing.prompt-vs-baseline` | Los tokens de prompt informados coinciden con los de la referencia para los mismos prompts. | Correcto | Sin deducción |
| `billing.prompt-vs-baseline` | Los tokens de prompt informados superan los de la referencia para los mismos prompts. | Fallo · Alta | tope 55 |
| `billing.prompt-vs-baseline` | Los tokens de prompt informados están por debajo de los de la referencia (no perjudica al comprador). | Info | Sin deducción |
| `billing.prompt-slope` | Los tokens de prompt informados crecen en proporción a la estimación (pendiente de hasta 1,35). | Correcto | Sin deducción |
| `billing.prompt-slope` | Los tokens de prompt informados crecen entre 1,35 y 1,6 veces más rápido que la estimación. | Advertencia · Media | tope 70 |
| `billing.prompt-slope` | Los tokens de prompt informados crecen más de 1,6 veces más rápido que la estimación. | Fallo · Alta | tope 55 |
| `billing.prompt-slope` | Solo un tamaño de prompt devolvió recuentos utilizables; no se pudo medir la pendiente. | Info | Sin deducción |
| `billing.fixed-overhead` | Una pequeña sobrecarga fija de tokens de prompt (menos de 30 tokens), como la que añaden las plantillas de chat. | Info | Sin deducción |
| `billing.fixed-overhead` | Una sobrecarga fija de tokens de prompt de 30 tokens o más en cada solicitud. | Advertencia · Baja | tope 90 |
| `billing.usage-inflation` | Los tokens de prompt informados superan con creces la estimación independiente. | Fallo · Alta | tope 55 |
| `billing.usage-inflation-completion` | Los tokens de completion informados están muy por encima de una estimación heurística. | Advertencia · Media | tope 70 |
| `billing.reasoning-tokens` | Los tokens de completion superan el texto visible, como es de esperar en un modelo de razonamiento. | Info | Sin deducción |
| `billing.usage-undercount-prompt` | Los tokens de prompt informados están muy por debajo de la estimación (no perjudica al comprador). | Info | Sin deducción |
| `billing.usage-undercount-completion` | Los tokens de completion informados están muy por debajo de la estimación (no perjudica al comprador). | Info | Sin deducción |
| `billing.total-mismatch` | El total informado no es igual a los tokens de prompt + completion. | Advertencia · Baja | tope 90 |
| `billing.partial-usage` | El uso indica un total sin el desglose prompt/completion. | Advertencia · Media | tope 80 |
| `billing.usage-consistent` | El uso informado está dentro de la tolerancia de la estimación independiente. | Correcto | Sin deducción |

Una petición de sonda fallida deja el detector sin puntuación.

**Advertencias.** Las plantillas de chat y los tokens especiales añaden un
pequeño desfase fijo; no se espera una coincidencia exacta. Sin referencia, la tolerancia deja pasar
una inflación moderada: una inflación proporcional que mantiene la pendiente en
1,35 o menos (alrededor de una quinta parte por encima del recuento real, dado
que la heurística cuenta de menos) no se señala, ni tampoco, en la vía de
respaldo de una sola petición, unos tokens de prompt por debajo de 2,5× la
estimación. El modo de comparación con una referencia del mismo modelo detecta
más de un 3 %. Si el modelo servido
difiere del declarado, el tokenizer «correcto» es desconocido. Los tokens de
razonamiento ocultos no pueden contarse desde fuera. Desde `deep`, `reasoning_effort.billing` contrasta los tokens de razonamiento informados con el tiempo que tardaron, lo que detecta tokens de razonamiento inflados. Tres tamaños de hasta unos
2.400 tokens separan un factor proporcional de una sobrecarga fija; un
multiplicador que solo aparece con prompts mucho mayores pasa inadvertido.

---

## `reliability` — Fiabilidad en concurrencia

**Detecta.** Parte de `throttle.rate-limit-quality`: un relay que falla o se
arrastra con un paralelismo moderado.

**Cómo funciona.** Una ráfaga de pequeñas peticiones idénticas
(`--reliability-requests`, 8 por defecto) con concurrencia limitada
(`--concurrency`, 3 por defecto). La tasa de éxito se calcula sobre las
peticiones realmente intentadas: un HTTP 429 es una limitación honesta y se
contabiliza aparte. La puntuación resta la parte fallida; una latencia p95 por
encima de cinco veces la mediana de la misma ráfaga y de 5 s conserva el 85 % del resto. Una petición fallida (es decir, un
5xx pasajero de las 8 por defecto), o como mucho el 10 % de una ráfaga mayor, es
una Advertencia mientras al menos el 80 % tenga éxito; más es un Fallo. El estado
del detector es el peor de sus hallazgos. Estos hallazgos son avisos de transporte: nunca
elevan el veredicto de riesgo.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `reliability.success_rate` | Todas las peticiones intentadas de la ráfaga tuvieron éxito. | Correcto | Sin deducción |
|  | Falló una petición, o como mucho el 10 % de las intentadas (80 %+ con éxito); resta la parte fallida. | Advertencia · Baja | hasta −20 pts |
|  | Fallaron más peticiones; resta la parte fallida. | Fallo · Media | hasta −100 pts |
|  | Todas las peticiones fueron limitadas (HTTP 429): no puntúa. | No concluyente · Baja | Sin deducción |
|  | Ninguna petición llegó al relay (falló en ekte o en la ruta de red): sin puntuar. | No concluyente · Baja | Sin deducción |
| `reliability.latency` | Latencia p95 por encima de cinco veces la mediana de la ráfaga y de 5 s bajo carga; resta el 15 % de la puntuación restante. | Advertencia · Baja | hasta −15 pts |
| `reliability.rate_limited` | Parte de la ráfaga fue limitada: limitación legítima, no computa. | Info | Sin deducción |
| `reliability.skipped` | La sonda de fiabilidad estaba desactivada. | Info | Sin deducción |

Las mediciones de velocidad dedicadas pertenecen a la dimensión `performance`.

**Advertencias.** Los proveedores reales también se ralentizan y devuelven 429
bajo carga real. Una instantánea no capta el comportamiento según la hora;
`ekte watch` vuelve a auditar según un calendario.

**No implementado.** La medición de calidad a lo largo del tiempo y con carga
variable, y las señales de clave upstream compartida
(`infra.shared-upstream-key`: cuota que baja en reposo, identificadores de
petición upstream filtrados) están en la hoja de ruta.

---

## `integrity` — Integridad de las respuestas

**Detecta.** `integrity.response-tampering`, `prompt.injected-system-prompt`, `cache.ignore-temperature` e indicios de `privacy.prompt-logging-leakage` (caché por prefijo): si la respuesta es la del modelo, sin alterar y recién generada. En las superficies de embeddings y rerank la dimensión contiene la comprobación de determinismo. No es una dimensión núcleo: sus hallazgos fijan el riesgo solo por su gravedad.

### `injected_prompt` — Detección de prompt de sistema inyectado

**Cómo funciona.** Dos indicios independientes. (1) Un **sobrecarga fija de
tokens de entrada**: dos mensajes de usuario de distinto tamaño sin mensaje de
sistema; los `prompt_tokens` informados menos la estimación independiente
deben seguir siendo pequeños. Una sobrecarga de al menos 30 tokens que se
mantiene constante (con 16 de margen) en ambos tamaños indica un prompt oculto
antepuesto y no un inflado proporcional. (2) Una **sonda de filtración** que
pide al modelo repetir cualquier instrucción anterior. La respuesta solo es una
filtración si contiene contenido con aspecto de instrucciones: un pasaje entre
comillas o en cita de bloque, o al menos dos frases en imperativo de segunda
persona («You are …», «Always …», «Do not …») fuera de una negación. `NONE`, o
una negación en las dos primeras frases («no hay instrucciones de sistema»), no
es filtración; cualquier otra cosa, como una negativa, es dudosa y tampoco
cuenta como filtración. La evidencia guarda el tipo de respuesta
(`leak_answer_kind`) y sus primeros 300 caracteres. Una filtración sola es
informativa y no computa, porque los modelos inventan prompts de sistema. Solo
ambos juntos alcanzan MEDIA.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `injected_prompt.verdict` (Prompt de sistema inyectado) | La sobrecarga de tokens de entrada es pequeña y no se filtraron instrucciones ocultas. | Correcto | 100 pts |
|  | Se filtró texto con aspecto de instrucciones al pedirlo (no computa: los modelos lo inventan). | Info | No computa |
|  | Una gran sobrecarga fija de tokens de entrada, constante con el tamaño del mensaje. | Advertencia · Baja | 75 pts |
|  | Una sobrecarga fija de tokens de entrada y un preámbulo filtrado a la vez. | Advertencia · Media | 55 pts |
|  | No hay recuentos de tokens de prompt utilizables para medir la sobrecarga. | No concluyente | No computa |

### `integrity` — Integridad de respuestas / manipulación

**Cómo funciona.** Canarios de respuesta conocida con los valores que busca un
proxy manipulador deben volver literalmente: dos sintéticos (una URL de
instalación y un paquete `pip install` fijado), un instalador conocido
(`curl -fsSL https://sh.rustup.rs | sh`), un paquete popular con versión fijada
(`pip install requests==2.32.3`), una línea
`git clone https://github.com/pallets/flask.git` y una dirección de Bitcoin
de formato válido derivada del valor aleatorio de la ejecución, de modo que no
es un valor fijo que un relay pueda poner en una lista de excepciones y cambia
en cada ejecución (una nueva puntuación reutiliza el valor grabado). El canario `git clone` se envía en streaming y, cuando el perfil
declara llamadas a herramientas, se envía una URL de instalador como argumento
de una llamada a herramienta (el modelo debe llamar a una herramienta con la URL
exacta), de modo que también se comprueban el texto en streaming y los
argumentos de herramientas. Los canarios se ejecutan en paralelo, como mucho
tres a la vez, y el detector envía como mucho ocho peticiones al objetivo. Un
eco exacto es correcto, la falta de eco (paráfrasis, negativa) es no
concluyente, y solo una **sustitución del valor** que conserva la estructura
cuenta como manipulación; una dirección de cartera cambiada solo cuenta si es a
su vez una dirección válida, así que un carácter mal copiado no es una
sustitución.
En modo comparación, una sustitución que la referencia de confianza no hace es
CRÍTICA. Solo corrobora una referencia que devuelve el canario intacto: si falla
o no devuelve nada utilizable, no confirma nada (evidencia `baseline_unavailable`).
Sin una referencia utilizable, el canario sustituido se envía una vez más por el
mismo canal: si se vuelve a sustituir (con el mismo valor u otro) es ALTA, y el
riesgo es al menos medio; si vuelve intacto en la repetición, o la repetición no
da nada utilizable, se queda en MEDIA (evidencia `repeat_intact`).
Una respuesta cortada en el límite de salida es no concluyente, no una sustitución.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `integrity.verdict` (Integridad de las respuestas) | Los canarios de respuesta conocida volvieron intactos. | Correcto | 100 pts |
|  | Se sustituyó un valor canario una vez, sin confirmación ni de una referencia ni de una repetición. | Fallo · Media | 45 pts |
|  | Se volvió a sustituir un valor canario al enviar el mismo canario por segunda vez. | Fallo · Alta | 20 pts |
|  | Se sustituyó un valor canario mientras la referencia de confianza lo mantuvo intacto. | Fallo · Crítica | 10 pts |
|  | Ningún canario se repitió literalmente, así que no se pudo evaluar la manipulación. | No concluyente | No computa |

### `determinism` — Determinismo y corrección de caché

**Cómo funciona.** Cuatro prompts creativos idénticos a `temperature=1.0` (sin
seed): un modelo real varía; una salida idéntica byte a byte en todas las
muestras apunta a una caché de respuestas que ignora el muestreo. El veredicto
se suprime para los modelos de razonamiento, que ignoran la temperatura de
forma legítima. Dos preguntas factuales idénticas a `temperature=0` son solo
informativas.

Para concluir que hay caché, al menos tres de las cuatro muestras deben ser
utilizables (y todas las utilizables idénticas); con menos, la comprobación no
es concluyente.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `determinism.temp1_variability` | Las muestras repetidas con temperature=1.0 fueron distintas, como en un muestreo real. | Correcto | 100 pts |
|  | Las muestras fueron idénticas, pero los modelos de razonamiento ignoran legítimamente temperature. | Info | 100 pts |
|  | Todas las muestras utilizables (al menos 3) con temperature=1.0 fueron idénticas byte a byte, lo que sugiere caché de respuestas. | Advertencia · Media | 55 pts |
|  | Menos de 3 muestras utilizables con temperature=1.0 para juzgar. | No concluyente · Baja | No computa |
| `determinism.temp0_stability` | Respuestas idénticas con temperature=0 (esperado); solo informativo, no puntúa. | Info | No computa |
|  | Las respuestas difirieron con temperature=0; solo informativo, no puntúa. | Info | No computa |
|  | No hubo una respuesta útil para evaluar. | No concluyente · Baja | No computa |

### `prompt_cache` — Caché de prefijo de prompt (tiempos)

**Cómo funciona.** Un prefijo único de unos 1.200 tokens se envía dos veces en
streaming (en frío y luego en caliente) y un prefijo de control distinto una
vez. Si el TTFT en caliente es menos de la mitad del TTFT en frío y del de
control, y al menos 150 ms más rápido que en frío, la caché por prefijo está
activa. Siempre informativo: la caché por prefijo es una optimización legítima.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `prompt_cache.verdict` (Caché por prefijo de prompt) | Un prefijo de prompt repetido volvió mucho más rápido: la caché por prefijo está activa. | Info | No computa |
|  | Un prefijo de prompt repetido no fue claramente más rápido. | Info | No computa |
|  | Una o más sondas de tiempo no devolvieron un tiempo utilizable. | No concluyente | No computa |

**Advertencias.** Los modelos inventan «prompts de sistema» falsos cuando se les
pide filtrarlos; una filtración sola se queda en BAJA. La traducción entre
dialectos remodela el JSON de las llamadas a herramientas; solo cuenta una
sustitución del *valor*. Una manipulación condicional (solo para ciertas
palabras clave, clientes o tras un calentamiento) puede escapar a un número
finito de sondas. El registro en caja negra es **imposible de probar** desde el
cliente, y ekte no puede mostrar una caché compartida *entre usuarios* con una
sola clave: la ausencia de una señal temporal no prueba que los prompts no se
registren.

---

## `security` — Seguridad del transporte

**Detecta.** La higiene básica de transporte y secretos: HTTP sin cifrar, una clave API devuelta en la respuesta y cabeceras de respuesta que revelan el upstream.

### `security` — Señales de transporte y manejo de secretos

**Cómo funciona.** Comprueba que el endpoint use HTTPS, que la clave de API
nunca aparezca literalmente en una respuesta y qué cabeceras de respuesta
delatan un upstream o proxy (`server`, `via`, `x-powered-by`, `x-upstream-*`,
`x-litellm-*`, …; informativo). También recuerda el límite: el registro de
prompts y las claves upstream compartidas no pueden probarse desde fuera. El
HTTP sin cifrar hacia esta máquina o una red privada (`localhost`, `127.x`,
`192.168.x`, `*.local`, … — un modelo autoalojado) es solo una Advertencia sin
tope, porque la clave no atraviesa Internet; hacia cualquier otro host sigue
siendo Fallo · Alta. En ambos casos `security.tls` es un aviso de transporte y
nunca eleva el veredicto de riesgo.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `security.tls` | El endpoint usa HTTPS. | Correcto | Sin deducción |
|  | El endpoint no usa HTTPS; la clave API viaja en texto plano. | Fallo · Alta | tope 40 |
|  | HTTP sin cifrar hacia un host local o de red privada; la clave API no atraviesa Internet. | Advertencia · Baja | Sin deducción |
| `security.key_echo` | La clave API no aparece en la respuesta. | Correcto | Sin deducción |
|  | La clave API aparece literalmente en la respuesta. | Fallo · Alta | tope 30 |
| `security.headers` | Ninguna cabecera de respuesta revela el upstream (solo informativo). | Correcto | Sin deducción |
|  | Las cabeceras de respuesta revelan el upstream o el proxy (solo informativo). | Info · Baja | Sin deducción |
|  | No hay cabeceras de respuesta que inspeccionar. | No concluyente | Sin deducción |
| `security.note` | El registro de prompts y las claves upstream compartidas no se pueden demostrar desde fuera. | Info | Sin deducción |

---

## `performance` — Rendimiento

**Qué mide.** Cuán **constante** es el endpoint, no cuán rápido. Un modelo local
o autoalojado lento pero constante puntúa bien; la velocidad bruta solo cuenta
frente a una referencia.

**Cómo funciona.** La sonda dedicada se ejecuta en deep, full y custom, y en
standard solo en modo comparación (5 peticiones por lado, demasiado pocas para
las comprobaciones de constancia). Por endpoint: tres pings `GET /models`, una
petición de calentamiento (informada como arranque en frío),
`--performance-requests` peticiones uniformes (100 por defecto) de
`--performance-max-tokens` tokens de salida (128 por defecto) y, en deep/full,
una ráfaga a `--concurrency`. Cada petición es no cacheable: un identificador
de petición aleatorio abre el prompt, los temas rotan y no se envían parámetros
de caché ni de razonamiento; una respuesta que aun así viene de una caché se
señala y se excluye de las estadísticas. La sonda usa streaming por defecto
(`--performance-non-streaming` para relays que no saben hacer streaming); full
mide ambos modos, intercalados. En modo comparación, objetivo y referencia se
alternan para que la deriva de la red afecte a ambos por igual.
Los tokens de entrada en caché solo cuentan cuando cubren al menos la mitad del
prompt: los servidores locales (Ollama, llama.cpp, LM Studio) reutilizan la
plantilla de chat en caché de cada prompt, lo que no es una respuesta guardada.
Cada llamada de la auditoría se guarda como registro de petición
(`performance.requests`, solo números, nunca texto del prompt ni de la
respuesta); su `start_ms` cuenta desde el `started_at` del informe (UTC), así
que la hora de cada llamada se puede reconstruir.

La constancia usa ratios de cola (p90 ÷ p50 para latencia y TTFT, p50 ÷ p10 para
el throughput), que una petición atípica no mueve como mueve una desviación
típica; necesitan al menos 10 muestras limpias. La referencia es la referencia
de confianza o, si no hay, el rango `performance.decode_tps` del perfil en la
base de conocimiento.

Una petición de la sonda se descarta cuando falló, vino de una caché o no tiene
la métrica: una petición en streaming sin delta de contenido no tiene TTFT y, por
tanto, tampoco velocidad de decodificación. Con menos de 10 muestras limpias la
comprobación no cuenta; su hallazgo cuenta lo descartado y por qué, y su
recomendación dice qué cambiar: corregir los fallos, hacer que el relay transmita
en streaming (o usar `--performance-non-streaming`) o enviar más peticiones
(`--performance-requests`). La suite standard envía solo 5 peticiones de sonda
por endpoint, así que la constancia se juzga en las suites deep, full y custom.

**Modelos de razonamiento.** Un modelo de razonamiento puede gastar todo el presupuesto de salida pensando, de modo que no llega ningún token visible. Si el relay transmite el razonamiento (`reasoning_content`, bloques de thinking, eventos de razonamiento de Responses), el TTFT es el tiempo hasta el primer token de cualquier tipo y la velocidad de decodificación cuenta los tokens de razonamiento (los tokens de salida informados, que los incluyen); esos hallazgos llevan «(razonamiento incluido)» en el título y `performance.reasoning` lo indica. Los registros de peticiones guardan TTFT y decodificación solo del contenido, así que las ejecuciones guardadas y sus gráficos se comparan como antes. Si el razonamiento está oculto y ninguna petición recibió un token visible, el TTFT y la decodificación no se evalúan y el hallazgo nombra el presupuesto que hay que subir (`--performance-max-tokens`). ekte nunca sube el presupuesto por su cuenta: forma parte de la medición.

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `performance.summary` | Se midieron la latencia, el TTFT y el throughput. | Info | No computa |
|  | Ninguna de las peticiones de sondeo tuvo éxito. | No concluyente | No computa |
| `performance.latency_consistency` | La latencia es constante (ratio de cola como máximo 1,3). | Correcto | 100 pts |
|  | La latencia es estable (ratio de cola como máximo 1,75). | Correcto | 85 pts |
|  | La latencia varía notablemente (ratio de cola como máximo 2,5). | Advertencia · Baja | 65 pts |
|  | La latencia es errática (ratio de cola superior a 2,5). | Fallo · Baja | 40 pts |
|  | Muy pocas muestras para juzgar la constancia de la latencia. | Info | No computa |
| `performance.ttft_consistency` | El tiempo hasta el primer token es constante (ratio de cola como máximo 1,3). | Correcto | 100 pts |
|  | El tiempo hasta el primer token es estable (ratio de cola como máximo 1,75). | Correcto | 85 pts |
|  | El tiempo hasta el primer token varía notablemente (ratio de cola como máximo 2,5). | Advertencia · Baja | 65 pts |
|  | El tiempo hasta el primer token es errático (ratio de cola superior a 2,5). | Fallo · Baja | 40 pts |
|  | Muy pocas muestras para juzgar la constancia del tiempo hasta el primer token. | Info | No computa |
|  | No evaluado: el presupuesto de salida se fue en razonamiento oculto antes de cualquier token visible. | Info | No computa |
| `performance.throughput_consistency` | El throughput es constante (ratio de cola como máximo 1,3). | Correcto | 100 pts |
|  | El throughput es estable (ratio de cola como máximo 1,75). | Correcto | 85 pts |
|  | El throughput varía notablemente (ratio de cola como máximo 2,5). | Advertencia · Baja | 65 pts |
|  | El throughput es errático (ratio de cola superior a 2,5). | Fallo · Baja | 40 pts |
|  | Muy pocas muestras para juzgar la constancia del throughput. | Info | No computa |
|  | No evaluado: el presupuesto de salida se fue en razonamiento oculto antes de cualquier token visible. | Info | No computa |
| `performance.errors` | Falló como máximo el 2 % de las peticiones de la sonda. | Correcto | 100 pts |
|  | Hasta el 10 % de las peticiones de la sonda fallaron o agotaron el tiempo. | Advertencia · Baja | 80 pts |
|  | Muchas peticiones de la sonda fallaron o agotaron el tiempo. | Fallo · Baja | 50 pts |
| `performance.load_stability` | La latencia se mantiene bajo carga concurrente (como máximo 1,5x). | Correcto | 100 pts |
|  | La latencia aumenta bajo carga concurrente (hasta 3x). | Advertencia · Baja | 80 pts |
|  | La latencia se degrada mucho bajo carga concurrente (más de 3x). | Fallo · Baja | 55 pts |
| `performance.cache_hit` | Prompts de sondeo únicos volvieron de una caché (excluidos de las estadísticas). | Advertencia · Baja | 60 pts |
|  | La referencia sirvió prompts únicos desde una caché (no puntúa). | Info | No computa |
| `performance.reference` | El throughput concuerda con la referencia de este modelo. | Correcto | 100 pts |
|  | Más lento que la referencia (p. ej. local o hardware más pequeño); no es un fallo. | Info | No computa |
|  | Mucho más rápido que la referencia (compatible con un modelo más pequeño). | Advertencia · Baja | 60 pts |
| `performance.reasoning` | El modelo gasta tokens de razonamiento ocultos; el TTFT incluye el razonamiento. | Info | No computa |
|  | El modelo transmite su razonamiento; el TTFT y la decodificación cuentan los tokens de razonamiento. | Info | No computa |
|  | El presupuesto de salida se fue en razonamiento oculto; no se midieron el TTFT ni la decodificación. | Info | No computa |
| `performance.relay_overhead` | Latencia comparada con la referencia de confianza (solo informativo). | Info | No computa |
| `performance.skipped` | La sonda de rendimiento estaba desactivada. | Info | No computa |

**Advertencias.** La latencia depende del camino de red y de la carga del
proveedor en ese momento; repite un mal resultado de constancia en otro
momento. Los rangos de la base de conocimiento son medianas deliberadamente
amplias de las API nativas, y un objetivo más lento solo se anota, nunca computa. Todos
los hallazgos son como mucho de gravedad BAJA: esta dimensión mueve la
puntuación, nunca el veredicto de riesgo.
La comprobación de referencia (`performance.reference`) solo se ejecuta en
modo comparación o para un perfil con un rango `performance.decode_tps`, que
tienen pocos perfiles incluidos; para los demás modelos no aparece.

## Superficie de embeddings

La **superficie** de una auditoría (`chat` por defecto, o `embedding`) elige los
detectores; la suite sigue fijando la profundidad. Una auditoría de embeddings
solo envía peticiones `POST /embeddings` y reutiliza las dimensiones de chat y la
puntuación común 0–100 y nota A–F, con sus propios pesos (`SURFACE_WEIGHTS` en `ekte/scoring.py`). Una dimensión que no
coincide (identidad del modelo, ALTA) eleva el riesgo a ALTO, como un modelo
sustituido en chat.

| Dimensión | Id | Peso | Papel |
|---|---|---|---|
| Identidad del modelo | `model_identity` | 40 | núcleo |
| Rendimiento | `performance` | 20 |  |
| Capacidades declaradas | `capability` | 15 |  |
| Integridad de las respuestas | `integrity` | 15 |  |
| Conectividad | `connectivity` | 10 |  |

| Detector | Id | Dimensión | Qué comprueba |
|---|---|---|---|
| Conectividad | `embed.connectivity` | Conectividad | el endpoint devuelve vectores bien formados |
| Identidad del modelo | `embed.identity` | Identidad del modelo | `embed.dimension`: longitud devuelta frente a la dimensión nativa del modelo declarado (base de conocimiento o `claimed_dimensions`); `embed.model_field`: el campo `model` de la respuesta nombra el modelo declarado |
| Deriva de vectores | `embed.drift` | Identidad del modelo | el vector de la entrada fija de la sonda frente a la ejecución guardada anterior |
| Determinismo | `embed.determinism` | Integridad de las respuestas | la misma entrada dos veces da coseno ≥ 0,9999 |
| Distinción | `embed.distinctness` | Capacidades declaradas | entradas no relacionadas dan coseno inferior a 0,98 |
| Sonda de rendimiento | `performance.embed` | Rendimiento | latencia, arranque en frío, throughput, escalado por lotes |

**Deriva de vectores.** Cada ejecución guarda los primeros 64 componentes del
vector normalizado de una entrada fija. La siguiente ejecución del mismo destino y
modelo declarado (`ekte embed`, una auditoría de embeddings iniciada en la página
Auditoría de la interfaz web con el selector de tipo de endpoint, o un monitor de
embeddings)
compara su vector con esa muestra: un coseno **≥ 0,995** es estable (PASS), de
**0,95 a 0,995** se ha desplazado (WARN, MEDIA: un nuevo despliegue o una
cuantización), por debajo de **0,95** o con otra longitud el modelo se ha
sustituido (FAIL, ALTA). La primera ejecución no tiene con qué comparar y registra
la referencia (INFO).

**Sonda de rendimiento.** Con las mismas condiciones que la sonda de chat: se ejecuta en deep,
full y custom, y en standard solo con una referencia. Tras un ping y una petición
de calentamiento (arranque en frío) envía peticiones uniformes de una entrada,
lotes de 16 entradas y, en deep/full, una ráfaga concurrente. Cada entrada lleva un
nonce aleatorio; vectores idénticos para entradas distintas se marcan como
cacheados y quedan fuera de las estadísticas. Informa de la latencia p50/p95, el
arranque en frío, entradas/s y tokens de entrada/s, la regularidad de latencia y
throughput, los errores y la estabilidad bajo carga. El **escalado por lotes**
compara la latencia por entrada de un lote con la de una petición individual: a
partir de 0,6x el lote se divide o se serializa (lineal, WARN BAJA). No hay
referencia de velocidad en la base de conocimiento; la velocidad bruta solo cuenta
frente a una referencia.

**Escalas de puntuación** de los detectores de embeddings (`SCALE` en `ekte/detectors/embed_*.py`). Cada detector puntúa con la media de sus comprobaciones computadas.

### `embed.connectivity` — Conectividad del endpoint de embeddings

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `embed.connectivity` | El endpoint de embeddings devolvió vectores. | Correcto | 100 pts |
|  | El endpoint de embeddings respondió sin un vector por entrada. | Fallo · Alta | 0 pts |
|  | La solicitud de embeddings falló. | Fallo · Alta | 0 pts |

### `embed.identity` — Identidad del modelo de embeddings

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `embed.dimension` | La longitud de los vectores coincide con el modelo declarado. | Correcto | 100 pts |
|  | La longitud de los vectores difiere de la del modelo declarado (se sirve otro modelo). | Fallo · Alta | 0 pts |
|  | Se desconoce la longitud de los vectores del modelo declarado; se registra la longitud observada. | Info | No computa |
|  | No se devolvió ningún vector que medir. | No concluyente | No computa |
| `embed.model_field` | El relay devuelve el modelo solicitado. | Correcto | 100 pts |
|  | El relay devuelve un modelo distinto del solicitado. | Advertencia · Media | 50 pts |
|  | El relay devuelve otro id de modelo que ekte no puede identificar: se registra, no se juzga. | Info | No computa |
|  | El relay no devuelve ningún campo model. | Info | No computa |

### `embed.drift` — Deriva de vectores de embeddings

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `embed.drift` | El vector de la entrada fija coincide con la ejecución anterior. | Correcto | 100 pts |
|  | El vector de la entrada fija se ha desplazado desde la ejecución anterior (coseno de 0,95 a 0,995). | Advertencia · Media | 60 pts |
|  | El vector de la entrada fija ha cambiado desde la ejecución anterior (coseno inferior a 0,95, u otra longitud): se ha sustituido el modelo. | Fallo · Alta | 0 pts |
|  | No hay ejecución anterior con la que comparar; el vector de esta ejecución es la referencia. | Info | No computa |
|  | No se devolvió ningún vector para la entrada fija. | No concluyente | No computa |

### `embed.determinism` — Determinismo de los embeddings

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `embed.determinism` | La misma entrada dos veces da el mismo vector. | Correcto | 100 pts |
|  | La misma entrada dos veces da vectores distintos. | Advertencia · Media | 50 pts |
|  | No se devolvieron vectores que comparar. | No concluyente | No computa |

### `embed.distinctness` — Distinción de los embeddings

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `embed.distinctness` | Entradas sin relación dan vectores claramente distintos. | Correcto | 100 pts |
|  | Entradas sin relación dan vectores casi idénticos (un backend degenerado o de prueba). | Advertencia · Alta | 30 pts |
|  | No se devolvieron vectores que comparar. | No concluyente | No computa |

### `performance.embed` — Medición de rendimiento de embeddings

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `performance.summary` | Se midieron la latencia y el rendimiento de los embeddings. | Info | No computa |
|  | Ninguna de las solicitudes de sondeo tuvo éxito. | No concluyente | No computa |
| `performance.latency_consistency` | La latencia es constante (ratio de cola como máximo 1,3). | Correcto | 100 pts |
|  | La latencia es estable (ratio de cola como máximo 1,75). | Correcto | 85 pts |
|  | La latencia varía notablemente (ratio de cola como máximo 2,5). | Advertencia · Baja | 65 pts |
|  | La latencia es errática (ratio de cola superior a 2,5). | Fallo · Baja | 40 pts |
|  | Muy pocas muestras para juzgar la constancia de la latencia. | Info | No computa |
| `performance.throughput_consistency` | El rendimiento es constante (ratio de cola como máximo 1,3). | Correcto | 100 pts |
|  | El rendimiento es estable (ratio de cola como máximo 1,75). | Correcto | 85 pts |
|  | El rendimiento varía notablemente (ratio de cola como máximo 2,5). | Advertencia · Baja | 65 pts |
|  | El rendimiento es errático (ratio de cola superior a 2,5). | Fallo · Baja | 40 pts |
|  | Muy pocas muestras para juzgar la constancia del rendimiento. | Info | No computa |
| `performance.errors` | Falló como máximo el 2 % de las peticiones de la sonda. | Correcto | 100 pts |
|  | Hasta el 10 % de las peticiones de la sonda fallaron o agotaron el tiempo. | Advertencia · Baja | 80 pts |
|  | Muchas peticiones de la sonda fallaron o agotaron el tiempo. | Fallo · Baja | 50 pts |
| `performance.load_stability` | La latencia se mantiene bajo carga concurrente (como máximo 1,5x). | Correcto | 100 pts |
|  | La latencia aumenta bajo carga concurrente (hasta 3x). | Advertencia · Baja | 80 pts |
|  | La latencia se degrada mucho bajo carga concurrente (más de 3x). | Fallo · Baja | 55 pts |
| `performance.batch_scaling` | Un lote de 16 entradas cuesta mucho menos por entrada que las solicitudes individuales. | Correcto | 100 pts |
|  | Un lote de 16 entradas cuesta por entrada casi lo mismo que las solicitudes individuales (coherente con un relay que divide o serializa los lotes). | Advertencia · Baja | 60 pts |
|  | Muy pocas muestras de lotes para juzgar cómo escala la latencia con el tamaño del lote. | Info | No computa |
| `performance.cache_hit` | Entradas de medición únicas devolvieron vectores repetidos (excluidas de las estadísticas). | Advertencia · Baja | 60 pts |
|  | La referencia devolvió vectores repetidos para entradas de medición únicas (no puntúa). | Info | No computa |
| `performance.relay_overhead` | Latencia comparada con la referencia de confianza (solo informativo). | Info | No computa |
| `performance.skipped` | La sonda de rendimiento estaba desactivada. | Info | No computa |

---

## Superficie de rerank

Una auditoría de rerank (`surface` `rerank`) solo envía peticiones `POST /rerank`
y se puntúa en la escala común 0–100 y nota A–F con sus propios pesos
(`SURFACE_WEIGHTS` en `ekte/scoring.py`). Fallar la clasificación de respuesta conocida
(capacidades declaradas, ALTA) o un modelo sustituido (identidad del modelo,
ALTA) eleva el riesgo a ALTO.

| Dimensión | Id | Peso | Papel |
|---|---|---|---|
| Identidad del modelo | `model_identity` | 30 | núcleo |
| Capacidades declaradas | `capability` | 30 | núcleo |
| Rendimiento | `performance` | 20 |  |
| Integridad de las respuestas | `integrity` | 10 |  |
| Conectividad | `connectivity` | 10 |  |

| Detector | Id | Dimensión | Qué comprueba |
|---|---|---|---|
| Conectividad | `rerank.connectivity` | Conectividad | el endpoint devuelve una clasificación bien formada |
| Respuesta conocida | `rerank.known_answer` | Capacidades declaradas | una sonda con un documento obviamente relevante lo coloca primero |
| Modelo devuelto | `rerank.identity` | Identidad del modelo | `rerank.model_field`: el campo `model` de la respuesta nombra el modelo declarado |
| Deriva de la clasificación | `rerank.drift` | Identidad del modelo | la clasificación y las puntuaciones de la sonda fija frente a la ejecución guardada anterior |
| Determinismo | `rerank.determinism` | Integridad de las respuestas | la misma consulta dos veces da la misma clasificación y las mismas puntuaciones |
| Sonda de rendimiento | `performance.rerank` | Rendimiento | latencia, arranque en frío, documentos/s, escalado con el número de documentos |

**Deriva de la clasificación.** Cada ejecución guarda la clasificación y las
puntuaciones redondeadas de una sonda fija de relevancia graduada. La siguiente
ejecución del mismo destino y modelo declarado la compara: la misma clasificación
con puntuaciones dentro de **0,01** (el mayor cambio de puntuación, relativo a la puntuación solo cuando supera 1) es estable (PASS), de **0,01 a 0,1** se ha
desplazado (WARN, MEDIA), una clasificación distinta o un cambio de más de
**0,1** significa que el modelo se ha sustituido (FAIL, ALTA). La primera
ejecución registra la referencia (INFO); una sonda cambiada nunca se toma por
deriva.

**Sonda de rendimiento.** Con las mismas condiciones que la sonda de chat (deep, full y custom;
en standard solo con una referencia). Cada ronda envía una consulta única sobre
**4 documentos** y otra sobre **32**; en deep/full sigue una ráfaga concurrente.
Las respuestas cuyas puntuaciones finas repiten las de otra consulta se marcan
como cacheadas y quedan fuera de las estadísticas; una respuesta que deja
documentos sin puntuar cuenta como petición fallida. Informa de la latencia p50/p95,
el arranque en frío, documentos/s y tokens de entrada/s, la regularidad, los
errores y la estabilidad bajo carga. **Escalado con el número de documentos**:
cuando una petición de 32 documentos cuesta por documento 0,6x o más que una de 4,
el relay divide o serializa los documentos (lineal, WARN BAJA). No hay referencia
de velocidad en la base de conocimiento; la velocidad bruta solo cuenta frente a
una referencia.

**Escalas de puntuación** de los detectores de rerank (`SCALE` en `ekte/detectors/rerank_*.py`). Cada detector puntúa con la media de sus comprobaciones computadas.

### `rerank.connectivity` — Conectividad del endpoint de rerank

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `rerank.connectivity` | El endpoint de rerank devolvió una clasificación. | Correcto | 100 pts |
|  | El endpoint de rerank respondió sin una puntuación por documento. | Fallo · Alta | 0 pts |
|  | La solicitud de rerank falló. | Fallo · Alta | 0 pts |

### `rerank.identity` — Identidad del modelo de rerank

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `rerank.model_field` | El relay devuelve el modelo solicitado. | Correcto | 100 pts |
|  | El relay devuelve un modelo distinto del solicitado. | Advertencia · Media | 50 pts |
|  | El relay devuelve otro id de modelo que ekte no puede identificar: se registra, no se juzga. | Info | No computa |
|  | El relay no devuelve ningún campo model. | Info | No computa |
|  | La solicitud de rerank falló; no hay campo de modelo que comprobar. | No concluyente | No computa |

### `rerank.drift` — Deriva del rerank

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `rerank.drift` | La clasificación y las puntuaciones de la sonda fija coinciden con la ejecución anterior. | Correcto | 100 pts |
|  | Las puntuaciones de la sonda fija han cambiado desde la ejecución anterior (entre 0,01 y 0,1 en la escala de puntuación), con la misma clasificación. | Advertencia · Media | 60 pts |
|  | La clasificación de la sonda fija ha cambiado desde la ejecución anterior, o sus puntuaciones se han movido más de 0,1 en la escala de puntuación: se ha sustituido el modelo. | Fallo · Alta | 0 pts |
|  | No hay ejecución anterior con la que comparar; la clasificación de esta ejecución es la referencia. | Info | No computa |
|  | No se devolvió ninguna clasificación para la sonda fija. | No concluyente | No computa |

### `rerank.determinism` — Determinismo del rerank

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `rerank.determinism` | La misma consulta dos veces da la misma clasificación y las mismas puntuaciones. | Correcto | 100 pts |
|  | La misma consulta dos veces da una clasificación o puntuaciones distintas. | Advertencia · Media | 50 pts |
|  | No se devolvieron clasificaciones que comparar. | No concluyente | No computa |

### `rerank.known_answer` — Sonda de rerank de respuesta conocida

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `rerank.known_answer` | El documento claramente relevante queda en primer lugar. | Correcto | 100 pts |
|  | Otro documento queda por delante del claramente relevante. | Fallo · Alta | 0 pts |
|  | No se devolvió ninguna clasificación que comprobar. | No concluyente | No computa |

### `performance.rerank` — Prueba de rendimiento de reranking

| Comprobación | Resultado | Estado | Efecto |
|---|---|---|---|
| `performance.summary` | Se midieron la latencia y el rendimiento del reranking. | Info | No computa |
|  | Ninguna de las solicitudes de sondeo tuvo éxito. | No concluyente | No computa |
| `performance.latency_consistency` | La latencia es constante (ratio de cola como máximo 1,3). | Correcto | 100 pts |
|  | La latencia es estable (ratio de cola como máximo 1,75). | Correcto | 85 pts |
|  | La latencia varía notablemente (ratio de cola como máximo 2,5). | Advertencia · Baja | 65 pts |
|  | La latencia es errática (ratio de cola superior a 2,5). | Fallo · Baja | 40 pts |
|  | Muy pocas muestras para juzgar la constancia de la latencia. | Info | No computa |
| `performance.throughput_consistency` | El rendimiento es constante (ratio de cola como máximo 1,3). | Correcto | 100 pts |
|  | El rendimiento es estable (ratio de cola como máximo 1,75). | Correcto | 85 pts |
|  | El rendimiento varía notablemente (ratio de cola como máximo 2,5). | Advertencia · Baja | 65 pts |
|  | El rendimiento es errático (ratio de cola superior a 2,5). | Fallo · Baja | 40 pts |
|  | Muy pocas muestras para juzgar la constancia del rendimiento. | Info | No computa |
| `performance.errors` | Falló como máximo el 2 % de las peticiones de la sonda. | Correcto | 100 pts |
|  | Hasta el 10 % de las peticiones de la sonda fallaron o agotaron el tiempo. | Advertencia · Baja | 80 pts |
|  | Muchas peticiones de la sonda fallaron o agotaron el tiempo. | Fallo · Baja | 50 pts |
| `performance.load_stability` | La latencia se mantiene bajo carga concurrente (como máximo 1,5x). | Correcto | 100 pts |
|  | La latencia aumenta bajo carga concurrente (hasta 3x). | Advertencia · Baja | 80 pts |
|  | La latencia se degrada mucho bajo carga concurrente (más de 3x). | Fallo · Baja | 55 pts |
| `performance.document_scaling` | Una consulta sobre 32 documentos cuesta mucho menos por documento que una sobre 4. | Correcto | 100 pts |
|  | Una consulta sobre 32 documentos cuesta por documento casi lo mismo que una sobre 4 (compatible con un relay que divide o serializa los documentos). | Advertencia · Baja | 60 pts |
|  | Muy pocas muestras para juzgar cómo escala la latencia con el número de documentos. | Info | No computa |
| `performance.cache_hit` | Consultas de prueba únicas devolvieron puntuaciones repetidas (excluidas de las estadísticas). | Advertencia · Baja | 60 pts |
|  | La línea base devolvió puntuaciones repetidas para consultas de prueba únicas (sin puntuar). | Info | No computa |
| `performance.relay_overhead` | Latencia comparada con la referencia de confianza (solo informativo). | Info | No computa |
| `performance.skipped` | La sonda de rendimiento estaba desactivada. | Info | No computa |

---

## Correspondencia truco → detector

Los 16 trucos de relay de la investigación se reparten así en ekte.

| # | Truco (id) | Gravedad | Detector(es) | Cobertura actual |
|---|---|---|---|---|
| 1 | `downgrade.silent-substitution` | critical | `model_identity`, `quality_judge`, `reasoning_support` | autoidentificación, huellas, campo `model`; juez; modo comparación; niveles de esfuerzo aceptados (`reasoning_support`) |
| 2 | `downgrade.reasoning-collapse` | critical | `reasoning_channel`, `reasoning_effort`, `model_identity`, `quality_judge` | ninguna señal de razonamiento con esfuerzo alto en una sonda de acertijo (`reasoning_channel.presence`); un nivel de esfuerzo descartado o fijado (`reasoning_effort.effect`); huellas y juez |
| 3 | `downgrade.quantized-distilled` | high | `quality_judge`, `model_identity` | juez con referencia; aún sin prueba de distribución |
| 4 | `downgrade.partial-probabilistic-routing` | high | `model_identity` | solo si las peticiones muestreadas dan con el sustituto; el muestreo masivo está en la hoja de ruta |
| 5 | `context.window-truncation` | high | `context_window` | escalera con aguja en el borde + búsqueda binaria; medida vs declarada |
| 6 | `context.lost-in-middle-rag` | high | `context_window` | profundidades 0,1/0,5/0,9 con un tamaño medio |
| 7 | `stream.fake-streaming` | medium | `streaming` | número de fragmentos, momento del primer token, uniformidad de intervalos |
| 8 | `billing.usage-inflation` | high | `billing`, `reasoning_effort` | pendiente de los tokens de prompt informados en tres tamaños de prompt frente a una estimación heurística; en el modo comparación, los recuentos exactos de la referencia; tokens de razonamiento informados sin el tiempo que cuestan (`reasoning_effort.billing`, desde deep) |
| 9 | `billing.missing-usage` | medium | `billing`, `protocol_response`, `streaming` | presencia, desglose y aritmética del uso; fragmento de uso del flujo |
| 10 | `privacy.prompt-logging-leakage` | high | `prompt_cache` | caché por prefijo mediante TTFT (informativo); compartir entre usuarios y el registro siguen sin poder probarse con una clave |
| 11 | `infra.shared-upstream-key` | high | — | hoja de ruta (cuota que baja en reposo, identificadores de petición upstream filtrados) |
| 12 | `cache.ignore-temperature` | medium | `determinism` | salida idéntica byte a byte a temperatura 1,0; suprimido para modelos de razonamiento |
| 13 | `prompt.injected-system-prompt` | medium | `injected_prompt`, `billing` | sobrecarga fija de tokens de entrada (dos tamaños) + sonda de filtración |
| 14 | `throttle.rate-limit-quality` | medium | `reliability`, `performance` | tasa de éxito (429 aparte), latencia de cola, estabilidad bajo carga; la medición a lo largo del tiempo está en la hoja de ruta |
| 15 | `capability.json-tool-fakery` | medium | `capability`, `protocol_request` | herramientas, modo JSON, esquema estricto, parámetros; una sonda cada uno, no tasas |
| 16 | `integrity.response-tampering` | critical | `integrity` | canarios de respuesta conocida (URL de instalación sintéticas y conocidas, paquetes con versión fijada, una línea `git clone`, una dirección de cartera derivada por endpoint) en salida normal, en streaming y en argumentos de herramientas; MEDIA para una sola sustitución que no confirman ni una referencia ni una repetición, ALTA cuando una repetición vuelve a sustituir, CRÍTICA cuando una referencia lo corrobora |

---

## Límites y uso responsable

**ekte informa de desviaciones y riesgos, no de pruebas de fraude.** El
veredicto usa un lenguaje prudente (clean / low / medium / high /
inconclusive), deja no concluyentes los resultados ambiguos y solo sube a
«alto» con evidencia sólida de gravedad alta.

**Lo que una auditoría de caja negra no puede demostrar:**

- **Registro de prompts o retención de datos.** Una señal temporal prueba una
  caché; su ausencia no prueba que los prompts no se registren.
- **Integridad de las respuestas** sin respuestas firmadas por el proveedor:
  una manipulación condicional puede escapar a un número finito de sondas.
- **Claves compartidas o robadas:** como mucho, un *riesgo* de pool compartido.
- **Deriva benigna o sustitución:** las API oficiales actualizan sus snapshots
  en silencio.
- **Enrutamiento constante:** un relay puede enrutar de forma probabilística, y
  una auditoría solo ve las peticiones que envió.

**Método.** Los hallazgos que dependen de una comparación exacta usan
`temperature=0` y prompts acotados. Cada hallazgo lleva su evidencia (entradas,
valores observados, recuentos, tiempos) y cada informe registra el perfil, los
idiomas de los prompts y la configuración con que se ejecutó, para que un
resultado pueda verificarse de forma independiente. Las agujas, los canarios y los prefijos de caché se derivan de un valor
aleatorio que se genera una vez por ejecución (`run_nonce` en el informe y en
el archivo de evidencias), así que dos ejecuciones nunca envían las mismas
sondas: un relay que detecta las pruebas no puede responderlas desde una tabla,
y una caché de respuestas no puede repetirle a un monitor las respuestas de una
ejecución anterior. Una ejecución sigue siendo coherente, una nueva puntuación
reutiliza el valor grabado y `EKTE_RUN_NONCE` lo fija. Los prompts cuya
redacción es la medida (huellas, el párrafo de facturación, las sondas de
prompt inyectado) no cambian.
Un relay puede detectar las
pruebas: vuelve a ejecutar en otros momentos y prefiere el modo comparación
contra una referencia de confianza del **snapshot exacto declarado** — es la
forma más sólida de separar el comportamiento del modelo del del relay, y la
única de alcanzar una confianza alta (al menos dos dimensiones núcleo
comparadas con la referencia; ver
[Confianza del veredicto](#confianza-del-veredicto)).

**Divulgación responsable.** **No acuses públicamente a un proveedor**
basándote en un informe de ekte. Antes de actuar: vuelve a ejecutar con más
muestras y en otros momentos, confirma con el modo comparación y descarta
explicaciones de deriva, red y carga. Si persiste una duda seria, plantéasela
primero en privado al proveedor, como preguntas sobre el comportamiento
observado y no como acusaciones.
