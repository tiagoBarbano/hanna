# Implementation Plan — Consulta à internet pelo agente com aprovação por domínio

- **Run:** `consulta-web-agente`
- **Data:** 2026-12-10
- **Spec:** `docs/domains/hanna/consulta-web-agente/specification.md`
  (REQ-045..048, RN-024/025, AC-060..063)
- **Análise:** `docs/domains/hanna/consulta-web-agente/analysis.md`
  (Alternativa A aprovada no gate `analysis`)

## 0. Decisões de projeto (da análise)

- **D-1 — Superfície nova mínima:** 1 tipo de ação (`consultar_site`),
  1 método de gateway (`fetch_approved_url`), 1 job (`chat_consult`).
- **D-2 — Caminho único (QO-020 = default sim):** host já na allowlist →
  job `chat_consult` enfileirado direto pela detecção, sem cartão;
  host novo → proposta `consultar_site` com aprovação humana.
- **D-3 — Opção "lembrar":** o cartão oferece um checkbox "lembrar este
  domínio" **antes** da aprovação; o flag viaja no corpo da decisão
  (`ApprovalDecisionRequest.remember`) e é gravado no payload da
  solicitação no momento da aprovação (merge `jsonb ||`), para o executor
  ler. Alternativa rejeitada: endpoint dedicado de cadastro (dupla
  escrita, corrida com a remoção).
- **D-4 — Resposta com conteúdo:** job `chat_consult` faz fetch, monta o
  prompt com a pergunta original + conteúdo entre os delimitadores
  vigentes (`---CONTEUDO-EXTERNO---`, supressão de ocorrências), roda
  inferência local e persiste a mensagem do assistente citando as URLs.
  Falha → mensagem clara + atividade (padrão do executor de propostas).
- **D-5 — Rate limit (QO-023):** coberto pelo gateway vigente
  (`min_request_interval_seconds=2.0` por host); nenhum código novo.

## 1. Passos de implementação

### Passo 1 — Backend: tipo `consultar_site` na detecção (REQ-045)

Arquivos: `app/back/src/hanna/features/chat/proposals.py`,
`tests/unit/test_chat_proposals.py`.

- `PROPOSAL_ACTION_TYPES` += `consultar_site`; prompt atualizado com o
  novo tipo e exemplo (params: `urls` lista 1..3 — QO-021, `remember`
  bool opcional default false);
- `_validate_params_shallow`: `consultar_site` exige `urls` (lista de
  strings `https://`, 1..3 itens, normalizáveis) — inválido → descarte
  registrado (mesmo padrão dos tipos vigentes);
- limite de 2 propostas/turno (QO-018) mantém-se;
- testes unitários: parse válido, URL inválida, >3 URLs, `remember`
  ausente/true, tipo fora da lista ainda descartado.

### Passo 2 — Backend: gateway `fetch_approved_url` (REQ-047)

Arquivos: `app/back/src/hanna/integrations/external.py`,
`tests/unit/test_external_gateway.py` (ou suíte equivalente vigente).

- novo método público `fetch_approved_url(url: str) -> FetchResult`:
  `normalize_url` + `assert_public_addresses` imediatamente antes do GET
  (mesma ordem defensiva de `_fetch_site`), depois `_fetch_with_limits`
  (rate limit, retry, anti-redirect, teto 1 MiB, `extract_visible_text`,
  truncamento 24 mil chars);
- bloqueios auditados com motivo (`ssrf_blocked`, `site_not_found` não se
  aplica) **sem rede**; divulgação registra URL normalizada + tamanho,
  nunca corpo (RN-017);
- sem mudança em `fetch_json`/`_fetch_site` (compatibilidade total);
- testes: alvo privado bloqueado sem rede, redirect não seguido, truncamento,
  corpo não persistido.

### Passo 3 — Backend: job `chat_consult` (REQ-047, D-4)

Arquivos: novo `app/back/src/hanna/features/chat/consult_runner.py`,
`app/back/src/hanna/worker/__main__.py` (handler registrado),
`tests/integration/test_chat_consult_flow.py`.

- payload: `conversation_id`, `user_message_id`, `question` (pergunta
  original), `targets` (lista de `{site_id}` ou `{url}`), `remember`
  (informativo para auditoria);
- fetch por target: `site_id` → caminho `fetch_json(provider="site")`
  vigente; `url` → `fetch_approved_url`;
- prompt: system de assistente + pergunta + conteúdo entre delimitadores
  (reuso dos constantes/padrão de `schedules/runner.py`, extraídos para
  módulo compartilhado se houver duplicação — decisão na implementação);
