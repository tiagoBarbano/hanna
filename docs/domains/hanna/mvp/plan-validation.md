# Plan Validation — HANNA MVP

> **Domínio:** `hanna` • **Feature:** `mvp`
>
> **Etapa SDD:** Etapa 3 — Validação (lifecycle) do run `hanna-escopo-produto`
>
> **Entradas validadas:**
> - `docs/domains/hanna/mvp/specification.md` (aprovada; REQ-001..015, RNF-001..005, RN-001..010, AC-001..026)
> - `docs/domains/hanna/mvp/analysis.md` (aprovada; mapa de impactos greenfield, riscos §5, alternativas §6, pendências §7)
> - `docs/domains/hanna/mvp/implementation-plan.md` (aprovado no gate `implementationPlan` por Tiago Ventura em 2026-12-06)
>
> Este documento não altera specification, analysis, implementation-plan, fontes nem o run SDD. A gestão do
> ciclo de vida (artifact/request/gate) é do orquestrador/humano.

---

## Veredito

**APROVADO COM RESSALVAS.**

O plano cobre integralmente os requisitos da specification, não introduz funcionalidade fora de escopo, cobre
26/26 AC por testes previstos, trata todas as alternativas da analysis com decisão registrada e registra riscos
com responsáveis. Nenhuma regra de negócio omitida foi encontrada. Foram encontradas **duas inconsistências
internas de baixa/média severidade** (tabela `tool_executions` referida mas ausente das migrations; caminho de
negação de aprovação sem estado definido) que não invalidam o desenho, mas devem ser corrigidas no plano antes
do início da implementação. Além disso, **o próprio plano condiciona a aprovação do gate `planValidation` a
decisões humanas pendentes** (benchmark de latência e fixação do modelo — plano seções 2.5 e 8), que devem ser
resolvidas antes do gate.

Fatos (verificáveis nos artefatos) e interpretações desta validação estão separados; interpretações estão
reunidas na seção 4.

---

## 1. Checklist dos 8 itens de validação

### 1.1 Todos os requisitos cobertos — PASS

**Fato.** Cada ID abaixo foi conferido um a um contra o texto do plano.

