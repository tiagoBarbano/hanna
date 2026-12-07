# Analysis — HANNA Agendamentos de Tarefas com APIs Externas

> **Domínio:** `hanna` • **Feature:** `agendamentos-tarefas`
> **Specification:** `docs/domains/hanna/agendamentos-tarefas/specification.md` (status: aprovada — gate do run, aprovador Tiago Ventura, 2026-12-07; perfil: to-be)
> **Run SDD:** `docs/plan/sdd-runs/hanna-agendamentos-tarefas.json` (etapa `analysis`: `in_progress`)
>
> A Analysis mapeia a specification aprovada contra o sistema existente.
> Não duplica, não altera e não cria requisitos. Fatos observados estão
> separados de interpretações; as interpretações e recomendações estão
> reunidas na seção 8. As questões em aberto QO-001 a QO-007 da
> specification permanecem abertas e não são respondidas nesta análise.

---

## 1. Referência à Specification e Fontes Consultadas

### 1.1 Specification de referência

`docs/domains/hanna/agendamentos-tarefas/specification.md`, aprovada pelo
Product Owner (Tiago Ventura) em 2026-12-07 (gate `specification` do run
`hanna-agendamentos-tarefas`). IDs analisados nesta análise:

- **Requisitos funcionais:** REQ-016 a REQ-021.
- **Requisitos não funcionais:** nenhum novo; aplicam-se RNF-001 a RNF-005
  do MVP (especialmente RNF-004 e RN-009 para acesso externo).
- **Regras de negócio:** RN-011 a RN-014 (e RN-001, RN-005 a RN-009 do MVP
  referenciadas por elas).
- **Critérios de aceite:** AC-027 a AC-034.
- **Questões em aberto:** QO-001 a QO-007 (seção 18 da specification),
  todas com responsável Product Owner — nenhuma respondida nesta análise.

A specification do MVP (`docs/domains/hanna/mvp/specification.md`) permanece
vigente; esta feature é uma extensão e não a substitui.

### 1.2 Fontes consultadas

| Fonte | Caminho | Uso nesta análise |
|-------|---------|-------------------|
| Specification aprovada desta feature | `docs/domains/hanna/agendamentos-tarefas/specification.md` | Fonte normativa dos IDs analisados |
| Fonte bruta | `docs/domains/hanna/agendamentos-tarefas/sources/requisito-bruto.md` | Contexto e questões em aberto |
| Specification aprovada do MVP | `docs/domains/hanna/mvp/specification.md` | Requisitos vigentes referenciados (REQ-009/010/011/012/014/015, RN-001/005..009, RNF-001..005) |
| Análise e plano do MVP | `docs/domains/hanna/mvp/analysis.md`, `docs/domains/hanna/mvp/implementation-plan.md` | Stack e padrões existentes (monólito modular, worker, outbox, APScheduler) |
| Revisão independente do run anterior | `docs/domains/hanna/mvp/independent-review.md` | Achados F-01/F-02 (seções 7/8), condicionantes de `comando_local` |
| Run SDD desta feature | `docs/plan/sdd-runs/hanna-agendamentos-tarefas.json` | Estado das etapas |
| Código backend existente | `app/back/src/hanna/**` | Evidências do comportamento atual (seção 3) |
| Código frontend existente | `app/front/src/**` | Evidências do comportamento atual (seção 3) |
| Infraestrutura | `docker-compose.yml`, `app/back/Dockerfile`, `app/front/Dockerfile` | Serviços e imagens atuais |
| Ciclo de vida e governance SDD | `sdd/core/lifecycle.md`, `sdd/core/governance.md`, `sdd/docs/ai/instructions.md` | Processo da Etapa 1 |
| Papel do agente | `sdd/agents/sdd-analysis.agent.md` | Escopo e regras desta atividade |
| Standards | `sdd/standards/` (backend, database, frontend, testing, quality, documentation) | Restrições técnicas aplicáveis ao plano |
| Template | `sdd/templates/analysis.md` | Estrutura deste documento |

