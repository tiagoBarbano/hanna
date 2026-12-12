# Analysis — Navegação agrupada e seleção de agente/modelo no chat

> **Domínio:** `hanna` • **Feature:** `ux-navegacao-selecao-modelo`
> **Specification:** `docs/domains/hanna/ux-navegacao-selecao-modelo/specification.md`
> **Run SDD:** `docs/plan/sdd-runs/ux-navegacao-selecao-modelo.json`
>
> A Analysis mapeia a specification aprovada contra o sistema existente.
> Não duplica, não altera e não cria requisitos. Separe fatos observados
> de interpretações.
>
> **Aditivo (2026-12-12):** a specification foi revisada e reaprovada pelo PO
> com expansão de escopo — presets de provedores com adaptadores de protocolo
> (REQ-079), GitHub Copilot via device flow (REQ-080), RNF-019, RN-036/037 e
> AC-096..098 (fonte: `sources/demanda-provedores-2026-12-12.md`). Os
> impactos desse novo escopo estão integrados às seções abaixo e marcados
> com **(aditivo)**.

---

## 1. Referência à Specification

Specification aprovada (gate registrado no run; confirmação do PO em
2026-12-12 — spec §20). Critérios mapeados nesta análise:

- **REQ-071..REQ-080** (requisitos funcionais; REQ-079/080 são do aditivo
  de provedores);
- **RNF-017, RNF-018, RNF-019** (chave de API sem texto claro; auditoria sem
  segredo; tokens OAuth do Copilot criptografados e nunca em texto claro);
- **RN-030..RN-037** (regras de negócio: padrão único, sempre há padrão,
  fallback na remoção, modelo vale também para inferência auxiliar, restrição
  loopback, persona não amplia permissões, adaptadores mapeiam autenticação/
  endpoint/serialização, token expirado falha com erro claro);
- **AC-085..AC-098** (critérios de aceite; AC-096..098 são do aditivo);
- Questões em aberto resolvidas: **QO-001** (modelo de ambiente semear o
  registry) e **QO-002** (teste de conexão na página `/models`).

Fontes: `sources/demanda-po-2026-12-12.md` (demanda + decisões de
clarificação do PO) e `sources/demanda-provedores-2026-12-12.md` (expansão
de escopo do PO — aditivo de provedores).

## 2. Mapa de Impactos

> Critério aprovado -> áreas, componentes, contratos e integrações afetados.

| Critério | Área/Componente afetado | Tipo de impacto |
|----------|-------------------------|-----------------|
| REQ-071, AC-085 | `app/front/src/components/shell/nav-items.ts` (estrutura de dados do menu) | alterado |
| REQ-071, AC-085 | `app/front/src/components/shell/sidebar-content.tsx` (renderização da lista — sidebar desktop e drawer mobile) | alterado |
| REQ-071, AC-085 | `app/front/src/components/shell/app-shell.tsx` (título da seção na topbar via busca no menu) | alterado |
| REQ-071, AC-085 | `app/front/src/app/(shell)/models/page.tsx` (nova rota na seção Sistema) | novo |
| REQ-072, AC-086 | Backend: nova feature `app/back/src/hanna/features/models/` (service, repository, router, dto) | novo |
| REQ-072, AC-086 | Migration `app/back/src/hanna/migrations/versions/sql/V015__*.sql` (tabela do registry) | novo |
| REQ-072, AC-086 | Frontend: nova feature `app/front/src/features/models/` (api + view) | novo |
| REQ-073, AC-086/AC-094 | Service/repository do registry (listar, editar, remover, marcar padrão, contagem de conversas por modelo) | novo |
| REQ-073, RN-030/AC-090 | Invariantes de padrão único (constraint/serviço + transação) | novo |
| REQ-074, AC-089 | `app/back/src/hanna/features/conversations/` (colunas de seleção, DTO, router — persistência da seleção) | alterado |
| REQ-074, AC-089 | `app/front/src/features/chat/chat.api.ts` + `chat-view.tsx` (seletor de modelo no cabeçalho da conversa) | alterado |
| REQ-075, AC-090 | `app/back/src/hanna/features/chat/service.py` (`AssistantTurnRunner` — resolução do modelo do turno com fallback ao padrão) | alterado |
| REQ-076, AC-091 | `app/front/src/features/chat/chat-view.tsx` (seletor de agente; reaproveita `features/agents/agents.api.ts`) | alterado |
| REQ-077, AC-091 | `app/back/src/hanna/features/conversations/service.py` (`TurnContext.to_prompt_messages` — persona do agente) e `chat/service.py` | alterado |
| REQ-077, RN-035/AC-092 | `app/back/src/hanna/features/permissions/` e `chat/proposals.py` (verificação: nada muda; persona não passa na guarda) | inalterado (verificar) |
| REQ-078, RN-032/AC-093 | Registry (remoção com aviso/confirmação) + `conversations` (realocação para o padrão) | novo/alterado |
| REQ-078, RN-031/AC-094 | Registry (bloqueio de remoção do padrão com outros existentes) | novo |
| RNF-017, AC-087 | Criptografia da chave (padrão vault Fernet de `features/mcp/vault.py`) + DTOs sem segredo | novo |
| RNF-018, AC-095 | Auditoria (`AuditLogRepository.record` — padrão de `features/mcp/service.py`, sem segredo) | novo |
| RN-033 | `app/back/src/hanna/features/chat/proposals.py` (`ProposalDetector`) e `chat/consult_runner.py` (inferências auxiliares da conversa usam o modelo da conversa) | alterado |
| RN-034, AC-088 | `app/back/src/hanna/inference/client.py` (reuso de `validate_loopback_url`/`allow_non_loopback`) no cadastro/seleção | reuso |
| QO-001 | Seed do registry a partir de `HANNA_INFERENCE_*` (bootstrap/compatibilidade) | novo |
| QO-002 | Endpoint de "testar conexão" do registry (padrão `McpConnectorService.test_connection`) | novo |
| REQ-079, AC-096 | `(aditivo)` Registry: campo de protocolo/provedor no modelo + catálogo de presets (ChatGPT, Claude, Copilot, Qwen nuvem, Qwen local) — migration V015 + feature `models/` | alterado/novo |
| REQ-079, RN-036/AC-098 | `(aditivo)` `app/back/src/hanna/inference/client.py` — extração do contrato OpenAI atual em adaptador genérico + adaptador Anthropic (autenticação/endpoint/serialização por contrato) | alterado |
| REQ-079, RN-036/AC-098 | `(aditivo)` Resolução de cliente por conversa passa a depender também do protocolo (chave de cache modelo+adaptador) — `chat/service.py`, `chat/proposals.py`, `chat/consult_runner.py` | alterado |
| REQ-080, AC-097 | `(aditivo)` Device flow GitHub: endpoints de backend para iniciar/consultar grant (nova feature `models/` ou submódulo de autenticação) + UI "Conectar com GitHub" em `/models` | novo |
| RNF-019, AC-097 | `(aditivo)` Armazenamento criptografado dos tokens OAuth (padrão vault Fernet; coluna de token + expiração em V015); redação em logs/erros | novo |
| RN-037 | `(aditivo)` Turno com token expirado/inválido: erro claro orientando reconectar (mapeamento de erro do adaptador → UI), sem reautenticação silenciosa | novo |
| RNF-018/019, AC-095/097 | `(aditivo)` Auditoria dos eventos de conexão/token sem segredo (padrão `mcp/service.py`) | novo |
| QO-001 + REQ-079 | `(aditivo)` Seed do modelo de ambiente: linha semeada precisa carregar protocolo compatível com o comportamento atual (genérico OpenAI-compatible/llama-server) | alterado |
| RN-034 + REQ-079 | `(aditivo)` Presets apontam para endpoints de rede (api.openai.com, api.anthropic.com, api.githubcopilot.com, DashScope): recusa sem opt-in já vale via `validate_loopback_url` (reuso) | reuso |

