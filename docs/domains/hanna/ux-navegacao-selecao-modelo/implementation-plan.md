# Implementation Plan — `Navegação agrupada e seleção de agente/modelo no chat`

> **Domínio:** `hanna` • **Feature:** `ux-navegacao-selecao-modelo`
> **Specification:** `docs/domains/hanna/ux-navegacao-selecao-modelo/specification.md`
> **Analysis:** `docs/domains/hanna/ux-navegacao-selecao-modelo/analysis.md`
> **Run SDD:** `docs/plan/sdd-runs/ux-navegacao-selecao-modelo.json`
> **Data:** 2026-12-12
> **Fontes:** specification aprovada; analysis (mapa de impactos);
> `sources/demanda-po-2026-12-12.md`; `sources/demanda-provedores-2026-12-12.md`
>
> O plano deriva da Specification aprovada e usa a Analysis como mapa de
> impactos. Não copia nem cria requisitos. A implementação só começa quando
> `implementationPlan` e `planValidation` estiverem `approved` no run.

---

## 1. Arquitetura Proposta

A solução opera em cinco frentes independentes que se integram no worker de
inferência e no shell do frontend.

### 1.1 Menu agrupado (front)

`nav-items.ts` passa de `SHELL_NAV_ITEMS: ShellNavItem[]` (lista plana) para
`SHELL_NAV_SECTIONS: NavSection[]`, onde cada seção tem `title` e `items`
mesmos itens/rotas de hoje, mais **Modelos** em Sistema (REQ-071):

- **Principal:** Dashboard, Chat;
- **Operação:** Tarefas, Agendamentos, Aprovações, Atividades;
- **Dados & Agentes:** Memória, Agentes;
- **Integrações:** MCP, Sites permitidos;
- **Sistema:** Backup, Modelos (`/models`).

`sidebar-content.tsx` renderiza as seções com títulos (`<h2>`/role de
cabeçalho de seção, WCAG 2.1 AA); `app-shell.tsx` mantém a busca
rota→item para o título da topbar achatando as seções (helper
`findNavItem`). Os dois consumidores (sidebar desktop e drawer mobile) já
compartilham `SidebarContent`, então a mudança é única nos três arquivos.

### 1.2 Registry de modelos + migration (back)

Nova feature `features/models/` (service/repository/router/dto), no padrão
de `features/agents/` e `features/mcp/`. Migration `V015__models.sql`:

- Tabela `inference_models`: `name` (nome interno, UNIQUE),
  `display_name`, `protocol` (`openai_compatible` | `anthropic`, CHECK),
  `provider` (`generic`|`chatgpt`|`claude`|`copilot`|`qwen_cloud`|
  `qwen_local`), `base_url`, `api_key_encrypted` (Fernet, opcional),
  `github_token_encrypted` + `github_token_expires_at` (REQ-080/RNF-019),
  `is_default`, datas. Índice **único parcial** `WHERE is_default` garante
  RN-030 no banco; o serviço reforça com `FOR UPDATE` na transação
  (precedente `agents/service.py#L223-L236`) e bloqueia remoção do padrão
  havendo outros modelos (RN-031).
- `conversations` ganha `model_id` e `agent_id` (FK opcional,
  `ON DELETE SET NULL` como rede de segurança; a realocação explícita para o
  padrão na remoção confirmada é feita pelo serviço na mesma transação —
  REQ-078/RN-032).
- **Seed inicial (QO-001):** boot idempotente (não migration — `env.py` só
  recebe a URL do banco): se o registry estiver vazio, insere o modelo de
  ambiente (`HANNA_INFERENCE_BASE_URL/_MODEL/_API_KEY`, chave criptografada)
  como `provider=generic`, `protocol=openai_compatible`, `is_default=TRUE`,
  via `INSERT ... ON CONFLICT (name) DO NOTHING` (seguro para API e worker
  competindo).

**Segredos (RNF-017/018/019):** novo módulo `shared/vault.py` com vault
Fernet genérico fail-closed + redação (extraído do padrão de
`features/mcp/vault.py`, que passa a delegar mantendo a API pública —
`McpVault`, `McpVaultError`, `redact`). Chave dedicada
`HANNA_MODELS_CREDENTIAL_KEY` (não reutiliza a chave MCP: segredos de
domínios distintos, blast radius separado; RNF-017 exige padrão, não a mesma
chave). A API nunca retorna a chave após salva (exibição mascarada), e
criação/edição/remoção/conexão são auditados sem segredo
(`AuditLogRepository.record`, padrão `mcp/service.py#L417-L441`).

### 1.3 Adaptadores de inferência + fábrica (back)

O contrato OpenAI atual do `InferenceClient` é extraído em
`inference/adapters/` (RN-036):

- `base.py` — `Protocol` `ProtocolAdapter`: autenticação (headers),
  montagem do payload, parse do streaming/SSE e mapeamento de erro;
- `openai_compatible.py` — comportamento idêntico ao vigente (Bearer,
  payload `model/messages/stream/max_tokens`, SSE `choices[0].delta.content`
  + `usage`, retry 5xx/429, `validate_loopback_url`);
