# Plan Validation — Integrações MCP: servidor e conectores externos

- **Run:** `integracoes-mcp` (`docs/plan/sdd-runs/integracoes-mcp.json`;
  pré-condição da Etapa 3 verificada: `implementationPlan: approved`,
  `planValidation: in_progress` — este documento **não altera o run**)
- **Data:** 2026-12-11
- **Plano:** `docs/domains/hanna/integracoes-mcp/implementation-plan.md`
- **Especificações:** `specification.md` (REQ-061..070, RNF-015/016,
  RN-027..029, AC-075..084, QO-001..003) + `analysis.md` (riscos §5,
  alternativas §6, questões G-01..G-05 §7)
- **Validador:** agente SDD **independente** (somente leitura no código; este
  documento é a única alteração produzida nesta atividade — nenhum código,
  teste, outro documento ou o run foram alterados). As decisões 1-8 da seção 0
  do plano foram aprovadas pelo PO no gate `implementationPlan` (2026-12-11)
  e **não são reabertas aqui como opções**; esta validação avalia
  viabilidade, execução e cobertura.
- **Formato de referência:** precedente
  `docs/domains/hanna/backup-restauracao/plan-validation.md`

## Veredito

**APROVADO COM RESSALVAS.** O plano cobre todos os requisitos/RNFs/regras/ACs
da specification (seção 1), resolve QO-001..003 e G-01..G-05 na seção 0, e as
premissas de código foram verificadas diretamente contra o código-fonte
(seção 2) — são verdadeiras nos pontos essenciais, incluindo a decisão mais
crítica de reuso do `PermissionGuard`/aprovações (decisão 6) e a extensão
aditiva de `tools` (decisão 8). Nenhuma funcionalidade extra fora do escopo
aprovado da spec §3 foi identificada. A verificação externa do SDK
(`mcp` v2 no PyPI, documentação oficial e Migration Guide v1→v2) confirma os
nomes e recursos citados na decisão 4 (`MCPServer`, `@mcp.tool()`, `Client`,
`streamable_http_client`, cliente in-memory para testes, Python ≥3.11,
licença MIT, `mcp>=2,<3` publicado).

**Nenhuma ressalva é ALTA/bloqueante** — nenhuma decisão aprovada é
inviável. Porém, quatro ressalvas exigem correção direcionada no texto do
plano durante os primeiros passos da implementação: V-01 (detalhe do cliente
SDK v2 está errado: `httpx` foi substituído por `httpx2` na v2 — impacto no
pin do passo 1), V-02 ("sem retry automático" de `external_tool_call`
contradiz o default de `max_attempts=3` da fila — precisa fixar
`max_attempts=1` no enqueue), V-03 (montagem do app SDK no FastAPI exige
wiring de `lifespan`/`session_manager` e proteção de DNS rebinding — ausentes
do plano) e V-04 (regressão do default-deny: estender `PROTECTED_PATHS` do
teste de sessão). As demais (V-05..V-09) são ajustes de conteúdo/registro
resolvidos na implementação sem mudança de escopo aprovado.

## 1. Cobertura requisito → passo do plano