## 3. Comportamento Atual

> Com evidências verificáveis em código, testes ou documentação.

### 3.1 Menu (REQ-071)

- A navegação autenticada é uma **lista plana** de itens: `SHELL_NAV_ITEMS`
  com 11 entradas (Dashboard, Tarefas, Agendamentos, Sites permitidos,
  Memória, Agentes, Aprovações, Atividades, MCP, Backup, Chat), sem seções —
  evidência: `app/front/src/components/shell/nav-items.ts#L23-L38`.
- O mesmo array alimenta a sidebar desktop e o drawer mobile (componente
  compartilhado `SidebarContent`) — evidência:
  `app/front/src/components/shell/sidebar-content.tsx#L54-L85` e
  `app/front/src/components/shell/app-shell.tsx#L48-L79`.
- O título da seção na topbar é derivado do mesmo array por busca de rota
  ativa (`currentPage`) — evidência:
  `app/front/src/components/shell/app-shell.tsx#L42-L44`.
- Helper de rota ativa: `isActivePath` — evidência:
  `app/front/src/components/shell/nav-items.ts#L41-L43`.

### 3.2 Inferência (REQ-072..075, RN-033/034)

- **Um único `InferenceClient` global**, construído no boot a partir de
  ambiente (`HANNA_INFERENCE_BASE_URL`/`_MODEL`/`_API_KEY`/
  `_ALLOW_NON_LOOPBACK`), com endpoint, modelo e chave **impostos na
  construção** — evidência: `app/back/src/hanna/main.py#L364-L373`,
  `app/back/src/hanna/worker/__main__.py#L194-L203`,
  `app/back/src/hanna/config/settings.py#L119-L144`.
- O cliente valida loopback na construção (`validate_loopback_url`), com
  desvio `allow_non_loopback` registrado — evidência:
  `app/back/src/hanna/inference/client.py#L72-L95` e `#L105-L158`.
- O turno do assistente (`assistant_turn`) usa o cliente global para gerar a
  resposta — evidência: `app/back/src/hanna/features/chat/service.py#L192-L211`
  (`self._inference.stream(prompt)` em `#L202`).
- A **detecção de propostas** usa o mesmo cliente global (segunda inferência
  do turno) — evidência: `app/back/src/hanna/features/chat/proposals.py#L669-L686`
  e `#L832`; o runner de consulta web também usa o cliente global —
  evidência: `app/back/src/hanna/features/chat/consult_runner.py#L214`.
- O prompt do turno parte do `SYSTEM_PROMPT` global fixo — evidência:
  `app/back/src/hanna/features/conversations/service.py#L22` e `#L44-L73`
  (`to_prompt_messages` injeta `SYSTEM_PROMPT` em `#L51`).
- Chave de API via header `Authorization: Bearer` sem logging do valor —
  evidência: `app/back/src/hanna/inference/client.py#L153-L158`.

### 3.3 Agentes e persona (REQ-076/077)

- Cadastro de agentes existe com `name`, `specialty`, `instructions`
  (tabela `agents`) — evidência:
  `app/back/src/hanna/migrations/versions/sql/V005__agents.sql#L2-L10` e
  `app/back/src/hanna/features/agents/repository.py#L19`.
