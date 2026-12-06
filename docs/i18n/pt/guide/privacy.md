# Privacidade e dados locais

> [🇬🇧 English](../../../guide/privacy.md) · [🇨🇳 中文](../../zh-CN/guide/privacy.md) · [🇫🇷 Français](../../fr/guide/privacy.md) · [🇪🇸 Español](../../es/guide/privacy.md) · **🇵🇹 Português** · [🇮🇹 Italiano](../../it/guide/privacy.md) · [🇩🇪 Deutsch](../../de/guide/privacy.md) · [🇳🇴 Norsk](../../nb/guide/privacy.md)

- **Apenas local.** `ekte serve` só escuta em loopback (`127.0.0.1`, `::1`,
  `localhost`), só responde a esses nomes de anfitrião e recusa pedidos entre
  sites; não tem início de sessão porque nada fora da sua máquina o consegue
  alcançar. O ekte só contacta os endpoints que configura (alvo, referência,
  juiz, webhooks); não descarrega nada em tempo de execução, nem sequer
  ficheiros de tokenizer.
- **Chaves.** Os relatórios e o histórico guardam apenas uma impressão de uma
  chave API. As chaves dos monitores são guardadas cifradas em `watches.db`;
  a chave mestra que as decifra nunca é escrita no diretório de dados
  (guarde-a, consulte [Monitorização](monitoring.md)), por isso uma cópia do
  diretório não revela nenhuma chave API. Mesmo assim, só o seu utilizador tem
  acesso ao diretório.
- **Ocultação.** Tudo o que o ekte guarda de uma execução (relatórios,
  histórico, arquivos de evidências) passa antes por um mesmo filtro. Ele
  remove suas chaves de API, outras sequências com aparência de chave (`sk-…`,
  `AIza…`, `Bearer …`) e os cabeçalhos sensíveis, e abrevia para `~/` os
  caminhos do diretório pessoal que nomeiam um usuário (`/Users/<nome>/`,
  `/home/<nome>/`, `/var/home/<nome>/`, `C:\Users\<nome>\`, inclusive escapados em JSON), para que
  um erro de origem com o traceback de um servidor local não revele seu nome de
  usuário. Isso vale igualmente para mensagens de erro, corpos de erro brutos
  e, no arquivo de evidências, os corpos de requisições e respostas e os erros.
- **Diretório de dados.** `~/.ekte` (ou `EKTE_DATA_DIR`), criado com `0700` e
  ficheiros com `0600`: `history.db` (histórico de auditorias), `watches.db`
  (monitores, com as suas chaves cifradas) e `kb.db` (as suas entradas da
  base de conhecimento). Apague o diretório para remover tudo.
  `ekte data-dir` mostra onde está; `--data-dir CAMINHO` escolhe outro para uma
  execução, p. ex. `ekte serve --data-dir .` guarda as bases de dados na pasta
  atual. São ficheiros SQLite normais que pode abrir para as suas próprias
  análises (de preferência só leitura enquanto o ekte corre). Não faça commit
  de `watches.db` se essa pasta for um repositório.
  `history_metrics` guarda uma linha de valores medidos por execução e
  `history_requests` cada registo de pedido (guardado aí uma só vez, não dentro
  de cada relatório).
- **Ficheiros de evidências.** Uma execução guardada no histórico (interface
  web, monitores, `ekte watch`, `ekte embed`, `ekte rerank`) mantém também cada
  pedido e resposta bruta que trocou, em `evidence/<run_id>.jsonl.zst` no
  diretório de dados, para que cada constatação possa ser verificada face ao
  que foi realmente enviado e recebido. As suas chaves de API, os valores de
  `--header`, `Authorization`, os cookies e os outros cabeçalhos sensíveis são
  removidos antes de qualquer escrita; prompts e respostas ficam como estavam,
  exceto que as chaves de API e os nomes de usuário dos caminhos do diretório
  pessoal são removidos (veja Ocultação acima).
  Apagar uma execução apaga o seu ficheiro. Desative-o por execução (a opção
  **Pedidos/respostas brutos** do formulário de auditoria, ou
  `"evidence": false` em `POST /api/v1/jobs`), por monitor, ou para todo o
  servidor (`ekte serve --no-evidence`, `EKTE_NO_EVIDENCE=1`). `ekte check`,
  `compare`, `image` e `audio` não mantêm nenhuma, exceto com
  `--evidence PATH` (ver [Relatórios](reports.md)).

## Utilização responsável

O ekte é uma ajuda de auditoria de caixa-preta. **Não consegue provar**:

- que um fornecedor guarda os seus prompts ou treina com eles,
- que encaminha sempre para um único modelo exato (os relays podem encaminhar de forma probabilística),
- fraude de faturação para lá do que a estimativa independente de tokens pode sugerir.

Use os relatórios para a sua própria diligência. **Não acuse publicamente um
fornecedor** com base numa única execução sem rever o tamanho da amostra, as
definições de custo e a lei local. Execute `ekte compare` contra uma referência
de confiança antes de tirar conclusões fortes.