| Critério | Passo(s)/decisão do plano | Avaliação |
|----------|---------------------------|-----------|
| REQ-061 (servidor MCP somente leitura, Streamable HTTP, 4 famílias de leitura) | §0 #4; §1 (5 ferramentas + reuso de `MemoryService`/`ConversationService`/`ScheduleService`/`TaskService`); §4 (`server.py`/`tools.py`); §7 passo 3; §6 AC-075/AC-084 | PASS — conjunto inicial de 5 ferramentas cobre memória/conversas/agendamentos/tarefas sem ampliação (spec REQ-061 autoriza refinamento); nomes v2 do SDK conferem (fonte: <https://github.com/modelcontextprotocol/python-sdk>, <https://py.sdk.modelcontextprotocol.io/whats-new/>); detalhes de montagem → V-03 |
| REQ-062 (token bearer gerado/listado/revogado pelo dono; recusa registrada) | §0 #5; §1 (C1: hash SHA-256, exibição 1×; middleware fail-closed); §4 (`McpTokenService`); §7 passos 2-3 | PASS — token só via app (alternativa C3 descartada corretamente); recusa → 401 + auditoria `mcp_request_denied` (§1) |
| REQ-063 (toda chamada registrada; tokens nunca em logs/auditoria/notificações) | §1 (auditoria `mcp_tool_called`/`mcp_request_denied`); §6 AC-077 (varredura de payloads por ausência de token/hash) | PASS — `AuditLogRepository.record` vigente reusado (verificado §2.3) |
| REQ-064 (habilitar/desabilitar pelo dono; padrão de QO-001) | §0 #1 (duas camadas: env + toggle DB); §1 (middleware valida env ∧ DB); §5.2 (settings) | PASS — padrão opt-in duplo coerente com precedente verificado (`settings.py:231,270,308`) |
| REQ-065 (cadastro genérico + guias GitHub/Jira/Figma; ação explícita do dono) | §0 #3 (só first-party); §1 (CRUD conectores + `guides.ts`); §7 passos 4/6 | PASS — conteúdo dos guias precisa dos fatos corretos de endpoint/transporte → V-05 |
| REQ-066 (descoberta de ferramentas + entrada na allowlist com classificação) | §0 #8; §1 (descoberta via SDK `Client`); §4 (`McpConnectorService`); §7 passo 4 | PASS — classificação por annotation com default prudente (`readOnlyHint=true` → CONDICIONADA; demais → PROTEGIDA); nomes de annotation na API Python v2 → V-08 |
| REQ-067 (PermissionGuard vigente: livre/condicionada/protegida + aprovação por operação) | §0 #6; §1 (detector → authorize → job `external_tool_call` / cartão `chat_proposal`); §5.2 (`proposals.py`, `proposal_executor.py`); §7 passo 5 | PASS — reuso ponta a ponta do modelo vigente verificado (§2.1/§2.2); nuance de revalidação na execução → V-06 |
| REQ-068 (credenciais protegidas; nunca em logs/UI após salvas; atualizáveis/removíveis) | §0 #7 (Fernet + chave fora do DB; exibição única; redação); §4 (`McpVault`); §6 AC-081 | **PASS parcial** — proteção e redação cobertas; atualização/remoção de credencial pelo dono sem teste mapeado no §6 → seção 4 |
| REQ-069 (falha de conector não afeta o núcleo) | §1 (timeouts + erro reportado); §3 (linhas "Servidor externo indisponível/lento" e "Embeddings indisponível"); §6 AC-082 | **PASS parcial** — a afirmação "sem retry automático" não é automática na fila `jobs` → **V-02**; timeout lento sem teste dedicado → seção 4 |
| REQ-070 (desabilitar servidores/revogar ferramentas imediatamente) | §0 #8 (cascade `mcp_server_id`); §1 (revogação via `PATCH /tools` vigente); §6 AC-083 | PASS — mecanismo vigente reusado (verificado §2.1); revalidação no momento da execução → V-06; endpoint real é `PATCH /api/v1/tools/{tool_id}/permission` → V-09 |
| RNF-015 (segurança: só token válido; recusas/chamadas auditáveis; sem vazamento de tokens) | §0 #5/#7; §3 (linhas 2-3); §6 AC-077/AC-081 | PASS — bearer fail-closed no mount + vault Fernet + redação + varredura em testes |
| RNF-016 (local-first: exposição somente leitura sob controle do dono) | §0 #1 (opt-in duplo); RN-028 por design (5 ferramentas de leitura); §1 (admin sob cookie) | PASS — nada exposto sem ação do dono |
| RN-027 (mesmo modelo de autonomia para ferramentas externas) | §0 #6/#8; reuso integral de `PermissionGuard.authorize`/`confirm_approval` + `ApprovalService` | PASS — verificado que os contratos existem e se comportam como o plano assume (§2.1) |
| RN-028 (servidor somente leitura) | §1 (conjunto fechado de 5 ferramentas); §6 AC-084 (assert de que `tools/list` contém exatamente o conjunto de leitura) | PASS — restrição testável |
| RN-029 (nenhum servidor externo sem cadastro explícito) | §1 (CRUD só por rota admin autenticada; sem descoberta automática); §7 passo 4 | PASS — não há job de descoberta periódica nem auto-cadastro no plano |
| AC-075..AC-084 | §6 (mapeamento completo critério→teste, todos os 10) | PASS com lacunas de cenário → seção 4 |
| QO-001 (default do servidor) | §0 #1 | PASS — desabilitado em duas camadas (responde QO-001 conforme recomendação da spec) |
| QO-002 (escopo de rede) | §0 #2 | PASS — sem porta/serviço novo; exposição = exposição da API (`127.0.0.1:8001` hoje, verificado `docker-compose.yml:63`); LAN só por mudança documentada |
| QO-003 (quais servidores nos guias) | §0 #3 | PASS quanto ao princípio (só first-party); fatos de endpoint/transporte dos três guias → **V-05** |

**Funcionalidade extra:** nenhuma identificada. Admin de tokens/config,
conectores, guias e página `/mcp` decorrem diretamente da spec §3.1; a
decisão de **não** notificar falha de conector (§3, última linha) é
redução de escopo registrada para aceite do PO (§8), não acréscimo. Nada
fora da spec §3.

## 2. Verificação das premissas de código (contra o código-fonte)

Verificadas diretamente no código em 2026-12-11 (leitura somente). Fatos
observados separados das avaliações.

### 2.1 Permissões, aprovações e propostas (base do reuso — decisões 6/8)

- **`features/permissions/service.py`**: `PERMISSION_LEVELS = {LIVRE,
  CONDICIONADA, PROTEGIDA}` (`:35`); `authorize` (`:98-141`) — ferramenta
  inexistente/desabilitada → deny + auditoria `tool_not_in_allowlist`
  (`:109-114`); sem grant → deny + auditoria `permission_not_granted`
  (`:116-123`); PROTEGIDA → `approvals.create_request` +
  `ApprovalRequiredError` (`:125-134`); CONDICIONADA → atividade
  `autonomia_condicionada` (`:136-137`, `_log_conditional` `:162-178`).
  `confirm_approval` (`:143-160`) **revalida apenas a aprovação** via
  `ApprovalService.validate_use` — **não** re-checa allowlist/revogação/
  habilitação no momento da borda. `ToolService.update_permission`
  (`:223-252`) / `revoke_permission` (`:254-272`). Premissas do plano
  (reuso integral): **VERDADEIRAS**; a ausência de revalidação de grant em
  `confirm_approval` importa para REQ-070 → V-06.
- **`features/approvals/service.py`**: `DEFAULT_APPROVAL_TTL = 15min`
  (`:33`); `create_request(operation, payload)` (`:66`); `validate_use`
  rejeita operação divergente (`:152-177`, código `approval_operation_mismatch`
  `:173-177`); tratamento especial de `chat_proposal` em `_decide` (`:194`).
  A operação `chat_proposal` é **carrier livre**: `approval_requests.operation`
  é `TEXT` sem constraint (`V007__approvals_tools.sql:5`). Decisão 6
  (operação `chat_proposal` com `payload.action_type=ferramenta_externa`):
  **VIÁVEL** no schema vigente.