- inferência local (`InferenceClient`) → mensagem persistida citando as
  URLs + atividade `chat_consult` (entrega SSE pelo tailer vigente);
- falha de um target: continua com os demais; falha de todos → mensagem
  de erro clara + atividade FALHOU (sem efeito parcial);
- idempotência por `idempotency_key` (mensagens padrão do JobService);
- testes: happy path com transport fake, citação de origem, falha
  parcial, SSRF bloqueado no caminho único, delimitador suprimido.

### Passo 4 — Backend: despacho da proposta + fast path allowlist (REQ-046, D-2)

Arquivos: `app/back/src/hanna/features/chat/proposal_executor.py`,
`app/back/src/hanna/features/chat/proposals.py` (detector),
`tests/integration/test_chat_proposals_flow.py`.

- executor: novo branch `consultar_site` no `_dispatch` — se
  `remember=true` (lido do payload mergeado na aprovação — D-3), cadastra
  via `ExternalSiteService.create` (validações vigentes) e enfileira
  `chat_consult` com `site_id`; senão enfileira com `url` (caminho único);
  a proposta em si **não cria registro direto** — o efeito é o job;
- detector (fast path D-2): para proposta `consultar_site` cujo host já
  está na allowlist (lookup por host no repositório de sites), **não cria
  aprovação** — enfileira `chat_consult` direto (site_id) e registra
  atividade `chat_consult_fastpath` (auditável);
- guard RN-012: `consult_runner.py` não cria agendamentos — sem mudança
  no conjunto autorizado;
- testes: remember cadastra + job com site_id; sem remember job com url;
  fast path não cria approval_request; fast path removível (remoção da
  allowlist corta o próximo turno).

### Passo 5 — Backend: decisão com "lembrar" (D-3)

Arquivos: `app/back/src/hanna/features/approvals/service.py`,
`dto`, `router.py`, testes de aprovações.

- `ApprovalDecisionRequest` += `remember: bool = False`;
- `approve(..., remember=False)`: quando `True` e
  `operation == "chat_proposal"`, faz merge no payload da solicitação
  (`payload || {"decision_options": {"remember": true}}`) na mesma
  transação da transição de status; auditoria registra a decisão com a
  opção;
- outros operations ignoram o flag (sem efeito);
- testes: merge no payload,ignore em outro operation, decisão auditada.

### Passo 6 — Frontend: cartão de consulta (REQ-045/046)

Arquivos: `app/front/src/features/chat/chat-view.tsx`,
`chat.api.ts`, `approvals.api.ts`.

- schema zod do cartão: `consultar_site` exibe as URLs e a justificativa;
- checkbox "Lembrar este domínio" no cartão (default desmarcado);
- "Aprovar" envia `remember` no corpo da decisão; "Recusar" inalterado;
- acessibilidade vigente (contraste AA, foco, sem animações); rótulos
  pt-BR.

### Passo 7 — Validação

- suítes: `pytest` completa + ruff + mypy; front lint/tsc/build;
- validação ao vivo na stack Docker (AC-060..063): pergunta que exige web
  → cartão → aprovar sem lembrar → resposta citando origem e site fora da
  allowlist; aprovar com lembrar → segundo turno sem cartão; alvo SSRF
  bloqueado; turno sem necessidade → sem proposta;
- evidências + traceability + revisão independente (mesmo padrão dos
  runs anteriores).

## 2. Ordem e dependências

Passo 1 (detecção) e Passo 2 (gateway) são independentes; Passo 3
depende do 2; Passo 4 depende de 1+3; Passo 5 é independente (mas o
Passo 4 lê o merge); Passo 6 depende de 4+5 (contratos). Passo 7 por
último.

## 3. Riscos de implementação

| Risco | Mitigação |
|-------|-----------|
| Merge no payload na aprovação (D-3) tocar outras operações | Flag só surte efeito em `chat_proposal`; testes de ignore |
| Delimitadores duplicados entre runner de agendamento e chat | Extrair para módulo compartilhado se necessário (Passo 3) |
| Fast path pular aprovação indevidamente (host ambíguo) | Lookup estrito por host normalizado; atividade `chat_consult_fastpath` auditável |
| Modelo inventar URL | Cartão exibe URL antes da aprovação; falha reportada no chat |

## 4. Fora do plano (coerente com a spec)

- buscador web (QO-022 — v2); PDFs/imagens remotas; cache de corpo;
  `comando_local` (F-01/F-02).

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Plano inicial (7 passos) a partir da Alternativa A da análise | Agente SDD |
