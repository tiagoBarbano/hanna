# Validação independente do plano — `ux-navegacao-selecao-modelo`

> **Domínio:** `hanna` • **Feature:** `ux-navegacao-selecao-modelo`
> **Etapa SDD:** `planValidation`
> **Run:** `docs/plan/sdd-runs/ux-navegacao-selecao-modelo.json`
> **Data:** 2026-12-12
> **Agente:** `sdd-quality-audit` (avaliação independente, somente-leitura quanto
> aos artefatos existentes; este relatório é o único artefato criado nesta etapa)
>
> Artefatos auditados:
> - Specification: `docs/domains/hanna/ux-navegacao-selecao-modelo/specification.md`
>   (REQ-071..080, RNF-017..019, RN-030..037, AC-085..098, QO-001/002)
> - Analysis (com aditivo): `docs/domains/hanna/ux-navegacao-selecao-modelo/analysis.md`
> - Plano a validar: `docs/domains/hanna/ux-navegacao-selecao-modelo/implementation-plan.md`
> - Template: `sdd/templates/implementation-plan.md`
> - Standards: `sdd/standards/` (backend, database, frontend, testing, quality)
> - Estado real do código: `app/back/`, `app/front/`
>
> Este relatório é recomendação consultiva de validação; **não constitui
> aprovação** — a decisão de `planValidation.approved` é humana (PO).

---

## 1. Veredicto

**APROVADO COM RESSALVAS** (status do envelope: `WARNING`; prontidão:
`READY_WITH_ACTIONS`).

O plano cobre integralmente os requisitos da specification (mapeamento
requisito→plano→teste completo, §4 abaixo), é coerente com a analysis
(impactos e riscos da §5 todos endereçados, §3), é viável contra o código real
(arquivos e padrões citados verificados, §5), conforma-se ao template e aos
standards aplicáveis (§6), e trata adequadamente RNF-017..019 (§7). Nenhum
achado é bloqueante; há três achados MEDIUM de detalhamento que devem ser
resolvidos no início da implementação (ou por retificação do plano antes do
gate de implementação), mais achados LOW/INFO.

## 2. Escopo e limitações

- Cobertura: documentação (spec/analysis/plano/template/standards) + verificação
  de factibilidade contra o código existente (backend Python e front Next.js).
- Não executado: suítes de teste, build, e2e (a validação independe de runtime).
- Não avaliado: segurança especializada profunda (recomenda-se revisão
  `sdd-security` antes do gate de código, conforme `sdd/docs/ai/instructions.md`),
  LGPD, licenciamento.
- A verificação do baseline "574 testes" foi feita por coleta (`pytest
  --collect-only`: **574 tests collected**) — confere com a afirmação do plano
  (`implementation-plan.md#L282`, `#L210`).

## 3. Coerência com a Analysis

### 3.1 Impactos do mapa (§2 da analysis) → plano

Todos os impactos mapeados têm correspondência no plano:

| Impacto da analysis | Local no plano | Status |
|---|---|---|
| Menu (nav-items/sidebar-content/app-shell) | §1.1, §5.2 | coberto |
| Feature `features/models/` (back) + V015 + front `features/models/` | §1.2, §5.1 | coberto |
| Colunas de seleção em `conversations` + PATCH | §1.5, §5.2 | coberto |
| Persona no `TurnContext` + `chat/service.py` | §1.5, §5.2 | coberto |
| RN-035 (permissions/propostas inalterados, verificar) | §1.5 (AC-092), §6 | coberto |
| RN-033 (ProposalDetector + ConsultRunner) | §1.3 (decisão §8: incluir ambos), §5.2, §6 linha RN-033 | coberto |
| RN-034 (reuso `validate_loopback_url`/opt-in) | §1.3, §3 | coberto |
| Vault/segredos (padrão MCP) | §1.2 (`shared/vault.py`, chave dedicada) | coberto (análise §6 alt. (b) escolhida, justificada) |
| Auditoria sem segredo | §1.2, §5.1 | coberto |
| QO-001 seed | §1.2 (boot idempotente), §7 passo 1 | coberto |
| QO-002 teste de conexão | §1.3, §6 | coberto |
| Adaptadores (extração OpenAI + Anthropic) | §1.3, §5.1 | coberto |
| Cache modelo+adaptador | §1.3 (LRU ~32, invalidação, aclose) | coberto |
| Device flow (endpoints back + UI) | §1.4 | coberto |
| RNF-019 (token criptografado + expiração em V015) | §1.2 (`github_token_encrypted`, `github_token_expires_at`), §1.4 | coberto |
| Egress de autenticação (questão §7 da analysis) | §1.4 (opt-in dedicado `HANNA_COPILOT_DEVICE_FLOW_ENABLED`) | coberto, decisão registrada (§8) |

