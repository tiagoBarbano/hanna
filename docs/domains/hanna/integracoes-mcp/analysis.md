# Analysis — `Integrações MCP: servidor e conectores externos`

> **Domínio:** `hanna` • **Feature:** `integracoes-mcp`
> **Specification:** `docs/domains/hanna/integracoes-mcp/specification.md`
> **Run SDD:** `docs/plan/sdd-runs/integracoes-mcp.json`
>
> A Analysis mapeia a specification aprovada contra o sistema existente.
> Não duplica, não altera e não cria requisitos. Separe fatos observados
> de interpretações.

---

## 1. Referência à Specification

Critérios aprovados cobertos: **REQ-061..070, RNF-015/016, RN-027..029,
AC-075..084** (`docs/domains/hanna/integracoes-mcp/specification.md`,
aprovada pelo PO em 2026-12-10, gate `specification` do run
`integracoes-mcp`). Reusados sem redefinição: REQ-004, REQ-005, REQ-009,
REQ-014, RN-001..004, RN-008 (MVP).

## 2. Mapa de Impactos

| Critério | Área/Componente afetado | Tipo de impacto |
|----------|-------------------------|-----------------|
| AC-075 | Backend: nova superfície HTTP (servidor MCP, Streamable HTTP) + reuso de `MemoryService`, `ConversationService`, `ScheduleService`, `TaskService` | novo (superfície) + reuso (leituras) |
| AC-075/076 | `features/auth/middleware.py` (`PUBLIC_PATHS`) — endpoint MCP não usa cookie de sessão; autenticacao por bearer token próprio | alterado |
| AC-076/078 | Novo registro de dados (tokens MCP + estado habilitacao) — migration nova (V014) | novo |
| AC-077 | `AuditLogRepository.record` (`features/activities/repository.py`) — novos tipos de registro (chamadas MCP, recusas) | alterado (novos registros, sem mudanca de schema) |
| AC-079 | Novo modulo de conectores (cadastro, descoberta via HTTP, importacao de ferramentas); frontend: nova pagina + item de nav | novo |
| AC-079 | Tabela `tools` (V007) — origem externa (servidor) nao tem campo proprio hoje | alterado (schema ou tabela hermana) |
| AC-080 | `PermissionGuard.authorize`/`confirm_approval` (`features/permissions/service.py`) + `ApprovalService` — reuso integral | reuso (sem mudanca de regra) |
| AC-080 | `ProposalExecutor._dispatch` (`features/chat/proposal_executor.py`) — nenhum despacho para ferramentas MCP externas hoje | alterado (novo caminho de despacho) |
| AC-081 | Armazenamento de credenciais de servidores externos — **nao existe precedente no codigo** (ver secao 3) | novo |
| AC-082 | Cliente HTTP de conectores (timeouts/falhas) — `httpx` ja e dependencia | novo (modulo de cliente) |
| AC-083 | `ToolPermissionRepository.revoke` + desabilitacao de servidor | reuso + novo (estado de servidor) |
| AC-084 | Superficie do servidor MCP — somente ferramentas de leitura | novo (restritivo por design) |
| AC-075..084 | Frontend: `app/front/src/features/` + `app/(shell)/` + `components/shell/nav-items.ts` + e2e Playwright | novo |
| AC-075..084 | Configuracao: novas envs `HANNA_MCP_*` (padrao `HANNA_` + opt-in) | novo |

## 3. Comportamento Atual

### 3.1 Ferramentas, allowlist e permissões (base do reuso — RN-027)

