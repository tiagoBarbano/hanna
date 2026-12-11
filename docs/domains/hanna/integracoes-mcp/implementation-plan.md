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
> (G-01..G-05). As respostas abaixo são **propostas do plano** — a confirmação
> do PO no gate `implementationPlan` (ou ajuste na conversa) as torna definitivas
> e serão refletidas na tabela de QO da specification na etapa de traceability.

| # | Questão | Decisão (proposta) | Justificativa |
|---|---------|--------------------|---------------|
| 1 | **QO-001** — servidor MCP habilitado por default? | **Desabilitado (opt-in) em duas camadas**: env `HANNA_MCP_SERVER_ENABLED=false` (kill-switch de deployment) **e** toggle no app persistido em `mcp_server_config` (default `false`). Responde só com **ambas** ligadas. | Precedente `backup_enabled`/`schedules_enabled` (Análise §3.6); a spec REQ-064 exige toggle pelo dono **no app**, o env cobre operação sem redeploy; padrão conservador coerente com local-first |
| 2 | **QO-002** — escopo de rede | **Montar o servidor MCP na API existente, no path `/mcp`** — sem porta/serviço novo. Exposição = exposição da API (compose hoje publica `127.0.0.1:8001` → loopback por default). LAN só por mudança documentada no mapeamento de porta do compose, mantendo bearer obrigatório + auditoria. | Menor superfície nova; evita topology/healthcheck/compose extra; responde QO-002 sem decisão de infra além da existente; bearer + auditoria (REQ-062/063) cobrem o caso LAN |
| 3 | **QO-003** — quais servidores nos guias GitHub/Jira/Figma | **Somente servidores oficiais/first-party**: GitHub — `github/github-mcp-server` (GitHub MCP oficial; remoto hospedado ou container local); Jira — Remote MCP Server oficial da Atlassian; Figma — Dev Mode MCP Server oficial (HTTP local). Guias = conteúdo próprio da HANNA (docs + ajuda na UI) linkando esses servidores; **nenhum servidor de terceiros embutido**. | Elimina risco de licença/supply chain de pacotes de terceiros nos guias; tokens de usuário padrão de cada serviço; se um oficial não atender, decidir caso a caso com o PO (novo registro) |
| 4 | **G-01** — SDK vs. manual | **SDK oficial Python `mcp` v2** (MIT; pin `mcp>=2,<3`): servidor via `MCPServer` + app Streamable HTTP montado no FastAPI; cliente via `Client` + `streamable_http_client` com `httpx` AsyncClient próprio (bearer). | Decisão do PO em 2026-12-11 ("open para rodar local… gostei da sua sugestão"); v2 atende as revisões 2025 **e** 2026 do protocolo sem flag, cliente in-memory para testes, Python ≥3.11 (projeto usa 3.12); manual reimplementaria protocolo (risco de conformidade) |
| 5 | **G-02** — bearer vs. default-deny | Path `/mcp` **fora da autenticação por cookie** (entra em `PUBLIC_PATHS` apenas como "dispensado de cookie") com **middleware ASGI dedicado envolvendo o mount do SDK, fail-closed**: token ausente/inválido/revogado → 401 + auditoria; servidor desligado (env **ou** DB) → recusa + auditoria. Teste de guarda dedicado à superfície (padrão dos guards de `backup-restauracao`). | Não altera o `AuthMiddleware` (menor risco de regressão no núcleo); a autenticação real fica no mount MCP com falha fechada; guard testado impede regressão do default-deny |
| 6 | **G-03** — ferramentas externas no chat | **Fluxo consciente de classificação (espelho do `CommandService`)**: detector de propostas ganha a ação `ferramenta_externa`; na proposta, `PermissionGuard.authorize`: **negado** → descarta + audita; **PROTEGIDA** → solicitação de aprovação (operação `chat_proposal`, payload `action_type=ferramenta_externa`) → cartão no app; **LIVRE/CONDICIONADA** → job novo `external_tool_call` (executa imediato; CONDICIONADA já registra atividade dentro do guard). `ProposalExecutor._dispatch` ganha o branch `ferramenta_externa`: `confirm_approval` na borda + chamada do conector + resultado como mensagem do assistente (precedente `chat_consult`/`consult_runner`). | Cumpre RN-027 ponta a ponta reusando PermissionGuard/aprovações vigentes (decisão do PO); o chat atual não tem tool calling nativo (Análise §3.3) e este caminho é o de menor atrito (Análise §8) |
| 7 | **G-04** — credenciais externas | **Criptografia em repouso (Fernet via `cryptography`)**; chave em env `HANNA_MCP_CREDENTIAL_KEY` (32 bytes base64; `openssl rand -base64 32`), **fora do banco**; salvar credencial sem chave → **fail-closed**; API nunca retorna a credencial após salva (exibida uma única vez no formulário de criação); **redação** de representações do token em resultados de ferramentas, logs, auditoria e notificações (padrão Nod). | Sem precedente no código (Análise §3.8); Fernet é maduro e wheel-based; chave fora do DB impede que dump do banco exponha credenciais; redação cobre AC-081; sinergia com o backup: a denylist vigente de `backup.sh` (`KEY\|CREDENTIAL\|TOKEN…`) já redige essa env no artefato `config.gpg` |
| 8 | **G-05** — nomes/revogação | **Extensão aditiva da tabela `tools`**: colunas `mcp_server_id UUID REFERENCES mcp_servers(id) ON DELETE CASCADE` + `external_name TEXT`; convenção `tools.name = <server_slug>__<tool_name>` (slug sanitizado lower-ascii). `UNIQUE` preservada. Remoção do servidor cascateia tools+grants. Na importação, grant criado com classificação **derivada das annotations MCP** (`readOnlyHint=true` → `CONDICIONADA`; demais → `PROTEGIDA`), ajustável pelo dono via `PATCH /tools` vigente. | Resolve colisão entre servidores sem migration destrutiva; grants/revogação/auditoria continuam nos mecanismos vigentes (RN-027/REQ-070); defaults prudentes (padrão Nod/pattern 1) sem análise manual |