### 3.2 Riscos da §5 da analysis → plano §3

Todos os 9 riscos base + 7 riscos do aditivo têm mitigação e responsável no
plano §3 (arquitetural do cliente global; RN-033; segredo exposto; invariantes
RN-030/031 sob concorrência; remoção em uso; egress ampliado; compatibilidade/
seed; ciclo de vida de clientes HTTP; refactor do menu; device flow; adaptador
Anthropic; RN-037; multiplexação; métricas degradadas; egress de autenticação;
presets de endpoint fixo). Nenhuma linha de risco ficou sem mitigação.

### 3.3 Alternativas da §6 e questões da §7 da analysis

- Todas as 10 alternativas técnicas da analysis §6 foram avaliadas na tabela §2
  do plano, com decisão e trade-offs (as 3 opções de resolução, vault,
  unicidade, seed, teste de conexão, persistência, estrutura de adaptadores,
  armazenamento do token, cliente HTTP, polling), mais as do aditivo (app OAuth,
  opt-in de egress, catálogo de presets).
- As questões em aberto da analysis §7 com bloqueio declarado em
  `implementationPlan` estão resolvidas na §8 do plano (chave de criptografia,
  escopo RN-033, cache/evicção, client OAuth, egress de autenticação, catálogo
  de presets, e2e do device flow). A questão "divergências exatas do contrato
  Anthropic" fica para a implementação — aceitável e explicitamente registrada
  (§8, linha 6), com desenho dimensionado na §1.3.

## 4. Cobertura requisito → plano → teste (matriz)

| ID | Marco no plano | Teste previsto (§6 do plano) | Cobertura |
|----|----------------|------------------------------|-----------|
| REQ-071 | §1.1 (`SHELL_NAV_SECTIONS`, 5 seções) | AC-085: e2e (`models-manage.spec.ts`, `chat-flow.spec.ts`) | COMPLETA* |
| REQ-072 | §1.2 (tabela `inference_models`, V015) | AC-086: `test_models_api.py`, `test_models_service.py` | COMPLETA |
| REQ-073 | §1.2, §5.1 (repository CRUD + contagem) | AC-086, AC-094: `test_models_api.py` | COMPLETA* (ver QA-005) |
| REQ-074 | §1.3/§1.5 (factory + PATCH + seletor) | AC-089: `test_chat_model_selection_flow.py`, `chat-flow.spec.ts` | COMPLETA |
| REQ-075 | §1.3 (fallback ao padrão) | AC-090: `test_models_api.py`, `test_models_seed.py` | COMPLETA |
| REQ-076 | §1.5 (seletor de agentes, reaproveita `agents.api.ts`) | AC-091: `test_chat_model_selection_flow.py`, `chat-flow.spec.ts` | COMPLETA |
| REQ-077 | §1.5 (persona em `TurnContext.to_prompt_messages`) | AC-091: idem | COMPLETA |
| REQ-078 | §1.2/§1.5 (remoção confirmada + realocação na mesma transação) | AC-093: `test_models_api.py`, `models-manage.spec.ts` | COMPLETA |
| REQ-079 | §1.3 (`inference/adapters/`, `presets.py`) | AC-096, AC-098: `test_models_presets.py`, adaptadores, `test_models_api.py`, `models-manage.spec.ts` | COMPLETA |
| REQ-080 | §1.4 (device flow back + UI) | AC-097: `test_models_device_flow.py`, `test_models_device_flow_api.py`, `models-manage.spec.ts` | COMPLETA |
| RNF-017 | §1.2 (vault Fernet fail-closed, API nunca retorna chave) | AC-087: `test_models_vault.py`, `test_models_api.py` (resposta/log sem segredo) | COMPLETA |
| RNF-018 | §1.2 (auditoria sem segredo, `AuditLogRepository.record`) | AC-095: `test_models_api.py` | COMPLETA |
| RNF-019 | §1.2/§1.4 (token criptografado + expiração; sem texto claro) | AC-097: `test_models_device_flow*.py` | COMPLETA |
| RN-030 | §1.2 (índice único parcial + `FOR UPDATE`) | AC-090 + concorrência (testcontainers) | COMPLETA |
| RN-031 | §1.2 (bloqueio de remoção do padrão com outros) | AC-094 | COMPLETA |
| RN-032 | §1.2 (realocação na mesma transação; FK SET NULL backstop) | AC-093 | COMPLETA |
| RN-033 | §1.3 (resolver único: turno + propostas + consulta) | linha RN-033: `test_chat_model_selection_flow.py` | COMPLETA |
| RN-034 | §1.3 (reuso `validate_loopback_url` + opt-in vigente) | AC-088: `test_models_service.py`, `test_models_api.py` | COMPLETA |
| RN-035 | §1.5 (nenhuma mudança em PermissionGuard) | AC-092: `test_chat_proposals.py` + novo teste de guarda | COMPLETA* (ver QA-007) |
| RN-036 | §1.3 (`ProtocolAdapter`; OpenAI-compatible reusado p/ ChatGPT/Qwen/Copilot) | AC-098: testes de adaptadores | COMPLETA |
| RN-037 | §1.3/§1.4 (401/403 → `token_invalid`, sem reauth silenciosa) | linhas RN-037: adaptador + integração | COMPLETA* (ver QA-001) |
| AC-085..098 | — | Todas as 14 ACs têm ao menos um teste na tabela §6 | COMPLETA* |
| QO-001 | §1.2 (seed boot idempotente `ON CONFLICT DO NOTHING`) | `test_models_seed.py` | COMPLETA |
| QO-002 | §1.3 (`POST /models/{id}/test`, chamada mínima auditada) | linha QO-002 | COMPLETA |