| ID | Onde no plano | Status |
|----|---------------|--------|
| REQ-001 (interface Web) | §1 (app/front), §4.2 (endpoints sob auth), §6.2 AC-001 | coberto |
| REQ-002 (chat) | §1.2, §4.2 (conversations/messages/SSE), §6.2 AC-002 | coberto |
| REQ-003 (inferência local) | §1.1, §2.5, §4.7 (`InferenceClient`), §6.2 AC-003 | coberto |
| REQ-004 (histórico/contexto) | §4.2, §4.9 V003, §6.2 AC-004 | coberto |
| REQ-005 (memória fatos/preferências/episódios + embeddings) | §2.6, §4.9 V004 (`memory_embeddings vector(384)`, HNSW), §6.2 AC-005 | coberto |
| REQ-006 (controle total da memória) | §2.6 (CRUD transacional, reindexação), §4.2 (`PATCH`/`DELETE /memories`), §6.2 AC-006 | coberto |
| REQ-007 (cadastro de agentes) | §4.2 (`/agents`), §4.9 V005, §6.2 AC-007 | coberto |
| REQ-008 (execução com estado/resultados/erros/logs) | §4.4 (`agent_run`), §4.9 V005 (`agent_run_logs`), §6.2 AC-008 | coberto |
| REQ-009 (permissões básicas; sem execução irrestrita) | §1.3, §4.1/§4.5 (`PermissionGuard`, allowlist), §6.2 AC-009 | coberto |
| REQ-010 (aprovação antes de operação protegida) | §1.2 passo 4, §4.5 `ApprovalService`, §6.2 AC-010 | coberto |
| REQ-011 (tarefas: prioridade, prazo, categoria, projetos, status, histórico) | §4.2 (`/tasks`, `/projects`), §4.4, §4.9 V006, §6.2 AC-012 | coberto |
| REQ-012 (criação por conversação; atualização por agentes) | §4.5 `TaskService`, §4.4 (`task_events`), §6.2 AC-013 | coberto |
| REQ-013 (dashboard com 5 elementos) | §4.2 `GET /dashboard`, §4.5 `DashboardService`, §6.2 AC-014 | coberto |
| REQ-014 (registro de atividades, cancelamento) | §4.2 (`/activities`, `POST /agent-runs/{id}/cancel`), §4.9 V008, §6.2 AC-015 | coberto |
| REQ-015 (proatividade só sugestões) | §4.5 `ProactivityService` ("nenhum caminho de execução autônoma"), §6.2 AC-016 | coberto |
| RNF-001 (autenticação/sessões) | §2.7, §4.2 `/auth/*`, §4.9 V002 (`user_sessions`), §6.2 AC-017 | coberto |
| RNF-002 (credenciais + isolamento) | §2.8 (sandbox Docker non-root/sem rede/rlimits), §4.7, §6.2 AC-018 | coberto |
| RNF-003 (criptografia em trânsito + backups) | §3 (HTTPS obrigatório; `pg_dump` protegido), §5.1 `scripts/backup.sh`, §6.2 AC-019 | coberto |
| RNF-004 (controle/divulgação de dados externos) | §1.4 (flag `external` padrão falso; divulgação obrigatória), §4.8 (`ExternalDataUsed`), §6.2 AC-020 | coberto |
| RNF-005 (observabilidade/auditoria) | §2.4, §4.9 V008/V009, §4.2 `/health`, §6.2 AC-021 | coberto |
| RN-001 (autonomia condicionada) | §4.1/§4.5 (`PermissionGuard` com revogação por agente/ferramenta), §6.2 AC-024 | coberto |
| RN-002 (aprovação explícita por operação) | §1.2 passo 4, §4.5, §6.2 AC-010 | coberto |
| RN-003 (expiração 15 min, só aquela operação) | §2.3 (`created_at + 15min`, revalidação na borda), §4.2, §6.2 AC-011/022 | coberto |
| RN-004 (expirada → falha no histórico) | §1.3, §2.3 (`reconcile_expirations` grava falha), §4.8 (`ApprovalExpired`), §6.2 AC-022 | coberto |
| RN-005 (sem ação autônoma) | §4.5 `ProactivityService`, §6.2 AC-016 | coberto |
| RN-006 (single-user; entidade usuário desde o início; sem registro/convites) | §2.7, §4.9 V002 (`users`), §4.2 (nenhum endpoint de registro/convite) | coberto |
| RN-007 (notificações só in-app) | §4.5 `NotificationService`, §4.9 V008, §6.2 AC-023 (ausência de adaptador externo) | coberto |
| RN-008 (comando local = protegido; permissão individual + registro de utilização) | §2.8 (regras 1–4), §4.2 `/tools`, §4.9 V007 (`tools`, `tool_permissions`), §6.2 AC-025 | coberto (mas ver inconsistência INC-01) |
| RN-009 (sem egress por default) | §1.4, §2.8 (sandbox sem rede por default), §6.2 AC-026 | coberto |
| RN-010 (sem meta no MVP; meta fixada no plano junto com o modelo) | §2.5 (metas propostas condicionadas a benchmark), §8 (decisões pendentes com responsável) | coberto |

### 1.2 Nenhuma funcionalidade extra — PASS (com nota interpretativa)

**Fato.** Itens que poderiam parecer escopo extra, examinados um a um:

- **"Projetos mínimos" (`GET/POST /projects`, migration V006):** REQ-011 exige explicitamente "relação com
  projetos" (specification, seção 6 e AC-012); a seção 3.2 da specification exclui apenas "Projetos como módulo
  completo". O plano cria entidade mínima de relação, sem módulo de projetos (sem dashboard, sem CRUD completo
  de projeto, sem roadmap da seção 12 da fonte). **Decisão legítima do plano.**