- Tabela `tools`: `id`, `name TEXT UNIQUE`, `description`, `enabled BOOLEAN DEFAULT TRUE`, `created_at` — sem campo de origem/servidor. — evidência: `app/back/src/hanna/migrations/versions/sql/V007__approvals_tools.sql#16-22`
- Tabela `tool_permissions`: `tool_id`, `agent_id` (nullable), `permission` ∈ `LIVRE|CONDICIONADA|PROTEGIDA` (default `CONDICIONADA`). — evidência: `V007__approvals_tools.sql#24-30`
- Tabela `tool_executions`: `tool_id`, `agent_run_id`, `status SUCCEEDED|FAILED`, `output`, `error`. — evidência: `V007__approvals_tools.sql#35-46`
- `PermissionGuard.authorize` (RN-001): ferramenta inexistente/desabilitada → nega + audita (`tool_not_in_allowlist`); sem grant → nega + audita (`permission_not_granted`); `PROTEGIDA` → cria solicitação de aprovação e levanta `ApprovalRequiredError`; `CONDICIONADA` → autoriza e registra atividade; `LIVRE` → autoriza. — evidência: `app/back/src/hanna/features/permissions/service.py#68,98-140`
- `PermissionGuard.confirm_approval` revalida a aprovação na borda de uso (RN-003) via `ApprovalService.validate_use`. — evidência: `permissions/service.py#143-157`; `features/approvals/service.py#152`
- `ToolService.update_permission`/`revoke_permission` (grant por ferramenta/agente, com auditoria `tool_permission_updated`/`tool_permission_revoked`). — evidência: `permissions/service.py#~210-272`
- API de ferramentas expõe apenas `GET /tools` e `PATCH` (permissão); **não existe POST de criação de ferramenta** — a ferramenta `comando_local` é resolvida por nome varrendo a allowlist e falha se ausente. — evidência: `features/permissions/router.py#23,53,72`; `features/commands/service.py#207-214`; nenhum `INSERT INTO tools` no código de aplicação (só o schema V007)
- Toda negação de permissão é auditada em `audit_logs` via `AuditLogRepository.record(actor, action, target, payload)`. — evidência: `permissions/service.py#180-196`; `features/activities/repository.py#201-213`; `V009__jobs_audit.sql#18`

### 3.2 Aprovações por operação

- `approval_requests`: `operation`, `payload JSONB`, `status PENDENTE|APROVADA|REJEITADA|EXPIRADA`, `expires_at`, `decided_at`. — evidência: `V007__approvals_tools.sql#3-13`
- `ApprovalService`: `create_request`, `approve`, `deny`, `expire_pending`, `validate_use` (revalidação por operação na borda de uso). — evidência: `features/approvals/service.py#66,91,109,136,152`

### 3.3 Chat e fluxo de ações (onde ferramentas externas seriam usadas)

- O cliente de inferência (`InferenceClient.complete/stream`) envia **somente `messages`** ao modelo (llama.cpp/OpenAI-compat) — **não há tool/function calling nativo** hoje. — evidência: `app/back/src/hanna/inference/client.py#138,165,189-203`
- Ações no chat fluem por **propostas em JSON**: após mensagem do usuário, o job `chat_proposal_detect` é enfileirado; `ProposalDetector` pede ao modelo propostas JSON (`build_detection_prompt`/`parse_proposals`), valida raso (`_validate_params_shallow`) e cria solicitação com operação `chat_proposal` — salvo fast path de consulta (todos os hosts na allowlist de sites → job `chat_consult` sem cartão). — evidência: `features/chat/service.py#223`; `features/chat/proposals.py#47,122,139,282,340,443-470,515,538`
- `ProposalExecutor._dispatch` despacha para tipos de ação **fixos**: `criar_agendamento`, `criar_tarefa`, `cadastrar_site`, `consultar_site`. Não há caminho para ferramentas externas genéricas. — evidência: `features/chat/proposal_executor.py#139-200` (linhas 154, 178, 188, 195)
- Comando local (precedente de ferramenta protegida ponta a ponta): `CommandService.execute` → `guard.authorize` → aprovação → `confirm_approval` na execução. — evidência: `features/commands/service.py#42-48,122-160`
- Agentes: `agent_run` também é job do worker. — evidência: `app/back/src/hanna/worker/__main__.py#346`

### 3.4 Superfície HTTP e sessão (impacto do token bearer)

- `AuthMiddleware` exige cookie de sessão em **todo** path HTTP exceto `PUBLIC_PATHS = {/api/v1/health, /api/v1/auth/login, /openapi.json, /docs, /docs/oauth2-redirect, /redoc}`; sem sessão → 401 `session_required`. — evidência: `features/auth/middleware.py#22-31,52-75`
- Ordem de middlewares: RequestId → CORS → Auth (Auth mais externo). — evidência: `app/back/src/hanna/main.py#354-372`
- Routers registrados com prefixo `/api/v1`. — evidência: `main.py#381-392`
- Single-user: tabela `users` (V002); `AuthService.login/resolve_session`. — evidência: `V002__identity.sql#2,10`; `features/auth/service.py#50,67`

### 3.5 Leituras que o servidor MCP reusaria (REQ-061)