- `anthropic.py` — contrato `/v1/messages`: `x-api-key` +
  `anthropic-version`, `system` como campo próprio, `max_tokens` obrigatório
  (constante no adaptador — parâmetros finos ficam fora do escopo, spec
  §3.2), SSE próprio (`content_block_delta`, `message_delta`, `message_stop`,
  `event: error`), uso de tokens mapeado dos eventos (ausente → `usage=None`,
  já tratado em `chat/service.py#L228`). Divergências exatas confirmadas
  contra a documentação oficial na implementação (questão registrada).
  Erros 401/403 → código `token_invalid` (RN-037).

`InferenceClient` permanece o tipo público (`stream`/`complete`/`aclose`),
composto pelo adaptador — preserva todos os call sites e a injeção de
transport usada nos testes (`tests/unit/test_inference_client.py`).

`inference/factory.py` — `ModelClientFactory`: resolve
`conversa → ModelRecord → ProtocolAdapter → InferenceClient` com cache
chaveado por `(model_id, protocol, base_url, fingerprint da chave)`,
LRU limitado (~32 clientes), invalidação na edição/remoção de modelo e
`aclose()` na evicção e no shutdown do worker (sem vazamento de fd).
Conversas sem seleção (incluindo as existentes) resolvem para o modelo
padrão (REQ-075); **RN-033:** o mesmo resolver alimenta o turno
(`AssistantTurnRunner`), a **detecção de propostas** (`ProposalDetector`) e o
**runner de consulta** (`ConsultRunner`) — decisão registrada na §8.

**RN-034:** cadastro/seleção reutilizam `validate_loopback_url` +
`HANNA_INFERENCE_ALLOW_NON_LOOPBACK` (sem novo mecanismo de política).

**Teste de conexão (QO-002):** `POST /models/{id}/test` faz uma chamada
mínima de geração (`max_tokens=1`) pelo adaptador resolvido — mesma
superfície do uso real — com resultado auditado sem segredo
(padrão `mcp/service.py#L443-L460`).

### 1.4 Copilot — device flow GitHub (back + front)

Decisão da análise §6: device flow roda **no backend** (não expõe client_id
a CORS nem faz polling no navegador). Endpoints na feature `models/`:

- `POST /models/copilot/connect` — solicita device code ao GitHub
  (`POST github.com/login/device/code`), retorna `user_code`,
  `verification_uri`, `interval`, `expires_in`;
- `GET /models/copilot/connection` — a cada chamada faz **um** poll do grant
  (`POST github.com/login/oauth/access_token`, `grant=device_code`); a UI
  faz o polling periódico. Estados: `pending` | `authorized` | `expired` |
  `error`. Em `authorized`, o token é criptografado (vault da §1.2) e
  persistido em `inference_models.github_token_*` com expiração (RN-037);
  eventos auditados sem token (RNF-019).

Opt-in de egress próprio: `HANNA_COPILOT_DEVICE_FLOW_ENABLED` (default
`false`) — o desvio `HANNA_INFERENCE_ALLOW_NON_LOOPBACK` cobre endpoints de
**inferência** (RN-034); o egress de **autenticação** (github.com) exige
opt-in dedicado explícito, fail-closed, documentado (§8). `client_id` via
`HANNA_COPILOT_GITHUB_CLIENT_ID` (client público do device flow — sem
client secret no produto; ver §8 para a confirmação do PO).

**RN-037:** turno com token expirado/inválido (401/403 do provedor) falha
com erro claro orientando reconectar em `/models`; sem reautenticação
silenciosa nem fallback.

### 1.5 Seleção por conversa + persona (back + front)

- `conversations`: colunas §1.2; DTO `ConversationUpdateRequest` estendido
  com `model_id`/`agent_id` opcionais (PATCH parcial — renomear continua
  funcionando); validação de existência do modelo/agente antes de persistir.
- Persona (REQ-077): `TurnContext.to_prompt_messages` recebe agente
  opcional e monta o system no padrão de `agents/runner.py#L102-L115`
  ("Você é {name}, ... especialidade em {specialty}. {instructions}"); sem
  agente, `SYSTEM_PROMPT` atual permanece. **RN-035:** nenhuma mudança em
  `PermissionGuard`/propostas — persona não passa na guarda (caminho
  verificado na implementação, AC-092).
- Front `chat-view.tsx`: dois `Select` no cabeçalho da conversa ativa
  (modelos + agentes, reaproveitando `features/agents/agents.api.ts`);
  seleção persiste via PATCH e sobrevive a reload (AC-089).

### 1.6 Fluxos principais

```mermaid
sequenceDiagram
    participant W as Worker (AssistantTurnRunner)
    participant F as ModelClientFactory
    participant R as Registry (DB)
    participant P as Provedor (endpoint)
    W->>R: conversa → model_id (ou padrão)
    W->>F: resolve(modelo)
    F->>R: linha + protocolo (cache)
    F-->>W: InferenceClient (adaptador)
    W->>P: payload do adaptador (auth do adaptador)
    P-->>W: SSE → mensagem persistida + métricas
```