- **Ponto genérico de divulgação externa (flag `external`, evento `ExternalDataUsed`, config de opt-in):**
  RNF-004 e RN-009 exigem controle e divulgação obrigatória; o plano declara explicitamente que é "interface sem
  implementação de serviço externo" (§1.4, §4.7) e que nenhum serviço externo é integração do MVP (specification,
  seção 13). **Decisão legítima do plano.**
- **Estados nomeados (`agent_run`, `task`, `job`):** a specification, seção 11, encaminha expressamente a
  nomeação e o ciclo de estados de execução de agente e tarefa ao Implementation Plan ("nenhum estado será
  inventado nesta specification; a nomeação pertence a Analysis e ao Implementation Plan"). O plano declara isso
  na convenção §0 e na seção 4.4. **Decisão legítima do plano**, não requisito disfarçado. Estados de `job`
  (`PENDING/RUNNING/DONE/FAILED/DEAD`) são infraestrutura interna de fila, sem superfície de produto.
- **Tabela `notifications`:** exigida por RN-007 e REQ-013 (dashboard inclui notificações).
- **`GET /health`:** observabilidade (RNF-005), sem superfície de produto.
- **Nenhum** marketplace, registro/convites, multiusuário como fluxo, voz, Telegram/WhatsApp, memória
  operacional avançada, agendamento/automações ou notícias aparece no plano.

### 1.3 Nenhuma regra de negócio omitida — PASS

**Fato.** Regras críticas verificadas uma a uma:

- RN-003 (15 min) + RN-004 (falha registrada): §2.3 (APScheduler `reconcile_expirations` a cada 30 s, transição
  `PENDENTE → EXPIRADA`, gravação da falha no histórico, revalidação na borda como defesa em profundidade);
  §6.2 AC-022 com relógio controlado.
- RN-002 (aprovação por operação não reutilizável): §4.4 ("autorização vale só para aquela operação"), §6.2
  AC-011 (`test_approval_not_reusable`).
- RN-001 (autonomia condicionada: registro, auditabilidade, revogação sem camada extra de aprovação): §4.1/§4.5
  (`PermissionGuard`), §6.2 AC-024.
- REQ-006 (controle total da memória): §2.6 + §4.2 (visualizar/buscar/editar/excluir).
- REQ-015 (proatividade só sugestões): §4.5 `ProactivityService`, §6.2 AC-016 (invariante estrutural de que
  nenhum caminho chama execução autônoma).
- AC-019 (backups): §3 (linha "Dados pessoais em memória"), §5.1 (`scripts/backup.sh`), §6.2 AC-019.
- AC-020/AC-026 (dados externos): §1.4, §6.2 AC-020/AC-026 (teste dedicado de ausência de egress por default).

### 1.4 Cobertura dos 26 AC por testes previstos — PASS

**Fato.** A tabela 6.2 do plano (`implementation-plan.md`, seção 6.2) contém 26 linhas, AC-001 a AC-026, sem
lacunas e sem duplicação; cada AC tem pelo menos um teste previsto, e vários têm unitário + integração/e2e. A
conferência foi feita linha a linha contra a lista de AC da specification, seção 14. O plano declara
"Confirmação: 26/26 AC cobertos" (§6.2) e "Nenhum teste valida funcionalidade fora do escopo da Specification".

**Nota (não bloqueante):** o teste de AC-019 combina verificação automatizada (HTTPS exigido) com "evidência
operacional" (verificação de script/config do backup). A specification não exige automação para esse AC; a
evidência operacional será produzida na implementação e vinculada ao run.

### 1.5 Alternativas técnicas e trade-offs — PASS

**Fato.** As 11 alternativas da analysis, seção 6, têm decisão correspondente no plano, seção 2:

| Alternativa (analysis §6) | Decisão no plano |
|---------------------------|------------------|
| Orquestração (LangGraph vs própria) | §2.1 — LangGraph descartada; orquestração própria com estado no banco |
| Fila/mensageria (broker vs banco) | §2.2 — broker descartado; polling no banco (outbox + `FOR UPDATE SKIP LOCKED`) |
| Agendador de expirações | §2.3 — APScheduler + reconciliação + verificação preguiçosa |
| Observabilidade (Langfuse vs local) | §2.4 — Langfuse descartada (RN-009); structlog + `audit_logs` + OTel local opcional |
| Modelo local na RTX 3060 12 GB | §2.5 — 7–8B Q4_K_M via llama.cpp; maiores/CPU descartados |
| Embeddings/pgvector | §2.6 — MiniLM multilingual 384 dims + HNSW; API externa e IVFFlat descartados |
| Autenticação single-user | §2.7 — sessão server-side com cookie + tabela `user_sessions`; JWT/OAuth2 descartados |
| Isolamento de comandos | §2.8 — sandbox Docker por execução; usuário restrito e sem isolamento descartados |
| Serialização msgspec vs Pydantic v2 | §2.9 — Pydantic v2 (standard); msgspec descartado |
| Transporte do chat | §2.10 — SSE; resposta única descartada |
| Estrutura de projeto (lacuna de standard) | §2.11 — princípios do kit por analogia; estrutura definida na seção 5; lacuna registrada |

Cada decisão tem trade-offs registrados contra as restrições aprovadas (local-first, single-user, operação
local simples). Nenhuma alternativa ficou sem decisão ou sem justificativa de não aplicabilidade.

### 1.6 Riscos, limites e mitigações com responsáveis — PASS

**Fato.** Os 10 riscos da analysis, seção 5, estão presentes na tabela da seção 3 do plano (herdados
explicitamente: "Herdados da Analysis, seção 5"), com mitigações técnicas e responsável:

- Teto de VRAM 12 GB → linha 1 (benchmark antes de `planValidation`; PO valida a meta).
- Mecanismo de expiração confiável → linha 2 (APScheduler + reconciliação + borda; testes com relógio
  controlado).
- Isolamento de comandos → linha 3 (sandbox; revisão de segurança antes de habilitar ferramenta real).
- Decisão de fila/orquestração atrasar execuções → resolvida por decisão registrada (§2.1/§2.2), não mais
  risco aberto; limite registrado em "Limites conhecidos".
- Estados de agente/tarefa indefinidos → linha 6 (estados nomeados na §4.4 com máquina de estados testada).
- Dados pessoais em memória → linha 4 (CRUD completo + backup protegido + HTTPS + logs sem dados sensíveis).
- Vazamento externo opt-in → linha 5 (sem egress default; ponto único de divulgação; teste dedicado).
- Autenticação single-user → linha 7 (sessão server-side; testes 401).
- Tensão msgspec vs Pydantic → resolvida por decisão (§2.9, tensão T1).
- Notificações in-app inalcançáveis → linha 8 (aceite da specification; notificações persistentes).
- Auditoria sem métricas → linha 9 (`audit_logs` + logs estruturados + consulta via API).

O plano acrescenta um risco adicional pertinente (job perdido/duplicado no polling, linha 10), com mitigação
(outbox transacional, `idempotency_key`, retry, reconciliação de boot). Todos os riscos têm responsável
explícito (Responsável técnico ou Product Owner). As decisões pendentes da seção 8 do plano têm responsável e
condição claras (ver seção 3 deste documento).

### 1.7 Aderência aos standards e tensões T1–T8 — PASS (cada citação verificada no texto do standard)

**Fato.** Cada resolução citada foi verificada contra o arquivo do standard correspondente:

- **T1 (msgspec vs Pydantic v2):** `backend/python-api-guidelines.md` §6 "Pydantic DTOs" existe e prescreve
  Pydantic. Resolução (Pydantic v2; msgspec descartado) aderente.
- **T2 (project-structure.md é Java/Spring):** `architecture/project-structure.md` declara "Java 21+ utilizando
  Spring Boot" (linha 3). Resolução (princípios por analogia; estrutura na seção 5; lacuna registrada)
  adequada.
- **T3 (JWT/OAuth2 vs sessão single-user):** `backend/python-api-guidelines.md` §12 "Segurança" contém
  literalmente "Autenticação via JWT ou OAuth2". O mecanismo de exceção de
  `frontend/nextjs-typescript.md` §13 "Exceções e evolução" existe e exige exatamente os campos que o plano
  preenche: regra afetada, justificativa, impacto técnico, escopo, responsável pela aprovação e prazo/condição
  de revisão. Resolução formalmente completa.
- **T4 (standards de mensageria vs ausência de broker):** os standards existem no kit
  (`sdd/standards/messaging/`, `architecture/messaging-patterns.md`); nenhuma restrição aprovada exige broker.
  Resolução (padrões de outbox/idempotência aplicados sobre o banco; ausência justificada) adequada.
- **T5 (Langfuse vs RN-009):** resolução (descarte no MVP; opt-in futuro self-hosted com divulgação) aderente
  a RN-009/RNF-004.
- **T6 (exemplos SQLAlchemy no kit de testes):** `testing/python-pytest.md` §6 usa
  `sqlalchemy.ext.asyncio` (linha 201). Resolução (fixtures adaptadas para asyncpg + testcontainers
  `pgvector/pgvector`, mantendo cobertura ≥ 80% — requisito do standard, linha 16 e checklist) adequada.
- **T7 (Tailwind + shadcn/ui fora do standard frontend):** confirmado que Tailwind/shadcn/ui **não** constam da
  stack de `frontend/nextjs-typescript.md` §3. O §3.1 exige "justificativa técnica e aprovação conforme a
  governança" para dependências adicionais — o plano fornece a justificativa e registra como complemento
  (ressalva: a aprovação formal de governança deve ocorrer no gate; ver seção 3).
- **T8 (OTel/Micrometer/Prometheus obrigatórios):** `architecture/project-structure.md` §13 "Observabilidade"
  exige OTel + Micrometer + Prometheus. Resolução (structlog + OTel com coletor local opcional; Prometheus
  server externo fora do MVP por RN-009) é uma **desvio justificado** de regra "deve possuir" — registrado
  como tensão com justificativa normativa (RN-009). Aceitável como tensão documentada; a confirmação humana
  cabe ao gate (seção 3).

Não foi encontrada afirmação do plano sobre standards que não corresponda ao texto real dos arquivos.

### 1.8 Inconsistências internas do plano — FAIL PARCIAL (2 achados; ver seção 2)

A comparação cruzada entre seções do plano (entidades §4.4, repositórios §4.6, migrations §4.9, endpoints §4.2,
regras §2.8) identificou duas inconsistências documentadas na seção 2. Nomes de tabelas, serviços, estados de
aprovação, convenções de endpoint (kebab-case, `/api/v1`) e migrations V001–V009 são consistentes entre as
seções no restante do documento.

---

## 2. Inconsistências encontradas

### INC-01 — Tabela `tool_executions` referida, mas ausente das migrations (severidade: média)

**Fato.** O plano referencia a tabela `tool_executions` em dois pontos:

- §2.8 (Regras do isolamento): "todo comando local passa por (…) (4) registro em `tool_executions`/`activities`";
- §3 (tabela de riscos, linha "Comandos locais"): "registro em `tool_executions`".

Porém, a lista de migrations da §4.9 (V001–V009) **não cria** `tool_executions` em nenhum ponto: V007 cria
apenas `approval_requests`, `tools` e `tool_permissions`; V008 cria `activities`, `activity_events` e
`notifications`. A entidade `ToolExecution` também não aparece na lista de entidades da §4.4 nem na lista de
repositórios da §4.6.

**Impacto.** RN-008 exige "registro de utilização" por ferramenta. A intenção de registrar está declarada
(registro em `tool_executions`/`activities`), mas o caminho de persistência nomeado não existe no esquema
proposto — risco de implementação ad-hoc exatamente no ponto mais sensível de segurança.

**Recomendação.** Corrigir o plano antes da implementação, escolhendo uma opção: (a) incluir `tool_executions`
na migration V007 e nas listas de entidades/repositórios (§4.4/§4.6), ou (b) remover a referência e declarar
explicitamente que a utilização de ferramentas é registrada em `activities`/`audit_logs` (com evento
`ToolExecuted` da §4.8). Qualquer das opções satisfaz RN-008; a correção elimina a ambiguidade.

### INC-02 — Caminho de negação de aprovação (`deny`) sem estado definido (severidade: baixa)

**Fato.** A §4.4 define os estados de `approval_request` como "já definidos pela Specification, seção 11:
`PENDENTE → APROVADA | EXPIRADA`". Contudo:

- §4.2 prevê o endpoint `POST /approval-requests/{id}/deny`;
- §4.8 prevê o evento `ApprovalDenied`.

A specification, seção 11, só define três estados (Pendente, Aprovada, Expirada) e duas transições principais;
o plano não nomeia um estado para o desfecho "negada" (ex.: `REJEITADA`) nem explica como `deny` se relaciona
com os estados declarados.

**Impacto.** Baixo: negar uma operação protegida é comportamento compatível com RN-002 (a operação não pode
executar sem aprovação) e não cria funcionalidade fora de escopo; porém há uma decisão de modelagem de estado
não registrada, exatamente o tipo de implementação ad-hoc que o plano se propôs a evitar na §4.4.

**Recomendação.** Corrigir o plano antes da implementação: definir explicitamente um estado terminal de
negação (ex.: `PENDENTE → REJEITADA`), documentando que é extensão de decisão do plano sobre a base da
specification (que não proíbe negação), ou declarar que `deny` registra decisão em `activities`/`audit_logs`
sem estado próprio na entidade.

### Observações não-classificadas como inconsistência

- **OBS-01 (informativo):** T7 e T8 são desvios/deleções de standards formalmente registrados como tensões,
  mas o §3.1 do standard frontend e o §13 do standard de arquitetura usam linguagem mandatória. A confirmação
  humana formal dessas duas resoluções deve acontecer no gate `planValidation` (questões Q3/Q4 na seção 3).
- **OBS-02 (informativo):** RN-006 (single-user, entidade de usuário desde o início) não possui AC próprio na
  specification (a matriz de rastreabilidade da specification, seção 19, também não vincula RN-006 a nenhum AC).
  O plano o cobre estruturalmente (entidade `users` em V002, ausência de endpoints de registro/convite). Não há
  lacuna do plano; registra-se apenas que a verificação de RN-006 é estrutural, não testada por AC dedicado.

---

## 3. Questões que precisam de decisão humana antes do gate `planValidation`

O próprio plano (§2.5 e §8) condiciona a aprovação de `planValidation` a itens que dependem de decisão/benchmark
humano. **Fato:** sem as respostas abaixo, o gate não pode ser aprovado conforme o próprio plano:

| # | Questão | Responsável | Evidência no plano |
|---|---------|-------------|--------------------|
| Q1 | O benchmark na RTX 3060 12 GB com o modelo proposto confirma a meta de latência (TTFT ≤ 5 s, ≥ 10 tokens/s)? Se não, o modelo/quantização deve ser reavaliado antes da aprovação do gate (o plano afirma isso duas vezes: §2.5 e §8, linha 1). | Responsável técnico (benchmark); Tiago Ventura (validação da meta, RN-010) | §2.5, §8 |
| Q2 | Confirmação humana da fixação do modelo (Qwen 7–8B instruct Q4_K_M via llama.cpp) e do modelo de embeddings (multilingual MiniLM 384 dims) — RN-010 remete a essa fixação. | Product Owner (Tiago Ventura) | §8, linha 2 |
| Q3 | Anuência formal à exceção T3 (sessão server-side single-user em vez de JWT/OAuth2 do `python-api-guidelines.md` §12), usando o mecanismo de exceção do §13 do standard frontend. | Product Owner / responsável técnico | §2.11 (T3) |
| Q4 | Anuência formal às resoluções T7 (adição de Tailwind + shadcn/ui fora da stack do standard, que exige governança) e T8 (Prometheus/server externo de observabilidade fora do MVP por RN-009, embora o §13 do standard de arquitetura exija). | Product Owner / responsável técnico | §2.11 (T7, T8) |
| Q5 | Confirmação das correções do plano para INC-01 e INC-02 (severidade média/baixa) antes do início da implementação — podem ser resolvidas por emenda ao plano sem reabrir a specification. | Responsável técnico | Seção 2 deste documento |

As demais decisões pendentes da seção 8 do plano (validação de segurança do sandbox antes do primeiro comando
real; tune HNSW; política detalhada de dados externos) **não bloqueiam** o gate: a primeira bloqueia apenas
habilitar ferramenta real, a segunda é baixa relevância no MVP e a terceira foi adiada por decisão registrada
do Product Owner na specification (seção 18).

---

## 4. Interpretações desta validação (separadas dos fatos)

- A classificação INC-01 como "média" e INC-02 como "baixa" é julgamento desta validação: ambas são
  inconsistências internas documentais corrigíveis por emenda, sem impacto no desenho arquitetural nem na
  conformidade com a specification; INC-01 toca um requisito de segurança (RN-008), o que eleva sua
  prioridade de correção.
- A leitura de que os "projetos mínimos" não excedem o escopo decorre da comparação textual entre a exclusão
  "Projetos como módulo completo" (specification, seção 3.2) e a exigência "relação com projetos" (REQ-011/
  AC-012); é uma interpretação da linha entre os dois, confortavelmente sustentada pelo texto.
- A avaliação de que T7/T8 são "desvios justificados" (e não violações) assume que o gate `planValidation` é o
  ponto de aprovação de governança previsto no §3.1 do standard frontend; é leitura processual coerente com o
  lifecycle.
- A constatação de que RN-006 não tem AC dedicado reflete a specification como aprovada (matriz da seção 19);
  não é defeito do plano nem demanda reabertura da specification.

---

## 5. Resultado

| Item | Esperado | Evidência | Status |
|------|----------|-----------|--------|
| Requisitos cobertos (REQ/RNF/RN) | Todos cobertos | Plano §1–§6 vs specification §6–§8 (tabela 1.1) | PASS |
| Sem funcionalidade extra | Nenhum item fora de escopo | Plano §0, §1.4, §2 vs specification §3.2 (seção 1.2) | PASS |
| Sem regra de negócio omitida | RN-001..004, RN-005, REQ-006/015, AC-019/020/026 | Plano §2.3, §2.6, §4.5 vs specification (seção 1.3) | PASS |
| 26 AC cobertos por testes | 26/26 na tabela 6.2 | Plano §6.2 vs specification §14 (seção 1.4) | PASS |
| Alternativas com decisão | 11 alternativas da analysis §6 | Plano §2.1–§2.11 (seção 1.5) | PASS |
| Riscos com responsáveis | 10 riscos da analysis §5 + adicionais | Plano §3 vs analysis §5 (seção 1.6) | PASS |
| Aderência a standards e T1–T8 | Resoluções existem nos standards citados | Verificação textual nos standards (seção 1.7) | PASS |
| Consistência interna | Sem contradições entre seções | INC-01 e INC-02 (seção 2) | FAIL PARCIAL |

**Validação concluída com ressalvas documentadas.** Pendências: Q1–Q5 da seção 3. Bloqueios: nenhum bloqueio
de processo (pré-condição `implementationPlan.approved` confirmada no run); a implementação deve permanecer
bloqueada até (a) correção de INC-01/INC-02 no plano e (b) decisões humanas de Q1–Q4. Próximo passo:
submeter este artefato ao orquestrador para `artifact`/`request` do gate `planValidation`; a aprovação final é
exclusivamente humana.