---

## 2. Mapa de Impactos

**Fato:** existe implementação do MVP em `app/back` (API FastAPI + worker) e
`app/front` (Next.js), com features conversations, chat, tasks, agents,
activities, approvals, permissions, commands, memory, notifications,
dashboard e jobs. Não existe qualquer código de agendamento
(`schedules`/`agendamentos`) — verificação na seção 3. Portanto, o núcleo
desta feature é `novo`, apoiado em componentes existentes que serão
`alterados` ou reutilizados. Rótulos de área abaixo; a arquitetura
definitiva pertence ao Implementation Plan.

| Critério(s) | Área/Componente afetado | Tipo de impacto |
|-------------|-------------------------|-----------------|
| REQ-016, AC-027 | Feature backend `schedules` (router/service/repository/DTOs — padrão das features existentes); endpoint(s) de criação/gerenciamento sob `/api/v1` | novo |
| REQ-016, AC-027 | Frontend: página de gerenciamento de agendamentos sob `(shell)` + módulo de feature (`*.api.ts` + view); canal de criação (painel dedicado vs chat) é decisão do plano | novo |
| REQ-017, AC-027 | Mecanismo de agendamento/recorrência no worker (ver alternativas, seção 6.A); persistência de horários/recorrência | novo |
| REQ-018, RN-011, AC-028, AC-029 | `integrations/external.py` (`ExternalDataGateway`): hoje registra/divulga, sem cliente HTTP real (fato, seção 3); extensão para consulta real a APIs públicas com opt-in | alterado |
| REQ-018, RN-011, AC-028 | Configuração de acesso externo por agendamento (fonte dos dados — QO-004) e divulgação (`audit_logs`, evento `ExternalDataUsed`) | novo + reutilização |
| REQ-017, REQ-020, AC-030 | Integração com `CommandService` (`features/commands`) e fluxo `comando_local` (default-deny); dependente de F-01/F-02 | alterado (condicional) |
| REQ-019, AC-031 | Operações de pausar/cancelar: endpoints + transições de estado do agendamento | novo |
| REQ-020, AC-032 | Persistência de execuções (histórico com estado rastreável) + registro como atividades (`ActivityService`, `activities`/`activity_events`) + auditoria (`audit_logs`) | novo + reutilização |
| REQ-021, AC-033 | Notificações in-app (`NotificationService`, tabela `notifications`), dashboard e chat (SSE existente em `features/chat`) | reutilização |
| RN-012, AC-034 | Criação exclusivamente via API autenticada do usuário; garantia de que nenhum caminho cria agendamentos automaticamente (incl. `notifications/proactivity.py`, que já existe) | novo + verificação |
| RN-013, AC-030 | Serviços externos: autonomia condicionada (registro/auditoria via gateway); comandos locais: aprovação por operação (`ApprovalService`, `approval_requests`) | reutilização |
| RN-014 | Novas tabelas (agendamento e execução) nascendo com `user_id` FK para `users` | novo |
| RNF-004, RN-009 (MVP), AC-029 | `ExternalDataPolicy`/`HANNA_EXTERNAL_ENABLED` (default `False`) como trava global do acesso externo | reutilização |
| RNF-005 (MVP) | Observabilidade das execuções (logs estruturados, `audit_logs`, métricas da V010) | reutilização |
| (transversal) | Worker: registro de novo handler de job e/ou job de varredura no `build_scheduler`/`compose_worker` | alterado |
| (transversal) | Migrations: nova versão SQL (próxima da sequência atual, `V011__...`) + wrapper Alembic | novo |
| (transversal) | `docker-compose.yml`/`Dockerfile`: sem mudança prevista de serviços; possíveis variáveis `HANNA_*` novas (config de APIs externas) | inalterado/alterado (a definir no plano) |

---

## 3. Comportamento Atual (com evidências verificáveis)

### 3.1 Stack e estrutura

