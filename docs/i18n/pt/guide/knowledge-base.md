# Base de conhecimento

> [🇬🇧 English](../../../guide/knowledge-base.md) · [🇨🇳 中文](../../zh-CN/guide/knowledge-base.md) · [🇫🇷 Français](../../fr/guide/knowledge-base.md) · [🇪🇸 Español](../../es/guide/knowledge-base.md) · **🇵🇹 Português** · [🇮🇹 Italiano](../../it/guide/knowledge-base.md) · [🇩🇪 Deutsch](../../de/guide/knowledge-base.md) · [🇳🇴 Norsk](../../nb/guide/knowledge-base.md)

O ekte avalia um relay segundo o **perfil** do modelo que declara: janela de
contexto nativa, saída máxima, data de corte do conhecimento, tokenizer,
capacidades, palavras-chave de identidade e impressões comportamentais. Os perfis
integrados cobrem OpenAI, Anthropic, Google Gemini, DeepSeek, Qwen, GLM e
Moonshot (`ekte kb` lista-os). Há três camadas; as posteriores prevalecem:

1. Perfis **integrados**, um ficheiro YAML por fornecedor em
   [`ekte/knowledge/data/`](../../../../ekte/knowledge/data).
2. **Um diretório com os seus próprios ficheiros YAML**: `--kb-dir ./my-profiles`
   (repetível) ou `EKTE_KB_DIR`.
3. **As suas entradas** (`kb.db` no diretório de dados), adicionadas sem ficheiros
   YAML nem instalação editável:
   - na página **Conhecimento** da interface web (`/kb`), com um separador
     para **Modelos**, **Fornecedores** e **Relays**. Cada separador lista o conjunto
     completo — incluídos, `EKTE_KB_DIR` e os seus (marcados **O seu**) — com um
     filtro, um interruptor por item e um formulário **Adicionar …**: **Adicionar
     um modelo** → **Copiar o prompt de pesquisa** para o assistente de IA da sua
     escolha, carregar ou colar o YAML com que ele responde e depois **Verificar e
     guardar**; **Adicionar um fornecedor** aceita YAML de fornecedor da mesma forma;
     **Adicionar um relay** pede um nome e um URL base. **Qual perfil um ID de
     modelo usa?** mostra como um id é resolvido; as suas entradas podem ser
     exportadas como YAML;
   - na página **Auditoria** da interface web: **Guardar na
     base** mantém o nome e o URL base de um relay (uma entrada de fornecedor sem
     modelos), listado em **Conhecimento → Relays**;
   - na linha de comandos: `ekte kb-prompt <model>`, `ekte kb-import <file>`
     (acrescente `--check` para apenas verificar) e `ekte kb-export`.

Antes de guardar uma entrada, o ekte verifica-a: esquema e limites, expressões
regulares perigosas, cada prompt que enviaria e ids de modelo que seriam
resolvidos para outro perfil. Um modelo seu com o id de um integrado substitui-o
(assinalado como *sombreando-o*), mas nunca altera as definições próprias de um
fornecedor integrado; as impressões são fundidas por id. Desativar um modelo,
fornecedor ou relay incluído na página **Conhecimento** também fica guardado em
`kb.db`: um id de modelo desativado deixa de ser resolvido e um fornecedor
desativado leva consigo os seus modelos e URLs base. `ekte check` e `ekte serve`
usam exatamente os mesmos perfis; `--no-user-kb` (ou `EKTE_NO_USER_KB=1`) deixa de
fora as suas entradas e interruptores.

Um modelo com `identity_keywords` vazio não é guardado assim: o ekte preenche
as suas próprias palavras de marca a partir dos nomes do fornecedor e do modelo
(por exemplo `glm` e `z.ai`) e mostra um
aviso para as verificar, pois sem elas a verificação de identidade poderia
tomar o próprio fabricante do modelo por uma marca rival. O prompt de pesquisa
pede-as explicitamente ao assistente de IA.

Um modelo de raciocínio pode ter um bloco opcional `reasoning_control`: os
níveis de esforço que a sua API nativa aceita (`efforts`, do mais baixo ao mais
alto), o nível usado quando um pedido não indica nenhum (`default`), o texto de
raciocínio que a API nativa devolve (`visible`: `raw`, `summary` ou `none`), a
documentação com que foi verificado (`source`, e `verified` como `YYYY-MM`) e,
apenas quando o parâmetro de esforço habitual do protocolo não serve, `params` e
`extra`. `params` indica um caminho por protocolo; `extra` (como o `thinking` da Anthropic) só é enviado no protocolo nativo do fornecedor, nunca através de uma camada de tradução noutro. O bloco só é permitido com `reasoning: true`; um nome de esforço que o
ekte não conhece é aceite com um aviso. As verificações de raciocínio usam-no
como referência, por isso retire-o da documentação oficial do fornecedor.
As verificações de raciocínio (`reasoning_support`, `reasoning_channel`,
`reasoning_effort`) só correm para um perfil com este bloco: um modelo de
raciocínio sem ele recebe uma constatação informativa «sem referência», nenhuma
sonda e nenhuma pontuação.
O campo opcional `validates` (por omissão `true`) diz se a API nativa
rejeita com um 4xx um valor de esforço fora de `efforts`; defina-o como `false`
só quando o fornecedor documenta (ou foi visto) aceitar qualquer valor, e então
O campo opcional `none_disables` (por omissão `null`: não declarado) diz se o
nível `none` desativa o raciocínio; exige `none` em `efforts`. Defina-o como
`true` só quando o fornecedor o documenta, e como `false` quando documenta que
com `none` continua a raciocinar (como a Thinking Machines para o Inkling):
`reasoning_effort` avalia o raciocínio com `none` só com `true`. Um perfil que
o omite mantém o seu hash de perfil.
`reasoning_support` reporta um valor inválido aceite como informativo. Um perfil
que o omite mantém o seu hash de perfil.
`reasoning_support` só levanta a sua constatação HIGH no protocolo nativo do
fornecedor, que o ekte deriva do perfil em vez de o guardar: um modelo com o
formato de ferramentas `anthropic_tool_use` fala Anthropic Messages; um
fornecedor com `openai_function` e `openai_compatible: true` fala Chat
Completions, e a OpenAI também a Responses API; qualquer outro formato (como
`gemini_function`) não é nenhum dos protocolos do ekte.

Cada relatório regista o perfil contra o qual auditou (`knowledge`: fornecedor,
modelo, como o id foi resolvido, a sua origem e um instantâneo completo com o seu
hash de conteúdo), pelo que um relatório continua verificável depois de a base de
conhecimento mudar.