Device flow: UI `/models` → `POST /models/copilot/connect` → dono confirma
no GitHub → `GET /models/copilot/connection` (poll) → token criptografado
no registry → turnos futuros do preset Copilot autenticam com esse token.

## 2. Alternativas Técnicas Consideradas

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Resolução de modelo: (a) fábrica/lookup com cache + invalidação; (b) cliente por turno sob demanda; (c) parâmetros por chamada no `InferenceClient` | (a) controla ciclo de vida (fd/memória), reusa conexões, invalidação simples; exige fábrica + evicção. (b) sem estado, mas handshake TLS por turno e descarte de conexões. (c) reescreve o contrato vigente — alto risco de regressão (QO-001) | (a) **escolhida** |
| Vault: (a) reutilizar `McpVault` direto; (b) módulo genérico em `shared/` com chave dedicada; (c) vault próprio copiado | (a) acopla feature models a MCP (domínios distintos). (b) DRY, sem acoplamento, blast radius separado; exige toque mínimo em MCP (delegação, API preservada). (c) duplica criptografia | (b) **escolhida** — chave dedicada `HANNA_MODELS_CREDENTIAL_KEY` |
| Unicidade do padrão (RN-030): (a) índice único parcial + `FOR UPDATE` no serviço; (b) só serviço/transação | (a) defesa em profundidade — o banco rejeita dois padrões mesmo sob corrida; (b) falha sob corrida sem constraint | (a) **escolhida** |
| Seed inicial (QO-001): (a) dentro da migration V015; (b) boot idempotente (`ON CONFLICT DO NOTHING`) | (a) migration não enxerga env de inferência (`env.py` só recebe URL); (b) simples, compatível com API+worker competindo | (b) **escolhida** |
| Teste de conexão (QO-002): (a) chamada mínima de geração pelo adaptador; (b) `GET /models` do endpoint; (c) ambos | (a) mesma superfície do uso real, funciona p/ todos os adaptadores; (b) nem todo servidor OpenAI-compatible expõe listagem | (a) **escolhida** |
| Persistência da seleção: (a) colunas `model_id`/`agent_id` com FK; (b) JSONB de configurações | (a) integridade referencial, contagem agregada simples (REQ-073/078), coerente com spec §10 "referência"; (b) sem FK, consultas frágeis | (a) **escolhida** |
| Adaptadores: (a) classes por contrato atrás de `Protocol`; (b) subclassing do `InferenceClient`; (c) funções de tradução por chamada | (a) fronteira clara auth/endpoint/serialização (RN-036), `InferenceClient` preserva API pública; (b) auth+SSE entrelaçados — herança frágil; (c) espalha o contrato | (a) **escolhida** |
| Token Copilot: (a) colunas na tabela do registry; (b) tabela genérica de credenciais OAuth | (a) Copilot é o único provedor OAuth — superfície mínima; (b) extensível a futuro, mas speculative generality | (a) **escolhida** |
| HTTP do device flow: (a) `httpx`; (b) `httpx2` | (a) dependência de runtime já usada no backend; (b) `httpx2` existe só por exigência do SDK MCP | (a) **escolhida** |
| Polling do grant: (a) backend polla, UI consulta status; (b) front polla o GitHub | (a) segredo/client fora do navegador, sem CORS; (b) expõe client_id e polling a CORS — desaconselhado (RNF-019) | (a) **escolhida** |
| App OAuth GitHub: (a) app próprio do dono (device flow habilitado, escopo mínimo, client público sem secret, `client_id` via env); (b) reutilizar client_id público de terceiro (ex.: GitHub CLI); (c) token manual (colado) | (a) controle/escopo mínimos e auditáveis do app do dono; requer criação única pelo dono. (b) depende de app de terceiro (escopo/rate-limit/revogação fora de controle). (c) já descartado pelo PO (spec §16.8) | (a) **proposta** — confirmação do PO no gate (§8) |
| Opt-in de egress de autenticação: (a) reutilizar `HANNA_INFERENCE_ALLOW_NON_LOOPBACK`; (b) opt-in dedicado `HANNA_COPILOT_DEVICE_FLOW_ENABLED` | (a) mistura inferência e autenticação em um único desvio de RN-009; (b) decisão explícita e documentada por tipo de egress, fail-closed | (b) **escolhida** |
| Catálogo de presets: (a) constante em código (`features/models/presets.py`); (b) tabela/seed no banco | (a) presets são estáveis por versão de API do provedor; atualização previsível via release; RN-036 mapeia adaptador por **protocolo**, não por preset. (b) overhead de migration e risco de o dono corromper presets | (a) **escolhida** |

## 3. Riscos Técnicos, Modos de Falha e Limites