- **Backend:** FastAPI + asyncpg + PostgreSQL/pgvector, sem ORM; migrations
  Alembic com SQL explícito `V001__..V010__*.sql` e wrappers Python
  (`app/back/src/hanna/migrations/versions/sql/`, `versions/v00x_V00x.py`,
  `migrations/sqlsplit.py`). Padrão por feature: `router.py`/`service.py`/
  `repository.py`/`dto/models.py` em `app/back/src/hanna/features/<feature>/`;
  rotas montadas sob prefixo `/api/v1` (`main.py:315-326`).
- **Frontend:** Next.js (App Router) com páginas sob
  `app/front/src/app/(shell)/` (`activities`, `agents`, `approvals`, `chat`,
  `dashboard`, `memory`, `tasks`) e módulos por feature em
  `app/front/src/features/<feature>/<feature>.api.ts` + `<feature>-view.tsx`;
  cliente SSE próprio em `app/front/src/lib/sse/client.ts`. **Não existe
  página nem módulo de agendamento** (listagem de `app/front/src/app/(shell)/`
  e `app/front/src/features/`).
- **Infra:** `docker-compose.yml` define `pgvector/pgvector:pg16`,
  `ghcr.io/ggml-org/llama.cpp:server-cuda` (inferência local), api, worker e
  front (evidência: `docker-compose.yml:16-105`); Caddy em
  `app/back/deploy/Caddyfile`.

### 3.2 Worker, jobs e agendamento existente

- **Processo worker** com dois mecanismos: (a) APScheduler
  (`AsyncIOScheduler`) com job único `reconcile_expirations` a cada 30 s
  (`app/back/src/hanna/worker/scheduler.py:35-48`); (b) poller de jobs com
  `FOR UPDATE SKIP LOCKED`, batch 5, intervalo ~1 s
  (`app/back/src/hanna/worker/poller.py:24-78`).
- **Tabela `jobs`** (V009): `kind`, `payload JSONB`, `status
  PENDING|RUNNING|DONE|FAILED|DEAD`, `attempts/max_attempts`,
  `idempotency_key UNIQUE`, `run_after TIMESTAMPTZ`
  (`migrations/versions/sql/V009__jobs_audit.sql:2-16`).
- **Outbox transacional:** `JobService.enqueue_in` enfileira dentro da
  transação de negócio; retry com backoff exponencial; `DEAD` auditado;
  reconciliação de órfãos no boot
  (`features/jobs/service.py:43-136`, `features/jobs/repository.py:48-169`,
  `worker/bootstrap.py:17-31`).
- **Handlers registrados hoje:** `assistant_turn`, `agent_run`,
  `task_create` (`worker/__main__.py:146-155`). Não há handler nem tabela de
  agendamento/recorrência.
- **Busca por mecanismo de agendamento de usuário:** não há código, tabela,
  rota ou UI com termos de agendamento/recorrência
  (busca por `schedul|cron|recorr|agendamento` no código de aplicação não
  retorna implementações além do APScheduler de expirações de aprovações).

### 3.3 Tarefas, atividades e notificações

- **`tasks`** (V006): `title`, `description`, `priority`, `category`,
  `due_date DATE`, `status ABERTA|EM_ANDAMENTO|CONCLUIDA|CANCELADA`,
  `project_id`; histórico em `task_events`
  (`migrations/versions/sql/V006__tasks.sql:8-32`). **Não possui `user_id`.**
- **`activities`/`activity_events`** (V008): `kind`, `status
  EM_ANDAMENTO|CONCLUIDA|FALHOU|CANCELADA`, `summary`, `payload JSONB`
  (`migrations/versions/sql/V008__activities_notifications.sql:2-23`).
  **Não possuem `user_id`.** `ActivityService` é usado por comandos locais,
  aprovações e jobs (`features/commands/service.py:150-180`,
  `features/approvals/service.py:71-77`).
- **`notifications`** (V008): `kind`, `message`, `read`; serviço
  exclusivamente in-app (`features/notifications/service.py:1-55`). **Não possui `user_id`.**
