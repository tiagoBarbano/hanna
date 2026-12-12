# Implementation Plan — Integrações MCP: servidor e conectores externos

> **Domínio:** `hanna` • **Feature:** `integracoes-mcp`
> **Specification:** `docs/domains/hanna/integracoes-mcp/specification.md`
> **Analysis:** `docs/domains/hanna/integracoes-mcp/analysis.md`
> **Run SDD:** `docs/plan/sdd-runs/integracoes-mcp.json`
>
> O plano deriva da Specification aprovada e usa a Analysis como mapa de
> impactos. Não copia nem cria requisitos. A implementação só começa quando
> `implementationPlan` e `planValidation` estiverem `approved` no run.

- **Data:** 2026-12-11

## 0. Decisões de projeto (resolução de QO-001..003 e G-01..G-05)

> Questões 1–3 vêm da Specification §18 (QO-001..003); 4–8 da Analysis §7
> (G-01..G-05). As respostas abaixo foram **confirmadas pelo PO no gate
> `implementationPlan` (2026-12-11)** e serão refletidas na tabela de QO da
> specification na etapa de traceability. As ressalvas V-01..V-09 da validação
> de plano (`plan-validation.md`, veredito APROVADO COM RESSALVAS, nenhuma ALTA)
> foram incorporadas nesta revisão direcionada de 2026-12-11 (§0.1) — sem
> mudança de escopo ou de decisões aprovadas.

| # | Questão | Decisão (proposta) | Justificativa |
|---|---------|--------------------|---------------|
| 1 | **QO-001** — servidor MCP habilitado por default? | **Desabilitado (opt-in) em duas camadas**: env `HANNA_MCP_SERVER_ENABLED=false` (kill-switch de deployment) **e** toggle no app persistido em `mcp_server_config` (default `false`). Responde só com **ambas** ligadas. | Precedente `backup_enabled`/`schedules_enabled` (Análise §3.6); a spec REQ-064 exige toggle pelo dono **no app**, o env cobre operação sem redeploy; padrão conservador coerente com local-first |
| 2 | **QO-002** — escopo de rede | **Montar o servidor MCP na API existente, no path `/mcp`** — sem porta/serviço novo. Exposição = exposição da API (compose hoje publica `127.0.0.1:8001` → loopback por default). LAN só por mudança documentada no mapeamento de porta do compose, mantendo bearer obrigatório + auditoria. | Menor superfície nova; evita topology/healthcheck/compose extra; responde QO-002 sem decisão de infra além da existente; bearer + auditoria (REQ-062/063) cobrem o caso LAN |
| 3 | **QO-003** — quais servidores nos guias GitHub/Jira/Figma | **Somente servidores oficiais/first-party**, no caminho HTTP (o conector v1 não alcança stdio): GitHub — MCP remoto hospedado `https://api.githubcopilot.com/mcp/` (oficial; bearer PAT ou OAuth; variante `/readonly`) — o repo open-source `github/github-mcp-server` é **stdio** (container local) e não se encaixa no v1; Jira — Remote MCP Server oficial da Atlassian `https://mcp.atlassian.com/v1/mcp` (Streamable HTTP; o legado `/v1/sse` foi descontinuado em 2026-06-30; auth OAuth 2.1 ou API token via Basic `email:token`); Figma — Dev Mode MCP Server oficial (app desktop local, `http://127.0.0.1:3845/mcp`, sem auth; API em contêiner → `host.docker.internal`). Guias = conteúdo próprio da HANNA (docs + ajuda na UI) com esses endpoints corretos; **nenhum servidor de terceiros embutido**. | Elimina risco de licença/supply chain de pacotes de terceiros nos guias; tokens de usuário padrão de cada serviço; fatos de endpoint/transporte/auth verificados na plan-validation §2.5 (V-05); se um oficial não atender, decidir caso a caso com o PO (novo registro) |
| 4 | **G-01** — SDK vs. manual | **SDK oficial Python `mcp` v2** (MIT; pin `mcp>=2,<3`): servidor via `MCPServer` + app Streamable HTTP montado no FastAPI, **com wiring do `session_manager` no lifespan da API e `transport_security`** (V-03); cliente via `Client` + `streamable_http_client` com **`httpx2.AsyncClient`** próprio (bearer) — a v2 removeu `httpx` em favor de `httpx2>=2.5.0` (V-01). Dependências obrigatórias novas da v2 a avaliar junto: `opentelemetry-api>=1.28` e `mcp-types` (pin exato à versão do SDK); timeouts efetivos do cliente v2 a confirmar na implementação (V-01). | Decisão do PO em 2026-12-11 ("open para rodar local… gostei da sua sugestão"); v2 atende as revisões 2025 **e** 2026 do protocolo sem flag, cliente in-memory para testes, Python ≥3.11 (projeto usa 3.12 — verificado); manual reimplementaria protocolo (risco de conformidade); detalhe do cliente corrigido pela plan-validation (V-01) |
| 5 | **G-02** — bearer vs. default-deny | Path `/mcp` **fora da autenticação por cookie** (entra em `PUBLIC_PATHS` apenas como "dispensado de cookie") com **middleware ASGI dedicado envolvendo o mount do SDK, fail-closed**: token ausente/inválido/revogado → 401 + auditoria; servidor desligado (env **ou** DB) → recusa + auditoria. Teste de guarda dedicado à superfície (padrão dos guards de `backup-restauracao`). | Não altera o `AuthMiddleware` (menor risco de regressão no núcleo); a autenticação real fica no mount MCP com falha fechada; guard testado impede regressão do default-deny |
| 6 | **G-03** — ferramentas externas no chat | **Fluxo consciente de classificação (espelho do `CommandService`)**: detector de propostas ganha a ação `ferramenta_externa` (extensão da constante fechada `PROPOSAL_ACTION_TYPES`); na proposta, `PermissionGuard.authorize`: **negado** → descarta + audita; **PROTEGIDA** → solicitação de aprovação (operação `chat_proposal`, payload `action_type=ferramenta_externa`) → cartão no app; **LIVRE/CONDICIONADA** → job novo `external_tool_call` **com `max_attempts=1`** (executa imediato; CONDICIONADA já registra atividade dentro do guard). `ProposalExecutor._dispatch` ganha o branch `ferramenta_externa`: validação da aprovação na borda (precedente do executor vigente) + chamada do conector + resultado como mensagem do assistente (precedente `chat_consult`/`consult_runner`). O runner **revalida allowlist/grant/habilitação no instante da execução** — `confirm_approval` revalida apenas a aprovação (V-06). | Cumpre RN-027 ponta a ponta reusando PermissionGuard/aprovações vigentes (decisão do PO); o chat atual não tem tool calling nativo (Análise §3.3) e este caminho é o de menor atrito (Análise §8); `max_attempts=1` corrige a contradição com o default 3 da fila (V-02, precedente `_RESTORE_MAX_ATTEMPTS=1`); revalidação na execução cobre revogação imediata (V-06/REQ-070) |
| 7 | **G-04** — credenciais externas | **Criptografia em repouso (Fernet via `cryptography`)**; chave em env `HANNA_MCP_CREDENTIAL_KEY` (32 bytes base64; `openssl rand -base64 32`), **fora do banco**; salvar credencial sem chave → **fail-closed**; API nunca retorna a credencial após salva (exibida uma única vez no formulário de criação); **redação** de representações do token em resultados de ferramentas, logs, auditoria e notificações (padrão Nod). | Sem precedente no código (Análise §3.8); Fernet é maduro e wheel-based; chave fora do DB impede que dump do banco exponha credenciais; redação cobre AC-081; sinergia com o backup: a denylist vigente de `backup.sh` (`KEY\|CREDENTIAL\|TOKEN…`) já redige essa env no artefato `config.gpg` |
| 8 | **G-05** — nomes/revogação | **Extensão aditiva da tabela `tools`**: colunas `mcp_server_id UUID REFERENCES mcp_servers(id) ON DELETE CASCADE` + `external_name TEXT`; convenção `tools.name = <server_slug>__<tool_name>` (slug sanitizado lower-ascii; `tools.name` é TEXT UNIQUE sem limite de comprimento — V-08). `UNIQUE` preservada. Remoção do servidor cascateia tools, grants **e histórico de execuções** dessas ferramentas (`tool_executions` tem CASCADE em `tools`; `audit_logs` sobrevive — V-08, consequência conhecida e registrada). Na importação, grant criado com classificação **derivada das annotations MCP** (`read_only_hint=true` → `CONDICIONADA`; demais → `PROTEGIDA`; na API Python v2 os annotations são snake_case — V-08), ajustável pelo dono via `PATCH /api/v1/tools/{id}/permission` vigente (V-09). | Resolve colisão entre servidores sem migration destrutiva; grants/revogação/auditoria continuam nos mecanismos vigentes (RN-027/REQ-070); defaults prudentes (padrão Nod/pattern 1) sem análise manual |