## 1. Arquitetura Proposta

```
api (FastAPI existente — nenhum serviço/porta novo; decisão 2)
  ├─ /mcp  (servidor MCP — NOVO)
  │    ├─ middleware ASGI bearer (fail-closed — decisão 5)
  │    │    └─ valida: env HANNA_MCP_SERVER_ENABLED ∧ mcp_server_config.enabled
  │    │       ∧ token ativo (SHA-256, compare_digest) → senão 401 + auditoria
  │    └─ SDK mcp v2 (MCPServer, streamable-http; revisões 2025+2026)
  │         └─ 5 ferramentas somente leitura (annotations readOnlyHint=true):
  │              hanna_search_memory · hanna_list_conversations ·
  │              hanna_get_conversation · hanna_list_schedules · hanna_list_tasks
  │              └─ reusam MemoryService/ConversationService/ScheduleService/
  │                 TaskService com user_id = dono único (RN-006)
  └─ /api/v1/mcp/*  (admin do dono — sessão cookie; default-deny vigente)
       ├─ GET/POST/DELETE tokens · GET/PATCH configuração do servidor
       └─ conectores: CRUD + credencial (vault, decisão 7) + testar/importar
          ferramentas (descoberta via SDK Client) · ferramentas importadas
          (listagem + revogação via PATCH /tools vigente)
  auditoria: AuditLogRepository (mcp_token_created/revoked,
  mcp_request_denied, mcp_tool_called, mcp_server_*, mcp_tools_imported)

worker (Poller existente)
  ├─ job NOVO external_tool_call — chamada de conector (SDK Client +
  │    bearer descriptografado in-memory; timeouts padrão do SDK; sem retry
  │    automático): resultado → mensagem do assistente na conversa +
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
`AuditLogRepository`, fila `jobs`, `PATCH /tools` (permissões), migrations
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
| Prompt injection/injeção de schema via servidor externo malicioso (Análise §5, spec R2) | defaults prudentes por annotation (não-`readOnlyHint` → PROTEGIDA); sanitização do schema importado (remover `pattern`/`patternProperties` antes de validação local — padrão Nod); resultados entram como dados na mensagem do assistente, nunca como instruções; chamada protegida passa por `confirm_approval` | Implementação + `sdd-security` na revisão |
| Abertura indevida do default-deny ao dispensar cookie em `/mcp` (Análise §5) | middleware bearer fail-closed no mount (decisão 5); guard dedicado (`test_mcp_guard.py`): `/mcp` **nunca** responde sem token válido ativo e servidor habilitado; auditoria de toda recusa | Implementação + testes |
| Vazamento de credenciais (Análise §5) | Fernet + chave fora do DB; exibição única; API nunca retorna credencial salva; redação de representações do token em resultados/logs/auditoria; teste dedicado varre artefatos por valores reais e padrões (espírito do `test_backup_config_redaction.py`) | Implementação + testes |
| Colisão de nomes `tools.name` / grants órfãos (Análise §5) | slug `server__tool` + `UNIQUE`; cascade `mcp_server_id`; teste de convenção e de remoção | Implementação + testes |
| Dependências novas (`mcp`, `cryptography`) — supply chain/licença | pins `mcp>=2,<3` e `cryptography>=44`; avaliação com `sdd-vulnerability` + `sdd-license-compliance` **antes do uso** (security-process §2, etapa 4); MIT/Apache-2.0 esperados | Implementação + agentes standalone |
| Regressão no fluxo de chat/propostas (Análise §5) | branches aditivos (detector/dispatch); suíte vigente (baseline 466) mantida verde; teste de cada classificação | Implementação + testes |
| Exposição acidental fora do loopback sem QO-002 respondido | decisão 2: sem porta nova; LAN exige mudança documentada no compose; bearer + auditoria em ambos os casos | Operação (Tiago Ventura) |
| Servidor externo indisponível/lento degradando o chat | timeouts padrão do SDK (30 s connect / 300 s read); sem retry automático; erro reportado ao agente e auditoria; núcleo intacto (REQ-069) + teste dedicado | Implementação + testes |
| Embeddings indisponível → `hanna_search_memory` falha | ferramenta retorna erro gracioso (payload de erro MCP), demais ferramentas seguem (REQ-069 por ferramenta) | Implementação |
| Job `external_tool_call` bloqueado por restore longo (poller sequencial) | aceitável (worker único, sem escala planejada — limite conhecido do modelo `jobs`, precedente V-08 de backup); timeouts limitam dano | Registro no plano |
| Dump de backup contém credenciais **criptografadas** | chave `HANNA_MCP_CREDENTIAL_KEY` fora do DB; denylist vigente de `backup.sh` já redige a env no `config.gpg`; documentação no README | Implementação + operação |
| Falha de conector sem notificação (decisão de escopo) | erro visível no chat + auditoria; notificação seria ruído em uso frequente — se o PO quiser, vira ajuste fino | PO (aceite no gate) |

Limites: v1 cobre Streamable HTTP (sem stdio/SSE/stdio-wrapper); token
estático (OAuth 2.1 = evolução futura registrada na spec §16); single-user
(RN-006); sem multi-instância/escala horizontal do servidor MCP.

## 4. Componentes Envolvidos

- `McpTokenService` (novo) — geração (segredo `secrets.token_urlsafe(32)`, hash SHA-256), listagem, revogação, validação constant-time; auditoria;
- `McpServerConfig` (novo) — toggle no app (tabela `mcp_server_config`, linha única); combinado com env (decisão 1);
- Bearer middleware (novo, `server_auth.py`) — ASGI fail-closed envolvendo o mount do SDK (decisão 5);
- Servidor MCP (novo, `server.py`/`tools.py`) — `MCPServer` com as 5 ferramentas de leitura + annotations; montagem do app Streamable HTTP;
- `McpVault` (novo, `vault.py`) — Fernet encrypt/decrypt + redação de segredos (decisão 7);
- `McpConnectorService` (novo) — CRUD de servidores, testar conexão + descoberta (SDK `Client` + `streamable_http_client` com bearer), importação de ferramentas com classificação por annotation (decisão 8);
- Runner `external_tool_call` (novo, `runner.py`) — handler do worker: chamada do conector, mensagem do assistente, atividade/auditoria, falha graciosa;
- Detector/executor de propostas (alterados) — ação `ferramenta_externa` nos dois caminhos (decisão 6);
- Front `features/mcp/` + página `/mcp` (novos) — servidor (toggle/tokens) + conectores (CRUD/guia/ferramentas).

## 5. Arquivos e Classes Afetados

### 5.1 Novos

- `app/back/src/hanna/features/mcp/__init__.py`, `models.py` (dataclasses `McpToken`, `McpServer`, `McpServerConfigState`), `repository.py` (`McpTokenRepository`, `McpServerRepository`, `McpServerConfigRepository`), `service.py` (`McpTokenService`, `McpServerAdminService`), `vault.py` (`McpVault`), `naming.py` (slug + convenção `server__tool`), `server.py` (`MCPServer` + montagem Streamable HTTP), `tools.py` (5 ferramentas de leitura), `server_auth.py` (middleware bearer), `connector.py` (fábrica de cliente SDK + descoberta + chamada), `runner.py` (handler `external_tool_call`), `router.py` (admin `/api/v1/mcp/*`), `dto/models.py`, `dependencies.py`;
- `app/back/src/hanna/migrations/versions/v014_V014.py` + `sql/V014__mcp.sql` — `mcp_tokens` (id, label, token_hash UNIQUE, created_at, revoked_at), `mcp_servers` (id, name UNIQUE, url, credential_encrypted, enabled, created_at, updated_at), `mcp_server_config` (id CHECK=1, enabled); `ALTER TABLE tools ADD COLUMN mcp_server_id UUID REFERENCES mcp_servers(id) ON DELETE CASCADE, ADD COLUMN external_name TEXT`;
- `app/back/tests/unit/test_mcp_vault.py`, `test_mcp_naming.py`, `test_mcp_tokens.py`, `test_mcp_server_tools.py` (mapeamento serviço↔ferramenta + annotations);
- `app/back/tests/integration/test_mcp_server_endpoint.py`, `test_mcp_guard.py`, `test_mcp_connector_import.py`, `test_external_tool_flow.py`;
- `app/front/src/features/mcp/mcp.api.ts`, `mcp-view.tsx` (seções servidor/conectores), `guides.ts` (texto dos guias GitHub/Jira/Figma — decisão 3);
- `app/front/src/app/(shell)/mcp/page.tsx`;
- `app/front/tests/e2e/mcp/mcp.spec.ts`.

### 5.2 Alterados

- `app/back/pyproject.toml` — dependências `mcp>=2,<3` e `cryptography>=44` (avaliadas antes do uso — §3);
- `app/back/src/hanna/config/settings.py` — `mcp_server_enabled: bool = False`, `mcp_credential_key: str | None = None` (descrições com marcadores SDD);
- `app/back/src/hanna/main.py` — montar app Streamable HTTP do SDK em `/mcp` envolto pelo middleware bearer; incluir router admin de MCP;
- `app/back/src/hanna/features/auth/middleware.py` — `/mcp` em `PUBLIC_PATHS` **apenas como dispensação de cookie** (a autenticação bearer é do mount — decisão 5), com comentário apontando o guard;
- `app/back/src/hanna/features/chat/proposals.py` — prompt do detector com ferramentas externas disponíveis (nome/descrição/importância) + branch `ferramenta_externa` (authorize → descarta/cartão/job `external_tool_call`);
- `app/back/src/hanna/features/chat/proposal_executor.py` — branch `ferramenta_externa` no `_dispatch` (`confirm_approval` + chamada do conector + registro);
- `app/back/src/hanna/worker/__main__.py` — compor runner e registrar handler `external_tool_call`;
- `docker-compose.yml` — envs `HANNA_MCP_SERVER_ENABLED` (default `false`) e `HANNA_MCP_CREDENTIAL_KEY` (interpolação do `.env`);
- `.env.example` (raiz) e `app/back/.env.example` — documentar as duas envs (geração da chave: `openssl rand -base64 32`; nota de redação no backup);
- `app/front/src/components/shell/nav-items.ts` — item `{ href: "/mcp", label: "MCP", icon: … }`;
- `app/back/README.md` — habilitação do servidor (duas camadas), geração de chave, procedimento LAN (QO-002/decisão 2), resumo dos guias.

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
| AC-082 | `test_external_tool_flow.py` (conector fora do ar → erro ao agente, chat segue; sem retry automático) | integração |
| AC-083 | `test_mcp_connector_import.py` (servidor desabilitado → ferramentas param de ser disponibilizadas/executadas; grant revogado via `PATCH /tools` → guard nega) + `mcp.spec.ts` | integração + e2e |
| AC-084 | `test_mcp_server_endpoint.py` (assert de que `tools/list` contém exatamente o conjunto de leitura; nenhum serviço de escrita/commands linkado no módulo do servidor) | integração |
| — | Regressão: suíte pytest completa (baseline 466 + novos), ruff, mypy; front lint/typecheck/build; Playwright | suíte |

Validação ao vivo (pós-implementação, autorização do PO): `docker compose up`
com `HANNA_MCP_SERVER_ENABLED=true` + chave; cliente MCP real (ex.: `mcp`
CLI/Inspector ou Claude Desktop) conectando em `http://127.0.0.1:8001/mcp`
com token gerado no app; opcional: conector GitHub MCP com token de dev do
dono. Evidências em `testing-evidence.md`.

## 7. Ordem de Implementação

1. **Dependências + config + migration V014** — pin `mcp`/`cryptography` (avaliados com `sdd-vulnerability`/`sdd-license-compliance` antes do uso), settings, V014 — verifica com `alembic upgrade head` em banco dev + ruff/mypy (pré-condição de tudo);
2. **Vault + naming + tokens** — `vault.py`, `naming.py`, `McpTokenService` — verifica com `test_mcp_vault.py`, `test_mcp_naming.py`, `test_mcp_tokens.py` (AC-076, AC-081 parcial);
3. **Superfície do servidor MCP** — `server.py`/`tools.py` (5 ferramentas + annotations), middleware bearer, mount em `/mcp`, `PUBLIC_PATHS`, endpoints admin de tokens/config — verifica com `test_mcp_server_endpoint.py` + `test_mcp_guard.py` (AC-075, AC-077, AC-078, AC-084);
4. **Conectores** — CRUD + credencial (vault) + descoberta/importação com classificação — verifica com `test_mcp_connector_import.py` (AC-079, AC-083 parcial);
5. **Chat** — branch do detector + dispatch do executor + job/handler `external_tool_call` — verifica com `test_external_tool_flow.py` (AC-080, AC-082);
6. **Front** — página `/mcp` + nav + api client + guias — verifica com lint/typecheck/build + `mcp.spec.ts` (AC-079..083 na UI);
7. **Docs + regressão + validação ao vivo** — `.env.example`, README, suíte completa, ruff/mypy, Playwright, validação compose — verifica com evidências no `testing-evidence.md`.

Dependências: 1→2/3/4; 2→3/4; 3→6 (contratos admin antes da UI); 4→5
(ferramentas importadas alimentam o detector); 3/4/5/6→7.

## 8. Decisões Pendentes

> Questões 1–8 da seção 0: propostas neste plano; a aprovação do gate
> `implementationPlan` pelo PO (ou ajuste na conversa) as confirma.
> Itens operacionais registrados:

| Questão | Responsável | Status |
|---------|-------------|--------|
| Confirmar respostas QO-001/002/003 e decisões G-01..G-05 (seção 0) | PO (Tiago Ventura) | aberta — no gate do plano |
| Refletir QO respondidas na specification (tabela §18) | Agente SDD (traceability) | registrada — pós-aprovação |
| Gerar `HANNA_MCP_CREDENTIAL_KEY` no host e habilitar `HANNA_MCP_SERVER_ENABLED=true` quando desejado | Operação (Tiago Ventura) | registrada — pré-condição de uso |
| Aceite de "falha de conector sem notificação in-app" (§3) | PO (Tiago Ventura) | aberta — no gate do plano |

## 9. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-11 | Plano inicial derivado da specification e analysis aprovadas; QO-001..003 e G-01..G-05 resolvidos como propostas (seção 0); direção SDK oficial `mcp` v2 confirmada pelo PO em conversa (open/local) | Agente SDD (plan) |