- **SSE do chat:** stream de eventos da conversa com o banco como fonte de
  verdade (`features/chat/router.py:1-51`); consumo no front via
  `lib/sse/client.ts`.
- **Usuários:** `users`/`user_sessions` existem desde V002
  (`migrations/versions/sql/V002__identity.sql`); autenticação por cookie
  HttpOnly com middleware (`features/auth/`).

### 3.4 Aprovações e fluxo `comando_local`

- **`ApprovalService`** (REQ-010, RN-002..004 do MVP): cria solicitação
  `PENDENTE` com TTL de 15 min, decide (`APROVADA`/`REJEITADA`), expira via
  APScheduler/boot e revalida na borda de uso
  (`features/approvals/service.py:33,61-161`).
- **Achados F-01/F-02 pendentes** (revisão independente do run anterior,
  `docs/domains/hanna/mvp/independent-review.md:80-81,207`): F-01 — a
  validação não compara o payload (comando) da solicitação, permitindo
  reutilização de aprovação entre comandos distintos na janela de 15 min;
  F-02 — com permissão `PROTEGIDA`, `authorize()` sempre cria nova
  solicitação e levanta erro, tornando o caminho pós-aprovação inalcançável.
  A resolução é **condição 1** para seed/habilitação de `comando_local`.
- **`CommandService`** (`features/commands/service.py:98-214`): todo comando
  passa por permissão individual + aprovação obrigatória
  (`ApprovalRequiredError` sem solicitação) + sandbox Docker
  (`worker/sandbox.py`, imagem `busybox:stable-musl`, sem rede e read-only —
  `config/settings.py:169-196`; revisão independente linha 124) + registro em
  `tool_executions`, atividades e `audit_logs`. A ferramenta chama-se
  `comando_local` (`commands/service.py:42`).

### 3.5 Acesso a serviços externos

- **`ExternalDataGateway`** (`integrations/external.py:62-119`): ponto único
  de controle/divulgação (RNF-004/RN-009). Hoje **não possui cliente HTTP**:
  com opt-in, a "transmissão" é registrada em `audit_logs`
  (`ExternalDataUsed`) e emitida como evento in-process — nunca executada
  contra destinos reais (comentário no código, linhas 106-107). Sem opt-in,
  falha antes de enviar e audita o bloqueio (`ExternalTransmissionBlockedError`).
- **Opt-in global:** `HANNA_EXTERNAL_ENABLED`, default `False`
  (`config/settings.py:229-237`).
- **Inferência local:** endpoint obrigatoriamente loopback, sem fallback
  externo (`config/settings.py:117-144`; `inference/client.py`).

### 3.6 Testes existentes relevant

- `tests/integration/test_jobs_integration.py`, `test_worker_composition.py`
  (composição do worker e handlers), `test_sandbox_commands.py` (fluxo de
  comandos; usa permissão LIVRE — limitação apontada em F-02),
  `test_approvals_api.py`, `test_activities_api.py`, `test_notifications_api.py`,
  `test_migrations.py`.

---

## 4. Impactos Técnicos, Dependências e Restrições

Restrições aprovadas e onde se materializam tecnicamente (não duplicam a
specification):

- **Recorrência é questão aberta (QO-001).** O mecanismo de agendamento
  precisa suportar a expressão escolhida pelo PO (cron ou intervalos simples).
  Fato: a tabela `jobs` já possui `run_after TIMESTAMPTZ` e APScheduler já é
  dependência e padrão adotado no worker (seção 3.2) — ambos suportam os dois
  formatos, mas a decisão de UX/expressão é do PO.
- **Acesso externo exige opt-in explícito + divulgação (RN-011; RNF-004/RN-009
  do MVP).** Hoje o gateway é audit-only (seção 3.5): qualquer consulta real
  a APIs públicas exige implementação de cliente HTTP nesse ponto único, com
  opt-in por agendamento (configuração explícita do usuário) além do opt-in
  global `HANNA_EXTERNAL_ENABLED`.