- **`features/chat/proposal_executor.py`**: `_dispatch` trata exatamente 4
  ações fixas — `criar_agendamento` (`:154`), `criar_tarefa` (`:178`),
  `cadastrar_site` (`:188`), `consultar_site` (`:195`) (premissa da Análise
  §3.3 e do plano: **VERDADEIRA** — não há caminho para ferramentas externas
  hoje); varredura de propostas APROVADA com `operation=chat_proposal`
  (`:98-108`); `ApprovalService.validate_use` na borda (`:127-129`) — o
  executor usa `validate_use` diretamente, **não** `guard.confirm_approval`
  (nuance registrada em V-06); falha → `_record_failure` com atividade FALHOU
  + mensagem no chat (`:300-343`); sucesso → mensagem do assistente +
  auditoria (`:261-298`). Padrão de precedência `chat_consult`/
  `consult_runner` citado pela decisão 6: **real** (handler registrado em
  `worker/__main__.py:349`).
- **`features/chat/proposals.py`**: `CHAT_PROPOSAL_OPERATION = "chat_proposal"`
  (`:47`); `CHAT_PROPOSAL_TTL = 24h` (`:59`); `PROPOSAL_ACTION_TYPES` é
  `frozenset` fechada (`:68`) — a adição de `ferramenta_externa` exige
  alterar essa constante (o plano prevê o branch; a constante fica implícita).
- **`features/permissions/router.py`**: prefixo `/tools` (`:23`); `GET ""`
  (`:53`) e `PATCH "/{tool_id}/permission"` (`:72`) — o endpoint de ajuste de
  permissão citado como "PATCH /tools" no plano é, na verdade,
  `PATCH /api/v1/tools/{tool_id}/permission` (V-09).

### 2.2 Superfície HTTP e default-deny (decisão 5)

- **`features/auth/middleware.py`**: `PUBLIC_PATHS` frozenset com 6 paths
  (`:22-31`); path listado **passa direto** (`:57-60`); fora → exige cookie,
  401 `session_required` (`:35`, `:62-70`). O match é de **path exato** (sem
  prefixo) — portanto adicionar `"/mcp"` dispensa exatamente `/mcp` e não
  abre superfície adicional; `/mcp/` (com barra) continuaria exigindo cookie.
  Decisão 5 ("dispensação de cookie" sem alterar `AuthMiddleware`):
  **VIÁVEL**. A autenticação bearer fica toda no mount dedicado — coerente
  com a Análise §4.
- **`main.py`**: ordem de empilhamento RequestId → CORS → Auth (`:354-372`;
  comentário em código confirma); routers com prefixo `/api/v1` (`:382` e
  vizinhos). O mount `/mcp` ficará sujeito ao `AuthMiddleware` — por isso a
  dispensação em `PUBLIC_PATHS` é necessária e o bearer precisa viver **no
  mount**, como o plano define. **VERDADEIRO**.
- **Regressão**: `tests/integration/test_session_required.py:14-31` mantém
  `PROTECTED_PATHS` com as rotas admin existentes (`/api/v1/tools`,
  `/api/v1/backups` etc.). O plano **não** menciona estender essa lista com
  `/api/v1/mcp/*` — V-04.

### 2.3 Jobs, worker e contratos reusados