- `MemoryService.search(user_id, query, limit)` — busca semântica pgvector (embedding da consulta). — evidência: `features/memory/service.py#95-103`
- `ConversationService.list_conversations/get_conversation/list_messages/build_context`. — evidência: `features/conversations/service.py#108,116,130,250`
- `ScheduleService` (`features/schedules/service.py#147`) e `TaskService` (`features/tasks/service.py#78`) — serviços de listagem/leitura existentes.
- Busca de memória depende de `embedding_client` (extra `embeddings` na imagem de produção; fake em testes) — consequência para o servidor MCP: a ferramenta de busca na memória requer o client de embeddings ativo. — evidência: `app/back/pyproject.toml` (extra `embeddings`); `features/memory/service.py#95-103`

### 3.6 Configuração e opt-in (padrão para QO-001)

- Envs com prefixo `HANNA_` via `pydantic-settings`. — evidência: `config/settings.py#18-20`
- Padrão opt-in: `backup_enabled` e `schedules_enabled` default `False`; com False o handler de restore nem é registrado no worker. — evidência: `config/settings.py#270,308-313`; `worker/__main__.py#351-356`
- `.env.example` documenta cada env com referência SDD. — evidência: `.env.example`

### 3.7 Migrations e jobs

- Migrations: Alembic com wrappers Python (`versions/vNNN_*.py`) apontando para `versions/sql/VNNN__*.sql`; última é `v013` (digest-diario-mural). — evidência: `app/back/src/hanna/migrations/versions/`; `docker-compose.yml#60` (`alembic upgrade head` antes do uvicorn)
- Jobs: poller no worker com handlers por kind (`assistant_turn`, `agent_run`, `task_create`, `chat_proposal_detect`, `chat_consult` + condicionais); tabela `jobs` (V009). — evidência: `worker/__main__.py#344-360`; `V009__jobs_audit.sql#2`

### 3.8 Conectores externos — precedentes e lacunas

- **Não existe nenhum código MCP no repositório** (grep por `modelcontextprotocol`/`\bmcp\b` no código: apenas ruído em `.venv` de dependência de terceiros e `package-lock.json` do front). — evidência: busca no workspace em 2026-12-11
- Dependências backend atuais: fastapi, uvicorn, pydantic(-settings), asyncpg, argon2, structlog, alembic, sqlalchemy, apscheduler, **httpx**, croniter. **Nenhuma lib MCP/SDK de servidor MCP.** — evidência: `app/back/pyproject.toml#5-21`
- `external_sites` (precedente de integração externa) **não armazena credenciais** (sites públicos, sem token/secret no service). — evidência: `features/external_sites/service.py` (nenhum match por `credential|token|secret|api_key`)
- **Não há precedente no código de armazenamento de credenciais no banco**; o único segredo persistido hoje é a passphrase do backup **fora do banco**, em arquivo com chmod 600. — evidência: `.env.example` (secção Backup), `scripts/backup.sh`
- SSRF: existe validação de URL/SSRF reusável (`normalize_url`, `SsrfValidationError` usados pelo fast path de consulta). — evidência: `features/chat/proposals.py#460-470` (import/uso em `features/` de normalização de URL)

### 3.9 Frontend (onde vive a gestão do dono)

- Next 16.5 (App Router) + React 19 + zod + shadcn; scripts `lint`, `typecheck`, `e2e` (Playwright). — evidência: `app/front/package.json#9-45`
- Páginas em `app/(shell)/<feature>/page.tsx`; módulos em `features/<feature>/<feature>.api.ts` + `<feature>-view.tsx`; cliente HTTP via `createApiClient` de `@/lib/http/client`; schemas zod espelhando os DTOs. — evidência: `features/backup/backup.api.ts#1-40`; `app/(shell)/backup/`
- Itens de nav em `components/shell/nav-items.ts` (array `SHELL_NAV_ITEMS`). — evidência: `app/front/src/components/shell/nav-items.ts#22-35`
- E2E por feature em `app/front/tests/e2e/<feature>/` (existentes: agents, auth, backup, chat, commands, dashboard, external-sites, memory, schedules…). — evidência: `app/front/tests/e2e/`

### 3.10 Topologia (relacionado a QO-002)

- `api` publica em **`127.0.0.1:8001:8000`** (somente loopback no host); `worker` em `network_mode: host`. — evidência: `docker-compose.yml#63,84`
- CORS restrito a `http://localhost:3000`. — evidência: `docker-compose.yml#43`

## 4. Impactos Técnicos, Dependências e Restrições

