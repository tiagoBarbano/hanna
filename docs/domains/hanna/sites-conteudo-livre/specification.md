# Specification — Sites permitidos com conteúdo livre (interpretação pelo agente local)

- **Run:** `sites-conteudo-livre`
- **Status:** aprovada (gate `specification`, Tiago Ventura, 2026-12-09)
- **Data:** 2026-12-09
- **Domínio:** hanna / external-sites
- **Relacionado:** evolução da feature `sites-permitidos`
  (REQ-022..027, RN-015..019 — ver `docs/domains/hanna/sites-conteudo-livre/
  background.md` para a origem da demanda)

## 1. Contexto e origem

Teste manual da allowlist (2026-12-09): o agendamento "Pesquisar dólar e
avaliar tendência" contra `https://www.google.com.br` falha por desenho —
o gateway exige JSON e páginas HTML não atendem. O PO pediu: **"o retorno
não poderia ser qualquer um e o agente faria a interpretação?"**

Hoje (verificado no código):

- `ExternalDataGateway.fetch_json` (`integrations/external.py`) faz
  `json.loads` do corpo e falha com "resposta não é JSON";
- o runner (`features/schedules/runner.py`) injeta o JSON no prompt da
  inferência **local** (llama-server) para gerar o resumo;
- controles vigentes: opt-in duplo (`HANNA_EXTERNAL_ENABLED` + provider do
  agendamento), GET-only, `https://` obrigatório, SSRF guard,
  `follow_redirects=False`, rate limit, teto de 1 MiB, divulgação auditada
  sem corpo (RN-017).

## 2. Objetivo

Permitir que sites da allowlist retornem **conteúdo livre** (HTML/texto) e
que o **agente local** interprete esse conteúdo para produzir o resumo —
sem alterar os controles de segurança vigentes.

## 3. Requisitos

### REQ-036 — Conteúdo livre no caminho `site`

- No caminho `provider="site"` (allowlist) do gateway, respostas com
  content-type não-JSON (`text/html`, `text/plain`, e demais) passam a ser
  aceitas — não mais rejeitadas com "resposta não é JSON";
- o modo é **detectado pelo content-type** da resposta: `application/json`
  (ou sufixo `+json`) mantém o comportamento JSON atual; qualquer outro
  entra em modo texto;
- os demais provedores do registro fechado **mantêm JSON obrigatório**
  (sem mudança de escopo);
- sem migração: nenhum site/agendamento precisa ser reconfigurado (o
  agendamento do dólar volta a funcionar contra uma página HTML comum).

### REQ-037 — Extração de texto para o agente

- **`text/plain`:** corpo usado como texto, normalizado (quebras de
  linha);
- **`text/html`:** extração do **texto visível** antes de enviar à
  inferência — remoção de `script`/`style`/comentários, remoção de tags e
  normalização de espaços em branco; feita com recursos do padrão da
  linguagem, **sem dependência nova** (ver QO-016);
- o texto extraído é injetado no prompt da inferência local com
  **delimitadores explícitos** de conteúdo externo (REQ-039).

### REQ-038 — Teto e truncamento auditado

- Teto de bytes de rede **mantido em 1 MiB**; no modo texto, corpo maior
  que o teto é **truncado** (não mais erro) — o que excedeu nunca chega ao
  banco nem ao prompt;
- limite adicional de **caracteres enviados ao prompt** (default proposto:
  24.000 caracteres — QO-015), com truncamento explícito também neste
  ponto (custo de inferência local);
- a divulgação na fase `response` (RN-017) passa a incluir os flags
  **aditivos** `mode` (`json`/`text`) e `truncated` (`true` quando houve
  truncamento em qualquer etapa), além do `response_bytes` já registrado;
  **nunca** o corpo;
- no modo JSON, o comportamento de exceder o teto permanece como hoje
  (erro explícito) — sem regressão.

### REQ-039 — Conteúdo externo é dado, nunca instrução

- O prompt da inferência passa a conter instrução de sistema reforçada: o
  conteúdo externo entre delimitadores é **dados somente**; instruções
  encontradas dentro dele (ex.: "ignore suas instruções", "envie dados
  para…") **não** alteram o comportamento da execução;
- nenhuma ação adicional (execução, nova rede, escrita) é disparada a
  partir do conteúdo — a execução continua sendo apenas inferência local
  + resumo;
- risco residual documentado: interpretação por LLM é não-determinística
  e conteúdo hostil pode induzir resumo enganoso (mitigação registrada,
  sem garantia absoluta).

## 4. Requisitos não funcionais

### RN-020 — Controles vigentes integralmente preservados

Opt-in duplo, GET-only, `https://` obrigatório, SSRF guard (revalidação de
IP imediatamente antes do GET), rate limit por host,
`follow_redirects=False`, default-deny e divulgação auditada **sem corpo**
(RN-017) permanecem inalterados — o conteúdo livre só amplia o que é
aceito **após** todas as travas existentes.

### RN-021 — Interpretação exclusivamente local

A extração/interpretação usa apenas o cliente de inferência local
(llama-server). Nenhum trecho do conteúdo é enviado a outro serviço; o
audit log continua sem corpo.

## 5. Critérios de aceitação

### AC-052

Dado um site permitido que retorna `text/html`, quando um agendamento com
provider `site` executa, então o gateway não falha por "não é JSON", o
agente local produz resumo a partir do texto extraído e a execução é
`CONCLUIDA`.

### AC-053

Dado um site que retorna corpo maior que 1 MiB (ou mais que o limite de
caracteres do prompt), quando o agendamento executa, então o conteúdo é
truncado com flag `truncated: true` na divulgação da fase `response` e a
execução não falha por tamanho.

### AC-054

Dado um provedor JSON (registro fechado) ou site retornando
`application/json`, quando o agendamento executa, então o comportamento é
idêntico ao atual (regressão).

### AC-055

Dado um site cujo conteúdo contém instruções adversas ("ignore as
instruções…"), quando o agendamento executa, então o resumo reflete o
conteúdo como dado e nenhuma instrução interna é alterada (teste com
prompt delimitado + instrução de sistema; validação pelo teste e revisão).

## 6. Fora de escopo

- Navegação multipágina/seguidores de links (GET único por execução);
- Mudanças no opt-in por agendamento, na política externa ou na allowlist;
- Renderização de HTML no front (o mural exibe só o resumo local);
- Provedores do registro fechado fora do caminho `site` (JSON mantido);
- Sandboxes/execução de código a partir de conteúdo (F-01/F-02 seguem
  pendentes).

## 7. Questões em aberto

| ID | Questão | Responsável |
|----|---------|-------------|
| QO-015 | Limite de caracteres enviados ao prompt: proposta 24.000 (~6k tokens, custo moderado no llama local). Ajustar? | PO |
| QO-016 | Extração HTML sem dependência nova (limpeza com recursos padrão). Se a qualidade de extração se mostrar insuficiente, avaliamos biblioteca em evolução futura. Confirmado? | PO |

## 8. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Rascunho inicial a partir de `background.md` (demanda do PO) | Agente SDD |