- **Inferência 100% local (RN-011).** Dados obtidos externamente podem ser
  processados/interpretados apenas pelo servidor de inferência loopback
  (`settings.py:117-144`); nenhuma chamada de inferência externa pode ser
  introduzida.
- **Comandos locais dependem de F-01/F-02 (RN-013; AC-030).** Execuções de
  agendamento que disparem `comando_local` herdam o fluxo default-deny e
  ficam bloqueadas até a resolução dos achados (condição 1 da revisão
  independente). Adicionalmente, o sandbox atual é sem rede e busybox-based:
  um check de GPU via `nvidia-smi` exigiria revisão do desenho do sandbox
  (fato: `worker/sandbox.py` + revisão independente linha 124; relevância
  para QO-003).
- **RN-014 (entidades nascem com usuário).** Novas tabelas de agendamento e
  execução devem ter `user_id` FK para `users`. Fato observado: tabelas
  existentes (`tasks`, `activities`, `notifications`, `jobs`,
  `approval_requests`) não possuem `user_id` — são anteriores à exigência de
  preparação multiusuário desta feature; a extensão não as altera (escopo
  desta feature é as novas entidades), mas o plano deve registrar a
  assimetria e evitar que novas FKs dependam de tabelas sem usuário.
- **Notificações apenas in-app (REQ-021).** Reutilizar `notifications` +
  dashboard + SSE do chat; nenhum adaptador de canal externo pode ser
  adicionado (o serviço atual é exclusivamente in-app por desenho,
  `notifications/service.py:1-8`).
- **RN-012 (sem criação autônoma).** A criação deve existir apenas como
  endpoint autenticado; deve-se garantir que o módulo de proatividade
  existente (`features/notifications/proactivity.py`) e qualquer runner não
  obtenham caminho de criação de agendamento.
- **Padrões do kit.** Backend Python (FastAPI, Pydantic v2, SQL asyncpg sem
  ORM), migrations versionadas com schema nunca alterado automaticamente,
  frontend Next.js/TS, testes pytest (+testcontainers) e Playwright;
  DoD/code review conforme `sdd/standards/quality/`.
- **Configuração.** Novas variáveis seguem o prefixo `HANNA_` e o padrão
  `Settings` (pydantic-settings) com defaults seguros (ex.: acesso externo
  desligado por default).
- **Migrations.** Próxima versão da sequência: `V011__...` (atual: V010),
  com SQL explícito + wrapper Alembic (`migrations/sqlsplit.py`,
  `tests/integration/test_migrations.py`).

---

## 5. Riscos

| Risco | Evidência | Severidade |
|-------|-----------|------------|
| Execuções com comandos locais (caso GPU) bloqueadas até resolução de F-01/F-02; se habilitadas antes, reproduzem aprovação não vinculada ao comando (F-01) ou caminho pós-aprovação inalcançável (F-02) | `mvp/independent-review.md:80-81,207`; `approvals/service.py:135-161`; `commands/service.py:131-147` | alta |
| Comportamento em falha indefinido (QO-006): falhas de APIs externas ou comandos podem gerar retry/desativação/repetição não previstos; o retry padrão de jobs (3 tentativas, backoff) já existe e pode interagir com a política de falha do agendamento | `specification.md` seção 17 e QO-006; `features/jobs/service.py:97-120` | alta |
| Questões em aberto QO-001..QO-004 afetam contrato de dados e UX (expressão de recorrência, formato de análise, conteúdo do check, fontes externas); risco de retrabalho se o plano avançar sem decisões | `specification.md` seção 18 | media |
| Perda/atraso de execuções quando o worker estiver fora do ar no horário previsto (sem política de catch-up definida); `jobs.run_after` + reconciliação de órfãos cobrem jobs já enfileirados, mas não a detecção de oportunidades perdidas antes do enfileiramento | `worker/poller.py`, `jobs/service.py:122-136`; ausência de política na specification | media |
| Exposição residual de dados a serviços externos: qualquer consulta real amplia a superfície RNF-004; rate limit, timeout e conteúdo enviado precisam de controle no gateway | `integrations/external.py`; `specification.md` seção 17 | media |
| Sandbox sem rede/busybox pode não comportar o check de GPU pretendido (QO-003); risco de desenhar o caso de uso sobre uma capacidade inexistente | `config/settings.py:169-196`; revisão independente linha 124 | media |
| Divergência RN-014 x schema atual: novas entidades com `user_id` convivendo com tabelas centrais sem `user_id`; risco de inconsistência de ownership em FKs futuras | V006/V007/V008/V009 (ausência de `user_id`); RN-014 | baixa |
| Sobrecarga do worker único: execuções agendadas concorrentes com jobs de chat/agentes no mesmo poller (batch 5, ~1 s); risco de atraso sob carga — irrelevante em escala single-user, mas deve ser considerado no plano | `worker/__main__.py:146-155`; `settings.py:206-227` | baixa |
| Notificações exclusivamente in-app podem não alcançar usuário ausente para alertas recorrentes | `specification.md` seção 17; RN-007 do MVP | baixa |