- O runner de execuções de agente já monta prompt de persona a partir do
  cadastro ("Você é {name}, ... especialidade em {specialty}. {instructions}")
  — evidência: `app/back/src/hanna/features/agents/runner.py#L102-L115`.
- O chat **não consome** agentes: `TurnContext` não referencia agentes —
  evidência: `app/back/src/hanna/features/conversations/service.py#L37-L73`.
- Frontend já expõe listagem de agentes reutilizável — evidência:
  `app/front/src/features/agents/agents.api.ts#L14-L27` e
  `app/front/src/features/agents/agents-view.tsx`.

### 3.4 Conversas (REQ-074/075/078)

- Tabela `conversations` **sem colunas de seleção** de modelo/agente —
  evidência: `app/back/src/hanna/migrations/versions/sql/V003__conversations.sql#L2-L8`.
- Entity/colunas do repositório espelham a tabela — evidência:
  `app/back/src/hanna/features/conversations/repository.py#L18` e `#L22-L30`.
- Contrato REST de conversa exposto sem seleção — evidência:
  `app/back/src/hanna/features/conversations/dto/models.py#L28-L36` e
  `app/front/src/features/chat/chat.api.ts#L14-L19`; existe PATCH para
  renomear (`chat.api.ts#L94-L101`), padrão estendível para seleção.
- Enfileiramento do turno (outbox mensagem+job na mesma transação) —
  evidência: `app/back/src/hanna/features/conversations/service.py#L152-L202`.

### 3.5 Padrões reutilizáveis de `integracoes-mcp` (RNF-017/018, QO-002)

- **Vault Fernet fail-closed** para credenciais em repouso, chave fora do
  banco — evidência: `app/back/src/hanna/features/mcp/vault.py#L25-L78`
  (`McpVault`) e coluna `credential_encrypted` em
  `app/back/src/hanna/migrations/versions/sql/V014__mcp.sql#L21-L29`.
- **API nunca retorna o segredo após salvo**; redação de segredos em texto
  livre (`redact`) — evidência: `app/back/src/hanna/features/mcp/vault.py#L4-L8`
  e `#L81-L103`.
- **Auditoria sem segredo** em criação/edição/remoção de conectores —
  evidência: `app/back/src/hanna/features/mcp/service.py#L417-L423` e
  `#L428-L441`; contrato de registro: `AuditLogRepository.record` em
  `app/back/src/hanna/features/activities/repository.py#L207-L226`.
- **"Testar conexão"** com descoberta real + auditoria — evidência:
  `app/back/src/hanna/features/mcp/service.py#L443-L460` e endpoint em
  `app/back/src/hanna/features/mcp/router.py#L221`.
- **Opt-in de não-loopback** (desvio de RN-009 registrado no run
  `integracoes-mcp`) — evidência: `settings.py#L137-L144`
  (`HANNA_INFERENCE_ALLOW_NON_LOOPBACK`) e docstring de
  `inference/client.py#L8-L12`.

### 3.6 Contrato de protocolo e autenticação (aditivo — provedores)

- **O `InferenceClient` atual é OpenAI-específico de ponta a ponta:**
  - payload fixo `model`/`messages`/`stream`/`max_tokens` +
    `stream_options.include_usage` — evidência:
    `app/back/src/hanna/inference/client.py#L225-L238`;
  - autenticação somente via header `Authorization: Bearer <api_key>` —
    evidência: `client.py#L153-L158`;
  - parse de SSE OpenAI (`choices[0].delta.content`, `usage`,
    `timings.predicted_per_second`) — evidência: `client.py#L281-L327`;
  - retry/erro por HTTP genérico (5xx/429; corpo do erro truncado em 500
    chars no `InferenceError`) — evidência: `client.py#L240-L278`.
- **Não existe nenhum fluxo OAuth/device flow no código** — evidência:
  busca por `oauth|device_code|device flow` em `app/back/src/hanna/` não
  encontra nenhum (apenas caminhos de docs em
  `features/auth/middleware.py#L24`/`#L35`, irrelevantes).
- **Dependências HTTP já disponíveis no backend:** `httpx>=0.27` é runtime
  dependency usada pelo `InferenceClient` — evidência:
  `app/back/pyproject.toml` (bloco `dependencies`) e
  `inference/client.py#L24`. Há também `httpx2` (exigência do SDK MCP —
  evidência: `app/back/src/hanna/features/mcp/connector.py#L34`) e
  `cryptography>=51` para Fernet (evidência: `pyproject.toml` e
  `features/mcp/vault.py#L15`).
- **Precedente de HTTP externo autenticado no backend:** descoberta de
  conectores MCP (`McpConnectorService._discover`) e gateway de dados
  externos (`ExternalDataGateway` — ponto único com política e auditoria) —
  evidência: `app/back/src/hanna/features/mcp/service.py#L587` e
  `app/back/src/hanna/integrations/external.py#L185-L193`.
- **Testes existentes como padrão a reutilizar:** unit do cliente de
  inferência (injeção de transport, bloqueio de egress — já parametriza
  `api.openai.com`/`api.anthropic.com` como hosts bloqueados) — evidência:
  `app/back/tests/unit/test_inference_client.py#L1-L39`; vault Fernet —
  `app/back/tests/unit/test_mcp_vault.py`; fluxos de integração —
  `app/back/tests/integration/test_chat_flow.py`, `test_mcp_connector_import.py`,
  `test_migrations.py`, `test_worker_composition.py`; e2e Playwright por
  feature — `app/front/tests/e2e/` (`chat/chat-flow.spec.ts`,
  `agents/agents-manage.spec.ts`, `mcp/mcp.spec.ts`) e
  `app/front/playwright.config.ts`.