### 0.1 Ressalvas da validação de plano incorporadas (2026-12-11)

> `plan-validation.md` (validador independente) — veredito **APROVADO COM
> RESSALVAS**, nenhuma ressalva ALTA/bloqueante. Correções direcionadas
> incorporadas abaixo; nenhuma decisão aprovada foi reaberta e nenhum
> requisito foi alterado.

| Ressalva | Classificação | Onde foi incorporada |
|----------|---------------|----------------------|
| V-01 — cliente v2 usa `httpx2` (não `httpx`); novas deps `opentelemetry-api`/`mcp-types`; confirmar timeouts efetivos | MÉDIA | §0 decisão 4; §3 (linha de dependências); §5.1/§5.2 (`pyproject.toml`); §7 passo 1 |
| V-02 — `max_attempts=1` no enqueue de `external_tool_call` (default da fila é 3) | MÉDIA | §0 decisão 6; §1 (diagrama worker); §5.2 (`proposals.py`); §6 (AC-082); §7 passo 5 |
| V-03 — wiring `session_manager` no lifespan da API + `transport_security` (421 em hosts fora do allowlist/LAN) | MÉDIA | §0 decisão 4; §1 (diagrama); §3 (nova linha); §5.2 (`main.py`, README); §7 passo 3 |
| V-04 — estender `PROTECTED_PATHS` de `test_session_required.py` com `/api/v1/mcp` | BAIXA | §5.2 (novo arquivo listado); §6 (regressão); §7 passo 3 |
| V-05 — fatos corretos dos guias GitHub/Jira/Figma (endpoints/transporte/auth) | BAIXA | §0 decisão 3; §5.1 (`guides.ts`); §5.2 (README); §7 passo 6 |
| V-06 — revalidar allowlist/grant/habilitação na execução (`confirm_approval` revalida só a aprovação) | BAIXA | §0 decisão 6; §3 (nova linha); §4 (runner); §6 (AC-083); §7 passo 5 |
| V-07 — validação de URL/SSRF no cadastro de conectores | BAIXA | §3 (nova linha); §4 (conector); §6; §7 passo 4 |
| V-08 — fatos de schema favoráveis à decisão 8 (TEXT UNIQUE; cascade inclui `tool_executions`; annotations snake_case) | INFORMATIVA | §0 decisão 8 |
| V-09 — endpoint real `PATCH /api/v1/tools/{id}/permission`; baseline 466 verificado; caminhos de teste aderentes | INFORMATIVA | §0 decisões 6/8; §1; §5.1/§5.2; §6 |

## 1. Arquitetura Proposta

```
api (FastAPI existente — nenhum serviço/porta novo; decisão 2)
  ├─ /mcp  (servidor MCP — NOVO)
  │    ├─ middleware ASGI bearer (fail-closed — decisão 5)
  │    │    └─ valida: env HANNA_MCP_SERVER_ENABLED ∧ mcp_server_config.enabled
  │    │       ∧ token ativo (SHA-256, compare_digest) → senão 401 + auditoria
  │    └─ SDK mcp v2 (MCPServer, streamable-http; revisões 2025+2026;
  │         wiring session_manager no lifespan da API + transport_security — V-03)
  │         └─ 5 ferramentas somente leitura (annotations readOnlyHint=true):
  │              hanna_search_memory · hanna_list_conversations ·
  │              hanna_get_conversation · hanna_list_schedules · hanna_list_tasks
  │              └─ reusam MemoryService/ConversationService/ScheduleService/
  │                 TaskService com user_id = dono único (RN-006)
  └─ /api/v1/mcp/*  (admin do dono — sessão cookie; default-deny vigente;
       PROTECTED_PATHS do teste de regressão estendido com /api/v1/mcp — V-04)
       ├─ GET/POST/DELETE tokens · GET/PATCH configuração do servidor
       └─ conectores: CRUD (validação de URL http/https — V-07) + credencial
          (vault, decisão 7) + testar/importar ferramentas (descoberta via
          SDK Client) · ferramentas importadas (listagem + revogação via
          PATCH /api/v1/tools/{id}/permission — V-09)
  auditoria: AuditLogRepository (mcp_token_created/revoked,
  mcp_request_denied, mcp_tool_called, mcp_server_*, mcp_tools_imported)

worker (Poller existente)
  ├─ job NOVO external_tool_call — chamada de conector (SDK Client +
  │    bearer descriptografado in-memory; max_attempts=1 — sem reexecução
  │    automática (V-02); revalida allowlist/grant/habilitação antes de
  │    chamar (V-06)): resultado → mensagem do assistente na conversa +
  │    atividade + auditoria; falha → erro reportado, núcleo intacto (REQ-069)
  └─ ProposalExecutor._dispatch — branch ferramenta_externa (caminho
       PROTEGIDA aprovado: confirm_approval + mesma chamada do conector)

front (Next.js — padrão backup/external-sites)
  └─ página /mcp: [Servidor MCP] toggle + tokens (criar/listar/revogar)
     [Conectores] CRUD + guia GitHub/Jira/Figma + ferramentas importadas
     com classificação e revogação
```

Fronteiras reusadas **sem alteração de regra**: `AuthMiddleware` (cookie — só
ganha `/mcp` na lista de dispensação, decisão 5), `PermissionGuard`,
`ApprovalService` (operação `chat_proposal` vigente), `ActivityService`,
`AuditLogRepository`, fila `jobs`, `PATCH /api/v1/tools/{id}/permission`
(permissões — V-09), migrations
forward-only (V014 única). Notificação in-app em falha de conector: **não**
(erro no chat + auditoria; evita ruído — registrado em §3).