---

## 6. Alternativas Técnicas Relevantes (para o Implementation Plan)

> Esta etapa não escolhe arquitetura. As alternativas abaixo precisam de
> avaliação no Implementation Plan, com trade-offs registrados. Recomendações
> marcadas como tal são sugestões do analista (seção 8), não decisões.

### 6.A Mecanismo de agendamento e recorrência

| Alternativa | Contexto | Avaliação a fazer no plano |
|-------------|----------|----------------------------|
| Tabela `schedules` no banco + job de varredura no APScheduler do worker que enfileira execuções via outbox (`jobs` com `run_after`, `idempotency_key` por ocorrência, handler `schedule_run`) | Reaproveita os dois padrões já existentes (APScheduler em `worker/scheduler.py`; outbox/poller em `features/jobs`); estado 100% no banco (sobrevive a restart; auditável; alinhado a RN-014 e RNF-005). **Recomendação do analista** | Confirmar granularidade da varredura, política de catch-up (missed executions) e timezone |
| Um job APScheduler por agendamento (jobstore em memória) | APScheduler suporta; porém estado em memória exige re-hidratação no boot e perde histórico de disparos fora do banco; mais código de reconciliação | Avaliar se o ganho de precisão de disparo justifica a complexidade |
| `pg_cron` (extensão Postgres) | Exige imagem/configuração Postgres diferentes (`pgvector/pgvector:pg16` atual não inclui) e sairia do padrão outbox/auditoria da aplicação; nova dependência operacional | Verificar se há benefit real frente às alternativas internas |
| Fila externa com delay (Redis/RabbitMQ) | Já **descartada** no plano do MVP (§2.2) por infra extra e atomicidade distribuída; mesma justificativa permanece | Reavaliar apenas se surgir requisito de escala |

A expressão de recorrência (cron vs intervalos simples — QO-001) é decisão
do PO; tecnicamente ambas comportam-se nas alternativas acima. A recomendação
já registrada na fonte (cron por agendamento) deve ser levada ao plano se
confirmada pelo PO.

### 6.B Acesso a APIs públicas externas

| Alternativa | Contexto | Avaliação a fazer no plano |
|-------------|----------|----------------------------|
| Estender o `ExternalDataGateway` existente com cliente HTTP real (ex.: httpx) + configuração de fontes por agendamento, mantendo opt-in global, divulgação (`audit_logs` + evento `ExternalDataUsed`) e bloqueio default-deny | Ponto único já exigido por RNF-004/RN-009 e já implementado para auditoria; extensão mínima e coerente. **Recomendação do analista** | Definir client por provedor (QO-004), timeout/retry, rate limit, tamanho de resposta, e como o conteúdo consultado entra no payload do job sem vazamento a inferência externa |
| Adaptadores dedicados por provedor (ex.: mercado) por trás do gateway | Mais estruturado se houver múltiplas fontes; custo maior no MVP | Avaliar conforme QO-004 |
| Cliente HTTP direto fora do gateway | Viável tecnicamente, porém viola o ponto único de controle/divulgação (RNF-004) e o default-deny atual | Não recomendada (registrar rejeição no plano) |