\* Asteriscos remetem aos achados QA-001/005/007 (ressalvas de detalhe, não
lacunas de requisito). Nenhum REQ/RNF/RN/AC ficou sem marco no plano e sem
teste previsto. Nenhuma funcionalidade fora da spec foi adicionada (os opt-ins
e o vault compartilhado são controles técnicos, não requisitos novos; a
delegação de `features/mcp/vault.py` preserva API pública — escopo justificado).

## 5. Viabilidade contra o código real (verificações independentes)

Verificações executadas nesta auditoria (todas confirmam o plano):

- **Migrações:** última existente é `V014__mcp.sql`
  (`app/back/src/hanna/migrations/versions/sql/`) — `V015__models.sql` é o
  próximo número ✓. Wrapper Alembic `v015_V015.py` segue a convenção
  `vNNN_VNNN.py` (V001..V014 existentes) ✓.
- **InferenceClient:** `validate_loopback_url` existe
  (`app/back/src/hanna/inference/client.py#L72`), `allow_non_loopback` na
  construção (`#L117`, `#L134-L147`), `aclose` (`#L170-L172`), `stream`
  (`#L201`) — a premissa de extração em adaptador com fachada preservando a API
  pública é viável ✓. Testes unitários já parametrizam hosts bloqueados
  (`app/back/tests/unit/test_inference_client.py#L34-L35`) ✓.
- **Vault MCP:** `McpVault` fail-closed e `redact` existem
  (`app/back/src/hanna/features/mcp/vault.py#L21-L25`, `#L81`) — o extração em
  `shared/vault.py` com delegação é viável; diretório `shared/` já existe
  (`app/back/src/hanna/shared/`) ✓.
- **PATCH de conversa:** `ConversationUpdateRequest` existe
  (`app/back/src/hanna/features/conversations/dto/models.py#L20`) e
  `@router.patch` existe (`app/back/src/hanna/features/conversations/router.py#L116`) — extensão parcial é viável ✓.
- **Lock transacional:** precedente `FOR UPDATE` confirmado
  (`app/back/src/hanna/features/agents/service.py#L227`, `#L242`) ✓.