| Risco | Mitigacao/Controle | Responsável |
|-------|--------------------|-------------|
| Arquitetural: único `InferenceClient` global imutável; mudar a cadeia de resolução (turno + propostas + consulta) é o maior impacto | Fábrica com cache + resolver único compartilhado pelos três consumidores; `InferenceClient` preserva API pública; testes existentes de cliente como rede de proteção | Agente SDD (implementation) |
| RN-033: detecção de propostas/consulta em outro modelo que o turno (dois modelos na mesma conversa) | Decisão fechada: **ambos** usam o modelo da conversa via mesmo resolver (§8); teste de integração dedicado | Agente SDD (implementation) |
| Segredo exposto (chave de API/token) em logs, auditoria ou UI | Vault Fernet fail-closed + API nunca retorna segredo + redação de defesa + auditoria sem segredo (padrão MCP); testes de log/auditoria/resposta (AC-087/095/097) | Agente SDD (implementation) |
| Invariantes de padrão (RN-030/031) sob concorrência | Índice único parcial no banco + `FOR UPDATE` na transação de marcação/remoção; teste de concorrência com testcontainers | Agente SDD (implementation) |
| Remoção de modelo em uso (REQ-078): realocação não-atômica ou perda de estado de conversa | Remoção + realocação na mesma transação; FK `ON DELETE SET NULL` como backstop; teste integration de realocação (AC-093) | Agente SDD (implementation) |
| Egress ampliado: registry abre múltiplos endpoints de rede | Reuso integral de `validate_loopback_url` + opt-in vigente (RN-034); sem novo mecanismo; teste AC-088 | Agente SDD (implementation) |
| Device flow: segredo do client, polling sem limite, expiração mal tratada podem travar o fluxo ou expor segredo | Client público **sem secret**; polling com `interval`/`expires_in` do GitHub e limite de tentativas; token criptografado; RN-037 sem reautenticação silenciosa; testes de estado (pend/expirado/erro) com transport mock | Agente SDD (implementation) |
| Adaptador Anthropic: divergências de schema/streaming/erros — parsing OpenAI-first por omissão faria turnos Claude falharem ou silenciar dados | Adapter próprio com testes unitários de SSE/usage/erro por evento; confirmação contra documentação oficial na implementação; `usage` ausente já é degradado (não falha) | Agente SDD (implementation) |
| RN-037: erro de auth do provedor precisa virar mensagem clara sem vazar token | Mapeamento 401/403 → código `token_invalid` no adaptador; corpo de erro truncado e sem segredo (padrão vigente `client.py#L254-L260`) | Agente SDD (implementation) |
| Multiplexação de clientes por modelo+adaptador: vazamento de fd/memória | Cache LRU limitado + `aclose()` na evicção e no shutdown; invalidação na edição/remoção de modelo | Agente SDD (implementation) |
| Métricas de turno (TTFT/tokens/s) degradam p/ adaptador sem evento de uso (Claude) | Mapear `message_delta`/`message_start`; ausente → `usage=None` (comportamento já tratado em `chat/service.py#L228`) — degradação informada, não falha | Agente SDD (implementation) |
| Compatibilidade: conversas existentes e seed (QO-001) precisam equivaler ao comportamento atual | Seed idempotente como padrão com protocolo genérico; conversas sem seleção resolvem ao padrão; teste de fluxo vigente preservado (baseline 574 testes) | Agente SDD (implementation) |
| Refactor do menu toca sidebar + drawer + topbar de uma vez | Estrutura única (`SHELL_NAV_SECTIONS`) com helper de busca achatada; e2e cobre as 5 seções e todas as rotas (AC-085) | Agente SDD (implementation) |
| Egress de autenticação (github.com) fora do escopo literal de RN-034 | Opt-in dedicado `HANNA_COPILOT_DEVICE_FLOW_ENABLED` (default off) + documentação no código; decisão registrada na §8 com apoio do PO | Tiago Ventura (PO) — política; agente — implementação |
| Presets com endpoint fixo em código viram ponto único de mudança quando a API evoluir | Constantes versionadas com atualização via release; cadastro genérico OpenAI-compatible permanece como caminho de extensão (spec §3.2) | Tiago Ventura (PO) |
| Ciclo de vida de `httpx.AsyncClient` por modelo (fd) | Coberto pela linha "Multiplexação" acima (LRU + aclose) | Agente SDD (implementation) |

## 4. Componentes Envolvidos

- `SHELL_NAV_SECTIONS` (`nav-items.ts`) — estrutura de menu agrupada (fonte única de sidebar, drawer e topbar);
- `SidebarContent` / `AppShell` — renderização das seções e busca rota→item;
- Página `/models` + `features/models/` (front) — CRUD, presets, teste de conexão, aviso de remoção, "Conectar com GitHub";
- Seletores de agente/modelo no cabeçalho do chat (`chat-view.tsx`) + `chat.api.ts` (schemas zod + PATCH de seleção);
- `features/models/` (back) — registry: `service.py`, `repository.py`, `router.py`, `dto/models.py`, `presets.py`, `device_flow.py`;
- `V015__models.sql` + `v015_V015.py` — tabela do registry + colunas de seleção em `conversations`;
- `shared/vault.py` — vault Fernet genérico fail-closed + redação (MCP delega, API pública preservada);
- `inference/adapters/` (`base.py`, `openai_compatible.py`, `anthropic.py`) — contratos de protocolo (RN-036);
- `inference/factory.py` — `ModelClientFactory` (cache por modelo+adaptador, evicção, shutdown);
- Composição `main.py` / `worker/__main__.py` — injeção do factory/resolver e seed idempotente (QO-001);
- `features/conversations/` — colunas de seleção, DTO/PATCH estendidos, persona no `TurnContext`;
- `features/chat/` — `AssistantTurnRunner`, `ProposalDetector` e `ConsultRunner` consumindo o resolver (RN-033);
- `AuditLogRepository` — eventos de registry/conexão sem segredo (RNF-018/019);
- Configuração `settings.py` + `.env.example` — `HANNA_MODELS_CREDENTIAL_KEY`, `HANNA_COPILOT_DEVICE_FLOW_ENABLED`, `HANNA_COPILOT_GITHUB_CLIENT_ID`.