## 4. Impactos Técnicos, Dependências e Restrições

### Backend — registry de modelos (REQ-072/073, RNF-017/018, RN-030/031)

- Nova feature `app/back/src/hanna/features/models/` seguindo a estrutura
  vigente de features (service/repository/router/dto) — evidência do padrão:
  `app/back/src/hanna/features/agents/` e `app/back/src/hanna/features/mcp/`.
- Nova migration `V015__*.sql` (a última é V014 — evidência:
  `app/back/src/hanna/migrations/versions/sql/`): tabela do registry com nome
  interno **UNIQUE**, nome de exibição, `base_url`, chave criptografada
  opcional (padrão `credential_encrypted` de V014) e flag de padrão.
- **Invariante de padrão único (RN-030) e "sempre há padrão" (RN-031):**
  não há hoje mecanismo equivalente no código; a marcação de padrão precisa
  de garantia de unicidade (constraint parcial ou serviço com transação/lock
  `FOR UPDATE` — precedente de lock transacional em
  `app/back/src/hanna/features/agents/service.py#L223-L236`).
- **Remoção com aviso/realocação (REQ-078/RN-032):** requer endpoint que
  liste/ conte conversas que usam o modelo e operação de remoção confirmada
  que realoca `conversations` afetadas ao padrão na mesma transação.
- **Contagem de conversas por modelo (REQ-073):** consulta agregada sobre
  `conversations` (coluna nova — ver abaixo).
- **Teste de conexão (QO-002):** padrão a imitar: `test_connection` de
  `mcp/service.py#L443-L460` (descoberta real + auditoria sem segredo).
- **Seed inicial (QO-001):** o modelo de ambiente deve semear o registry na
  primeira execução como padrão; ponto de apoio: a composição no boot já
  lê as settings de inferência (`main.py#L364-L373`,
  `worker/__main__.py#L194-L203`). Onde o seed acontece (migration vs. boot
  idempotente) é decisão do plano.

### Backend — inferência por conversa (REQ-074/075, RN-033/034)

- **Maior impacto técnico da feature:** hoje existe um `InferenceClient`
  único e imutável por processo (endpoint/modelo/chave na construção —
  `client.py#L105-L158`). Para o turno usar o modelo da conversa, é
  necessário um mecanismo de resolução (ex.: fábrica/lookup por modelo do
  banco com cache — alternativa na seção 6) aplicado em
  `AssistantTurnRunner.run` (`chat/service.py#L186-L266`).