## 2. Alternativas Técnicas Consideradas

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| A1 — SDK oficial `mcp` v2 | MIT; duas revisões de protocolo; cliente in-memory p/ testes; encaixe FastAPI/ASGI | **escolhida** (decisão 4; PO 2026-12-11) |
| A2 — FastMCP 2.0 (Prefect) | auth providers prontos (útil na evolução OAuth); mas dependente extra, 3.0 em desenvolvimento (pin `<3`), superfície maior que o v1 precisa | descartada no v1 (caminho futuro p/ OAuth 2.1) |
| A3 — implementação manual | zero dependência; reimplementaria JSON-RPC/initialize/tools/session — risco de conformidade | descartada |
| B1 — mount `/mcp` na API + middleware dedicado | sem topo nova; falha fechada isolada no mount; guard testável | **escolhida** (decisão 5) |
| B2 — serviço/porta separados | isolamento total; custo: compose, healthcheck, docs, CORS — desnecessário ao tamanho local single-user | descartada |
| B3 — bearer no `AuthMiddleware` | toca o núcleo de auth (risco de regressão no default-deny do MVP) | descartada |
| C1 — token como hash SHA-256, exibido 1× | revogação real; dump do banco não expõe token | **escolhida** |
| C2 — token em claro no banco | UI mais simples; vazaria em dump de backup (o dump **inclui o banco**) | descartada |
| C3 — token só via env | sem revogação/listagem no app — viola REQ-062 | descartada |
| D1 — Fernet + chave em env fora do DB | dump não expõe; fail-closed sem chave; redação AC-081 | **escolhida** (decisão 7) |
| D2 — arquivo fora do banco (precedente backup) | funciona p/ 1 segredo; várias credenciais virariam arquivos soltos; backup já cobre o DB criptografado | descartada |
| D3 — credencial em claro no banco | viola REQ-068/AC-081 | descartada |
| E1 — `tools` + colunas de origem + slug `server__tool` | additive; grants/revogação vigentes; cascade na remoção | **escolhida** (decisão 8) |
| E2 — tabela de mapeamento separada | indireção extra sem ganho (grants já vivem em `tools`) | descartada |
| E3 — sem convenção de nome | colisão `UNIQUE` entre servidores | descartada |
| F1 — detector/executor consciente de classificação | RN-027 ponta a ponta; reusa aprovação vigente | **escolhida** (decisão 6) |
| F2 — sempre cartão de aprovação | simples; mas contradiz "LIVRE executa" (RN-027/spec AC-080) | descartada |
| F3 — tool calling nativo do modelo | llama.cpp suporta, mas o `InferenceClient` não envia tools; mudança grande no núcleo de inferência — fora do escopo | descartada |
| G1 — sem gateway externo | conectores HTTP diretos (spec decisão do PO) | **escolhida** |
| G2 — supergateway/mcp-proxy sidecar | só faria sentido p/ servidores stdio (QO-003 oficial = HTTP) | descartada (futuro, se QO-003 mudar) |
| G3 — Docker MCP Gateway | isolamento por contêiner; peso operacional + Desktop | descartada |
| H1 — sem SaaS gerenciado (Composio/Arcade/Glama) | local-first; tokens do dono; lição Smithery (shutdown 2026-10-31) | **escolhida** |
| I1 — conectores só Streamable HTTP | spec decisão 4 (SSE clássico descartado como superfície de produto) | **escolhida** |
| I2 — fallback SSE no lado cliente (padrão Nod) | resiliência extra; expansão de escopo no v1 | descartada (evolução futura registrada) |

## 3. Riscos Técnicos, Modos de Falha e Limites

| Risco | Mitigacao/Controle | Responsável |
|-------|--------------------|-------------|
| Prompt injection/injeção de schema via servidor externo malicioso (Análise §5, spec R2) | defaults prudentes por annotation (não-`readOnlyHint` → PROTEGIDA); sanitização do schema importado (remover `pattern`/`patternProperties` antes de validação local — padrão Nod); resultados entram como dados na mensagem do assistente, nunca como instruções; chamada protegida passa por aprovação e o runner revalida grant/habilitação na execução (V-06) | Implementação + `sdd-security` na revisão |
| Abertura indevida do default-deny ao dispensar cookie em `/mcp` (Análise §5) | middleware bearer fail-closed no mount (decisão 5); guard dedicado (`test_mcp_guard.py`): `/mcp` **nunca** responde sem token válido ativo e servidor habilitado; auditoria de toda recusa; `PROTECTED_PATHS` de `test_session_required.py` estendido com `/api/v1/mcp` (V-04) | Implementação + testes |
| Vazamento de credenciais (Análise §5) | Fernet + chave fora do DB; exibição única; API nunca retorna credencial salva; redação de representações do token em resultados/logs/auditoria; teste dedicado varre artefatos por valores reais e padrões (espírito do `test_backup_config_redaction.py`) | Implementação + testes |
| Colisão de nomes `tools.name` / grants órfãos (Análise §5) | slug `server__tool` + `UNIQUE`; cascade `mcp_server_id`; teste de convenção e de remoção | Implementação + testes |
| Dependências novas (`mcp`, `cryptography`, `httpx2`, `opentelemetry-api`, `mcp-types`) — supply chain/licença | pins finais `mcp>=2.3,<3`, `cryptography>=51`, `httpx2>=2.12,<3` (obrigatória na v2 — V-01); avaliação do conjunto completo com `sdd-vulnerability` + `sdd-license-compliance` **concluída em 2026-12-11** (ambas APROVADO COM RESSALVAS, nenhuma bloqueante — evidência `dependency-assessment.md`); MIT/BSD/Apache-2.0 confirmados, `httpx2`/`mcp-types` oficiais (sem typosquatting) | Implementação + agentes standalone (concluído) |
| Regressão no fluxo de chat/propostas (Análise §5) | branches aditivos (detector/dispatch); suíte vigente (baseline 466) mantida verde; teste de cada classificação | Implementação + testes |
| Exposição acidental fora do loopback sem QO-002 respondido | decisão 2: sem porta nova; LAN exige mudança documentada no compose; bearer + auditoria em ambos os casos | Operação (Tiago Ventura) |
| Servidor externo indisponível/lento degradando o chat | timeouts efetivos do cliente v2 (a confirmar na implementação — V-01); enqueue com `max_attempts=1` — **sem reexecução automática** (V-02); erro reportado ao agente e auditoria; núcleo intacto (REQ-069) + teste dedicado | Implementação + testes |
| Embeddings indisponível → `hanna_search_memory` falha | ferramenta retorna erro gracioso (payload de erro MCP), demais ferramentas seguem (REQ-069 por ferramenta) | Implementação |
| Job `external_tool_call` bloqueado por restore longo (poller sequencial) | aceitável (worker único, sem escala planejada — limite conhecido do modelo `jobs`, precedente V-08 de backup); timeouts limitam dano | Registro no plano |
| Dump de backup contém credenciais **criptografadas** | chave `HANNA_MCP_CREDENTIAL_KEY` fora do DB; denylist vigente de `backup.sh` já redige a env no `config.gpg`; documentação no README | Implementação + operação |
| Falha de conector sem notificação (decisão de escopo) | erro visível no chat + auditoria; notificação seria ruído em uso frequente — se o PO quiser, vira ajuste fino | PO (aceite no gate) |
| SSRF/endereço interno no cadastro de conectores (V-07) | validar URL com utilitário vigente (`normalize_url`) + restringir esquema a `http`/`https`; **sem allowlist de hosts** — justificado por single-user local + cadastro explícito do dono (RN-029); URL inválida recusada com mensagem clara + teste | Implementação + testes |
| Wiring do mount: `session_manager` fora do lifespan ou `Host` fora do allowlist (V-03) | `mcp.session_manager.run()` no lifespan da API; `transport_security` configurado para o cenário LAN (documentado no README); teste de integração monta o app real (não só o servidor isolado) | Implementação + testes |
| Revogação entre aprovação e execução (V-06, REQ-070) | runner revalida allowlist/grant/habilitação no instante da chamada; cenário "revogado antes do dispatch" coberto no teste do AC-083 | Implementação + testes |