## 5. Arquivos e Classes Afetados

### 5.1 Novos

- `app/back/src/hanna/migrations/versions/sql/V015__models.sql` — tabela `inference_models` + colunas `model_id`/`agent_id` em `conversations` + índice único parcial do padrão;
- `app/back/src/hanna/migrations/versions/v015_V015.py` — wrapper Alembic (forward-only, padrão V014);
- `app/back/src/hanna/shared/vault.py` — `SecretVault` (Fernet fail-closed) + `redact_secret`;
- `app/back/src/hanna/features/models/__init__.py`;
- `app/back/src/hanna/features/models/dto/models.py` — DTOs do registry, presets, teste de conexão e device flow (sem campos de segredo);
- `app/back/src/hanna/features/models/repository.py` — CRUD + contagem/realocação de conversas + padrão único;
- `app/back/src/hanna/features/models/service.py` — invariantes RN-030/031, auditoria, validação RN-034, teste de conexão;
- `app/back/src/hanna/features/models/presets.py` — catálogo de presets (ChatGPT, Claude, Copilot, Qwen nuvem, Qwen local);
- `app/back/src/hanna/features/models/device_flow.py` — state machine do device flow GitHub (iniciar/poll/armazenar token);
- `app/back/src/hanna/features/models/router.py` — endpoints `/models` (CRUD, padrão, teste, uso, copilot/connect, copilot/connection);
- `app/back/src/hanna/inference/adapters/__init__.py`;
- `app/back/src/hanna/inference/adapters/base.py` — `Protocol` `ProtocolAdapter`;
- `app/back/src/hanna/inference/adapters/openai_compatible.py` — contrato OpenAI extraído do `InferenceClient` vigente;
- `app/back/src/hanna/inference/adapters/anthropic.py` — contrato `/v1/messages`;
- `app/back/src/hanna/inference/factory.py` — `ModelClientFactory` + resolver de modelo da conversa com fallback ao padrão;
- `app/front/src/app/(shell)/models/page.tsx` — rota da página de modelos;
- `app/front/src/features/models/models.api.ts` — schemas zod + chamadas do registry/device flow;
- `app/front/src/features/models/models-view.tsx` — UI de gestão (CRUD, presets, teste de conexão, remoção com aviso, conexão GitHub);
- `app/front/tests/e2e/models/models-manage.spec.ts` — e2e da página de modelos;
- Testes (backend): `tests/unit/test_models_service.py`, `tests/unit/test_models_presets.py`, `tests/unit/test_models_vault.py`, `tests/unit/test_inference_adapter_openai.py`, `tests/unit/test_inference_adapter_anthropic.py`, `tests/unit/test_models_device_flow.py`, `tests/integration/test_models_api.py`, `tests/integration/test_models_seed.py`, `tests/integration/test_chat_model_selection_flow.py`, `tests/integration/test_models_device_flow_api.py`.

### 5.2 Alterados

- `app/back/src/hanna/inference/client.py` — compor `ProtocolAdapter` (OpenAI-compatible por padrão), preservando API pública e injeção de transport;
- `app/back/src/hanna/config/settings.py` — novas settings (`models_credential_key`, `copilot_device_flow_enabled`, `copilot_github_client_id`);
- `app/back/src/hanna/main.py` — composição do factory/resolver, registro do router `models`, seed idempotente;
- `app/back/src/hanna/worker/__main__.py` — factory/resolver injetados em `AssistantTurnRunner`, `ProposalDetector` e `ConsultRunner`; encerramento fecha clientes em cache;
- `app/back/src/hanna/features/mcp/vault.py` — delegar ao `shared/vault.py` mantendo `McpVault`/`McpVaultError`/`redact`;
- `app/back/src/hanna/features/conversations/repository.py` — entity/colunas `model_id`/`agent_id`;
- `app/back/src/hanna/features/conversations/service.py` — PATCH de seleção + persona opcional no `TurnContext.to_prompt_messages`;
- `app/back/src/hanna/features/conversations/dto/models.py` — `ConversationUpdateRequest` com `model_id`/`agent_id` opcionais;
- `app/back/src/hanna/features/conversations/router.py` — PATCH estendido (renomear + seleção);
- `app/back/src/hanna/features/chat/service.py` — `AssistantTurnRunner` resolve modelo da conversa (RN-033/fallback);
- `app/back/src/hanna/features/chat/proposals.py` — `ProposalDetector` usa o modelo da conversa;
- `app/back/src/hanna/features/chat/consult_runner.py` — `ConsultRunner` usa o modelo da conversa (system prompt próprio preservado);
- `app/front/src/components/shell/nav-items.ts` — `SHELL_NAV_SECTIONS` + item Modelos + helper achatado;
- `app/front/src/components/shell/sidebar-content.tsx` — renderização por seção com títulos;
- `app/front/src/components/shell/app-shell.tsx` — busca rota→item sobre estrutura agrupada;
- `app/front/src/features/chat/chat-view.tsx` — seletores de modelo/agente no cabeçalho + persistência;
- `app/front/src/features/chat/chat.api.ts` — schemas de seleção + chamada de PATCH;
- `app/front/tests/e2e/chat/chat-flow.spec.ts` — cobertura dos seletores (persistência após reload);
- `.env.example` — documentação das novas variáveis.