- **Auth default-deny vs. token bearer:** o endpoint MCP precisa de um caminho de autenticação alternativo ao cookie (o middleware hoje só conhece cookie). Qualquer abertura em `PUBLIC_PATHS` enfraquece o default-deny do MVP se mal feito — a autenticação bearer tem de ser validada **dentro** do próprio roteador MCP, sem confiar no middleware. — evidência: `features/auth/middleware.py#52-75`
- **SDK MCP:** não há lib MCP na stack. Streamable HTTP exige implementar/suportar o protocolo (mensagens JSON-RPC, `initialize`, tools/list, tools/call, e possivelmente cabeçalho de sessão MCP). Opção: adicionar o SDK oficial Python `mcp` ou implementar manualmente sobre FastAPI/httpx — ambas têm implicações de licença/dependência a avaliar. — evidência: `app/back/pyproject.toml` (grep sem resultado no repositório)
- **`tools.name` é `UNIQUE` global:** ferramentas de servidores externos diferentes podem colidir de nome; a modelagem precisa de convenção de nomes ou de tabela hermana de origem (ex.: `mcp_servers` + vínculo), sem quebrar grants existentes. — evidência: `V007__approvals_tools.sql#16-22`
- **Chat sem tool calling nativo:** para agentes usarem ferramentas externas no chat, o caminho existente é o padrão de propostas JSON (detector + `ProposalExecutor._dispatch`), cuja dispatch é fechado por tipos de ação; qualquer integração nova toca `proposal_executor.py` ou cria caminho paralelo. — evidência: `inference/client.py#189-203`; `proposal_executor.py#139-200`
- **Migrations:** nova feature adiciona tabelas via V014 (wrapper + SQL), alinhado ao padrão existente; `tools`/`tool_permissions` não devem mudar de forma sem migração. — evidência: `migrations/versions/`; `docker-compose.yml#60`
- **Embeddings:** a ferramenta de busca na memória do servidor MCP depende do client de embeddings (extra de produção; fake em testes) — o servidor MCP precisa degradar/gracefully falhar se embeddings indisponível (convergente com REQ-069, a detalhar no plano). — evidência: `pyproject.toml` (extra `embeddings`); `features/memory/service.py#95-103`
- **Front:** nova área de config segue o padrão backup/external-sites (api client zod + view + página + nav + e2e). — evidência: seções 3.9
- **Rede/QO-002:** hoje a API só escuta em loopback no host publicado; exposição LAN exigiria mudar publicação de porta e política de CORS/origens. — evidência: `docker-compose.yml#43,63`

## 5. Riscos

| Risco | Evidência | Severidade |
|-------|-----------|------------|
| Prompt injection via resultados de ferramentas externas (spec R2) — resultados entram no contexto do modelo sem isolamento | `inference/client.py#189-203` (resultados viram mensagens); spec secao 17 R2 | alta |
| Abertura indevida do default-deny ao criar path público para o servidor MCP (bearer fraco ou path mal escopado) | `features/auth/middleware.py#22-31,52-75` | alta |
| Ausência de precedente de armazenamento de credenciais no banco (sem criptografia em repouso vigente) | secao 3.8 (external_sites sem credenciais; backup usa arquivo fora do DB) | alta |
| Colisão de nomes de ferramentas entre servidores (`tools.name UNIQUE`) e grants órfãos em remocao de servidor | `V007__approvals_tools.sql#16-22` | media |
| Dependência nova (SDK MCP) — licença, maturidade e superficie de supply chain | `app/back/pyproject.toml`; criterios de dependencia do workspace (`sdd/standards/`) | media |
| Regression no fluxo de chat ao tocar `ProposalExecutor`/detector para suportar ferramentas externas | `proposal_executor.py#139-200`; `proposals.py#340+` | media |
| Servidor externo indisponivel degradando experiencia do chat | REQ-069 ja exige isolamento; padrao de degradacao existe (digest) | baixa |
| Exposicao acidental do servidor MCP fora do localhost sem QO-002 respondida | `docker-compose.yml#63` | media |

## 6. Alternativas Técnicas Relevantes

> Precisam de avaliação no Implementation Plan. Não escolher arquitetura
> nesta etapa.