- **Settings:** `inference_allow_non_loopback`
  (`app/back/src/hanna/config/settings.py#L137`) e `mcp_credential_key`
  (`#L386`) existem — novas settings do plano seguem o padrão ✓.
- **RN-033 (consumidores do cliente global):** `ProposalDetector` usa
  `self._inference.stream` (`app/back/src/hanna/features/chat/proposals.py#L611`,
  `#L670`, `#L832`) e `ConsultRunner` usa `self._inference.complete`
  (`app/back/src/hanna/features/chat/consult_runner.py#L214`) — a afirmação da
  analysis de que ambos usam o cliente global confere; a injeção do resolver é
  viável ✓.
- **Front:** `app/front/src/components/shell/{nav-items.ts,sidebar-content.tsx,app-shell.tsx}`
  e `app/front/src/features/chat/chat-view.tsx` existem ✓; não há ainda
  `app/front/src/features/models/` nem `app/front/src/app/(shell)/models/`
  (novos, coerente com o plano) ✓; e2e existe em `app/front/tests/e2e/` por
  feature ✓.
- **RN-034/opt-in:** a reutilização de `validate_loopback_url` + opt-in vigente
  para cadastro/seleção não contradiz o código; o desvio registrado em
  `integracoes-mcp` é preservado (plano não cria novo mecanismo para inferência) ✓.
- **Baseline de testes:** 574 testes coletados no backend — confere com o plano ✓.
- **Testes citados como existentes:** `test_chat_proposals.py`
  (`app/back/tests/unit/`) ✓; `test_mcp_vault.py` ✓; `test_migrations.py` ✓;
  `test_chat_flow.py` ✓.

## 6. Conformidade com template e standards