## 6. Testes Previstos

Baseline obrigatório: suíte atual verde (574 testes backend) permanece
verde; backend pytest + testcontainers; e2e Playwright por feature em
`app/front/tests/e2e/`.

| Critério | Teste | Tipo |
|----------|-------|------|
| AC-085 (REQ-071) | `models-manage.spec.ts` + `chat-flow.spec.ts`: 5 seções com os itens exatos de REQ-071 e todas as rotas acessíveis (sidebar e drawer) | e2e |
| AC-086 (REQ-072/073) | `test_models_api.py`: criar/listar/editar/remover; nome interno único, exibição e chave opcional | integracao |
| AC-086 (REQ-072/073) | `test_models_service.py`: validações do serviço (nome único, chave opcional, montagem de linhas do registry) | unitario |
| AC-087 (RNF-017) | `test_models_vault.py`: criptografia/redação fail-closed | unitario |
| AC-087 (RNF-017) | `test_models_api.py`: resposta/listagem sem chave em texto claro + captura de logs sem segredo | integracao |
| AC-088 (RN-034) | `test_models_service.py`: endpoint de rede recusado sem opt-in (mensagem clara) e aceito com `HANNA_INFERENCE_ALLOW_NON_LOOPBACK`; reuso de `validate_loopback_url` | unitario |
| AC-088 (RN-034) | `test_models_api.py`: cadastro/seleção via API recusam endpoint de rede sem opt-in | integracao |
| AC-089 (REQ-074) | `test_chat_model_selection_flow.py`: PATCH persiste seleção; turno usa o modelo selecionado (transport mock) | integracao |
| AC-089 (REQ-074) | `chat-flow.spec.ts`: seletor de modelo persiste após recarregar a página | e2e |
| AC-090 (REQ-075, RN-030) | `test_models_api.py`: conversa sem seleção usa o padrão; marcar novo padrão remove o anterior e não afeta conversas com seleção própria; `test_models_seed.py` (QO-001) | integracao |
| AC-091 (REQ-076/077) | `test_chat_model_selection_flow.py`: persona do agente molda o prompt; sem agente, comportamento idêntico ao atual | integracao |
| AC-091 (REQ-076/077) | `chat-flow.spec.ts`: seletor de agente no cabeçalho e persistência | e2e |
| AC-092 (RN-035) | `test_chat_proposals.py` (existente) verde + teste novo: `PermissionGuard` invocado igualmente com persona ativa (nada liberado/bloqueado pela persona) | integracao |
| AC-093 (REQ-078, RN-032) | `test_models_api.py`: remoção confirmada realoca conversas afetadas na mesma transação, nenhuma mensagem perdida | integracao |
| AC-093 (REQ-078, RN-032) | `models-manage.spec.ts`: aviso com conversas afetadas antes da confirmação | e2e |
| AC-094 (RN-031) | `test_models_api.py`: remoção do padrão bloqueada com outros existentes + orientação; concorrência: duas marcações simultâneas de padrão (testcontainers) | integracao |
| AC-095 (RNF-018) | `test_models_api.py`: criação/edição/remoção auditadas sem a chave de API | integracao |
| AC-096 (REQ-079) | `test_models_presets.py`: catálogo de presets (provedor/protocolo/endpoint pré-preenchido) | unitario |
| AC-096 (REQ-079) | `test_models_api.py`: cadastro a partir de cada preset (só credenciais + nome) e aparecimento na seleção do chat | integracao |
| AC-096 (REQ-079) | `models-manage.spec.ts`: fluxo de preset na UI de `/models` | e2e |
| AC-097 (REQ-080, RNF-019) | `test_models_device_flow.py`: state machine do device flow (iniciar/poll/expira/erro), token criptografado, sem texto claro em logs/auditoria/respostas (transport mock do GitHub) | unitario |
| AC-097 (REQ-080, RNF-019) | `test_models_device_flow_api.py`: endpoints de conexão persistem token criptografado; eventos auditados sem token | integracao |
| AC-097 (REQ-080, RNF-019) | `models-manage.spec.ts`: botão "Conectar com GitHub" com opt-in desligado exibe mensagem clara | e2e |
| AC-098 (REQ-079, RN-036) | `test_inference_adapter_openai.py`/`test_inference_adapter_anthropic.py`: serialização/SSE/erros por contrato | unitario |
| AC-098 (REQ-079, RN-036) | `test_chat_model_selection_flow.py`: turno Claude usa adaptador Anthropic, Qwen local usa llama-server (transport mock) | integracao |
| RN-033 | `test_chat_model_selection_flow.py`: detecção de propostas e consulta web usam o modelo da conversa (mesmo resolver do turno) | integracao |
| RN-037 | `test_inference_adapter_anthropic.py`: 401/403 → erro claro orientando reconectar, sem reautenticação silenciosa | unitario |
| RN-037 | `test_chat_model_selection_flow.py`: turno com token inválido falha com mensagem orientando reconectar | integracao |
| QO-002 | `test_models_api.py`: teste de conexão com chamada mínima auditada (sucesso e falha informada) | integracao |
| Regressão | Suíte completa backend (baseline 574 verdes) + `test_inference_client.py` + `test_mcp_vault.py` (API pública preservada); front: `npm run typecheck` e `npm run lint` como evidência complementar da esteira | unitario |

