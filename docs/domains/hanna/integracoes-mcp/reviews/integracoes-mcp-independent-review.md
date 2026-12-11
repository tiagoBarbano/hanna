# Independent Review — `integracoes-mcp`

> **Domínio:** `hanna` • **Feature:** `integracoes-mcp`
> **Run SDD:** `docs/plan/sdd-runs/integracoes-mcp.json`
> **Entradas recebidas:** specification, diff (`284721d..c298594`, passos 1–7 do
> plano), testes e standards relevantes, sem o histórico ou as conclusões do
> implementador.
>
> Este relatório não aprova o PR. A aprovação continua sendo decisão humana
> registrada no run (`codeReview`).

---

## 0. Limitações do Contexto

- A revisão foi conduzida sem o histórico da conversa de implementação; apenas
  artefatos versionados foram lidos. `traceability.md` e `testing-evidence.md`
  foram tratados como **alegações a verificar**, não como evidência — as
  alegações principais foram revalidadas de forma independente (seção 5).
- Em vez da suíte completa, foram executados **spot checks** locais:
  - `tests/unit/test_mcp_vault.py`, `test_mcp_naming.py`, `test_mcp_tokens.py`,
    `test_mcp_server_tools.py` → **46 passed** (0,08 s);
  - `tests/integration/test_mcp_guard.py` + `test_mcp_server_endpoint.py` →
    **12 passed** (25 s, testcontainers pgvector);
  - `tests/integration/test_mcp_connector_import.py` +
    `test_external_tool_flow.py` → **24 passed** (8 s).
  - Total verificado nesta revisão: **82 testes, 0 falhas**.
- O e2e Playwright (`app/front/tests/e2e/mcp/mcp.spec.ts`) **não foi executado**
  (exige a pilha compose em execução); a spec foi lida e avaliada estaticamente
  (seção 5).
- O comportamento interno do SDK `mcp` v2.3 (instalação em `app/back/.venv`)
  foi verificado lendo o código-fonte do pacote, para checar o desvio declarado
  (b) — ver seção 6.
- Versões de dependências e CVEs citados em `dependency-assessment.md` não
  foram reconsultados em OSV nesta revisão (escopo declarado do plano).

## 1. Diagnóstico Geral

O diff (`284721d..c298594`, 8 commits, 54 arquivos, ~8.464 inserções) entrega as
duas metades da feature:

1. **Servidor MCP da HANNA** (read-only, `/mcp` na API existente): cinco
   ferramentas de leitura, tokens bearer (hash SHA-256 no banco), toggle em
   duas camadas (env ∧ app), guarda fail-closed com auditoria, proteção
   DNS-rebinding e página admin `/mcp` no front.
2. **Conectores MCP externos**: CRUD de servidores com credencial em vault
   Fernet (chave fora do banco, fail-closed sem chave), descoberta/importação
   de ferramentas com classificação por annotation, uso no chat via
   `PermissionGuard` (RN-027) com revalidação no instante da execução
   (V-06) e falha isolada do núcleo (REQ-069/AC-082).

**Conformidade com a specification:** verificada de forma independente — todos
os IDs REQ-061..070, RNF-015/016, RN-027..029 e AC-075..084 possuem
implementação e marcadores `SDD:` (evidência na seção 5). Os desvios
declarados no §9 do `implementation-plan.md` — (a) setting
`mcp_allowed_hosts`; (b) `McpMountRoute` no lugar de `Mount`; (c) correção de
infraestrutura de testes (lifespan em tarefa dedicada); (d) seam `transport`
no `McpConnectorService`; (e) rota nova `DELETE /api/v1/tools/{id}/permission`;
(f) correção factual sobre geração de chave Fernet — foram verificados e todos
se mostram aderentes à specification (nenhum amplia escopo não aprovado; os
dois consertos de bugs pré-existentes, `$2` não usado no `_upsert_permission`
e preservação de grant ajustado pelo dono na reimportação, estão declarados no
plano e cobertos por testes).

Não foi identificado comportamento fora da specification nem requisito
aparentado e não implementado. Achados: **0 BLOCKER, 0 REQUIRED, 1 RISK,
3 SUGGESTION** (seções 2 e 3).

## 2. Problemas Críticos

