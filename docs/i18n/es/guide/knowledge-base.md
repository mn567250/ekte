# Base de conocimiento

> [🇬🇧 English](../../../guide/knowledge-base.md) · [🇨🇳 中文](../../zh-CN/guide/knowledge-base.md) · [🇫🇷 Français](../../fr/guide/knowledge-base.md) · **🇪🇸 Español** · [🇵🇹 Português](../../pt/guide/knowledge-base.md) · [🇮🇹 Italiano](../../it/guide/knowledge-base.md) · [🇩🇪 Deutsch](../../de/guide/knowledge-base.md) · [🇳🇴 Norsk](../../nb/guide/knowledge-base.md)

ekte juzga un relay según el **perfil** del modelo que declara: ventana de
contexto nativa, salida máxima, fecha de corte del conocimiento, tokenizer,
capacidades, palabras clave de identidad y huellas de comportamiento. Los
perfiles integrados cubren OpenAI, Anthropic, Google Gemini, DeepSeek, Qwen, GLM
y Moonshot (`ekte kb` los lista). Hay tres capas; las posteriores prevalecen:

1. Perfiles **integrados**, un archivo YAML por proveedor en
   [`ekte/knowledge/data/`](../../../../ekte/knowledge/data).
2. **Un directorio con tus propios archivos YAML**: `--kb-dir ./my-profiles`
   (repetible) o `EKTE_KB_DIR`.
3. **Tus entradas** (`kb.db` en el directorio de datos), añadidas sin archivos
   YAML ni instalación editable:
   - en la página **Conocimiento** de la interfaz web (`/kb`), con una pestaña
     para **Modelos**, **Proveedores** y **Relays**. Cada pestaña lista el conjunto
     completo —incluidos, `EKTE_KB_DIR` y los tuyos (marcados **Tuyo**)— con un
     filtro, un interruptor por elemento y un formulario **Añadir …**: **Añadir un
     modelo** → **Copiar el prompt de investigación** en el asistente de IA que
     prefieras, subir o pegar el YAML con el que responde y después **Comprobar y
     guardar**; **Añadir un proveedor** acepta YAML de proveedor del mismo modo;
     **Añadir un relay** pide un nombre y una URL base. **¿Qué perfil usa un ID de
     modelo?** muestra cómo se resuelve un id; tus entradas se pueden exportar
     como YAML;
   - en la página **Auditoría** de la interfaz web:
     **Guardar en la base** conserva el nombre y la URL base de un relay (una
     entrada de proveedor sin modelos), que aparece en **Conocimiento → Relays**;
   - en la línea de comandos: `ekte kb-prompt <model>`, `ekte kb-import <file>`
     (añade `--check` para solo comprobarlo) y `ekte kb-export`.

Antes de guardar una entrada, ekte la comprueba: esquema y límites, expresiones
regulares peligrosas, cada prompt que enviaría e ids de modelo que se
resolverían a otro perfil. Un modelo tuyo con el id de uno integrado lo sustituye
(se indica que lo *oculta*), pero nunca cambia los ajustes propios de un
proveedor integrado; las huellas se fusionan por id. Desactivar un modelo,
proveedor o relay incluido en la página **Conocimiento** también se guarda en
`kb.db`: un id de modelo desactivado ya no se resuelve y un proveedor desactivado
se lleva sus modelos y URL base. `ekte check` y `ekte serve` usan exactamente los
mismos perfiles; `--no-user-kb` (o `EKTE_NO_USER_KB=1`) deja fuera tus entradas e
interruptores.

Un modelo con `identity_keywords` vacío no se guarda así: ekte completa sus
propias palabras de marca a partir de los nombres del proveedor y del modelo
(por ejemplo `glm` y `z.ai`) y muestra una
advertencia para que las revises, ya que sin ellas la comprobación de identidad
podría tomar a su propio fabricante por una marca rival. El prompt de
investigación se las pide expresamente al asistente de IA.

Un modelo de razonamiento puede llevar un bloque opcional `reasoning_control`:
los niveles de esfuerzo que acepta su API nativa (`efforts`, de menor a mayor),
el nivel que se usa cuando una solicitud no indica ninguno (`default`), el texto
de razonamiento que devuelve la API nativa (`visible`: `raw`, `summary` o
`none`), la documentación con la que se comprobó (`source`, y `verified` como
`YYYY-MM`) y, solo cuando el parámetro de esfuerzo habitual del protocolo no
sirve, `params` y `extra`. `params` indica una ruta por protocolo; `extra` (como `thinking` de Anthropic) solo se envía en el protocolo nativo del proveedor, nunca a través de una capa de traducción en otro. El bloque solo se admite con `reasoning: true`; un
nombre de esfuerzo que ekte no conoce se acepta con una advertencia. Las
comprobaciones de razonamiento lo usan como referencia, así que tómelo de la
documentación oficial del proveedor.
Las comprobaciones de razonamiento (`reasoning_support`, `reasoning_channel`,
`reasoning_effort`) solo se ejecutan para un perfil con este bloque: un modelo
de razonamiento sin él recibe un hallazgo informativo «sin referencia», ninguna
sonda y ninguna puntuación.
El campo opcional `validates` (por defecto `true`) indica si la API nativa
rechaza con un 4xx un valor de esfuerzo fuera de `efforts`; póngalo en `false`
solo cuando el proveedor documente (o se haya visto) que acepta cualquier valor,
y entonces `reasoning_support` informa de un valor no válido aceptado como
informativo. Un perfil que lo omite conserva su hash de perfil.
El campo opcional `none_disables` (por defecto `null`: no declarado) indica si
el nivel `none` desactiva el razonamiento; requiere `none` en `efforts`.
Póngalo en `true` solo cuando el proveedor lo documente, y en `false` cuando
documente que con `none` sigue razonando (como Thinking Machines para Inkling):
`reasoning_effort` evalúa el razonamiento con `none` solo con `true`. Un perfil
que lo omite conserva su hash de perfil.
`reasoning_support` emite su hallazgo HIGH solo en el protocolo nativo del
proveedor, que ekte deriva del perfil en lugar de guardarlo: un modelo con el
formato de herramientas `anthropic_tool_use` habla Anthropic Messages; un
proveedor con `openai_function` y `openai_compatible: true` habla Chat
Completions, y OpenAI también la Responses API; cualquier otro formato (como
`gemini_function`) no es ninguno de los protocolos de ekte.

Cada informe registra el perfil contra el que auditó (`knowledge`: proveedor,
modelo, cómo se resolvió el id, su origen y una instantánea completa con su hash
de contenido), de modo que un informe sigue siendo verificable después de que
cambie la base de conocimiento.