## 7. Ordem de Implementação

1. **Migration V015 + seed idempotente (QO-001)** — `V015__models.sql`,
   wrapper Alembic, seed no boot com `ON CONFLICT DO NOTHING` — verifica
   com `test_migrations.py` (V015 aplicada) e `test_models_seed.py`
   (AC-090, QO-001);
2. **Vault genérico** — `shared/vault.py` + delegação de `features/mcp/vault.py`
   (API pública preservada) — verifica com `test_mcp_vault.py` (inalterado)
   e `test_models_vault.py` (RNF-017);
3. **Registry (CRUD + invariantes + auditoria + RN-034 + QO-002)** —
   feature `models/` sem adaptadores ainda (teste de conexão usa o caminho
   OpenAI-compatible vigente) — verifica com `test_models_api.py` e
   `test_models_service.py` (AC-086..088, AC-094/095, QO-002);
4. **Extração do adaptador OpenAI-compatible** — `inference/adapters/` +
   `InferenceClient` como fachada — verifica com `test_inference_client.py`
   existente verde + `test_inference_adapter_openai.py` (comportamento
   preservado, QO-001);
5. **Adaptador Anthropic** — `anthropic.py` (auth, system, max_tokens, SSE,
   usage, erro 401/403) — verifica com `test_inference_adapter_anthropic.py`
   (AC-098, RN-036/037);
6. **Fábrica + resolver + wiring do worker (RN-033)** — `ModelClientFactory`,
   fallback ao padrão, injeção em `AssistantTurnRunner`, `ProposalDetector`
   e `ConsultRunner`, encerramento fecha cache — verifica com
   `test_worker_composition.py` + `test_chat_model_selection_flow.py`
   (AC-089/090, RN-033);
7. **Seleção por conversa + persona** — colunas/DTO/PATCH + persona no
   `TurnContext` — verifica com `test_chat_model_selection_flow.py` e
   `test_chat_proposals.py` (AC-089/091/092);
8. **Front: menu + `/models`** — `SHELL_NAV_SECTIONS`, página de modelos
   (CRUD, presets, teste de conexão, remoção com aviso) — verifica com
   `models-manage.spec.ts` e e2e de navegação (AC-085/086/093/094/096);
9. **Front: seletores no chat** — cabeçalho da conversa + persistência —
   verifica com `chat-flow.spec.ts` estendido (AC-089/091);
10. **Device flow GitHub** — backend (`device_flow.py` + endpoints) + UI
    "Conectar com GitHub" + RN-037 — verifica com `test_models_device_flow*.py`
    (transport mock) e gating e2e com opt-in desligado (AC-097, RNF-019,
    RN-037);
11. **Validação final** — suíte completa backend (baseline + novos),
    Playwright, `typecheck`/`lint`, marcadores `SDD:` nos código tocado —
    verifica com evidências na etapa de validation/traceability do run.

## 8. Decisões Pendentes