> Bloqueadores. Cada item com evidência (arquivo, teste ou documento).

Nenhum achado crítico ou alto. A tabela fica deliberadamente vazia.

| # | Problema | Evidência | Severidade |
|---|----------|-----------|------------|
| — | *(nenhum)* | — | — |

## 3. Melhorias Recomendadas

| # | Melhoria | Evidência |
|---|----------|-----------|
| 1 | **RISK** — `hanna_get_conversation` busca a conversa por ID **sem** conferir `conversation.user_id == user_id`, enquanto o docstring do módulo afirma que "conversas são filtradas pelo `user_id` do dono único". Sob RN-006 (single-user) não há vazamento prático, mas há divergência entre documentação e código e um IDOR lativo caso o sistema deixe de ser single-user. Sugere-se validação explícita (`ToolError` se não for do dono), de custo mínimo. Confiança: alta (código lido integralmente). | `app/back/src/hanna/features/mcp/tools.py:158-185` (chama `services.get_conversation(uuid_value)` sem escopo); `app/back/src/hanna/features/conversations/service.py:116-121` (sem filtro de usuário); docstring em `tools.py:8-11` |
| 2 | **SUGGESTION** — `build_transport_security` adiciona apenas origens `http://` para hosts extras de `HANNA_MCP_ALLOWED_HOSTS`. Se a API for exposta atrás de proxy HTTPS na LAN, a verificação de `Origin` de clientes de navegador recusaria (403). Clientes MCP não-navegador não enviam `Origin`, então o impacto é baixo; o cenário LAN documentado é http. Considerar aceitar `https://` também. Confiança: alta. | `app/back/src/hanna/features/mcp/server.py:160-185`; cenário documentado em `app/back/README.md` (seção "Exposição em LAN") |
| 3 | **SUGGESTION** — o e2e "deve alternar a habilitação do servidor MCP e restaurar o estado" alterna a configuração do app na pilha compartilhada sem `try/finally`: se a asserção intermediária falhar, o toggle fica fora do estado original (efeito colateral para execuções seguintes). Demais specs do arquivo restauram estado ou usam porta descartável. Confiança: alta. | `app/front/tests/e2e/mcp/mcp.spec.ts:145-173` |
| 4 | **SUGGESTION** — `mcp_tokens.label` tem `DEFAULT ''` no banco, mas a API exige `min_length=1` (DTO). Inconsistência inofensiva (defensiva), porém um insert direto via SQL permitiria rótulo vazio. Considerar `CHECK (label <> '')` ou remover o default. Confiança: alta. | `app/back/src/hanna/migrations/versions/sql/V014__mcp.sql:10`; `app/back/src/hanna/features/mcp/dto/models.py:16-20` |

## 4. Verificação contra os Standards

| Standard/Seção | Evidência | Resultado | Pendência |
|----------------|-----------|-----------|-----------|
| `code-review.md` — segurança (segredos, fail-closed, logs) | Token só como hash (`V014__mcp.sql:11`; `repository.py`); DTOs sem token/hash/credencial (`dto/models.py`; `McpServerResponse` expõe só `has_credential`); `redact()` no conector; auditoria `mcp_request_denied`/`mcp_tool_called` sem segredos (`server_auth.py:126-150`, `server.py:82-122`) | atende | — |
| `code-review.md` — arquitetura (Controller/Service/Repository) | Router só valida contratos (`router.py`); SQL só em `repository.py`; regras em services (`service.py`, `runner.py`) | atende | — |
| `definition-of-done.md` — API REST (DTOs imutáveis, status corretos) | DTOs pydantic (`dto/models.py`); 204 em DELETE, 401+`WWW-Authenticate`, 422 `invalid_url`, 409 nome duplicado (cobertos em testes) | atende | — |
| `definition-of-done.md` — transações (asyncpg explícito) | `pool.transaction()`/`FOR UPDATE` nos upserts (`permissions/repository.py`, diff do `_upsert_permission`); nothing iniciado na camada HTTP | atende | — |
| `definition-of-done.md` — persistência (índices, cascade) | `idx_mcp_tokens_revoked_at`; `mcp_server_id ... ON DELETE CASCADE` (V014) cascateando grants/execuções (V007 já tinha `ON DELETE CASCADE` em `tool_permissions`/`tool_executions`) | atende | — |
| `python-coding-standards.md` — docstrings, logging estruturado, async | Padrão consistente nos 14 módulos novos (`SDD:` em docstrings, `logger.info("evento", k=v)`, `async/await` em todo o fluxo); injeção via `app.state` + `dependencies.py` | atende | — |
| `python-pytest.md` — testes reais (sem estado externo indevido) | testcontainers pgvector; e2e usa `http://127.0.0.1:9/mcp` (porta descartável, sem tráfego externo); fakes só em testes unitários | atende | — |
| `playwright-e2e.md` — AAA, seletores acessíveis, restauração de estado | `mcp.spec.ts` usa roles/labels acessíveis e AAA; um caso não restaura estado em falha | parcial | Item 3 da seção 3 |
| Rastreabilidade (`sdd/core/lifecycle.md`) | 25/25 IDs da feature com marcadores (verificação independente na seção 5) | atende | — |