Limites: v1 cobre Streamable HTTP (sem stdio/SSE/stdio-wrapper); token
estático (OAuth 2.1 = evolução futura registrada na spec §16); single-user
(RN-006); sem multi-instância/escala horizontal do servidor MCP.

## 4. Componentes Envolvidos

- `McpTokenService` (novo) — geração (segredo `secrets.token_urlsafe(32)`, hash SHA-256), listagem, revogação, validação constant-time; auditoria;
- `McpServerConfig` (novo) — toggle no app (tabela `mcp_server_config`, linha única); combinado com env (decisão 1);
- Bearer middleware (novo, `server_auth.py`) — ASGI fail-closed envolvendo o mount do SDK (decisão 5);
- Servidor MCP (novo, `server.py`/`tools.py`) — `MCPServer` com as 5 ferramentas de leitura + annotations (snake_case na v2 — V-08); montagem do app Streamable HTTP com wiring do `session_manager` no lifespan + `transport_security` (V-03);
- `McpVault` (novo, `vault.py`) — Fernet encrypt/decrypt + redação de segredos (decisão 7);
- `McpConnectorService` (novo) — CRUD de servidores (validação de URL http/https — V-07), testar conexão + descoberta (SDK `Client` + `streamable_http_client` com bearer via `httpx2.AsyncClient` — V-01), importação de ferramentas com classificação por annotation (decisão 8);
- Runner `external_tool_call` (novo, `runner.py`) — handler do worker: revalidação de allowlist/grant/habilitação no instante da execução (V-06), chamada do conector (`max_attempts=1` — V-02), mensagem do assistente, atividade/auditoria, falha graciosa;
- Detector/executor de propostas (alterados) — ação `ferramenta_externa` nos dois caminhos (decisão 6);
- Front `features/mcp/` + página `/mcp` (novos) — servidor (toggle/tokens) + conectores (CRUD/guia/ferramentas).

## 5. Arquivos e Classes Afetados

### 5.1 Novos

- `app/back/src/hanna/features/mcp/__init__.py`, `models.py` (dataclasses `McpToken`, `McpServer`, `McpServerConfigState`), `repository.py` (`McpTokenRepository`, `McpServerRepository`, `McpServerConfigRepository`), `service.py` (`McpTokenService`, `McpServerAdminService`), `vault.py` (`McpVault`), `naming.py` (slug + convenção `server__tool`), `server.py` (`MCPServer` + montagem Streamable HTTP), `tools.py` (5 ferramentas de leitura), `server_auth.py` (middleware bearer), `connector.py` (fábrica de cliente SDK + descoberta + chamada), `runner.py` (handler `external_tool_call`), `router.py` (admin `/api/v1/mcp/*`), `dto/models.py`, `dependencies.py`;
- `app/back/src/hanna/migrations/versions/v014_V014.py` + `sql/V014__mcp.sql` — `mcp_tokens` (id, label, token_hash UNIQUE, created_at, revoked_at), `mcp_servers` (id, name UNIQUE, url, credential_encrypted, enabled, created_at, updated_at), `mcp_server_config` (id CHECK=1, enabled); `ALTER TABLE tools ADD COLUMN mcp_server_id UUID REFERENCES mcp_servers(id) ON DELETE CASCADE, ADD COLUMN external_name TEXT`;
- `app/back/tests/unit/test_mcp_vault.py`, `test_mcp_naming.py`, `test_mcp_tokens.py`, `test_mcp_server_tools.py` (mapeamento serviço↔ferramenta + annotations);
- `app/back/tests/integration/test_mcp_server_endpoint.py`, `test_mcp_guard.py`, `test_mcp_connector_import.py`, `test_external_tool_flow.py`;
- `app/front/src/features/mcp/mcp.api.ts` (revogação via `PATCH /api/v1/tools/{id}/permission` — V-09), `mcp-view.tsx` (seções servidor/conectores), `guides.ts` (texto dos guias GitHub/Jira/Figma — decisão 3, com endpoints/transporte/auth corretos — V-05);
- `app/front/src/app/(shell)/mcp/page.tsx`;
- `app/front/tests/e2e/mcp/mcp.spec.ts`.

### 5.2 Alterados

- `app/back/pyproject.toml` — dependências `mcp>=2.3,<3`, `cryptography>=51` e `httpx2>=2.12,<3` (obrigatória na v2 — V-01); `opentelemetry-api`/`mcp-types` **não declaradas** (transitivas via `mcp`, que pina `mcp-types==<versão do SDK>` — VULN-005); avaliação completa em `dependency-assessment.md` (2026-12-11, ambas APROVADO COM RESSALVAS — pisos elevados conforme VULN-002/004 e LIC-005); confirmar na implementação os timeouts efetivos do cliente v2 e o nome exato da utility de teste in-memory (V-01/V-09);
- `app/back/src/hanna/config/settings.py` — `mcp_server_enabled: bool = False`, `mcp_credential_key: str | None = None` (descrições com marcadores SDD);
- `app/back/src/hanna/main.py` — montar app Streamable HTTP do SDK em `/mcp` envolto pelo middleware bearer; **wiring do `mcp.session_manager.run()` no lifespan da API + `transport_security`** (V-03); incluir router admin de MCP;
- `app/back/src/hanna/features/auth/middleware.py` — `/mcp` em `PUBLIC_PATHS` **apenas como dispensação de cookie** (a autenticação bearer é do mount — decisão 5), com comentário apontando o guard;
- `app/back/tests/integration/test_session_required.py` — estender `PROTECTED_PATHS` com `/api/v1/mcp` (V-04);
- `app/back/src/hanna/features/chat/proposals.py` — prompt do detector com ferramentas externas disponíveis (nome/descrição/importância) + extensão da `frozenset` fechada `PROPOSAL_ACTION_TYPES` + branch `ferramenta_externa` (authorize → descarta/cartão/job `external_tool_call` com `max_attempts=1` — V-02);
- `app/back/src/hanna/features/chat/proposal_executor.py` — branch `ferramenta_externa` no `_dispatch` (validação da aprovação na borda seguindo o precedente vigente + chamada do conector + registro; a revalidação de grant na execução é do runner — V-06);
- `app/back/src/hanna/worker/__main__.py` — compor runner e registrar handler `external_tool_call`;
- `docker-compose.yml` — envs `HANNA_MCP_SERVER_ENABLED` (default `false`) e `HANNA_MCP_CREDENTIAL_KEY` (interpolação do `.env`);
- `.env.example` (raiz) e `app/back/.env.example` — documentar as duas envs (geração da chave: `openssl rand -base64 32`; nota de redação no backup);
- `app/front/src/components/shell/nav-items.ts` — item `{ href: "/mcp", label: "MCP", icon: … }`;
- `app/back/README.md` — habilitação do servidor (duas camadas), geração de chave, procedimento LAN (QO-002/decisão 2, incluindo `transport_security` — V-03), resumo dos guias (endpoints corretos — V-05, incluindo nota `host.docker.internal` do Figma).