| Questão | Responsável | Status |
|---------|-------------|--------|
| App OAuth do GitHub para o device flow: proposta — **app próprio do dono** (device flow habilitado, escopo mínimo da API do Copilot, client público **sem secret**, `client_id` via `HANNA_COPILOT_GITHUB_CLIENT_ID`); alternativas descartadas: client_id público de terceiro (dependência/escopo fora de controle) e token manual (descartado pelo PO na spec §16.8) | Tiago Ventura (PO) | `resolvida` — proposta confirmada pelo PO na conversa de 2026-12-12 ("podemos seguir assim. Plano aprovado"); o dono cria o app e fornece o `client_id` antes do marco 10 |
| Chave de criptografia do registry: dedicada `HANNA_MODELS_CREDENTIAL_KEY` (vault genérico em `shared/`, MCP delega) em vez de reutilizar `HANNA_MCP_CREDENTIAL_KEY` — RNF-017 exige padrão, não a mesma chave | Responsável técnico (plano) | `resolvida` — neste plano (§1.2, §2) |
| Escopo de RN-033 nas inferências auxiliares: **incluir** detecção de propostas (`ProposalDetector`) e runner de consulta (`ConsultRunner`) — ambos atendem a conversa; incluir os dois evita dois modelos na mesma conversa | Responsável técnico (plano) | `resolvida` — neste plano (§1.3, §3) |
| Cache/evicção dos clientes por modelo: fábrica LRU (~32) chaveada por modelo+adaptador, invalidação na edição/remoção, `aclose()` na evicção/shutdown | Responsável técnico (plano) | `resolvida` — neste plano (§1.3, §3) |
| Egress de autenticação do device flow (github.com): opt-in dedicado `HANNA_COPILOT_DEVICE_FLOW_ENABLED` (default off) em vez de reutilizar o desvio de inferência — decisão de política registrada | Responsável técnico (plano), com apoio do PO | `resolvida` — neste plano (§1.4, §2); ciência do PO no gate |
| Mapeamento do contrato Anthropic (system próprio, `max_tokens` obrigatório, eventos SSE, uso de tokens, formato de erro): dimensionado na §1.3; divergências exatas confirmadas contra a documentação oficial na implementação | Responsável técnico (plano/implementação) | `resolvida` — desenho no plano; confirmação na implementação (§1.3) |
| Catálogo de presets: constante em código (`features/models/presets.py`); protocolo do modelo semeado do ambiente = `openai_compatible`/`generic` (compatibilidade atual, QO-001) | Responsável técnico (plano) | `resolvida` — neste plano (§1.2, §2) |
| E2E do device flow (depende de conta GitHub externa): lógica completa cobrada em integração com transport mock do GitHub; e2e cobre o gating da UI (opt-in desligado → mensagem clara) e o fluxo de início até exibição de código/URI | Responsável técnico (plano) | `resolvida` — neste plano (§6) |
| Transparência (análise §7): "13 itens" do contexto da spec é imprecisão — a enumeração normativa do REQ-071 (11 existentes + Modelos) governa; Gemini/Azure seguem fora de escopo, cadastro genérico como extensão | Tiago Ventura (PO) | `resolvida` — sem impacto no desenho (§1.1, §2) |

## 9. Retificações Pós-Validação (2026-12-12)

Retificações derivadas da validação independente do plano
(`reviews/ux-navegacao-selecao-modelo-plan-validation.md`, veredicto
aprovado com ressalvas; achados QA-001..006):

- **QA-001 (RN-037 no Copilot):** o mapeamento RN-037 passa a valer para o
  adaptador **genérico OpenAI-compatible** também, não só o Anthropic:
  respostas 401/403 de endpoints com token GitHub (Copilot) — e de qualquer
  endpoint compatível — viram `token_invalid` com mensagem clara
  orientando reconectar em `/models`, sem vazar corpo/tokens do provedor.
  Testes dedicados: unit do adaptador genérico (401/403 → `token_invalid`) e
  de integração do turno Copilot com token expirado.
- **QA-002 (estado pendente do device flow):** o grant pendente
  (`device_code`, `interval`, `expires_at`) vive **em memória** no backend,
  um pendente por vez; expiração natural do device flow ou restart da API
  invalida o pendente — o usuário reinicia o fluxo com mensagem clara
  ("conexão reiniciada"). Nada sensível é persistido antes da conclusão.
- **QA-003 (vinculação do token GitHub):** o token é vinculado à **linha de
  modelo** em `inference_models` (coluna de token criptografada). O fluxo
  "Conectar com GitHub" só existe a partir de um modelo de protocolo
  `copilot` já cadastrado; múltiplos modelos Copilot podem existir
  (cada um com seu próprio token, potencialmente da mesma conta GitHub).
  Nenhuma conexão ocorre antes do cadastro do modelo.
- **QA-004 (seed sem chave):** o seed do modelo de ambiente (QO-001) não
  exige `HANNA_MODELS_CREDENTIAL_KEY` — modelos sem chave não usam o vault;
  a chave dedicada só é obrigatória ao cadastrar/editar modelo com chave ou
  token.
- **QA-005 (REQ-073 na UI):** a listagem de `/models` exibe a contagem de
  conversas por modelo (campo de retorno da API já previsto no marco 3).
- **QA-006 (e2e do menu):** coberto por teste e2e dedicado do shell
  (seções visíveis e itens por seção) em `app/front/tests/e2e/`.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-12 | Criação do plano a partir da specification aprovada (REQ-071..080, RNF-017..019, RN-030..037, AC-085..098), da analysis (mapa de impactos e alternativas §6) e das fontes `sources/demanda-po-2026-12-12.md` e `sources/demanda-provedores-2026-12-12.md`; decisões técnicas da §8 registradas; questão do app OAuth GitHub aberta para confirmação do PO no gate | Agente SDD (Implementation) |
| 2026-12-12 | Questão do app OAuth GitHub resolvida: proposta confirmada pelo PO na conversa de 2026-12-12 | Tiago Ventura (PO) |
| 2026-12-12 | Retificações pós-validação (§9): RN-037 no adaptador genérico (QA-001), estado pendente do device flow em memória (QA-002), token vinculado à linha de modelo (QA-003), seed sem chave (QA-004), contagem de conversas na UI (QA-005), e2e do menu (QA-006) | Agente SDD (Implementation) |