## 5. Testes

**Cobertura dos critérios de aceite (verificação independente):**

- `check_traceability.py docs/domains/hanna/integracoes-mcp/specification.md
  app/back/src app/back/tests app/front/src app/front/tests` → **zero erros
  "sem marcador"** para os IDs da feature; os 158 erros "marcador
  desconhecido" são IDs de outras specifications em arquivos compartilhados
  (pré-existentes — conferido que os marcadores RN-020..026/RNF-002..014 não
  foram introduzidos por este diff). Contagem de arquivos com marcador por ID:
  REQ-061..070, RNF-015/016, RN-027..029 e AC-075..084 ≥ 2 arquivos cada
  (RN-028: 2; AC-084: 2 — ambos legitimamente cobertos em
  `tools.py`/`server.py` e `test_mcp_server_tools.py`).
- Mapeamento AC → teste: AC-075/077/078 (`test_mcp_server_endpoint.py`,
  `test_mcp_guard.py`); AC-076/079 (`test_mcp_tokens.py`, `mcp.spec.ts`);
  AC-080/081/082/083 (`test_external_tool_flow.py` — 12 testes incluindo
  revogação entre aprovação e execução, servidor desabilitado, conector fora
  do ar e timeout gracioso); AC-084 (`test_mcp_server_tools.py:159-166`,
  superfície somente leitura); AC-083 também via `test_tools_api.py`
  (DELETE de grant + idempotência).
- **Spot checks executados nesta revisão: 82 testes, 0 falhas** (seção 0). A
  alegação de 551/551 da suíte completa em `testing-evidence.md` não foi
  reproduzida por inteiro (fora do escopo do spot check), mas nada observado
  contraria.
- Aleatoriedade/flakiness: a correção declarada (pytest-asyncio 1.5, lifespan
  em tarefa dedicada — `tests/conftest.py:lifespan_app`) é justificada
  tecnicamente (cancel scope anyio exige a mesma tarefa) e o padrão foi
  aplicado de forma consistente (os testes abrem a sessão SDK no corpo do
  teste, não na fixture).
- Assertions verificadas como significativas: varredura de payloads de
  auditoria por vazamento de token/hash (AC-077), verificação de que o segredo
  não reaparece na listagem (AC-076), verificação de grants=0 + auditoria após
  DELETE (AC-083), verificação de criptografia em repouso e recusa de URLs com
  credencial embutida (V-07).

**Lacunas de teste:** nenhuma bloqueadora. Observação menor: não há teste
e2e de backend para o header `Host`/`Origin` (DNS rebinding) — coberto apenas
indiretamente pela construção de `transport_security`; risco baixo (código de
terceiros verificado na seção 6).

## 6. Segurança e Operação

Verificações independentes dos controles de segurança:

1. **Bearer fail-closed em 3 camadas** (`server_auth.py:83-124`): env desligado
   → 403 auditado; toggle do app desligado (ou falha de leitura do banco) →
   403; token ausente/inválido/revogado → 401 + `WWW-Authenticate: Bearer`.
   Auditoria de recusa nunca pode mascarar a recusa (`_deny` com try/except).
   Cookie é dispensado no `AuthMiddleware` **apenas** para `/mcp` e `/mcp/*`
   (`auth/middleware.py`), com autenticação real no mount — coberto por
   `test_mcp_guard.py` (inclui recusa de acesso via cookie). O admin
   `/api/v1/mcp` permanece sob sessão (`test_session_required.py`).