### 6.C Persistência

- Novas tabelas (agendamento e execução) em migration `V011__...`, com
  `user_id` FK para `users` (RN-014), estados do agendamento
  (ativo/pausado/cancelado — nomenclatura e estados adicionais pertencem ao
  plano) e histórico de execuções com estado rastreável (REQ-020).
- Opção a avaliar: histórico de execuções em tabela própria
  (`schedule_runs`) **e** registro correspondente em `activities`
  (padrão já usado por comandos/aprovações) vs apenas `activities`.
  Recomendação do analista: tabela própria para o ciclo de vida da execução
  (cancelamento "quando aplicável", REQ-020) + atividade para o registro
  transversal — a decidir no plano em conjunto com QO-005.
- Relação com a entidade `tasks` (QO-005): decisão do PO. Recomendação já
  registrada na specification: registrar execução como atividade e criar
  tarefa somente quando o agendamento assim definir.

### 6.D Integração com worker/outbox existente

- Execuções como job `kind` dedicado no poller (handler registrado em
  `compose_worker`), reutilizando retry/backoff, `idempotency_key`,
  reconciliação de órfãos e registro `DEAD` auditável — ou execução direta
  dentro do job de varredura (perde retry estruturado). A primeira opção
  reaproveita mais infra existente. **Recomendação do analista.**

### 6.E UI e canais de apresentação

- Página dedicada sob `(shell)` (ex.: `schedules`) seguindo o padrão
  `features/<feature>/*.api.ts` + view, vs criação/gerenciamento apenas via
  chat. A specification deixa o canal em aberto (REQ-016, classificação
  EXPLICIT com nota). Recomendação do analista: painel dedicado para CRUD +
  acompanhamento, com resultados/notificações reaproveitando `notifications`,
  dashboard e SSE do chat (REQ-021).
- Tempo real: reaproveitar SSE existente (chat) vs polling simples no painel;
  decisão de UX do plano.

---

## 7. Lacunas, Conflitos e Decisões Pendentes

As questões funcionais QO-001 a QO-007 **permanecem abertas** e são de
responsabilidade do Product Owner; esta análise não as responde. Questões
técnicas adicionais identificadas para o Implementation Plan:

| Questão | Quem resolve | Bloqueia |
|---------|--------------|----------|
| QO-001 — expressão de recorrência (cron vs intervalos) | Product Owner | ~~`implementationPlan` (detalhe de schema/UX)~~ — respondida: expressão cron por agendamento (decisão do PO em 2026-12-07, na aprovação desta análise). |
| QO-002 — formato das análises/alertas | Product Owner | detalhe de UI/payload; não bloqueia o plano |
| QO-003 — conteúdo do check de GPU (e viabilidade no sandbox sem rede) | Product Owner + responsável técnico | caso de uso GPU; não bloqueia o plano |
| QO-004 — fontes de APIs externas e quem as define por agendamento | Product Owner | ~~schema de configuração externa~~ — respondida: CoinGecko como fonte inicial; configuração por agendamento (decisão do PO em 2026-12-07, na aprovação desta análise). |
| QO-005 — relação execução/agendamento x entidade `tasks` | Product Owner | modelo de dados final; não bloqueia o plano |
| QO-006 — comportamento em falha (repetir/desativar/notificar) | Product Owner | política de retry do handler; não bloqueia o plano |
| QO-007 — operações de gerenciamento além de pausar/cancelar | Product Owner | escopo de endpoints/UI; não bloqueia o plano |
| F-01/F-02 (achados da revisão independente do MVP) devem ser resolvidos antes do seed/habilitação de `comando_local` | run anterior (`hanna-escopo-produto`) / responsável técnico | habilitação de agendamentos com comandos locais (AC-030 na prática); não bloqueia o plano desta feature |
| Política de catch-up: o que acontece com execuções cujo horário passou com o worker fora do ar (executar ao subir? descartar? notificar?) | Implementation Plan (responsável técnico) | `implementationPlan` |
| Timezone dos agendamentos (armazenamento em UTC + timezone do usuário ou UTC puro) | Implementation Plan | `implementationPlan` |
| Granularidade/idempotência da varredura (chave de idempotência por ocorrência; prevenção de duplo disparo após restart) | Implementation Plan | `implementationPlan` |
| Nomenclatura e ciclo de estados de agendamento/execução (a specification define apenas ativo/pausado/cancelado) | Implementation Plan | `implementationPlan` |
| Ponto de imposição de RN-012 (garantia técnica de criação apenas por usuário autenticado) | Implementation Plan | `implementationPlan` |
| Tratamento de segredos/config de APIs externas (ex.: chaves de API, se houver — hoje apenas dados públicos) e novas variáveis `HANNA_*` | Implementation Plan | `implementationPlan` |