- **SDK MCP oficial vs. implementação manual de Streamable HTTP:** o SDK cobre JSON-RPC/sessão/spec vigente; implementação manual evita dependência nova mas reimplementa protocolo (e arrisca conformidade). Relevantes para REQ-061 e para o cliente (REQ-066).
- **Autenticacao do servidor MCP: path dedicado fora de `PUBLIC_PATHS` + validação bearer no roteador** vs. extensão do `AuthMiddleware` com strategy de bearer — impactam o default-deny (secao 4).
- **Modelagem de conectores: tabela `mcp_servers` hermana + tools com vínculo** vs. extender `tools` com colunas de origem — impactam unicidade de nome e revogacao (AC-083).
- **Armazenamento de credenciais: criptografia em repouso no banco (chave derivada de env) vs. arquivo fora do banco (precedente backup) vs. env por servidor** — impactam REQ-068/AC-081 e o fluxo de update/removal pelo dono.
- **Integracao das ferramentas externas no chat: extender o detector de propostas (acao tipo `ferramenta_externa` + novo dispatch) vs. mecanismo paralelo (ex.: comando dedicado) vs. tool calling nativo do modelo** — o modelo atual nao tem tool calling; a extensao de propostas reusa o fluxo de aprovacao existente (RN-027).
- **Descoberta de ferramentas: sob demanda (acao do dono) vs. job periodico no worker** — impacta AC-079 e a superficie de jobs.
- **Health dos conectores: sob demanda no chat vs. job de verificacao** — impacta visibilidade de estado (secao 10 da spec) e REQ-069.

## 7. Lacunas, Conflitos e Decisões Pendentes

| Questão | Quem resolve | Bloqueia |
|---------|--------------|----------|
| QO-001 (spec) — servidor MCP habilitado/desabilitado por default | PO (Tiago Ventura) | implementationPlan (detalhe de config; nao bloqueia a aprovacao desta analise) |
| QO-002 (spec) — escopo de rede (localhost vs. LAN) | PO + responsavel tecnico | implementationPlan (topologia docker-compose) |
| QO-003 (spec) — quais servidores MCP os guias GitHub/Jira/Figma recomendam | PO (Tiago Ventura) | implementationPlan (conteudo dos guias; afeta licenças) |
| **G-01 (nova)** — SDK MCP oficial como dependencia vs. implementacao manual do Streamable HTTP (licenca/versao/supply chain) | Responsavel tecnico | implementationPlan |
| **G-02 (nova)** — como o bearer token do servidor MCP convive com o default-deny sem enfraquecer `PUBLIC_PATHS` (path dedicado + validacao interna) | Responsavel tecnico | implementationPlan |
| **G-03 (nova)** — mecanismo de uso das ferramentas externas no chat (sem tool calling nativo hoje): extensao do detector de propostas vs. alternativa | PO + responsavel tecnico (deciso funcional afeta UX do chat) | implementationPlan |
| **G-04 (nova)** — armazenamento das credenciais externas (criptografia em repouso vs. arquivo fora do banco) — sem precedente no codigo | Responsavel tecnico (com aval do PO se implicar gesto operacional de chave) | implementationPlan |
| **G-05 (nova)** — convencao de nomes de ferramentas importadas (`tools.name` UNIQUE global) e comportamento de grants/revogacao quando um servidor e removido | Responsavel tecnico | implementationPlan |

Nenhuma lacuna contradiz a specification aprovada; todas sao decisões de
implementação a registrar no Implementation Plan. QO-001..003 permanecem
abertas na specification e devem ser respondidas antes de concluir o plano.

## 8. Interpretações (separadas dos fatos)

- A extensao do detector de propostas para despachar `ferramenta_externa` via `ProposalExecutor` e o caminho de **menor atrito** para reusar aprovacoes (RN-027), pois o fluxo protegido ja existe ponta a ponta (`chat_proposal` → aprovação → dispatch). Não confirmado por requisito; hipótese de desenho.
- Um endpoint MCP dedicado (ex.: `/mcp`) validando bearer internamente, sem entrar em `PUBLIC_PATHS` como "público de verdade", tende a preservar melhor o default-deny; a validação continua obrigatória e auditada (REQ-062/063). Hipótese de desenho.
- Ferramentas importadas merecem nome prefixado pelo servidor (ex. `github__list_issues`) para preservar a unicidade global de `tools.name` sem migration destrutiva. Hipótese de desenho.
- Streamable HTTP do MCP suporta sessão (`Mcp-Session-Id`); se o SDK escolhido exigir, o servidor precisará de estado de sessão em memoria — efeito colateral operacional a considerar (clientes read-only simples podem dispensar). Hipótese técnica, a confirmar na escolha do SDK (G-01).
- A busca na memória via servidor MCP vai depender do client de embeddings; sem ele, a ferramenta deve falhar graciosamente (coerente com REQ-069), mas isso nao esta na specification — nao criar requisito, tratar como detalhe de implementacao.
- Conectores externos introduzem a primeira comunicacao ativa com terceiros na HANNA; o SSRF-utility existente e o cadastro explicito do dono (RN-029) cobrem a maior parte da superficie, mas a allowlist de hosts de conectores (se aplicavel) fica a critério do plano.