- **RN-033 (inferências auxiliares):** `ProposalDetector`
  (`chat/proposals.py#L625-L840`) e `ChatConsultRunner`
  (`chat/consult_runner.py`) também atendem conversas e devem usar o modelo
  da conversa; hoje usam o cliente global — impacto confirmado no código,
  escopo exato a fechar no plano (a spec deriva RN-033 da intenção "o modelo
  da conversa").
- **RN-034:** cadastro/seleção de endpoint devem reutilizar a validação
  vigente (`validate_loopback_url`, `client.py#L72-L95`) combinada com o
  opt-in `inference_allow_non_loopback` (`settings.py#L137-L144`); sem isso,
  o registry abriria egress não-loopback fora do desvio registrado.
- **Fallback (REQ-075/AC-090):** conversa sem seleção (incluindo todas as
  existentes) resolve para o modelo padrão do registry; o padrão precisa
  corresponder ao modelo configurado hoje por ambiente (QO-001) para manter
  o comportamento atual.
- Clientes por modelo exigem gestão de ciclo de vida dos `httpx.AsyncClient`
  (`client.py#L170-L172` — `aclose`); estratégia de cache/evicção é do plano.

### Backend — persona de agente no chat (REQ-076/077, RN-035)

- `TurnContext.to_prompt_messages` (`conversations/service.py#L44-L73`)
  injeta o `SYSTEM_PROMPT` global; com agente selecionado, a persona deve
  moldar o sistema do turno. Precedente de composição de persona:
  `agents/runner.py#L102-L115`.
- **RN-035 (verificação, não mudança):** propostas/ferramentas já passam por
  `PermissionGuard` independentemente do prompt
  (`chat/proposals.py#L886-L908`); a persona não deve alterar esse caminho —
  não há ponto de acoplamento persona→permissão no código atual.
- O seletor de agente reutiliza o cadastro existente
  (`features/agents/`, spec §3.2 — sem alterações no CRUD de agentes).

### Banco (REQ-072..078, RN-030..032)

- Migration V015: tabela do registry + colunas opcionais em `conversations`
  (referências a modelo e agente — spec §10), com FK e política de
  exclusão/coerência coerentes com RN-032 (remover modelo não pode invalidar
  conversa; a realocação é explícita). Precedentes de migração aditiva:
  V003, V005, V014 (listados em §3.4/§3.5).
- Padrão de segredo em repouso: coluna criptografada (V014 `mcp_servers.
  credential_encrypted`) — evidência em §3.5.
- Padrão de migração: SQL versionado em
  `app/back/src/hanna/migrations/versions/sql/` aplicado via Alembic
  (`migrations/env.py`).

### Frontend (REQ-071, REQ-073..076, QO-002)

- **Menu:** reestruturar `nav-items.ts` para seções (mantendo itens/rotas
  existentes — REQ-071) e ajustar os dois consumidores: `sidebar-content.tsx`
  (agrupamento com títulos) e `app-shell.tsx` (título da topbar precisa
  continua a resolver rota→item, agora sobre estrutura agrupada). Acessibilidade
  (WCAG 2.1 AA e convenções) conforme `sdd/standards/frontend/
  nextjs-typescript.md`.
- **Página `/models`:** nova rota no grupo `(shell)` (padrão das demais —
  `app/front/src/app/(shell)/*/page.tsx`) com CRUD + marcação de padrão +
  teste de conexão + aviso de conversas afetadas na remoção; seguir padrão
  de feature (`features/models/` espelhando `features/agents/` e
  `features/mcp/` no front).
- **Chat:** dois seletores no cabeçalho da conversa ativa em
  `features/chat/chat-view.tsx` (hoje um único Client Component com estado
  local — `chat-view.tsx#L100-L117`); `chat.api.ts` ganha schemas para os
  campos de seleção e chamada de persistência (o PATCH de conversa já existe
  como padrão — `chat.api.ts#L94-L101`).
- Contratos validados com zod no front (padrão vigente — `chat.api.ts`,
  `agents.api.ts`); novos DTOs devem espelhar os responses do backend.

### Segurança (RNF-017/018, RN-034, RN-035)

- Chave de API de modelo: criptografar em repouso (vault Fernet — reuso de
  `features/mcp/vault.py` ou extração equivalente), jamais em logs/
  auditoria/UI pós-criação (exibição única ou mascarada), com redação de
  defesa em profundidade (`vault.py#L81-L103`).
- Auditoria de criação/edição/remoção sem a chave — padrão
  `mcp/service.py#L417-L441` + `AuditLogRepository.record`.
- Endpoints de rede só com o opt-in já registrado (RN-034) — mesma política
  de `client.py`/`settings.py` citada em §4 (backend).
- Single-user (RN-006 do MVP): gestão de modelos herda o controle de sessão
  vigente (middleware de auth — `main.py#L429-L433`).

### Backend — adaptadores de protocolo (aditivo: REQ-079, RN-036, AC-098)

- O contrato OpenAI atual precisa ser extraído do `InferenceClient`
  concreto em um **adaptador de protocolo** (autenticação, endpoint e
  serialização por contrato — RN-036). Ponto de partida: o cliente vigente
  já é o adaptador genérico; os pontos OpenAI-específicos estão listados em
  §3.6 (`client.py#L153-L158`, `#L225-L238`, `#L240-L278`, `#L281-L327`).
- **Adaptador Anthropic (Claude):** contrato `/v1/messages` diverge do
  OpenAI em autenticação (headers próprios em vez de `Bearer`), serialização
  da mensagem de sistema, exigência de `max_tokens`, eventos de streaming e
  formato de erro — evidência de que hoje só o contrato OpenAI existe:
  §3.6. Divergências exatas de schema/streaming devem ser confirmadas na
  implementação (decisão de plano).
- **Presets OpenAI-compatible reusam o adaptador genérico (RN-036):**
  ChatGPT (OpenAI), Qwen nuvem (DashScope, modo OpenAI-compatible) e GitHub
  Copilot (API compatível OpenAI autenticada por token GitHub — spec §13).
  Qwen local (llama-server) permanece no comportamento atual (loopback, sem
  chave).
- **Registry ganha protocolo/provedor** (spec §10): coluna na tabela do
  registry (V015) + catálogo de presets no código; o preset pré-preenche
  endpoint e método de autenticação (REQ-079).
- **Resolução por conversa passa a depender do protocolo:** a chave de
  cache/fábrica de clientes (ver §4 "Backend — inferência por conversa")
  passa a ser modelo+adaptador; métricas de turno (TTFT/tokens/s) dependem
  de `usage`/`timings` do contrato OpenAI (`client.py#L310-L327`,
  `chat/service.py#L228-L235`) — o adaptador Anthropic precisa mapear uso
  de tokens do seu próprio evento de fim, sob risco de métricas ausentes
  (comportamento degradado, não falha — hoje `usage=None` já é tratado,
  evidência: `chat/service.py#L228`).

### Backend — device flow do GitHub Copilot (aditivo: REQ-080, RNF-019, RN-037, AC-097)

- **Não há fluxo OAuth/device flow vigente** (§3.6) — é código novo. O
  device flow envolve: solicitação de device code ao GitHub, exibição de
  código/URI de verificação ao dono e **polling do grant** até conclusão ou
  expiração. Endpoints de backend novos (iniciar/consultar) na feature
  `models/` (ou submódulo de autenticação) — decisão de plano.
- **Cliente HTTP:** `httpx` já é dependência de runtime e usada no
  backend (§3.6); `httpx2` existe apenas por exigência do SDK MCP — a
  escolha do cliente do device flow é decisão de plano.
- **Armazenamento do token (RNF-019):** criptografia Fernet fail-closed do
  padrão MCP (`features/mcp/vault.py#L25-L78`) com coluna de token
  criptografado + expiração em V015 (precedente de coluna criptografada:
  V014 `credential_encrypted` — `migrations/versions/sql/V014__mcp.sql#L21-L29`).
  Redação de defesa em profundidade disponível (`vault.py#L81-L103`).
- **RN-037 (expiração):** turnos com token expirado/inválido devem falhar
  com erro claro orientando reconectar em `/models`, **sem reautenticação
  automática silenciosa nem fallback não pedido** (spec §9.3). O mapeamento
  de erro do adaptador (401/403 do provedor → mensagem orientando reconectar)
  é novo; hoje `InferenceError` propaga o corpo do erro cru
  (`client.py#L254-L260`) — o adaptador precisa distingir erro de auth de
  outros erros sem vazar segredo.
- **Auditoria (RNF-018/019):** eventos de conexão/conclusão do device flow
  e uso do token auditados **sem** o token (padrão: `mcp/service.py#L417-L441`
  — auditoria sem credencial; `AuditLogRepository.record`).
- **UX `/models`:** botão "Conectar com GitHub" + fluxo de confirmação
  (código + URI) e polling de status; padrão de página do aditivo anterior
  (feature `features/models/`).
- **RN-034 (opt-in) e egress de autenticação:** os endpoints dos presets
  (api.openai.com, api.anthropic.com, api.githubcopilot.com, DashScope) são
  não-loopback e herdam a recusa vigente sem opt-in (reuso de
  `validate_loopback_url` — `client.py#L72-L95`; os testes já bloqueiam
  esses hosts — `tests/unit/test_inference_client.py#L28-L39`). O device
  flow, porém, chama github.com para **autenticação** (não inferência):
  o alcance do opt-in RN-034/RN-009 sobre esse egress é questão em aberto
  (§7).

### Banco — impactos do aditivo (REQ-079/080)

- A migration V015 passa a carregar: campo de protocolo/provedor por
  modelo; token OAuth do Copilot criptografado quando aplicável, com
  timestamp de expiração (spec §10) — tudo na mesma migration do registry.
- Seed inicial (QO-001): a linha semeada do modelo de ambiente deve
  declarar protocolo compatível com o comportamento atual (genérico
  OpenAI-compatible / llama-server local, sem chave) para preservar a
  compatibilidade — decisão de onde vive o catálogo de presets (código vs.
  banco) é de plano.

### Testes — impactos do aditivo (REQ-079/080, RN-036/037)

- **Unit:** adaptadores de protocolo (serialização/SSE/erros de cada
  contrato) no padrão de `tests/unit/test_inference_client.py` (injeção de
  transport — evidência §3.6); lógica de polling/validação do device flow;
  criptografia/redação de tokens no padrão de `tests/unit/test_mcp_vault.py`;
  catálogo de presets.
- **Integration:** turno usando adaptador por protocolo e fallback de erro
  de token expirado no padrão de `tests/integration/test_chat_flow.py` e
  `test_worker_composition.py`; V015 no padrão de `test_migrations.py`;
  device flow com GitHub mockado (transport injetado — padrão de
  `connector.py#L206`/`#L263`).
- **E2E (Playwright):** fluxo de presets em `/models` e seletores no chat
  no padrão de `app/front/tests/e2e/` (`chat-flow.spec.ts`,
  `agents-manage.spec.ts`, `mcp/mcp.spec.ts`). O device flow depende de
  conta GitHub externa — estratégia de e2e (mock vs. integração) é decisão
  de plano.

### Documental

- Este `analysis.md` é o artefato da etapa; a rastreabilidade (etapa 6)
  alimentará `traceability.md` com marcadores `SDD:` do código (regra em
  `sdd/core/lifecycle.md`, "Marcadores de Rastreabilidade").
- A spec referencia as specifications relacionadas `chat-que-age` e
  `integracoes-mcp` (spec §2) — nenhum conteúdo delas muda; o registry e o
  opt-in de RN-009 apenas reusam padrões já registrados nesses runs.

## 5. Riscos

| Risco | Evidência | Severidade |
|-------|-----------|------------|
| Arquitetural: existe um único `InferenceClient` global imutável por processo; resolver modelo por conversa exige mudar a cadeia de resolução do worker (turno + detecção de propostas + consulta) | `worker/__main__.py#L194-L203`, `#L316-L332`; `chat/service.py#L202`; `chat/proposals.py#L670` | alta |
| RN-033: se a detecção de propostas continuar no cliente global enquanto o turno usa o modelo da conversa, o comportamento fica inconsistente (dois modelos na mesma conversa) | `chat/proposals.py#L625-L686` vs. `chat/service.py#L186-L266` | media |
| Segredo exposto: chave de API em logs, auditoria ou respostas de UI se o padrão MCP (vault + não-retorno + redação) não for seguido integralmente | `features/mcp/vault.py#L4-L8`; `mcp/service.py#L417-L441` | media |
| Invariantes de padrão (RN-030/RN-031) sob concorrência: duas marcações simultâneas de padrão ou remoção do padrão sem outro | não há mecanismo vigente; precedente de lock `FOR UPDATE` em `agents/service.py#L223-L236` | media |
| Remoção de modelo em uso (REQ-078): realocação deve ser atômica e não perder mensagens/estado de conversa | `conversations/service.py#L152-L248` (outbox/persistência vigente) | media |
| Egress ampliado: registry permite múltiplos endpoints de rede (só com opt-in); erro de configuração ampliaria superfície de RN-009 se a validação não for reutilizada | `inference/client.py#L72-L95`, `#L134-L147`; `settings.py#L137-L144` | media |
| Compatibilidade: conversas existentes sem seleção devem continuar funcionando; seed inicial (QO-001) precisa garantir padrão equivalente ao de ambiente hoje | `V003__conversations.sql#L2-L8`; `settings.py#L119-L129` | baixa |
| Ciclo de vida de clientes HTTP por modelo (vazamento/fd) se não houver cache/evicção definidos | `inference/client.py#L153-L158`, `#L170-L172` | baixa |
| Refactor do menu tocar sidebar + drawer + topbar de uma vez (três consumidores do mesmo array) | `nav-items.ts#L23-L38`; `sidebar-content.tsx#L58-L84`; `app-shell.tsx#L42-L44` | baixa |

Riscos do aditivo de provedores (REQ-079/080):

| Risco | Evidência | Severidade |
|-------|-----------|------------|
| Device flow GitHub: segredo do client OAuth (se existir), polling do grant sem timeout/limite claro e expiração de token mal tratada podem travar o fluxo ou expor segredo | não há fluxo OAuth vigente no código (§3.6); padrão de segredo: `features/mcp/vault.py#L25-L78` | alta |
| Adaptador Anthropic: divergências de schema (sistema como content block próprio, `max_tokens` obrigatório, eventos de streaming distintos) e de formato de erro; se o parsing for OpenAI-first por omissão, turnos Claude falham ou silencia dados | `inference/client.py#L225-L238`, `#L281-L327` (só contrato OpenAI vigente) | alta |
| Expiração de token (RN-037): erro do provedor precisa virar mensagem clara orientando reconectar sem vazar o token nem tentar reautenticação silenciosa; mapeamento de erro ainda não existe | `client.py#L254-L260` (`InferenceError` com corpo cru) | media |
| Multiplexação de clientes por modelo+adaptador: cache/evicção agora tem duas dimensões; erro de chave aumenta superfície de vazamento de fd/memória | `client.py#L153-L158`, `#L170-L172` | media |
| Métricas de turno (TTFT/tokens/s) dependem de `usage`/`timings` do contrato OpenAI; adaptador Anthropic pode não emitir equivalente, degradando métricas silenciosamente | `client.py#L310-L327`; `chat/service.py#L228` (`usage=None` já tratado) | baixa |
| Egress de autenticação do device flow (github.com) fora do escopo explícito do opt-in RN-034 (que fala de endpoints de inferência); sem decisão, ambiguidade de política | `client.py#L72-L95`; spec §9.3/§13 | media |
| Presets com endpoint fixo no código viram ponto único de mudança quando a API do provedor evoluir; catálogo precisa de mecanismo de atualização previsível | spec §13; §4 "Backend — adaptadores" (aditivo) | baixa |

## 6. Alternativas Técnicas Relevantes

> Precisam de avaliação no Implementation Plan. Não escolher arquitetura
> nesta etapa.

- **Resolução de modelo por conversa:** (a) fábrica/lookup de `InferenceClient`
  por modelo com cache + evicção; (b) construir cliente por turno sob
  demanda; (c) estender `InferenceClient` para receber endpoint/modelo/chave
  por chamada. Contexto: `client.py` impõe endpoint/modelo na construção
  (`#L105-L158`) e há `aclose` a considerar (`#L170-L172`).
- **Vault para a chave do modelo:** (a) reutilizar `McpVault` (acoplamento
  semântico "MCP" fora do domínio); (b) extrair módulo de criptografia
  genérico compartilhado; (c) vault próprio do registry. Em todos, decidir
  reuso da chave `HANNA_MCP_CREDENTIAL_KEY` vs. nova env dedicada — spec
  exige apenas "mesmo padrão" (RNF-017), não a mesma chave.
- **Unicidade do padrão (RN-030):** (a) índice único parcial no banco;
  (b) serviço com transação + `FOR UPDATE` (precedente em
  `agents/service.py#L223-L236`).
- **Semeadura inicial (QO-001):** (a) dentro da migration V015; (b) no boot
  da aplicação, idempotente (migration não conhece a env de inferência
  facilmente — `migrations/env.py` só recebe `HANNA_DATABASE_URL`).
- **Teste de conexão (QO-002):** (a) chamada mínima de `chat/completions`
  (mesma superfície do uso real); (b) listagem `GET /models` do endpoint
  (mais barato, mas nem todo servidor OpenAI-compatible o expõe); (c) ambos
  com degradação informada. Precedente de descoberta real:
  `mcp/service.py#L443-L460`.
- **Persistência da seleção:** (a) colunas `model_id`/`agent_id` em
  `conversations` (spec §10 — referência); (b) JSONB de configurações por
  conversa. A spec descreve "referência opcional"; a confirmação é do plano.
- **(Aditivo) Estrutura dos adaptadores de protocolo:** (a) classe de
  adaptador por contrato (autenticação + endpoint + serialização — RN-036)
  escolhida pelo protocolo do registro; (b) subclassing do `InferenceClient`
  atual; (c) função de tradução de payload/SSE por chamada. O cliente
  vigente concentra endpoint/modelo na construção e SSE OpenAI no parse
  (`client.py#L105-L158`, `#L281-L327`); a extração precisa preservar o
  comportamento atual (QO-001) e a injeção de transport usada nos testes
  (`tests/unit/test_inference_client.py`).
- **(Aditivo) Armazenamento do token Copilot:** (a) coluna própria na tabela
  do registry com token criptografado + expiração (mais simples — Copilot é
  o único provedor com OAuth); (b) tabela genérica de credenciais OAuth por
  modelo (mais extensível a futuros provedores, mais superfície). Padrão de
  criptografia idêntico em ambas (vault Fernet — RNF-019).
- **(Aditivo) Cliente HTTP do device flow:** (a) `httpx` já dependência de
  runtime do backend; (b) `httpx2` (presente só por exigência do SDK MCP —
  `features/mcp/connector.py#L34`). Escolher um e justificar no plano.
- **(Aditivo) Polling do grant:** (a) polling pelo backend com endpoint de
  status para a UI; (b) polling direto do front contra o GitHub. A opção (b)
  exporia o client OAuth e o polling a CORS do navegador e é desaconselhada
  pela superfície de segredo (RNF-019).

## 7. Lacunas, Conflitos e Decisões Pendentes

| Questão | Quem resolve | Bloqueia |
|---------|--------------|----------|
| O contexto da spec (§2) afirma "13 itens de navegação", mas o código tem 11 itens (`nav-items.ts#L23-L38`); a enumeração normativa do REQ-071 (11 existentes + Modelos) é clara e coerente com o código. Confirmar que não havia itens adicionais esperados | Tiago Ventura (PO) | não bloqueia (enumeração do REQ-071 é inequívoca); registrado para transparência |
| Chave de criptografia do registry: reusar `HANNA_MCP_CREDENTIAL_KEY` ou introduzir env dedicada (RNF-017 exige padrão, não a mesma chave) | responsável técnico (plano) | `implementationPlan` |
| Escopo exato de RN-033 nas inferências auxiliares: além da detecção de propostas, o runner de consulta web (`consult_runner.py#L214`) também atende conversas — incluir ou não | responsável técnico (plano), com apoio do PO se ambíguo | `implementationPlan` |
| Estratégia de cache/evicção dos clientes de inferência por modelo (gestão de ciclo de vida) | responsável técnico (plano) | `implementationPlan` |
| **(Aditivo)** Existe client OAuth do GitHub (client_id/secret) para o device flow, ou o fluxo é usado sem client secret? Isso define o que precisa ser configurado/secreteno no boot (`pyproject.toml` e settings não têm nada de OAuth hoje — §3.6) | responsável técnico (plano), com apoio do PO/dono quanto a credenciais do app GitHub | `implementationPlan` |
| **(Aditivo)** Escopo do opt-in RN-034/RN-009 sobre o egress de **autenticação** do device flow (github.com), que não é endpoint de inferência: o desvio `HANNA_INFERENCE_ALLOW_NON_LOOPBACK` cobre ou o device flow precisa de política própria documentada | responsável técnico (plano), com apoio do PO | `implementationPlan` (não bloqueia aprovação da análise — RN-034 vigente já cobre inferência) |
| **(Aditivo)** Divergências exatas do contrato Anthropic (streaming, erros, eventos de uso) que o adaptador precisa mapear; confirmar na implementação com documentação oficial (RN-036/AC-098) | responsável técnico (plano/implementation) | `implementationPlan` |
| **(Aditivo)** Onde vive o catálogo de presets (constante em código vs. tabela/seed no banco) e como o modelo semeado do ambiente (QO-001) declara seu protocolo sem quebrar a compatibilidade atual | responsável técnico (plano) | `implementationPlan` |
| **(Aditivo)** Estratégia de e2e do device flow (depende de conta GitHub externa): mock do GitHub em teste e2e vs. fluxo manual assistido; e e2e dos adaptadores Anthropic/OpenAI com transport injetado | responsável técnico (plano) | `implementationPlan` |
| **(Aditivo)** Gemini/Azure OpenAI estão fora de escopo e o cadastro genérico fica como extensão (demanda-provedores §"Fora de escopo"): confirmar que o desenho dos adaptadores não precisa de mecanismo de registro dinâmico nesta etapa | Tiago Ventura (PO) | não bloqueia (decisão registrada na demanda); transparência |

Nenhuma questão revela comportamento esperado ausente ou contraditório na
specification aprovada; as questões acima são decisões técnicas de plano ou
confirmações de transparência, sem introdução de requisito novo.

## 8. Interpretações (separadas dos fatos)

> Liste aqui tudo que é inferência, hipótese ou leitura do analista,
> nunca confirmado por evidência direta.

- Interpreta-se que o maior esforço da feature está na cadeia de resolução
  de inferência do worker (turno + auxiliares), não no CRUD do registry nem
  no frontend — baseado na extensão dos pontos de contato citados em §4
  (backend) vs. esforço localizado dos demais.
- Interpreta-se que reutilizar `validate_loopback_url` + a flag de opt-in
  vigente atende RN-034 sem novo mecanismo de política — inferência a partir
  de `client.py#L72-L95`/`#L134-L147` e da decisão registrada em
  `integracoes-mcp` (spec §3.2).
- Interpreta-se que a persona de agente pode ser injetada no mesmo ponto de
  `TurnContext.to_prompt_messages` sem tocar em permissões/propostas —
  inferido da separação vigente entre prompt e `PermissionGuard`
  (`proposals.py#L886-L908`); confirmado em código apenas o fato de que não
  há acoplamento persona→permissão hoje.
- Interpreta-se que "13 itens" do contexto da spec é imprecisão descritiva
  (o código tem 11) — inferência; o REQ-071 normatiza a lista exata.
- A contagem de conversas por modelo (REQ-073) e o aviso de remoção
  (REQ-078) presumem coluna de seleção em `conversations` (spec §10); se o
  plano escolher outra persistência, os impactos de consulta mudam —
  interpretativo, a confirmar no plano.
- **(Aditivo)** Interpreta-se que o adaptador genérico de protocolo pode ser
  extraído do `InferenceClient` atual com risco controlado (o contrato OpenAI
  vigente é o comportamento a preservar — QO-001); inferência a partir da
  extensão dos pontos OpenAI-específicos em `client.py` (§3.6).
- **(Aditivo)** Interpreta-se que o device flow deve rodar no backend (não
  no navegador) para não expor client OAuth nem fazer polling com CORS;
  inferência de segurança a partir da ausência de qualquer fluxo OAuth no
  código e do padrão de segredo vigente (`vault.py`).
- **(Aditivo)** Interpreta-se que a métrica de tokens/s pode degradar
  silenciosamente para adaptadores sem evento de uso equivalente (Claude),
  dado que `usage=None` já é tratado no turno — comportamento aceitável, mas
  a confirmar na implementação.
- **(Aditivo)** Interpreta-se que RN-034 se aplica a endpoints de **inferência**
  e o egress de autenticação do device flow (github.com) é uma decisão de
  política a registrar; a spec não distingue explicitamente os dois casos —
  leitura do analista, sinalizada em §7.