## 6. Testes Previstos

| Critério | Teste | Tipo |
|----------|-------|------|
| AC-075 | `test_mcp_server_endpoint.py` (cliente SDK in-memory/ASGITransport: `initialize` → `tools/list` expõe as 5 → `tools/call` de cada uma retorna dados reais do dono); `test_mcp_server_tools.py` | integração + unitário |
| AC-076 | `test_mcp_tokens.py` (geração → hash no banco, sem plaintext; revogação → 401; listagem sem hash) | unitário + integração |
| AC-077 | `test_mcp_server_endpoint.py` (chamada e recusa viram `audit_logs`; varredura de payloads por ausências de token/hash) + `test_mcp_guard.py` | integração |
| AC-078 | `test_mcp_guard.py` (env false → recusa; toggle DB false → recusa; ambas true + token válido → responde; recusas auditadas) | integração |
| AC-079 | `test_mcp_connector_import.py` (cadastro → descoberta via servidor SDK in-process/ASGITransport → ferramentas importadas com slug + classificação por annotation; guia presente na UI via `guides.ts`) + `mcp.spec.ts` | integração + e2e |
| AC-080 | `test_external_tool_flow.py` (LIVRE → job executado + atividade; CONDICIONADA → guard registra + executa; PROTEGIDA → aprovação → `confirm_approval` → chamada; negado → descarta + audita; aprovação expirada → não executa) | integração |
| AC-081 | `test_mcp_vault.py` (round-trip; sem chave → fail-closed; varredura por valores reais/padrões em resultados/logs/auditoria) + `mcp.spec.ts` (credencial exibida 1× e nunca depois) | unitário + e2e |
| AC-082 | `test_external_tool_flow.py` (conector fora do ar → erro ao agente, chat segue; **sem reexecução** — job `max_attempts=1` vai a DEAD sem retry (V-02); credencial inválida (401) → erro + auditoria, sem vazar credencial; conector lento/timeout → erro gracioso + registro) | integração |
| AC-083 | `test_mcp_connector_import.py` (servidor desabilitado → ferramentas param de ser disponibilizadas/executadas; grant revogado via `PATCH /api/v1/tools/{id}/permission` → guard nega; **revogação entre aprovação e execução → não executa** (V-06)) + `mcp.spec.ts` | integração + e2e |
| AC-084 | `test_mcp_server_endpoint.py` (assert de que `tools/list` contém exatamente o conjunto de leitura; nenhum serviço de escrita/commands linkado no módulo do servidor) | integração |
| REQ-068 | atualização e remoção de credencial pelo dono (endpoints + round-trip do vault) | integração |
| — (V-07) | URL inválida no cadastro (esquema não-http/https, malformada) → recusa com mensagem clara | integração |
| — (decisão 8) | colisão de slug: dois servidores importando a mesma ferramenta → nomes distintos (`srv1__get_x`/`srv2__get_x`), importação bem-sucedida | integração |
| — (AC-076) | token revogado em sessão ativa → próxima requisição 401 | integração |
| — | Regressão: suíte pytest completa (baseline 466 + novos), ruff, mypy; front lint/typecheck/build; Playwright; `PROTECTED_PATHS` de `test_session_required.py` estendido com `/api/v1/mcp` (V-04) | suíte |

Validação ao vivo (pós-implementação, autorização do PO): `docker compose up`
com `HANNA_MCP_SERVER_ENABLED=true` + chave; cliente MCP real (ex.: `mcp`
CLI/Inspector ou Claude Desktop) conectando em `http://127.0.0.1:8001/mcp`
com token gerado no app; opcional: conector GitHub MCP com token de dev do
dono. Evidências em `testing-evidence.md`.

## 7. Ordem de Implementação

1. **Dependências + config + migration V014** — pin `mcp`/`cryptography`/`httpx2` (conjunto completo avaliado com `sdd-vulnerability`/`sdd-license-compliance` antes do uso — V-01); confirmar os timeouts efetivos do cliente v2 e o nome exato da utility de teste in-memory; settings, V014 — verifica com `alembic upgrade head` em banco dev + ruff/mypy (pré-condição de tudo);
2. **Vault + naming + tokens** — `vault.py`, `naming.py`, `McpTokenService` — verifica com `test_mcp_vault.py`, `test_mcp_naming.py`, `test_mcp_tokens.py` (AC-076, AC-081 parcial);
3. **Superfície do servidor MCP** — `server.py`/`tools.py` (5 ferramentas + annotations), middleware bearer, mount em `/mcp` com **wiring `session_manager` no lifespan + `transport_security`** (V-03), `PUBLIC_PATHS`, endpoints admin de tokens/config, extensão de `PROTECTED_PATHS` (V-04) — verifica com `test_mcp_server_endpoint.py` (montando o app real, não só o servidor isolado) + `test_mcp_guard.py` + `test_session_required.py` (AC-075, AC-077, AC-078, AC-084);
4. **Conectores** — CRUD (com validação de URL http/https — V-07) + credencial (vault) + descoberta/importação com classificação — verifica com `test_mcp_connector_import.py` (AC-079, AC-083 parcial);
5. **Chat** — branch do detector + dispatch do executor + job/handler `external_tool_call` (`max_attempts=1` — V-02; revalidação na execução — V-06) — verifica com `test_external_tool_flow.py` (AC-080, AC-082);
6. **Front** — página `/mcp` + nav + api client + guias (endpoints corretos — V-05) — verifica com lint/typecheck/build + `mcp.spec.ts` (AC-079..083 na UI);
7. **Docs + regressão + validação ao vivo** — `.env.example`, README, suíte completa, ruff/mypy, Playwright, validação compose — verifica com evidências no `testing-evidence.md`.

Dependências: 1→2/3/4; 2→3/4; 3→6 (contratos admin antes da UI); 4→5
(ferramentas importadas alimentam o detector); 3/4/5/6→7.

## 8. Decisões Pendentes

> Questões 1–8 da seção 0: confirmadas pelo PO no gate `implementationPlan`
> (2026-12-11). Ressalvas V-01..V-09 da validação de plano incorporadas na
> revisão de 2026-12-11 (§0.1). Itens operacionais registrados:

| Questão | Responsável | Status |
|---------|-------------|--------|
| Confirmar respostas QO-001/002/003 e decisões G-01..G-05 (seção 0) | PO (Tiago Ventura) | resolvida — gate `implementationPlan` aprovado (2026-12-11) |
| Refletir QO respondidas na specification (tabela §18) | Agente SDD (traceability) | registrada — pós-aprovação |
| Gerar `HANNA_MCP_CREDENTIAL_KEY` no host e habilitar `HANNA_MCP_SERVER_ENABLED=true` quando desejado | Operação (Tiago Ventura) | registrada — pré-condição de uso |
| Aceite de "falha de conector sem notificação in-app" (§3) | PO (Tiago Ventura) | aberta — no gate `planValidation` |
| Ressalvas V-01..V-09 da validação de plano | Agente SDD (plano) | incorporadas — revisão de 2026-12-11 (§0.1) |
| Avaliação das dependências novas (`sdd-vulnerability` + `sdd-license-compliance`) | Agentes SDD standalone | resolvida — 2026-12-11, ambas APROVADO COM RESSALVAS, nenhuma bloqueante (`dependency-assessment.md`); pins finais no pyproject |
| Introduzir lockfile/hash pinning em `app/back` (VULN-001) | Agente SDD + PO | aberta — recomendação de processo (muda o fluxo de build); registrada em `dependency-assessment.md` |
| Definir licença do repositório (LIC-001) | PO (Tiago Ventura) | aberta — exigida antes de qualquer exposição pública; PoC interno sem distribuição não tem obrigações |