- **Template `sdd/templates/implementation-plan.md`:** todas as 8 seções
  obrigatórias presentes e com conteúdo correspondente (arquitetura,
  alternativas com trade-offs, riscos com mitigação/responsável, componentes,
  novos/alterados, testes relacionados a AC, ordem de implementação com
  critério de verificação por passo, decisões pendentes). As questões da §8
  estão todas `resolvida` — condição do template ("devem estar resolvidas antes
  de `planValidation` ser aprovado") atendida ✓. Seção `Histórico` presente ✓.
- **Standards backend/database:** plano segue o padrão de features
  (service/repository/router/dto), migração SQL versionada + wrapper Alembic,
  settings via env documentada em `.env.example` ✓.
- **Standards frontend:** acessibilidade WCAG 2.1 AA citada na §1.1 (títulos de
  seção com papel de cabeçalho) ✓; zod nos DTOs do front ✓.
- **Standards testing:** pirâmide respeitada (unit/integracao/e2e por
  critério), baseline de regressão explícito, testcontainers para concorrência,
  transport mock para GitHub/provedores ✓.
- **Governança:** plano referencia spec/analysis/run corretamente; não duplica
  nem cria requisitos; decisões humanas (app OAuth) registradas com confirmação
  do PO espelhada no run (`implementationPlan.approved`, evidência
  "Plano aprovado") ✓.

## 7. Segurança (RNF-017..019)

- **RNF-017 (chave de API):** vault Fernet fail-closed em `shared/vault.py`
  (padrão MCP confirmado no código), chave dedicada
  `HANNA_MODELS_CREDENTIAL_KEY` (blast radius separado — decisão justificada),
  API nunca retorna a chave pós-criação (exibição mascarada), redação de defesa,
  teste dedicado de resposta/log sem segredo (AC-087) ✓.
- **RNF-018 (auditoria):** eventos de criação/edição/remoção/conexão auditados
  sem segredo via `AuditLogRepository.record` (padrão `mcp/service.py`), teste
  AC-095 ✓.
- **RNF-019 (tokens Copilot):** token criptografado + expiração em V015;
  device flow **no backend** (client_id em env do servidor, sem client secret,
  polling pelo backend — nada de segredo no navegador, decisão alinhada à
  análise §6/§8); eventos auditados sem token; RN-037 sem reautenticação
  silenciosa; testes de estado/log/auditoria (AC-097) ✓.
- **Opt-in de egress:** RN-034 reutiliza o mecanismo vigente para inferência;
  egress de autenticação (github.com) ganha opt-in dedicado fail-closed
  (`HANNA_COPILOT_DEVICE_FLOW_ENABLED`, default off) — decisão de política
  registrada e com ciência do PO ✓.
- Observação (não achado): a exibição de `user_code`/`verification_uri` na UI é
  inerente ao device flow do GitHub e não configura segredo nos termos de
  RNF-019 (o token em si nunca aparece); o plano não expõe token na UI.
- Recomendação: revisão `sdd-security` dedicada antes do gate de código, como
  prevê o processo do workspace (não avaliada nesta auditoria).

## 8. Achados

| ID | Severidade | Blocking | Achado |
|----|-----------|----------|--------|
| QA-001 | MEDIUM | não | RN-037 mapeado só para o adaptador Anthropic; Copilot usa adaptador OpenAI-compatible |
| QA-002 | MEDIUM | não | Estado pendente do device flow (device_code entre connect e poll) não especificado |
| QA-003 | MEDIUM | não | Vinculação do token GitHub à linha de `inference_models` não especificada |
| QA-004 | LOW | não | Comportamento do seed sem `HANNA_MODELS_CREDENTIAL_KEY` não definido |
| QA-005 | LOW | não | Contagem de conversas por modelo (REQ-073) não explicitada na UI de `/models` |
| QA-006 | LOW | não | e2e do menu (AC-085) sem arquivo dedicado; home dos testes de navegação ambígua |
| QA-007 | INFO | não | AC-092 referencia teste unitário mas classifica como integração |
| QA-008 | INFO | não | `user_code` na UI é inerente ao device flow; sem ação (registrado para transparência) |

### QA-001 — Mapeamento de erro 401/403 ausente no adaptador OpenAI-compatible (usado pelo Copilot)
- **Severidade:** MEDIUM • **Confiança:** HIGH • **Blocking:** não
- **Categoria:** testing/traceability • **Requisitos afetados:** RN-037, REQ-080
- **Descrição:** a spec posiciona o GitHub Copilot como "API compatível com
  OpenAI autenticada por token" (specification.md#L251-L252), ou seja, o token
  OAuth do Copilot é usado pelo adaptador **OpenAI-compatible**. porém, o plano
  especifica `401/403 → código token_invalid` apenas em
  `inference/adapters/anthropic.py` (implementation-plan.md#L92) e a tabela de
  testes RN-037 (implementation-plan.md#L314-L315) cobre somente o adaptador
  Anthropic (unitário) e um teste de integração genérico. Falta definir o
  mapeamento de erro de auth no adaptador OpenAI-compatible (necessário para
  RN-037 via Copilot) e um teste dedicado.
- **Evidência:** `implementation-plan.md#L85-L92`; `implementation-plan.md#L314-L315`;
  `specification.md#L251-L252`.
- **Recomendação:** explicitar na §1.3 que o adaptador OpenAI-compatible também
  mapeia 401/403 do Copilot para `token_invalid` (com mensagem orientando
  reconectar, sem vazar segredo) e adicionar teste unitário em
  `test_inference_adapter_openai.py`.
- **Verificação:** plano retificado (ou decisão registrada na §8) + teste citado.

### QA-002 — Estado pendente do device flow não especificado
- **Severidade:** MEDIUM • **Confiança:** HIGH • **Blocking:** não
- **Categoria:** architecture • **Requisitos afetados:** REQ-080
- **Descrição:** o desenho `POST /models/copilot/connect` → `GET
  /models/copilot/connection` com "um poll por chamada" (implementation-plan.md#L121-L129)
  exige que o backend retenha o `device_code`/`interval`/`expires_in` entre as
  chamadas. O plano não especifica onde esse estado vive (memória do processo
  da API? tabela?) nem o comportamento quando a API reinicia no meio do fluxo.
  Com usuário único e fluxos curtos, memória do processo é plausível, mas a
  decisão deve estar registrada.
- **Evidência:** `implementation-plan.md#L121-L129`; `analysis.md#L358-L362`
  (polling do grant até conclusão ou expiração).
- **Recomendação:** registrar na §1.4/§8 onde o estado pendente vive e o que
  acontece com um fluxo interrompido por restart (ex.: reiniciar o fluxo —
  aceitável).
- **Verificação:** decisão registrada no plano.

### QA-003 — Vinculação do token GitHub à linha do registry não especificada
- **Severidade:** MEDIUM • **Confiança:** MEDIUM • **Blocking:** não
- **Categoria:** architecture • **Requisitos afetados:** REQ-080, REQ-079
- **Descrição:** a spec coloca o token OAuth "quando aplicável" **dentro do
  Modelo** (specification.md#L223-L225) e o plano persiste em
  `inference_models.github_token_*` (implementation-plan.md#L48-L49,
  #L127-L129). porém, o fluxo de conexão começa na página `/models`
  (implementation-plan.md#L173-L175) e pode ocorrer antes de existir um modelo
  Copilot cadastrado; também não fica claro se vários modelos Copilot
  compartilham o mesmo token da conta ou se um token pertence a uma linha.
  A ordem "conectar primeiro vs. cadastrar modelo" e a regra de vinculação
  precisam estar explícitas para não gerar estado órfão.
- **Evidência:** `implementation-plan.md#L48-L49`, `#L121-L129`, `#L173-L175`;
  `specification.md#L140-L143`, `#L205-L207`, `#L223-L225`.
- **Recomendação:** definir no plano a ordem (ex.: conexão GitHub é por conta e
  só é oferecida/aplicada quando há modelo Copilot cadastrado, ou token fica
  pendente até o cadastro) e o comportamento com múltiplos modelos Copilot.
- **Verificação:** decisão registrada no plano.

### QA-004 — Seed sem `HANNA_MODELS_CREDENTIAL_KEY` definido
- **Severidade:** LOW • **Confiança:** HIGH • **Blocking:** não
- **Categoria:** architecture/operabilidade
- **Descrição:** o seed (implementation-plan.md#L58-L63) insere o modelo de
  ambiente com a chave de API criptografada; o vault é fail-closed
  (implementation-plan.md#L65-L71; padrão confirmado em
  `features/mcp/vault.py#L65-L69`). Se `HANNA_MODELS_CREDENTIAL_KEY` não estiver
  definido e `HANNA_INFERENCE_API_KEY` existir, o comportamento do boot não está
  especificado (falha fail-closed? semeia sem chave? loga?).
- **Recomendação:** registrar o comportamento esperado (provavelmente: seed sem
  chave quando o vault não puder criptografar, com aviso; ou exigência da chave
  no boot) na §1.2/§8.

### QA-005 — Contagem de conversas por modelo ausente da descrição da UI
- **Severidade:** LOW • **Confiança:** HIGH • **Blocking:** não
- **Categoria:** traceability • **Requisito:** REQ-073
- **Descrição:** REQ-073 inclui "ver quantas conversas usam cada modelo"
  (specification.md#L116-L118). A contagem existe no repositório
  (implementation-plan.md#L242), mas a descrição de `models-view.tsx`
  (implementation-plan.md#L254) e dos testes de UI não mencionam explicitamente
  a exibição da contagem na listagem (só o aviso de remoção, AC-093).
- **Recomendação:** citar a exibição da contagem na §5.1 (`models-view.tsx`) e
  cobri-la em `test_models_api.py` (listagem) ou `models-manage.spec.ts`.

### QA-006 — e2e de navegação (AC-085) sem arquivo dedicado
- **Severidade:** LOW • **Confiança:** MEDIUM • **Blocking:** não
- **Categoria:** testing
- **Descrição:** AC-085 (menu agrupado + todas as rotas acessíveis) está
  alocado a `models-manage.spec.ts` e `chat-flow.spec.ts`
  (implementation-plan.md#L288), enquanto o passo 8 menciona "e2e de navegação"
  sem arquivo (implementation-plan.md#L347-L349). Recomenda-se um spec dedicado
  (ex.: `app/front/tests/e2e/shell/navigation.spec.ts`) para evitar teste de
  menu espalhado.

### QA-007 — Classificação do teste de RN-035/AC-092
- **Severidade:** INFO • **Confiança:** HIGH • **Blocking:** não
- **Descrição:** a linha AC-092 (implementation-plan.md#L300) referencia
  `test_chat_proposals.py` — arquivo que existe em
  `app/back/tests/unit/` (unitário) — mas classifica a verificação como
  `integracao`. O arquivo de integração correspondente é
  `test_chat_proposals_flow.py`. Ajustar a referência/nome.

### QA-008 — Transparência: `user_code` exibido na UI
- **Severidade:** INFO • **Descrição:** a exibição do código de confirmação do
  device flow na UI é o comportamento esperado do fluxo (o usuário confirma no
  GitHub); não é segredo nos termos de RNF-019. Registrado para que a revisão
  futura não o trate como violação. Sem ação.

## 9. Áreas não avaliadas e decisões humanas necessárias

- Não avaliadas: segurança especializada (recomendar `sdd-security` antes do
  gate de código), LGPD, licenciamento de dependências, desempenho.
- Decisão humana pendente nesta etapa: o PO/delegado deve revisar este
  relatório e decidir `planValidation.awaiting_approval` → `approved`. A
  recomendação deste agente é **aprovado com ressalvas**: as ressalvas QA-001..003
  podem ser resolvidas por retificação do plano antes do gate de implementação
  ou como decisões registradas no início da implementação (QA-002/QA-003 são
  decisões de desenho que o implementador não deve inventar isoladamente).
- Este relatório é recomendação consultiva; não aprova nem libera nada.

## 10. Envelope de resultado

```json
{
  "agent_id": "sdd-quality-audit",
  "agent_name": "Quality and Architecture Audit",
  "status": "WARNING",
  "summary": "Plano cobre integralmente REQ-071..080, RNF-017..019, RN-030..037, AC-085..098 e QO-001/002, com mapeamento requisito→plano→teste completo; coerente com a analysis (todos os impactos, riscos §5, alternativas §6 e questões §7 endereçados); viável contra o código real (verificações independentes confirmam arquivos, padrões e baseline de 574 testes); conforme template e standards; segurança RNF-017..019 tratada. Ressalvas MEDIUM: mapeamento RN-037 ausente no adaptador OpenAI-compatible (usado pelo Copilot), estado pendente do device flow não especificado e vinculação do token GitHub à linha do registry indefinida.",
  "scope": {
    "target": "Plano de implementação de ux-navegacao-selecao-modelo (etapa planValidation)",
    "included": ["specification.md", "analysis.md (com aditivo)", "implementation-plan.md", "template", "standards aplicáveis", "código back/front citado pelo plano"],
    "excluded": ["execução de testes", "avaliação de segurança especializada", "LGPD", "licenciamento"],
    "artifacts_reviewed": ["docs/domains/hanna/ux-navegacao-selecao-modelo/specification.md", "docs/domains/hanna/ux-navegacao-selecao-modelo/analysis.md", "docs/domains/hanna/ux-navegacao-selecao-modelo/implementation-plan.md", "sdd/templates/implementation-plan.md", "docs/plan/sdd-runs/ux-navegacao-selecao-modelo.json"]
  },
  "coverage": {
    "requirements_reviewed": ["REQ-071..080", "RNF-017..019", "RN-030..037", "AC-085..098", "QO-001", "QO-002"],
    "architecture_artifacts_reviewed": ["implementation-plan.md §1-§8", "analysis.md §2/§5/§6/§7"],
    "implementation_areas_reviewed": ["migrations V014/V015", "inference/client.py", "features/mcp/vault.py", "features/conversations", "features/chat", "features/agents", "config/settings.py", "front shell/chat"],
    "tests_reviewed": ["pytest --collect-only (574)", "test_inference_client.py", "test_chat_proposals.py", "test_mcp_vault.py", "test_migrations.py", "test_chat_flow.py", "e2e dirs"],
    "specialist_reports_reviewed": [],
    "areas_not_assessed": ["segurança especializada", "LGPD", "licenciamento", "desempenho", "runtime/e2e executados"]
  },
  "traceability": [
    {"requirement_id": "REQ-071", "design_reference": ["plan §1.1"], "implementation_reference": ["plan §5.1/§5.2 (nav)"], "test_reference": ["AC-085 e2e"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-072", "design_reference": ["plan §1.2"], "implementation_reference": ["V015", "features/models/"], "test_reference": ["AC-086"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-073", "design_reference": ["plan §1.2"], "implementation_reference": ["repository CRUD+contagem"], "test_reference": ["AC-086", "AC-094"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-074", "design_reference": ["plan §1.3/§1.5"], "implementation_reference": ["factory+PATCH+seletor"], "test_reference": ["AC-089"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-075", "design_reference": ["plan §1.3"], "implementation_reference": ["fallback padrão"], "test_reference": ["AC-090", "test_models_seed"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-076", "design_reference": ["plan §1.5"], "implementation_reference": ["seletor agentes"], "test_reference": ["AC-091"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-077", "design_reference": ["plan §1.5"], "implementation_reference": ["persona TurnContext"], "test_reference": ["AC-091"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-078", "design_reference": ["plan §1.2/§1.5"], "implementation_reference": ["remoção+realocação transacional"], "test_reference": ["AC-093"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-079", "design_reference": ["plan §1.3"], "implementation_reference": ["adapters+presets"], "test_reference": ["AC-096", "AC-098"], "coverage": "COMPLETE"},
    {"requirement_id": "REQ-080", "design_reference": ["plan §1.4"], "implementation_reference": ["device_flow+endpoints+UI"], "test_reference": ["AC-097"], "coverage": "COMPLETE"},
    {"requirement_id": "RNF-017", "design_reference": ["plan §1.2"], "implementation_reference": ["shared/vault+masking"], "test_reference": ["AC-087"], "coverage": "COMPLETE"},
    {"requirement_id": "RNF-018", "design_reference": ["plan §1.2"], "implementation_reference": ["audit sem segredo"], "test_reference": ["AC-095"], "coverage": "COMPLETE"},
    {"requirement_id": "RNF-019", "design_reference": ["plan §1.2/§1.4"], "implementation_reference": ["token criptografado+expiração"], "test_reference": ["AC-097"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-030", "design_reference": ["plan §1.2"], "implementation_reference": ["índice único parcial+FOR UPDATE"], "test_reference": ["AC-090"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-031", "design_reference": ["plan §1.2"], "implementation_reference": ["bloqueio remoção padrão"], "test_reference": ["AC-094"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-032", "design_reference": ["plan §1.2"], "implementation_reference": ["realocação na transação"], "test_reference": ["AC-093"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-033", "design_reference": ["plan §1.3"], "implementation_reference": ["resolver único (turno+propostas+consulta)"], "test_reference": ["linha RN-033"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-034", "design_reference": ["plan §1.3"], "implementation_reference": ["reuso validate_loopback_url+opt-in"], "test_reference": ["AC-088"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-035", "design_reference": ["plan §1.5"], "implementation_reference": ["sem mudança em PermissionGuard"], "test_reference": ["AC-092"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-036", "design_reference": ["plan §1.3"], "implementation_reference": ["ProtocolAdapter+reuso OpenAI-compatible"], "test_reference": ["AC-098"], "coverage": "COMPLETE"},
    {"requirement_id": "RN-037", "design_reference": ["plan §1.3/§1.4"], "implementation_reference": ["401/403→token_invalid (Anthropic; OpenAI-compat implícito)"], "test_reference": ["linhas RN-037"], "coverage": "PARTIAL (QA-001)"}
  ],
  "findings": ["QA-001 (MEDIUM)", "QA-002 (MEDIUM)", "QA-003 (MEDIUM)", "QA-004 (LOW)", "QA-005 (LOW)", "QA-006 (LOW)", "QA-007 (INFO)", "QA-008 (INFO)"],
  "specialist_review": {
    "reports_available": [],
    "potentially_needed": ["sdd-security (antes do gate de código)", "sdd-integration-contract (contratos dos adaptadores/provedores)"],
    "conflicts_or_gaps": []
  },
  "readiness_recommendation": "READY_WITH_ACTIONS",
  "limitations": ["não executou testes nem e2e", "não avaliou segurança/privacidade/licenciamento especializados", "divergências exatas do contrato Anthropic diferidas para a implementação (registrado no plano)"],
  "human_review_required": true
}
```

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-12 | Validação independente do implementation-plan (etapa planValidation): veredicto aprovado com ressalvas; 8 achados (3 MEDIUM, 3 LOW, 2 INFO); matriz de cobertura requisito→plano→teste completa | Agente SDD (sdd-quality-audit) |