- **`features/jobs/service.py`**: `default_max_attempts=3` (`:32`), retry base
  5 s (`:33`); `enqueue(max_attempts=None)` aceita override (`:49`, aplicado
  em `:83` como `max_attempts or self._default_max_attempts`);
  `handle_failure` reexecuta com backoff até `max_attempts` → `DEAD` +
  auditoria (`:97-120`). **`settings.py:214`**:
  `worker_job_max_attempts` default **3**. **`V009__jobs_audit.sql`**: coluna
  `jobs.max_attempts INTEGER NOT NULL DEFAULT 3`. Fato crítico: um job
  `external_tool_call` enfileirado **sem** `max_attempts=1` seria
  reexecutado automaticamente — contradiz o "sem retry automático" do plano
  → **V-02**. Precedente existente de correção: `backup/service.py:62,146,167`
  (`_RESTORE_MAX_ATTEMPTS = 1` no enqueue) e comentário em
  `worker/__main__.py:353-354` ("max_attempts=1 no enqueue (V-03) — falha vai
  a DEAD sem retry automático"). Os enqueues atuais de chat
  (`chat/service.py:217`, `proposal_executor.py:247`, `proposals.py:497`) não
  passam `max_attempts` (default 3).
- **`worker/poller.py`**: handlers executados **sequencialmente**
  (`:63-66`); handler ausente → `LookupError` → `handle_failure` → retry até
  `DEAD` (`:68-76`). Conector lento bloqueia a fila durante o timeout — o
  plano registra isso na tabela de riscos (§3, linha "Job `external_tool_call`
  bloqueado por restore longo"): **coerente com o código**.
- **`worker/__main__.py`**: dicionário `handlers` com os 5 kinds vigentes
  (`:344-350`) + condicionais (`:351-356`); `default_max_attempts` vem de
  settings (`:158`); poller com `poll_interval_seconds`
  (`worker_poll_interval_seconds` default 1.0 s — `settings.py:207-212`).
  Registro do novo handler `external_tool_call`: padrão estabelecido,
  **VIÁVEL**.
- **Migrations**: última é `v013` (`migrations/versions/` — `v001..v013` +
  `sql/V001..V013`); `V014` como próxima é **correto** (confirmado por listagem
  do diretório). `V007__approvals_tools.sql`: `tools.name` é
  `TEXT NOT NULL UNIQUE` (`:18`) — **sem limite de comprimento**, o slug
  `<server>__<tool>` cabe e a colisão entre servidores é resolvida pelo slug;
  `tool_permissions.tool_id REFERENCES tools ON DELETE CASCADE` (`:26`) e
  `tool_executions.tool_id REFERENCES tools ON DELETE CASCADE` (`:37`) — a
  remoção de um servidor (cascade de `tools.mcp_server_id`, decisão 8) apaga
  tools, grants **e histórico de execuções** dessas ferramentas
  (`audit_logs` sobrevive, tabela separa em V009). Decisão 8: **VIÁVEL**
  (consequência registrada em V-08).
- **Contratos reusados** (todos verificados): `ActivityService.start/
  complete/fail` (`activities/service.py:48-71`); `AuditLogRepository.record`
  (`activities/repository.py:207`); `NotificationService.notify(kind,
  message)` (`notifications/service.py:24`) — o plano decide **não** usar
  notificação em falha de conector (decisão de escopo registrada no §3 do
  plano e no §8); `MemoryService.search`, `ConversationService`,
  `ScheduleService`, `TaskService` conforme Análise §3.5 (linhas citadas na
  Analysis, não re-lidas aqui).

### 2.4 Configuração, dependências e infra

- **`settings.py`**: padrão opt-in com precedente — `external_enabled`
  (`:231`), `schedules_enabled` (`:270`, "opt-in; False por padrão"),
  `backup_enabled` (`:308-313`). Envs com prefixo `HANNA_` (Análise §3.6).
  Decisão 1 (`HANNA_MCP_SERVER_ENABLED=false` + toggle DB): **aderente** ao
  padrão vigente.
- **`app/back/pyproject.toml`**: `requires-python = ">=3.12"` (`:5`) —
  atende ao piso Python ≥3.11 do SDK v2 (premissa da decisão 4:
  **VERDADEIRA**); dependências atuais **sem** `mcp` e **sem**
  `cryptography` (a adição é prevista no §5.2); `httpx>=0.27` presente para
  inferência — relevante para V-01 (a v2 do SDK usa `httpx2`, não `httpx`).
- **`app/back/Dockerfile`**: `FROM python:3.12-slim` (`:4`) — compatível.
- **`docker-compose.yml`**: API publica `127.0.0.1:8001:8000` (`:63`) —
  premissa da decisão 2 (loopback por default): **VERDADEIRA**; o plano
  adiciona as duas envs ao compose (§5.2): padrão já usado para outras envs.
- **`scripts/backup.sh`**: `redact_config` (`:95-98`) redige nomes de chave
  casando `PASSWORD|SECRET|TOKEN|KEY|PASSPHRASE|PRIVATE|CREDENTIAL|
  DATABASE_URL|DSN` (`:97`) — **`HANNA_MCP_CREDENTIAL_KEY` é coberto** (casa
  `KEY` e `CREDENTIAL`). Afirmação da decisão 7 sobre a sinergia com backup:
  **VERDADEIRA**.
- **Front**: `SHELL_NAV_ITEMS` em `components/shell/nav-items.ts:22` (padrão
  para o item `/mcp`: **VERDADEIRO**); páginas em `src/app/(shell)/<feature>/`
  (existem 12 features — padrão para `(shell)/mcp/page.tsx`: aderente);
  e2e Playwright em `app/front/tests/e2e/<feature>/<nome>.spec.ts` (ex.:
  `tests/e2e/backup/backup.spec.ts`) — **o plano desta vez usa o caminho
  correto** (`app/front/tests/e2e/mcp/mcp.spec.ts`); `features/<x>/<x>.api.ts`
  é padrão real (Análise §3.9). Baseline de testes: `pytest --collect-only`
  coletou **466** testes em 2026-12-11 — o número citado no §3 do plano está
  correto.

### 2.5 Verificação externa do SDK e das fontes citadas (decisões 3/4)

- **PyPI `mcp`**: versão 2.x publicada (2.3.0 na verificação), licença **MIT**,
  classificadores Python 3.10-3.14; documentação em
  <https://py.sdk.modelcontextprotocol.io/> (fonte: <https://pypi.org/pypi/mcp/json>).
  Pin `mcp>=2,<3` é executável.
- **Nomes da API v2** (Migration Guide oficial,
  <https://py.sdk.modelcontextprotocol.io/migration/>): `FastMCP` foi
  **renomeado para `MCPServer`** (import `mcp.server.mcpserver`); `@mcp.tool()`
  mantido; `Client` de primeira classe; `streamablehttp_client` (alias v1)
  **removido** — o nome vigente no cliente é `streamable_http_client`
  (`mcp.client.streamable_http`). O plano usa exatamente os nomes v2
  (`MCPServer`, `Client`, `streamable_http_client`): **CORRETOS**.
- **Montagem em app existente**: `mcp.streamable_http_app()` montada via
  `Mount` funciona em Starlette/FastAPI, **mas** o lifespan do sub-app montado
  nunca roda — o app host precisa entrar em `mcp.session_manager.run()` no
  próprio lifespan, senão toda requisição falha com "Task group is not
  initialized" (Migration Guide, seção "Transport parameters moved off the
  MCPServer constructor"/"Add to an existing app"). Além disso, a proteção
  contra DNS rebinding é **autoativada** para hosts `127.0.0.1/localhost/::1`
  e rejeita `Host` fora do allowlist com **421** (mesma fonte). Nenhum dos
  dois pontos aparece no plano → **V-03**.
- **Dependências da v2** (Migration Guide, tabela "Dependency floors"):
  `httpx` e `httpx-sse` **removidos**, substituídos por **`httpx2` >=2.5.0**
  (obrigatória); novas dependências obrigatórias `opentelemetry-api >=1.28`
  e `mcp-types` (pin exato à versão do SDK); pisos elevados de `anyio`,
  `pydantic`, `typing-extensions` (e `sse-starlette` 1.x→3.x, irrelevante
  aqui). A decisão 4 descreve o cliente como "`streamable_http_client` com
  `httpx` AsyncClient próprio" — na v2 o `http_client` precisa ser
  `httpx2.AsyncClient`; o `httpx` 0.x do projeto não serve → **V-01**.
- **Cliente in-memory para testes** (recurso citado na decisão 4): a
  Migration Guide lista "test against in-memory server/client pairs —
  Testing utilities" como surface de teste da v2 (<https://py.sdk.modelcontextprotocol.io/migration/>):
  **confirmado em linhas gerais**; o nome exato da utility deve ser
  conferido na implementação (passo 1).
- **Annotations** (decisão 8): o protocolo define `readOnlyHint`/
  `destructiveHint`/`idempotentHint`/`openWorldHint` em `tools/list`; a
  documentação v2 do SDK usa o kwarg Python `ToolAnnotations(read_only_hint=True, ...)`
  (snake_case — campos renomeados de camelCase na v2; fonte:
  <https://py.sdk.modelcontextprotocol.io/servers/tools/>, seção "Names,
  titles, and annotations"). A classificação por annotation é viável; o
  código deve ler o tipo v2 → nota em V-08.
- **QO-003 / decisão 3 — fatos dos três servidores** (verificação web
  2026-12-11):
  - **GitHub**: o repositório open-source `github/github-mcp-server` opera
    **stdio** (container local com `GITHUB_PERSONAL_ACCESS_TOKEN`); a opção
    **HTTP é o servidor remoto hospedado** `https://api.githubcopilot.com/mcp/`
    (Streamable HTTP; bearer PAT ou OAuth; sufixo `/readonly` disponível)
    (fontes: <https://github.com/github/github-mcp-server>,
    <https://docs.github.com/copilot/customizing-copilot/extending-copilot-chat-with-mcp>).
    O container local (stdio) **não** é compatível com o conector v1 (só
    Streamable HTTP, limite do §3 do plano) — o guia deve apontar o remoto
    hospedado → **V-05**.
  - **Jira/Atlassian**: Remote MCP Server oficial em `https://mcp.atlassian.com/v1/mcp`
    (Streamable HTTP); o endpoint legado `/v1/sse` foi **descontinuado em
    2026-06-30** (já expirado nesta data); autenticação OAuth 2.1 ou API
    token via **Basic** (email + token) (fontes:
    <https://www.apitracker.io/mcp-guides/atlassian-mcp>,
    <https://subagentic.ai/howtos/atlassian-mcp-http-sse-deprecation-migrate-streamable-http>).
    O modelo de credencial de string única do plano precisa comportar o
    formato Basic → **V-05**.
  - **Figma**: Dev Mode MCP Server oficial é **local** (app desktop Figma)
    em `http://127.0.0.1:3845/mcp` (Streamable HTTP, **sem autenticação**),
    exigindo o app desktop aberto na mesma máquina (fontes:
    <https://developers.figma.com/docs/figma-mcp-server/local-server-installation>,
    <https://deepwiki.com/figma/mcp-server-guide/3.2-local-desktop-server-setup>).
    Com a API em contêiner, o acesso exige `host.docker.internal`/rede do
    host → detalhe de guia/documentação → **V-05**.
  - Conclusão para QO-003: **nenhum dos três-alvos é stdio-only no caminho
    HTTP** — todos são alcançáveis via Streamable HTTP, sem conflito com o
    limite I1 do plano; os ajustes são de conteúdo dos guias.

## 3. Cobertura dos riscos da análise (§5) e riscos novos

| Risco (analysis §5) | Cobertura no plano |
|---------------------|--------------------|
| 1 — Prompt injection via resultados de ferramentas externas (alta) | Coberto — §3 linha 1: defaults prudentes por annotation, sanitização de schema, resultados como dados, `confirm_approval` na borda; revisão `sdd-security |
| 2 — Abertura indevida do default-deny (alta) | Coberto — §3 linha 2: middleware bearer fail-closed + `test_mcp_guard.py`; complemento necessário: `PROTECTED_PATHS` do teste de sessão (V-04) |
| 3 — Sem precedente de armazenamento de credenciais (alta) | Coberto — decisão 7 (Fernet + chave fora do DB + exibição única + redação); verificado que `backup.sh` redige a env (§2.4) |
| 4 — Colisão de nomes / grants órfãos (média) | Coberto — §0 #8 (slug + cascade) + §3 linha 4 (teste de convenção e de remoção) |
| 5 — Dependência nova: licença/maturidade/supply chain (média) | Coberto em princípio — §3 linha 5 (pins + `sdd-vulnerability`/`sdd-license-compliance` antes do uso; MIT confirmado na fonte §2.5); detalhe técnico do cliente v2 → V-01 |
| 6 — Regressão no fluxo de chat/propostas (média) | Coberto — §3 linha 6 (branches aditivos + baseline 466, número verificado §2.4) |
| 7 — Servidor externo indisponível degradando o chat (baixa) | Coberto — §3 linha 8 (timeouts + erro reportado + teste); mas "sem retry automático" exige fixação explícita → **V-02** |
| 8 — Exposição acidental fora do loopback (média) | Coberto — decisão 2 + §3 linha 7 (LAN só por mudança documentada no compose) |

O plano cobre ainda riscos que a Análise não listou (embeddings indisponível,
bloqueio da fila por restore longo, dump de backup com credencial
criptografada, ausência de notificação de falha) — cobertura adicional
aceitável, sem funcionalidade extra.

**Riscos novos identificados por esta validação e não cobertos pelo plano:**

1. **Retry automático de `external_tool_call`** (V-02) — a fila reexecuta por
   default; chamadas externas podem ter efeitos colaterais (ferramentas
   importadas não-readonly executam com aprovação, e ferramentas LIVRE podem
   escrever no serviço de destino); reexecução automática duplicaria o efeito.
2. **Wiring de lifespan/session_manager e DNS rebinding no mount** (V-03) —
   falha de runtime ("Task group is not initialized") ou 421 se não tratado.
3. **SSRF/validação de URL no cadastro de conectores** (V-07) — a Análise
   §3.8/§8 aponta `normalize_url` reusável e deixa "allowlist de hosts a
   critério do plano"; o plano é omisso.
4. **Revalidação de grant/habilitação na execução** (V-06) — revogação entre
   aprovação e execução não é coberta por `confirm_approval`.

## 4. Testes: mapeamento AC → teste e cenários faltantes

O §6 do plano mapeia **todos** os ACs (075-084) para unit/integrado/e2e e
cita apenas caminhos aderentes ao layout real: `tests/unit/` e
`tests/integration/` existem em `app/back/tests/`; o e2e
`app/front/tests/e2e/mcp/mcp.spec.ts` segue o padrão
`tests/e2e/<feature>/<nome>.spec.ts` (confirmado com `tests/e2e/backup/`);
o baseline "466" foi verificado (§2.4). Cenários **ausentes** do mapeamento:

1. **`max_attempts=1` do job `external_tool_call`** (V-02): teste afirmando
   que falha do conector vai a `DEAD`/erro **sem reexecução** (o teste do
   AC-082 cita "sem retry automático" mas nada garante o mecanismo).
2. **Credencial inválida no conector** (servidor remoto responde 401): erro
   reportado ao agente + auditoria, sem retry e sem vazar a credencial.
3. **Conector lento/timeout**: ferramenta excede o timeout → erro gracioso +
   registro (citado na tabela de riscos do §3, sem teste dedicado).
4. **Revogação/desabilitação entre aprovação e execução** (V-06): proposta
   PROTEGIDA aprovada, dono revoga o grant/desabilita o servidor antes do
   dispatch → a chamada **não** executa.
5. **Atualização e remoção de credencial pelo dono** (REQ-068 "pode
   atualizá-las e removê-las"): o mapeamento do AC-081 cobre vault + exibição
   única, mas não os endpoints de update/remove.
6. **Colisão de slug**: dois servidores com a mesma ferramenta importada →
   nomes distintos (`srv1__get_x` / `srv2__get_x`) e importação bem-sucedida.
7. **URL inválida/SSRF-like no cadastro** (V-07, se a validação for
   adotada): recusa com mensagem clara.
8. **Token revogado em sessão ativa** (REQ-062/AC-076): revogação imediatamente
   após emissão → próxima requisição 401 (implícito no AC-076; vale explicitar
   como cenário de integração).

## 5. Ressalvas

### V-01 — Detalhe do cliente SDK v2 está errado: `httpx` foi substituído por `httpx2` (MÉDIA — corrigir no passo 1, antes de fixar pins)

**Fatos:** a decisão 4 descreve "cliente via `Client` +
`streamable_http_client` com `httpx` AsyncClient próprio (bearer)" e o §5.2
adiciona `mcp>=2,<3` sem mencionar `httpx2`. O Migration Guide oficial da v2
(<https://py.sdk.modelcontextprotocol.io/migration/>, seção "httpx and
httpx-sse replaced by httpx2") registra: `httpx` e `httpx-sse` foram
**removidos** das dependências da v2; a nova dependência obrigatória é
`httpx2 >=2.5.0`; o `http_client` pré-construído entregue a
`streamable_http_client` deve ser `httpx2.AsyncClient` (os kwargs são
mantidos, os tipos não). O projeto hoje pin `httpx>=0.27` para inferência
(`app/back/pyproject.toml`) — pacote diferente e incompatível com a API v2.
A v2 também adiciona dependências obrigatórias novas (`opentelemetry-api
>=1.28`, `mcp-types` com pin exato à versão do SDK) e eleva pisos de
`anyio`/`pydantic`. A afirmação do §3 do plano sobre "timeouts padrão do SDK
(30 s connect / 300 s read)" não foi verificável na documentação v2 e deve
ser confirmada na implementação.

**Avaliação:** a decisão de usar o SDK v2 permanece válida (é decisão do PO
aprovada); o que está incorreto é o detalhe de construção do cliente. Um
implementador que seguir o plano literalmente esbarra em erro de tipos/import
já no passo 1 e pode subestimar o conjunto de dependências transitivas
(`opentelemetry-api`, `mcp-types`) na avaliação `sdd-vulnerability`/
`sdd-license-compliance`.

**Recomendação:** corrigir no plano (decisão 4 + §3 linha 5 + §5.2): cliente
com `httpx2.AsyncClient`; avaliar `httpx2`, `opentelemetry-api` e
`mcp-types` junto com `mcp`/`cryptography`; confirmar os timeouts efetivos do
cliente v2 na implementação.

### V-02 — "Sem retry automático" de `external_tool_call` contradiz o default da fila (MÉDIA — exige fixação explícita no plano)

**Fatos:** `JobService` usa `default_max_attempts=3`
(`features/jobs/service.py:32,83`), `settings.worker_job_max_attempts`
default 3 (`config/settings.py:214`) e a coluna `jobs.max_attempts` default 3
(`V009__jobs_audit.sql`); `handle_failure` reexecuta com backoff até esgotar
(`jobs/service.py:97-120`). Os enqueues existentes de chat não passam
`max_attempts` (`chat/service.py:217`). O plano afirma "sem retry automático"
(§1 e §3) e o teste do AC-082 o afirma, mas **nenhum ponto do plano fixa
`max_attempts=1` no enqueue** do novo job. O precedente de correção existe e
está documentado em código: `backup/service.py:62,146,167`
(`_RESTORE_MAX_ATTEMPTS = 1`) e `worker/__main__.py:353-354`.

**Avaliação:** sem a fixação, uma chamada externa que falha (rede, 5xx,
timeout) seria **reexecutada automaticamente** — duplicando efeitos no
servidor de destino quando a ferramenta escrita no destino (ferramentas
importadas não-readonly são o caso padrão PROTEGIDA, mas LIVRE executa sem
cartão) e contrariando o AC-082 como testado. A afirmação do plano é
incompatível com o mecanismo vigente por omissão.

**Recomendação:** registrar no plano (decisão 6/§1/§5.2) que o enqueue de
`external_tool_call` usa `max_attempts=1` (falha → erro ao agente +
auditoria, sem reexecução), com teste dedicado cobrindo a ausência de retry.

### V-03 — Montagem do app SDK no FastAPI: lifespan/`session_manager` e proteção de DNS rebinding ausentes do plano (MÉDIA — corrigir no passo 3)

**Fatos:** o Migration Guide v2 (<https://py.sdk.modelcontextprotocol.io/migration/>,
seções de transporte/mount) documenta: (a) ao montar
`mcp.streamable_http_app()` em um app host (Starlette/FastAPI), o **lifespan
do sub-app montado nunca roda** — o app host precisa entrar em
`mcp.session_manager.run()` no próprio lifespan, sem o que "every request to
the mounted path fails with RuntimeError: Task group is not initialized";
(b) a proteção contra DNS rebinding é **autoativada** quando o host é
`127.0.0.1/localhost/::1` (default das app factories) e requisições com
`Host` fora do allowlist são rejeitadas com **421 Invalid Host header**,
exigindo `transport_security=TransportSecuritySettings(...)` para servir
outro hostname. O plano (§5.2, `main.py`) descreve apenas "montar app Stream
able HTTP do SDK em `/mcp` envolto pelo middleware bearer". A API é publicada
em `127.0.0.1:8001:8000` (`docker-compose.yml:63`) — o padrão `localhost:*`
entra no allowlist automático, mas qualquer acesso por outro hostname (LAN,
proxy) esbarra no 421.

**Avaliação:** não é um problema de decisão (a montagem na API existente está
aprovada e é viável), mas são duas condições de execução que, se omitidas,
produzem falha em runtime ou recusa 421 em cenários legítimos de acesso. O
guia de LAN do README (§5.2) precisa mencionar `transport_security` junto
com o mapeamento de porta.

**Recomendação:** acrescentar ao §5.2 (`main.py` + README): wiring do
`session_manager` no lifespan da API; configuração de `transport_security`
para o cenário LAN (QO-002/decisão 2); teste de integração montando o app
real (não só o servidor isolado) cobre o wiring.

### V-04 — Regressão do default-deny: estender `PROTECTED_PATHS` do teste de sessão (BAIXA — correção localizada)

**Fatos:** a decisão 5 adiciona `/mcp` a `PUBLIC_PATHS`
(`features/auth/middleware.py:22-31`) com match de path **exato** (`:57-60`).
O plano prevê `test_mcp_guard.py` para a superfície `/mcp`, mas **não**
previs a extensão de `tests/integration/test_session_required.py:14-31`
(`PROTECTED_PATHS`) com as novas rotas admin `/api/v1/mcp/*` — que devem
continuar exigindo cookie. O precedente de backup fez exatamente isso.

**Avaliação:** sem a extensão, o teste de regressão do default-deny (AC-017)
não cobre a nova superfície admin; o risco de regressão é baixo (rotas novas
não estão na lista de públicos), mas o guard existe precisamente para
impedir regressões silenciosas.

**Recomendação:** acrescentar ao §6 do plano a extensão de
`PROTECTED_PATHS` com `/api/v1/mcp` (e cobrir, no guard, que `/mcp` **não**
responde sem token mesmo com o path dispensado — já previsto).

### V-05 — Fatos dos guias GitHub/Jira/Figma (QO-003/decisão 3) precisam de correção de conteúdo (BAIXA — conteúdo de `guides.ts`)

**Fatos (verificação §2.5):** (a) GitHub — o servidor open-source
`github/github-mcp-server` é **stdio** (container local); o caminho HTTP é o
remoto hospedado `https://api.githubcopilot.com/mcp/` (bearer PAT/OAuth;
`/readonly` disponível) — a decisão 3 admite "container local", que é
**incompatível** com o conector v1 (só Streamable HTTP, limite I1); (b)
Atlassian/Jira — endpoint Streamable HTTP oficial
`https://mcp.atlassian.com/v1/mcp`; o legado `/v1/sse` foi descontinuado em
2026-06-30 (já expirado); auth OAuth 2.1 ou API token via **Basic**
(email:token) — o modelo de credencial de string única precisa comportar
esse formato; (c) Figma — Dev Mode MCP Server é local (app desktop) em
`http://127.0.0.1:3845/mcp`, sem auth, exigindo o app na mesma máquina (API
em contêiner → `host.docker.internal`).

**Avaliação:** nenhum alvo é stdio-only no caminho HTTP — QO-003 não conflita
com o limite do plano. Mas os guias (conteúdo próprio da HANNA, `guides.ts`)
precisam citar os endpoints corretos; repetir "container local" para o
GitHub induziria o dono a configurar algo que o conector não alcança.

**Recomendação:** ajustar o conteúdo dos guias na implementação (passo 6)
conforme os fatos acima; registrar no README a nota de rede do Figma.

### V-06 — "confirm_approval na borda" não revalida grant/habilitação; revalidação na execução precisa ser explícita (BAIXA — registro no plano + teste)

**Fatos:** `PermissionGuard.confirm_approval` (`permissions/service.py:143-160`)
revalida **apenas** a aprovação (via `ApprovalService.validate_use`). O
`ProposalExecutor` atual usa `validate_use` diretamente na borda
(`proposal_executor.py:127-129`). Nada no mecanismo vigente re-checa
allowlist/grant/habilitação do servidor no instante da execução de um job já
enfileirado/aprovado.

**Avaliação:** REQ-070/AC-083 exigem que ferramenta revogada/servidor
desabilitado "deixe de ser disponibilizado/executado imediatamente". Entre a
aprovação (ou o authorize do LIVRE) e a execução do job pode haver revogação.
O runner `external_tool_call` precisa re-checar (ferramenta habilitada +
grant vigente + servidor habilitado) antes de chamar o conector — o teste do
AC-083 ("servidor desabilitado → ferramentas param de ser
disponibilizadas/executadas") sugere essa intenção, mas o plano não a
explicita.

**Recomendação:** registrar no §5.2 (`runner.py`) que a execução revalida
allowlist/grant/servidor no instante da chamada (reuso de
`PermissionGuard.authorize` ou consulta equivalente) e acrescentar o cenário
"revogado entre aprovação e execução" aos testes (seção 4, item 4).

### V-07 — Validação de URL/SSRF no cadastro de conectores não tratada (BAIXA — decisão a registrar no plano)

**Fatos:** a Análise §3.8/§8 registra utilitário `normalize_url` reusável
(`features/chat/proposals.py:460-470`) e coloca "allowlist de hosts de
conectores (se aplicável) a critério do plano". O plano não menciona
validação de URL nem SSRF para `mcp_servers.url` em nenhum ponto.

**Avaliação:** app single-user local reduz a severidade (o cadastro é ação
explícita do dono — RN-029), mas um URL de cadastro pode apontar para
serviços internos da rede do host (metadados de cloud, admin panels). A
decisão deve ser explícita: validar a URL com o utilitário vigente e/ou
restringir esquemas (http/https) — e registrar a decisão, mesmo que seja
"sem allowlist de hosts, justificado por single-user".

**Recomendação:** registrar no plano (decisão 8 ou §5.2 `repository/service`)
a validação de URL adotada; cobrir com teste o caso de URL inválida.

### V-08 — Fatos de schema favoráveis à decisão 8, com uma consequência a registrar (INFORMATIVA)

Verificado: `tools.name` é `TEXT NOT NULL UNIQUE` **sem limite de
comprimento** (`V007__approvals_tools.sql:18`) — o slug `<server>__<tool>`
cabe e resolve colisão entre servidores; `approval_requests.operation` é
`TEXT` sem constraint (`:5`) — `chat_proposal` é carrier livre; FKs
`tool_permissions`/`tool_executions` → `tools` são `ON DELETE CASCADE`
(`:26`, `:37`) — a remoção de um servidor apaga **também o histórico de
execuções** das ferramentas importadas (`audit_logs` sobrevive). Consequência
aceitável, mas deve ser conhecida pelo dono (o histórico de chamadas those
tools permanece em `audit_logs`). Nota adicional: na API Python v2 os
annotations seguem snake_case (`read_only_hint` — fonte §2.5); a
classificação por annotation deve ler o tipo v2.

### V-09 — Nomes/paths citados no plano: ajustes cosméticos (INFORMATIVA)

- "PATCH /tools vigente" (decisão 8/§1) é, na implementação,
  `PATCH /api/v1/tools/{tool_id}/permission` (`permissions/router.py:23,72`)
  — alinhar a nomenclatura no front (`mcp.api.ts`) para não induzir endpoint
  inexistente.
- Baseline "466" verificado (`pytest --collect-only`, 2026-12-11): correto.
- Caminhos de teste novos (§5.1) aderentes ao layout real (`tests/unit/`,
  `tests/integration/`, `app/front/tests/e2e/mcp/`): corretos.
- O nome exato da utility de teste in-memory do SDK v2 deve ser confirmado na
  implementação (a documentação garante a existência da surface — fonte
  Migration Guide, "Testing utilities").

## 6. Decisões e pendências

- **Decisões da seção 0 avaliadas (viabilidade/execução/cobertura — não
  reabertas):** decisões 1 (opt-in duplo), 2 (mount na API), 5 (dispensação
  de cookie + bearer fail-closed), 7 (Fernet fora do DB) e 8 (extensão aditiva
  de `tools`) são **viáveis** conforme a seção 2. A decisão 4 (SDK v2) é
  viável e os nomes citados estão corretos, mas o detalhe do cliente
  (`httpx` → `httpx2`) requer correção (V-01). A decisão 6 (fluxo de
  propostas) é viável e cumpre RN-027 ponta a ponta, com as fixações de
  V-02 (retry) e V-06 (revalidação na execução). A decisão 3 (QO-003) mantém
  o princípio first-party válido; o conteúdo dos guias precisa dos fatos de
  V-05.
- **Pendências que exigem revisão direcionada do plano (sem reabrir
  decisões):** V-01 (passo 1 — pins/dependências) e V-02 (decisão 6 —
  `max_attempts=1`). Recomenda-se incorporá-las ao texto antes do passo 1 da
  ordem de implementação; V-03/V-04 no passo 3.
- **Pendências resolvidas durante a implementação (sem mudança de escopo):**
  V-05..V-09.
- **Não há questão funcional nova** introduzida por esta validação; nenhum
  ponto contradiz a specification. A ausência de notificação in-app em falha
  de conector permanece como registro de aceite do PO (§8 do plano).

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-11 | Validação do plano (Etapa 3): veredito APROVADO COM RESSALVAS (V-01..V-09); premissas verificadas contra o código-fonte e contra a documentação oficial do SDK `mcp` v2/PyPI; V-01/V-02 exigem correção antes do passo 1 da implementação | Agente SDD (validador independente) |