Conflitos normativos registrados: **nenhum**. A specification desta feature
é consistente com a specification do MVP (é uma extensão explícita). A
única tensão observada é de estado atual do código (tabelas existentes sem
`user_id` x RN-014 para novas entidades), registrada na seção 4 como fato e
sem conflito normativo: RN-014 aplica-se às entidades desta feature.

---

## 8. Interpretações (separadas dos fatos)

Itens abaixo são inferência, recomendação ou leitura do analista, não
evidência direta nem requisito da specification:

- A avaliação de severidade dos riscos na seção 5 é julgamento do analista
  baseado nas evidências citadas; a specification não classifica severidade.
- As recomendações marcadas (seções 6.A, 6.B, 6.C, 6.D, 6.E) são sugestões
  técnicas do analista derivadas dos padrões existentes no código; nenhuma
  substitui a decisão do Implementation Plan nem responde QO-001..QO-007.
- A leitura de que a extensão do `ExternalDataGateway` com cliente HTTP é o
  caminho de menor risco para o acesso externo decorre da comparação entre o
  ponto único já existente (RNF-004) e a alternativa de cliente direto; não é
  requisito aprovado.
- A observação de que o sandbox atual (busybox, sem rede) pode não comportar
  um check de GPU é inferência a partir do desenho documentado do sandbox e
  do achado da revisão independente; nenhum teste foi executado nesta etapa.
- A percepção de que F-01/F-02 condicionam AC-030 na prática (e não apenas o
  seed de `comando_local`) deriva da leitura dos achados; a specification os
  referencia como condicionantes, sem detalhar o impacto por critério.
- A classificação de impactos como `novo`/`alterado`/`reutilização` na seção 2
  é leitura do analista sobre o código existente; o mapa definitivo pertence
  ao Implementation Plan.
- A avaliação de que a política de catch-up é lacuna técnica (e não
  requisito faltante) baseia-se no fato de a specification não definir o
  comportamento quando o worker está fora do ar; a questão foi registrada na
  seção 7 para o plano, sem introduzir requisito.

---

## Próximo Passo Recomendado

1. Submeter esta análise para aprovação humana do gate `analysis` (somente
   após confirmação explícita; nenhum gate foi registrado por esta atividade).
2. Levar ao Product Owner, em paralelo, a decisão de QO-001 a QO-007 — em
   particular QO-001 (recorrência) e QO-004 (fontes externas), que impactam
   schema e configuração.
3. Após aprovação, iniciar o Implementation Plan (Etapa 2) avaliando as
   alternativas da seção 6 e resolvendo as questões técnicas da seção 7.
4. Manter como pré-condição para qualquer habilitação de agendamentos com
   comandos locais a resolução de F-01/F-02 do run anterior.

*Esta análise não duplica, não altera e não cria requisitos da
specification; não implementa código e não altera fontes ou run (além do
vínculo do artefato e da etapa `analysis` como `in_progress`).*