## 9. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-11 | Plano inicial derivado da specification e analysis aprovadas; QO-001..003 e G-01..G-05 resolvidos como propostas (seção 0); direção SDK oficial `mcp` v2 confirmada pelo PO em conversa (open/local) | Agente SDD (plan) |
| 2026-12-11 | Revisão direcionada incorporando as ressalvas V-01..V-09 da plan-validation (`plan-validation.md`): `httpx2` + novas dependências (`opentelemetry-api`/`mcp-types`), `max_attempts=1` no enqueue, wiring `session_manager`/`transport_security`, `PROTECTED_PATHS`, fatos dos guias GitHub/Jira/Figma, revalidação na execução, validação de URL/SSRF, cascade/annotations snake_case, endpoint real de permissão; criada a subseção 0.1. Sem mudança de escopo ou de decisões aprovadas | Agente SDD (revisão do plano) |
| 2026-12-11 | Passo 1 da implementação: avaliações de dependências concluídas (`sdd-vulnerability` + `sdd-license-compliance`, ambas APROVADO COM RESSALVAS, nenhuma bloqueante — `dependency-assessment.md`); pins finais `mcp>=2.3,<3`, `httpx2>=2.12,<3`, `cryptography>=51` (pisos elevados conforme VULN-002/004/LIC-005), `mcp-types`/`opentelemetry-api` mantidos transitivos; migration V014 (`mcp_tokens`, `mcp_servers`, `mcp_server_config`, colunas MCP em `tools`) e settings (`mcp_server_enabled`, `mcp_credential_key`) criadas; dependências instaladas no ambiente de desenvolvimento | Agente SDD (implementação) |
| 2026-12-11 | Passo 1 — confirmações V-01/V-09 registradas em `dependency-assessment.md` (timeouts efetivos do cliente v2: 30 s connect/write/pool + 300 s read via `create_mcp_http_client`; utility in-memory: `mcp.client._memory.InMemoryTransport`); regressão completa 466/466 verde com as novas dependências; corrigido flaky pré-existente do digest (`test_digest_flow.py`: seed `now() - interval '1 hour'` caía fora da janela do detector entre 00:00–01:00 — agora `now()`); `alembic upgrade head` validado pela suíte (testcontainer) | Agente SDD (implementação) |
| 2026-12-11 | Passo 2 da implementação: `features/mcp/` — vault de credenciais (Fernet fail-closed sem chave + redação `<redacted>`), convenção de nomes `server__tool` (slug lower-ascii), `McpToken`/`McpTokenRepository`/`McpTokenService` (segredo `secrets.token_urlsafe(32)` exibido 1×, hash SHA-256 only no banco, validação em tempo constante, revogação idempotente, auditoria `mcp_token_created/revoked` sem segredos) + testes unitários (`test_mcp_vault.py`, `test_mcp_naming.py`, `test_mcp_tokens.py` — 38 verdes; AC-076, AC-081 parcial); regressão completa 504/504 verde; ruff/mypy limpos | Agente SDD (implementação) |
| 2026-12-11 | Passo 3 da implementação (superfície do servidor MCP): `server.py` (`build_mcp_server` — `MCPServer` v2 com as 5 ferramentas read-only `hanna_search_memory/hanna_list_conversations/hanna_get_conversation/hanna_list_schedules/hanna_list_tasks`, annotations `read_only_hint`; `streamable_http_app()` chamado para materializar o `session_manager` — V-03; middleware `ServerMiddleware` audita `tools/call` como `mcp_tool_called` sem argumentos crus), `tools.py` (funções puras com clamp 1–100, `ToolError` legível, sem vazamento de user_id/embedding), `server_auth.py` (guarda bearer fail-closed em 3 camadas — env ∧ toggle no app ∧ token; recusas 401/403 auditadas `mcp_request_denied`; dono único RN-006 resolvido via `find_single_user` e propagado no `scope["state"]`), `McpMountRoute` (rota ASGI dedicada em `server.py`) e admin `router.py`/`dto/`/`dependencies.py` (`GET/POST/DELETE /api/v1/mcp/tokens`, `GET/PATCH /api/v1/mcp/config`); wiring em `main.py` (montagem `/mcp` + `session_manager.run()` no lifespan + `PROTECTED_PATHS`/`PUBLIC_PATHS` + V-04). **Desvios registrados**: (a) nova setting `mcp_allowed_hosts` (CSV) — allowlist de Hosts LAN além dos loopbacks para `transport_security` (V-03 cobria apenas loopback; cenário LAN documentado no README pede entrada configurável); (b) `Mount` do Starlette não serve `/mcp` exato (regex `^/mcp/` → 307, quebraria clientes MCP reais) — montado via `McpMountRoute(BaseRoute)` dedicada, e `AuthMiddleware` dispensa também subcaminhos `/mcp/*` (bearer cobre todos). **Achado de infraestrutura**: pytest-asyncio 1.5 executa setup/teardown de fixtures assíncronas em tarefas diferentes, incompatível com cancel scopes anyio do SDK — `lifespan_app` em `tests/conftest.py` roda o lifespan em tarefa dedicada e os testes abrem a sessão SDK no corpo do teste. Testes: `test_mcp_guard.py` (6), `test_mcp_server_endpoint.py` (6 — handshake SDK real: initialize/tools/list/tools/call com dados do dono + varredura de segredos na auditoria), `test_mcp_server_tools.py` (8 — unit); regressão completa 525/525 verde; ruff/mypy limpos | Agente SDD (implementação) |
| 2026-12-11 | Passo 4 da implementação (conectores MCP externos): `McpServer` (models) + `McpServerRepository` (CRUD parcial com sentinela `UNSET`; remoção cascateia via V014), `connector.py` (validação de URL estrita http/https sem credenciais/fragmento e host canônico — V-07, sem allowlist de hosts por single-user local + cadastro explícito RN-029; `discover_tools`/`call_connector_tool` via `streamable_http_client` + `ClientSession` + `httpx2` com bearer; `sanitize_input_schema` remove `pattern`/`patternProperties` — padrão Nod; resultados com `redact`), `McpConnectorService` (CRUD + credencial no vault fail-closed + `test_connection` + `import_tools` com classificação por annotation — decisão 8: `read_only_hint` → `CONDICIONADA`, demais → `PROTEGIDA`, ajustável via `PATCH /api/v1/tools/{id}/permission` V-09; nomes `<server_slug>__<tool>` com `external_name`/`mcp_server_id`; auditoria `mcp_server_created/updated/deleted/connection_tested/mcp_tools_imported` sem segredos), extensões de `ToolRepository` (`create`/`find_by_name`/`find_with_origin`/`update_description`/`list_mcp_tools`) e `ToolPermissionRepository.find/upsert` com `conn` opcional (participam da transação do chamador), rotas `GET/POST /api/v1/mcp/servers`, `PATCH/DELETE .../{id}`, `POST .../test`, `POST .../import`, `GET .../tools` + DTOs que nunca expõem credencial (`has_credential`). **Bugs pré-existentes corrigidos**: (a) `_upsert_permission` UPDATE com parâmetro `$2` sem uso no SQL (asyncpg `IndeterminateDatatypeError`; nunca exercitado pela suíte anterior — agora `AND tool_id = $2`); (b) reimportação reportava a classificação derivada em vez do grant persistido (agora preserva o ajuste do dono — V-09). **Desvio registrado**: seam `transport` no construtor de `McpConnectorService` (testes apontam a descoberta a um servidor MCP real in-process via `httpx2.ASGITransport`; produção usa rede — `None`). Testes: `test_mcp_connector_import.py` (12 — servidor externo SDK real in-process: credencial criptografada/API sem claro, V-07 recusada com mensagem clara, 409 nome duplicado, descoberta real, classificação por annotation, reimportação preserva grant, cascade de remoção, auditoria sem segredos, fail-closed sem chave); regressão completa 537/537 verde; ruff/mypy limpos | Agente SDD (implementação) |
| 2026-12-11 | Passo 5 da implementação (chat: ferramentas externas): branch `ferramenta_externa` no detector (`proposals.py`) — prompt lista as ferramentas externas com clamp de 300 chars, `parse_proposals` valida o nome contra a lista disponível (descarte defensivo); classificação via `PermissionGuard.authorize` com `operation=CHAT_PROPOSAL_OPERATION` (RN-027/decisão 6): LIVRE/CONDICIONADA enfileiram `external_tool_call` com `idempotency_key=external_tool_call:{assistant_message_id}:{tool_name}` e `max_attempts=1` (V-02); PROTEGIDA → `ApprovalRequiredError` → cartão na conversa; `PermissionDeniedError` → descarte (guard audita `tool_action_denied` com `actor=system`); fallback de proposal quando guard/jobs não compõem. `proposal_executor._dispatch_external_tool`: varredura de propostas APROVADA → job com `idempotency_key=external_tool_call:{request.id}` + sumário de resposta adiada (precedente `_dispatch_consult`; chamada real fica no runner — V-06 num só lugar). Novo `features/mcp/runner.py`: `ExternalToolRunner.run` revalida no instante da execução ferramenta MCP habilitada + grant + servidor habilitado (V-06/AC-083), `connection_for` + `call_tool`; sucesso → `wrap_external_content` + mensagem do assistente + atividade CONCLUIDA + auditoria `mcp_tool_called`; falha de conector/revalidação → mensagem + atividade FALHOU + auditoria sem credencial + propagação (job DEAD sem retry — AC-082/V-02); erro remoto `ok=False` → registra e conclui o job. `McpConnectorService.call_tool`/`connection_for`; `McpToolInfo`/`find_mcp_tool`/`list_external_tools` no `permissions/repository.py`; `compose_worker` compõe guard + runner e registra o handler. Testes: `test_external_tool_flow.py` (12 — servidor MCP SDK real in-process via `httpx2.ASGITransport`: LIVRE sem cartão, CONDICIONADA com registro, PROTEGIDA cartão, negado descarte auditado, nome desconhecido descartado; aprovação→sweep→job→runner end-to-end com resultado no chat + atividade + auditoria; revogação de grant e servidor desabilitado bloqueiam a execução; conector inatingível e timeout registram falha sem vazar credencial; erro remoto conclui o job sem propagação; aprovação expirada não executa — RN-003) + `test_worker_composition.py` atualizado (handler `external_tool_call`); regressão completa 549/549 verde; ruff/mypy limpos | Agente SDD (implementação) |
| 2026-12-11 | Passo 6 da implementação (front + revogação): página `/mcp` (server page + view client, padrão `external-sites`) — seção **Servidor MCP** (toggle da camada do app com leitura das duas camadas e aviso quando a de deployment está off — REQ-061/064; tokens bearer: criar com segredo exibido 1× + listagem + revogar — REQ-062/063/AC-076/077) e seção **Conectores** (cadastro nome/URL/credencial opcional, ativar/desativar, remover com confirmação de cascade, testar conexão, importar ferramentas, lista de ferramentas com select de permissão por ferramenta + revogar — REQ-065/066/068/070, AC-079/081/083); **guias** GitHub/Jira/Figma em `guides.ts` com os fatos V-05 (GitHub remoto `https://api.githubcopilot.com/mcp/` + variante `/readonly`, nota stdio do repo open-source; Jira `https://mcp.atlassian.com/v1/mcp` com nota do descontinuado `/v1/sse` 2026-06-30 e Basic `email:token`; Figma Dev Mode local `http://127.0.0.1:3845/mcp` sem auth + `host.docker.internal` para contêiner); item de nav MCP (`nav-items.ts`); client `mcp.api.ts` (schemas Zod dos DTOs vigentes + mapeamento de erros de domínio: `invalid_url`/`mcp_vault_unavailable`/`connector_unreachable`/`mcp_tool_name_conflict`/409 nome duplicado). **Desvio registrado**: `DELETE /api/v1/tools/{tool_id}/permission` — AC-083 exige revogar ferramenta importada na UI, mas o `PATCH` vigente só faz upsert e `ToolService.revoke_permission` era código morto (sem rota); rota aditiva idempotente (204, auditoria `tool_permission_revoked`) reaproveitando serviço/auditoria vigentes + testes (`test_tools_api.py`: revogação remove grant e audita; idempotência sem grant). **Deploy/config**: `docker-compose.yml` — api recebe `HANNA_MCP_SERVER_ENABLED` (default false) e `HANNA_MCP_CREDENTIAL_KEY`; worker recebe a chave (runner descriptografa no instante da execução — V-06); seção MCP no `.env.example` da raiz (geração da chave, nota de fail-closed, `HANNA_MCP_ALLOWED_HOSTS`); `app/back/.env.example` fica para o passo 7 (docs). **Correção factual registrada**: geração de chave Fernet — o plano §5/§7 citava `openssl rand -base64 32`, que produz base64 **padrão** (pode conter `+`/`/`) rejeitado pelo Fernet; mensagens em `vault.py`/`settings.py`/`.env.example`/compose corrigidas para `Fernet.generate_key()` (ou `openssl rand -base64 32 \| tr '+/' '-_'`). Testes: `tests/e2e/mcp/mcp.spec.ts` (5 — token criar/revogar com segredo 1× e ausente da listagem; guias com endpoints corretos V-05; conector CRUD sem expor credencial + confirmação de cascade; URL inválida com mensagem amigável; toggle com restauração do estado) — 6/6 verdes contra a pilha compose real; lint/typecheck/build do front ok (rota `/mcp`); regressão completa 551/551 verde; ruff/mypy limpos | Agente SDD (implementação) |
| 2026-12-11 | Passo 7 da implementação (docs + regressão + validação ao vivo): seção "MCP — servidor e conectores externos" no `app/README.md` (habilitação em duas camadas, exemplo com SDK oficial, envs `HANNA_MCP_CREDENTIAL_KEY`/`HANNA_MCP_ALLOWED_HOSTS`, geração Fernet com a correção factual registrada no passo 6, redação da chave no backup via denylist vigente de `scripts/backup.sh`, cenário LAN documentado — QO-002, resumo dos guias V-05, limites do conector v1 — V-07); seção "Integrações MCP" no `app/back/.env.example`; **validação ao vivo** (pilha compose real + SDK oficial `mcp` v2): servidor — handshake `initialize` (protocol 2025-11-25), `tools/list` com as 5 ferramentas `read_only_hint=True`, `tools/call hanna_list_tasks` com dado real do dono, varredura sem vazamento de segredos, bearer inválido → 401; conector — mini servidor MCP real (porta 8123) via gateway do bridge: cadastro, `test` 200 (2 ferramentas), `import` com classificação por annotation correta (`get_weather`→CONDICIONADA, `create_issue`→PROTEGIDA) e nomes `<server_slug>__<tool>`, remoção em cascade 204; estado restaurado ao default (off) e artefatos de validação revogados/removidos; regressão completa 551/551 + Playwright 31/31 (5 falhas de timing na primeira rodada completa sob carga paralela do worker — flakes pré-existentes, verdes ao isolar e na re-execução) + lint/typecheck/build limpos; evidências consolidadas em `testing-evidence.md` | Agente SDD (implementação) |
| 2026-12-11 | Revisão independente pré-PR (`sdd-review`, contexto novo): `reviews/integracoes-mcp-independent-review.md` — veredito **Apto para PR** (0 BLOCKER, 0 REQUIRED, 1 RISK, 3 SUGGESTION; 25/25 IDs da spec com marcadores verificados independentemente; spot checks 82 testes verdes). **Correções aplicadas nesta etapa**: (a) RISK 1 — `hanna_get_conversation` agora confere `conversation.user_id == user_id` do dono do token (mensagem idêntica a "não encontrada" para não virar oráculo de existência) + teste dedicado (`test_mcp_server_tools.py` — 9 no arquivo); (b) SUGGESTION 2 — `build_transport_security` aceita origens `https://` para hosts extras de `HANNA_MCP_ALLOWED_HOSTS` (API atrás de proxy HTTPS na LAN); (c) SUGGESTION 3 — e2e do toggle restaura o estado em `try/finally` (pilha compartilhada). **Aceita como dívida técnica documentada**: SUGGESTION 4 — `mcp_tokens.label` com `DEFAULT ''` no banco vs `min_length=1` na API (inofensiva; alterar SQL de migração aplicada seria pior; só afeta insert direto via SQL). Regressão completa **552/552** verde; ruff/mypy limpos; front lint/prettier limpos | Agente SDD (implementação + revisão independente) |
| 2026-12-12 | Validação em uso real (deployment, conector GitHub MCP hospedado com PAT do dono — 49 ferramentas importadas: 29 CONDICIONADA / 20 PROTEGIDA): no chat, o modelo local emiteu o nome da ferramenta diretamente como `action_type` (`{"action_type": "github__search_repositories"}`) em vez do contrato `ferramenta_externa` + `params.name` — o parser descartava com "tipo de ação fora da lista fechada" e o turno respondia sem a ferramenta (observado em `chat_proposal_discarded`). **Correção**: normalização defensiva em `parse_proposals` — quando `action_type` fora da lista fechada é um nome da lista de ferramentas externas disponíveis, normaliza para `ferramenta_externa` com `params.name` preservando demais argumentos (log `chat_proposal_external_name_normalized`; sem ampliar a lista fechada; revalidação plena segue no detector/runner — decisão 6). Testes: `test_chat_proposals.py` +4 (normalização com/sem args extras; nome desconhecido ainda descartado; `None` desliga a normalização) — regressão completa **556/556** verde; ruff/mypy limpos; api/worker reconstruídos na pilha | Agente SDD (implementação — validação em uso) |
| 2026-12-12 | Validação em uso real — segunda rodada (mesmo conector GitHub): três achados restantes do modelo local 7B com o prompt/decoding originais. **Correções** (todas no detector `proposals.py`): (1) **decoding estruturado** — quando há catálogo externo, a detecção passa a usar `response_format` json_schema estrito com enum de `action_type` = tipos fixos ∪ nomes EXATOS do catálogo, com `temperature=0.0` (classificação determinística; verificado duas execuções idênticas) — o modelo fica fisicamente impedido de emitir nomes inexistentes (causa das alucinações `github__list_repositories` etc.); fallback automático repetindo o turno sem schema quando o servidor rejeita json_schema (log `chat_proposal_structured_detection_fallback`); (2) **reparo com escolha restrita** — se ainda assim o parse descarta por nome fora do catálogo (`unknown_tool_names_from_discards`), o detector faz uma segunda inferência com catálogo real e instrução de copiar nomes integralmente; (3) **correção de contrato da normalização** — quando o modelo emitia `action_type=<ferramenta>` com `params.name` sendo argumento da ferramenta (ex.: create_repository com `name: "hanna-poc-teste"`), o `setdefault` anterior perdia o nome; agora os argumentos são embrulhados em `params["params"]` (contrato que o runner lê) e a justificativa aninhada sobe para o item; (4) **prompt** — prioridade explícita das ferramentas externas sobre `consultar_site`, escolha pela descrição (não pelo nome), orientação busca→ferramenta de busca/localização, criação→ferramenta de criação, `cadastrar_site` exclusivo para allowlist de sites, aviso contra atração por nome, e "é melhor não propor nada do que propor ferramenta errada". Validação ao vivo com o modelo real: perfil→`github__get_me` ✓, issues→`github__list_issues` com params ✓, criar repositório→`github__create_repository` ✓ (cartão de aprovação — PROTEGIDA), busca/listagem de repositórios→`github__list_releases` (o MCP do GitHub não expõe "listar meus repositórios"; limite do modelo 7B após esgotar prompt-golf — registrado; nomes sempre válidos desde a correção 1). Testes: +14 (schema builder unit, `unknown_tool_names_from_discards` unit, normalização com colisão de `name`/forma aninhada, integração: reparo com escolha restrita com asserção do enum, fallback sem json_schema) — regressão completa **567/567** verde; ruff/mypy limpos; worker reconstruído na pilha | Agente SDD (implementação — validação em uso) |