2. **Tokens**: segredo `secrets.token_urlsafe(32)` exibido 1×; banco guarda só
   SHA-256; validação com `hmac.compare_digest`; revogação idempotente pelo
   dono. Nenhum DTO/auditoria expõe token ou hash (verificado em
   `dto/models.py` e varredura em `test_mcp_server_endpoint.py`).
3. **Vault Fernet** (`vault.py`, `service.py`): fail-closed sem chave
   (`HANNA_MCP_CREDENTIAL_KEY`); chave fora do banco; credencial nunca retorna
   pela API (`has_credential` apenas — DTO + e2e); backup redige a chave
   (denylist vigente de `scripts/backup.sh`, documentado no README).
4. **DNS rebinding — desvio (b) verificado contra o SDK v2.3**:
   `build_mcp_server` descarta o Starlette de `streamable_http_app()`, mas
   essa chamada cria o `StreamableHTTPSessionManager` **com**
   `security_settings=transport_security` e o registra em
   `self._session_manager`
   (`mcp/server/lowlevel/server.py:760-771` da instalação do venv); o mount
   usa `server.session_manager` → `StreamableHTTPASGIApp`, e o security
   settings viaja até o `StreamableHTTPServerTransport` por requisição
   (`streamable_http_manager.py:109,196,316` +
   `streamable_http.py:212`). A proteção é, portanto, **real no caminho
   montado**, não apenas no app descartado. Loopbacks sempre permitidos +
   hosts extras via `HANNA_MCP_ALLOWED_HOSTS`.
5. **SSRF de conectores**: validação estrita http/https sem credenciais nem
   fragmento, host obrigatório (`connector.py`, V-07); ausência de allowlist de
   hosts é decisão declarada e justificada (single-user + cadastro explícito
   do dono, RN-029) — aceita como risco residual documentado, não como falha.
6. **Revalidação na execução (V-06/AC-083)**: `runner.py` revalida
   allowlist/habilitação/origem MCP da ferramenta, grant e habilitação do
   servidor no instante da chamada; `max_attempts=1` em ambos os enfileiramentos
   (`proposals.py:652`, `proposal_executor.py:298`) com chaves de idempotência
   distintas e não colidentes (mensagem+ferramenta no detector; request.id no
   executor).
7. **Isolamento de falha (REQ-069/AC-082)**: conector fora do ar/timeout →
   job morre com registro, chat segue (coberto por
   `test_external_tool_flow.py:837,888`).
8. **Rollback/migração**: V014 é aditiva (novas tabelas + colunas nullable +
   cascade), forward-only conforme convenção do repositório; config padrão
   `FALSE` (opt-in duplo). Compose interpola `HANNA_MCP_SERVER_ENABLED`
   (default `false`) e a chave apenas para API/worker que precisam.

**Limites conhecidos aceitos:** sem allowlist de hosts de conector (RN-029);
origens `https://` não aceitas em hosts extras (item 2 da seção 3); escopo de
`hanna_get_conversation` sem filtro de usuário (item 1 da seção 3).

## 7. Conclusão

**Resultado: apto para PR** — sem achados BLOCKER ou REQUIRED. A implementação
cobre integralmente a specification (REQ-061..070, RNF-015/016, RN-027..029,
AC-075..084), os desvios declarados são aderentes e verificados (inclusive o
desvio de montagem contra o código-fonte do SDK), e os controles de segurança
principais (bearer fail-closed, hash de tokens, vault Fernet, redação de
segredos, revalidação na execução, cascata de remoção) foram confirmados
independentemente, com 82 testes executados localmente sem falhas.

Ficam registrados, sem bloqueio: **1 RISK** (escopo de usuário em
`hanna_get_conversation` — defensivo, lativo sob multi-usuário) e **3
SUGGESTION** (origens `https://` em hosts extras; restauração de estado no e2e
de toggle; default de `mcp_tokens.label`). Recomenda-se que o RISK seja
endereçado na próxima iteração ou aceito formalmente como dívida técnica
documentada.

A aprovação do PR permanece como decisão humana registrada no run
(`codeReview`); este relatório não a substitui.
