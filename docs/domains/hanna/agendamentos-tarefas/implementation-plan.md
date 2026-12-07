# Implementation Plan — HANNA Agendamentos de Tarefas com APIs Externas

> **Domínio:** `hanna` • **Feature:** `agendamentos-tarefas`
>
> **Specification:** `docs/domains/hanna/agendamentos-tarefas/specification.md`
> (status: aprovada — gate `specification` do run, aprovador Tiago Ventura,
> 2026-12-07; perfil: to-be)
>
> **Analysis:** `docs/domains/hanna/agendamentos-tarefas/analysis.md` (status:
> aprovada — gate do run, aprovador Tiago Ventura, 2026-12-07; mapa de impactos
> seção 2, alternativas seção 6, questões técnicas seção 7)
>
> **Run SDD:** `docs/plan/sdd-runs/hanna-agendamentos-tarefas.json`
>
> **Decisões humanas consideradas como fato:**
>
> - Product Owner (Tiago Ventura), 2026-12-07, na aprovação da análise:
>   **QO-001 = expressão cron por agendamento**; **QO-004 = CoinGecko como
>   fonte externa inicial** (a configuração por agendamento aponta a fonte;
>   inferência e processamento 100% locais).
> - Recomendações do analista validadas pelo PO ao aprovar a análise: tabela
>   `schedules` + varredura APScheduler do worker enfileirando via outbox
>   `jobs` (idempotency_key por ocorrência); extensão do `ExternalDataGateway`
>   com cliente HTTP real (opt-in global `HANNA_EXTERNAL_ENABLED` default
>   `False` + opt-in por agendamento + divulgação em `audit_logs`/evento
>   `ExternalDataUsed`); migration `V011` com `user_id` FK (RN-014); execução
>   em tabela própria `schedule_runs` + registro em atividades; painel
>   dedicado `/schedules` no front.
>
> O plano deriva da Specification aprovada e usa a Analysis como mapa de
> impactos; não copia nem cria requisitos. Questões em aberto QO-002, QO-003,
> QO-005, QO-006 e QO-007 **não foram respondidas por este plano**: onde o
> plano depende delas, há premissa explícita na seção 10, marcada como
> pendência do Product Owner. A implementação só começa quando
> `implementationPlan` e `planValidation` estiverem `approved` no run.

---

## 0. Convenções deste plano

- **Não há código de agendamento existente** (Análise, seção 2: verificação
  por busca na aplicação não retorna implementações); o núcleo é `novo`,
  apoiado em componentes do MVP que serão reutilizados ou pontualmente
  alterados (`worker/scheduler.py`, `worker/__main__.py`,
  `integrations/external.py`, `config/settings.py`, `main.py`).
- Cada decisão técnica está ancorada em uma restrição aprovada da
  Specification (REQ-016..021, RN-011..014, RNF-001..005 do MVP) ou em
  questão técnica da Analysis (seção 7) que este plano resolve.
- As questões funcionais QO-002, QO-003, QO-005, QO-006 e QO-007 permanecem
  abertas e **não são respondidas aqui**; as dependências do plano sobre elas
  são premissas explícitas (seção 10) com responsável Product Owner.
- Nomes de estados (`ATIVO/PAUSADO/CANCELADO` de agendamento e
  `PENDENTE/EM_ANDAMENTO/CONCLUIDA/FALHOU/CANCELADA` de execução) são
  decisões deste plano: a Specification (seção 11) define apenas ativo/pausado/
  cancelado e encaminha nomenclatura e estados adicionais ao Implementation
  Plan; nenhum comportamento novo é criado por eles.
- Nenhuma métrica é inventada; valores de configuração propostos são defaults
  técnicos revisáveis no gate `planValidation`.

---

## 1. Arquitetura Proposta

A feature estende o monólito modular existente sem alterar a topologia de
processos: a API recebe e valida os agendamentos, o worker descobre as
ocorrências vencidas e as executa como jobs do outbox, e o Postgres permanece
a fonte única de verdade (agendamentos, execuções, atividades, auditoria,
notificações).

```text
┌──────────────────────────── app/front (Next.js) ────────────────────────────┐
│  App Router · NOVO: (shell)/schedules + features/schedules (api + view)     │
│ existentes: dashboard, chat (SSE), activities, notifications                │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │ HTTPS (REST /api/v1)
┌──────────────────────────────────▼──────────────────────────────────────────┐
│ app/back — API FastAPI (processo `api`)                                     │
│  NOVO: features/schedules (router → service → repository → dto)             │
│  existentes: auth/sessões (RNF-001) · activities · notifications            │
└──────────┬───────────────────────────────────────────────────────────────────┘
           │ PostgreSQL (fonte única: schedules, schedule_runs, jobs,
           │  activities, notifications, audit_logs) — migration V011
┌──────────▼───────────────────────────────────────────────────────────────────┐
│ app/back — Worker (processo `worker`)                                       │
│  APScheduler: reconcile_expirations (existente) + NOVO schedules_sweep      │
│  poller de jobs (FOR UPDATE SKIP LOCKED) + NOVO handler schedule_run        │
│  handler: acesso externo via ExternalDataGateway (estendido, httpx)         │
│           comandos locais via CommandService (default-deny até F-01/F-02)   │
│           inferência e processamento 100% locais (llama.cpp)                │
└──────────┬───────────────────────────────────────────────────────────────────┘
           │ HTTP (somente se opt-in global E opt-in por agendamento)
┌──────────▼─────────────┐        ┌────────────────────────────────────────────┐
│ API pública externa    │        │ Servidor de inferência local (loopback)    │
│ (CoinGecko — QO-004)   │        │ — única via de processamento dos dados    │
└────────────────────────┘        └────────────────────────────────────────────┘
```

### 1.1 Componentes e fronteiras

- **API (`processo api`)** — expõe o CRUD e as operações de gerenciamento de
  agendamentos sob `/api/v1/schedules`, validando contratos (Pydantic), a
  expressão cron e o opt-in externo. Não executa trabalho demorado nem cria
  agendamentos fora do endpoint autenticado (RN-012, seção 2.7).
- **Worker (`processo worker`)** — dois mecanismos novos: (a) job
  `schedules_sweep` no APScheduler que detecta ocorrências vencidas e as
  enfileira; (b) handler de job `schedule_run` que executa uma ocorrência.
  Todo o estado de recorrência vive no banco (sobrevive a restart).
- **`ExternalDataGateway` (estendido)** — mantém-se como ponto único de
  controle/divulgação (RNF-004/RN-009) e ganha a capacidade de consulta HTTP
  real de somente-leitura (GET), com opt-in global e por agendamento,
  divulgação obrigatória e limites técnicos (timeout, tamanho, rate limit).
- **PostgreSQL** — novas tabelas `schedules` e `schedule_runs` (migration
  `V011`, ambas com `user_id` FK — RN-014); reutiliza `jobs` (outbox),
  `activities`/`activity_events` (REQ-020/REQ-014), `notifications`
  (REQ-021/RN-007) e `audit_logs` (RNF-005, RN-013a).
- **Frontend** — painel dedicado `(shell)/schedules` para criação, edição,
  pausa, cancelamento e acompanhamento de execuções (REQ-016, REQ-019,
  REQ-020); resultados consumidos via notificações in-app e dashboard
  (REQ-021).

### 1.2 Fluxo principal (mapeado do fluxo 9.1 da Specification)

1. Usuário cria um agendamento no painel `/schedules`
   (`POST /api/v1/schedules`, autenticado — REQ-016, RN-012). A API valida a
   expressão cron (QO-001, decidida), calcula a próxima ocorrência em UTC e
   persiste `schedules` com `status=ATIVO`, `next_run_at` e, opcionalmente, a
   configuração de acesso externo (REQ-018; RN-014).
2. O job `schedules_sweep` do APScheduler do worker (a cada
   `HANNA_SCHEDULES_SWEEP_INTERVAL_SECONDS`, default 30 s) consulta
   agendamentos `ATIVO` com `next_run_at <= now` e, em transação, para cada
   ocorrência: cria `schedule_runs` (`PENDENTE`) e enfileira o job
   `schedule_run` via outbox (`enqueue_in`), com `idempotency_key` única por
   ocorrência; em seguida avança `next_run_at` para a próxima ocorrência do
   cron (REQ-017).
3. O poller (existente, `FOR UPDATE SKIP LOCKED`) despacha o job ao handler
   `schedule_run`, que revalida o estado do agendamento (se pausado/cancelado
   entre o enfileiramento e a execução, a execução é `CANCELADA` sem efeito).
4. O handler verifica a classificação de autonomia aplicável (RN-013):
   acesso externo = autonomia condicionada (registrado e auditado, sem camada
   extra de aprovação); comando local = operação protegida (fluxo
   `comando_local` default-deny + aprovação por operação).
5. Se o agendamento tem acesso externo configurado, o handler consulta os
   dados pelo `ExternalDataGateway` (divulgação `ExternalDataUsed` obrigatória
   — REQ-018, RN-011); a inferência e o processamento dos dados ocorrem
   exclusivamente no servidor de inferência local (RN-011).
6. O resultado é registrado em `schedule_runs` (estado, resultado, erro,
   timestamps), em `activities`/`activity_events` e, quando aplicável,
   notificado in-app (REQ-020, REQ-021; RN-007 do MVP).
7. O usuário acompanha o histórico em `/schedules` (painel) e os resultados
   em notificações/dashboard (REQ-021).

### 1.3 Fluxos alternativos e de erro

- **Pausa/cancelamento (REQ-019):** `POST /schedules/{id}/pause` (ATIVO →
  PAUSADO) e `POST /schedules/{id}/cancel` (ATIVO|PAUSADO → CANCELADO,
  terminal). A varredura só enfileira agendamentos `ATIVO`; execuções já
  enfileiradas e ainda `PENDENTE` podem ser canceladas individualmente
  (`POST /schedule-runs/{id}/cancel` — "cancelamento quando aplicável",
  REQ-020); execuções `EM_ANDAMENTO` não são interrompidas no meio (limite
  conhecido, seção 8).
- **Execução com falha (QO-006 pendente):** o handler usa o retry estruturado
  de jobs (3 tentativas, backoff exponencial — existente); excedidas as
  tentativas, o job vira `DEAD` (auditado, existente) e a execução é marcada
  `FALHOU` com erro, registrada como atividade `FALHOU` e notificada
  in-app. Premissa P3 (seção 10): o agendamento **não é desativado
  automaticamente** — repetição/desativação automática aguarda decisão do PO.
- **Aprovação expirada (comandos locais):** reaproveita o fluxo existente
  (`ApprovalService`, RN-003/RN-004 do MVP): sem aprovação válida até o TTL,
  o comando não executa e a falha fica registrada no histórico
  (specification, seção 9.3).
- **Worker fora do ar no horário (catch-up):** decisão técnica deste plano
  (questão 7 da Analysis): na retomada, a varredura executa no máximo a
  ocorrência mais recente perdida
  (`HANNA_SCHEDULES_CATCHUP_MAX_OCCURRENCES`, default 1); ocorrências mais
  antigas não são executadas nem viram linhas de execução — são registradas
  em `audit_logs` (`schedule_occurrences_skipped`, com contagem e janela) e
  `next_run_at` avança para a próxima ocorrência futura. Nenhum efeito de
  negócio é inventado para ocorrências perdidas.
- **Acesso externo bloqueado:** sem opt-in global ou sem configuração explícita
  no agendamento, a consulta falha antes de qualquer requisição de rede e o
  bloqueio é auditado (`ExternalDataBlocked` — comportamento existente do
  gateway, preservado) (AC-029).

### 1.4 Integrações afetadas

- **CoinGecko (QO-004, decisão do PO):** primeira e única fonte externa
  registrada no plano; consultada somente por GET, somente quando o
  agendamento declara a fonte e o opt-in global está ativo. Nenhuma URL
  arbitrária é aceita (registro fechado de provedores — seção 2.2).
- **Inferência local:** inalterada; permanece loopback-only e sem fallback
  externo (RN-011; `settings.py` vigente). Dados externos obtidos são
  processados exclusivamente por ela.
- **`CommandService`/`ApprovalService`/sandbox:** reutilizados sem alteração
  de contrato para execuções `comando_local`; a habilitação prática depende
  de F-01/F-02 (seção 8).

---

## 2. Alternativas Técnicas Consideradas e Decisões

> Alternativas listadas na Analysis, seção 6 (6.A–6.E), avaliadas com trade-offs
> e decisão. As recomendações do analista foram validadas pelo PO ao aprovar a
> análise; este plano as confirma com a justificativa técnica correspondente.

### 2.1 Mecanismo de agendamento e recorrência (Analysis 6.A)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Tabela `schedules` no banco + job de varredura `schedules_sweep` no APScheduler do worker enfileirando via outbox `jobs` (idempotency_key por ocorrência, handler `schedule_run`) | Reaproveita os dois padrões já existentes (`worker/scheduler.py`, `features/jobs`); estado 100% no banco (sobrevive a restart, auditável, alinhado a RN-014 e RNF-005); zero infra nova; custo: precisão de disparo limitada à granularidade da varredura (default 30 s) — aceitável em single-user; política de catch-up precisa ser explícita (resolvida na seção 1.3) | **Escolhida** |
| Um job APScheduler por agendamento (jobstore em memória) | Precisão de disparo melhor, porém estado em memória exige re-hidratação no boot, perde histórico de disparos fora do banco e adiciona código de reconciliação; sem ganho proporcional em escala single-user | **Descartada** |
| `pg_cron` (extensão Postgres) | Exige imagem Postgres diferente da atual (`pgvector/pgvector:pg16` não inclui) e sairia do padrão outbox/auditoria da aplicação; nova dependência operacional sem benefício real frente às alternativas internas | **Descartada** |
| Fila externa com delay (Redis/RabbitMQ) | Infra extra e atomicidade distribuída; já descartada no plano do MVP (seção 2.2); mesmo raciocínio permanece | **Descartada** |

**Justificativa:** a recorrência é expressão cron por agendamento (QO-001,
decisão do PO de 2026-12-07). A expressão é persistida como texto e avaliada
pela biblioteca `croniter` (nova dependência backend, justificada na seção 4.3
— parser próprio seria superfície de erro indesejada); a próxima ocorrência é
sempre materializada em UTC na coluna `schedules.next_run_at`, tornando a
varredura independente da expressão.

### 2.2 Acesso a APIs públicas externas (Analysis 6.B)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Estender o `ExternalDataGateway` existente com cliente HTTP real (httpx, já dependência do projeto) + registro fechado de provedores, mantendo opt-in global (`HANNA_EXTERNAL_ENABLED`, default `False`), opt-in por agendamento, divulgação (`audit_logs` + evento `ExternalDataUsed`) e bloqueio default-deny auditado | Ponto único já exigido por RNF-004/RN-009 e já implementado para auditoria; extensão mínima e coerente; registro fechado de provedores (inicialmente apenas CoinGecko — QO-004) impede URL arbitrária (risco de SSRF/exfiltração) | **Escolhida** |
| Adaptadores dedicados por provedor por trás do gateway (módulos finos em `integrations/providers/`) | Estruturado para múltiplas fontes; custo maior. Adotado em forma mínima: o registro de provedores existe, mas o único provedor inicial é CoinGecko com mapeamento enxuto de endpoints | **Escolhida (forma mínima)** |
| Cliente HTTP direto fora do gateway | Viola o ponto único de controle/divulgação (RNF-004) e o default-deny atual | **Rejeitada** (registrada na Analysis) |

**Controles técnicos do fetch (questões da Analysis 6.B):** somente GET;
timeout de conexão e de leitura (`HANNA_EXTERNAL_CONNECT_TIMEOUT_SECONDS`,
`HANNA_EXTERNAL_TIMEOUT_SECONDS`); teto de tamanho de resposta em streaming
(`HANNA_EXTERNAL_MAX_RESPONSE_BYTES`, default 1 MiB); rate limit por host com
intervalo mínimo entre requisições (`HANNA_EXTERNAL_MIN_REQUEST_INTERVAL_SECONDS`,
default 2 s — compatível com o free tier da CoinGecko); retry limitado em
429/5xx (`HANNA_EXTERNAL_MAX_RETRIES`, default 2, com backoff); divulgação
antes/depois da chamada em `audit_logs` (`ExternalDataUsed` com destino,
parâmetros de consulta — nunca segredos — e tamanho da resposta) e evento
in-process; parâmetros de consulta são definidos pelo provedor (ex.: id da
moeda), não aceitam dados livres do usuário como query string.

### 2.3 Persistência (Analysis 6.C)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Tabela própria `schedule_runs` (ciclo de vida da execução: estados, cancelamento de pendentes, resultado) **+** registro transversal em `activities`/`activity_events` | Histórico consultável com tipo e índices próprios (REQ-020) e registro de atividades reaproveitando o padrão de comandos/aprovações; custo: duas escritas correlacionadas (mesma transação quando possível) | **Escolhida** (recomendação do analista validada pelo PO) |
| Apenas `activities` | Menos código, porém perde consulta tipada por agendamento, estados de execução e cancelamento estruturado de execuções pendentes | **Descartada** |

**Relação com `tasks` (QO-005 pendente):** premissa P4 (seção 10) — a
execução gera `schedule_runs` + atividade; **nenhuma tarefa (`tasks`) é
criada** por agendamento neste plano. Se o PO decidir diferente (QO-005), a
integração entra como incremento (campo de configuração + criação via
`TaskService`), sem alteração das tabelas acima.

### 2.4 Integração com worker/outbox existente (Analysis 6.D)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Execução como job `kind=schedule_run` no poller existente | Reaproveita retry/backoff, `idempotency_key`, claim concorrente (`FOR UPDATE SKIP LOCKED`), reconciliação de órfãos no boot e registro `DEAD` auditável; handler registrado em `compose_worker` | **Escolhida** (recomendação validada) |
| Execução direta dentro do job de varredura | Perde retry estruturado, observabilidade de fila e reprocessamento pós-restart | **Descartada** |

**Idempotência por ocorrência (questão 7 da Analysis):** chave
`schedule:{schedule_id}:{scheduled_at ISO-8601 UTC}` no campo
`jobs.idempotency_key` (UNIQUE — tabela `jobs`, V009) **+** unicidade
`(schedule_id, scheduled_at)` em `schedule_runs`. Dupla garantia: mesmo se a
varredura rodar duas vezes sobre a mesma janela (restart, atraso), a
ocorrência é enfileirada/executada uma única vez. A transição
`next_run_at → próxima ocorrência` acontece na mesma transação do
enfileiramento, impedindo re-disparo.

### 2.5 UI e canais de apresentação (Analysis 6.E)

| Alternativa | Trade-offs | Decisão |
|-------------|------------|---------|
| Painel dedicado `(shell)/schedules` (CRUD + histórico) seguindo o padrão `features/<feature>/*.api.ts` + view; resultados em notificações in-app e dashboard | Visibilidade completa de estados e execuções (REQ-019/020); padrão já usado por tasks/approvals; custo: uma página nova | **Escolhida** (recomendação validada) |
| Criação/gerenciamento apenas via chat | Esconde estados e histórico; exige intenção explícita por turno para operações administrativas; não atende bem "histórico consultável" | **Descartada** como canal exclusivo; o chat permanece como superfície de consulta/sugestão (RN-012: nunca de criação) |
| Tempo real via novo endpoint SSE no painel vs polling simples | Polling simples (recarga periódica da listagem) é suficiente em single-user e não adiciona stream; SSE existente do chat não precisa ser estendido | **Polling simples escolhido**; SSE do chat reaproveitado apenas onde já existe |

### 2.6 Questões técnicas da Analysis (seção 7) resolvidas neste plano

| Questão técnica | Decisão deste plano |
|-----------------|---------------------|
| Política de catch-up (worker fora do ar) | Executa no máximo a ocorrência mais recente perdida (default 1, configurável; 0 desliga); demais não executam, não viram linhas de execução e são auditadas (`schedule_occurrences_skipped`). Justificativa: evita rajada de execuções retroativas (efeitos colaterais) sem perder a intenção mais recente do usuário |
| Timezone | Armazenamento sempre em UTC (`TIMESTAMPTZ`, padrão do banco). Cada agendamento guarda `timezone` IANA (default `HANNA_SCHEDULER_DEFAULT_TIMEZONE=UTC`); o cron é avaliado no fuso do agendamento e a próxima ocorrência é materializada em UTC (croniter trata transições de horário de verão) |
| Granularidade/idempotência da varredura | Varredura a cada `HANNA_SCHEDULES_SWEEP_INTERVAL_SECONDS` (default 30 s), `max_instances=1`, `coalesce=True`; idempotência por ocorrência conforme seção 2.4 |
| Nomenclatura e ciclo de estados | Agendamento: `ATIVO → PAUSADO`; `ATIVO|PAUSADO → CANCELADO` (terminal). Execução: `PENDENTE → EM_ANDAMENTO → CONCLUIDA | FALHOU | CANCELADA`. Maquinário de transições coberto por teste unitário |
| Ponto de imposição de RN-012 | Criação existe apenas como `POST /api/v1/schedules` atrás do `AuthMiddleware` (sessão obrigatória, RNF-001); `ScheduleService.create_schedule` é referenciado somente pelo router — nenhum runner, handler ou `proactivity.py` importa o serviço de criação (seção 2.7) |
| Segredos/config de APIs externas | Nenhuma credencial necessária (CoinGecko free tier sem chave no escopo inicial); se uma chave vier a ser necessária, entra como variável `HANNA_*` sem default (padrão de `single_user_password`), nunca hardcoded |

### 2.7 RN-012 — garantia técnica de criação apenas por usuário autenticado

Camadas de garantia (verificáveis por teste):

1. **Transporte:** todo `/api/v1/*` passa pelo `AuthMiddleware` existente
   (sessão HttpOnly; sem sessão = 401) — a rota de criação não é pública.
2. **Estrutural:** a única chamada de produção a
   `ScheduleService.create_schedule` está em `features/schedules/router.py`;
   `features/notifications/proactivity.py`, runners de agentes/chat/tarefas e
   o handler `schedule_run` não referenciam o serviço de criação (proibido por
   teste de fronteira que escaneará os imports/marks).
3. **Testável:** `test_schedule_no_autonomous_creation` — 401 sem sessão;
   verificação estática de que nenhum módulo fora do router chama a criação;
   o handler `schedule_run` só transiciona execuções existentes.

---

## 3. Modelo de Dados

### 3.1 Migration `V011__schedules.sql` (+ wrapper `v011_V011.py`)

Segue o padrão vigente (SQL explícito + wrapper Alembic via
`migrations/sqlsplit.py`; teste `test_migrations.py` cobre toda a sequência):

```sql
-- V011: agendamentos de tarefas e execuções (REQ-016..021, RN-011..014)
CREATE TABLE schedules (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    instructions TEXT NOT NULL DEFAULT '',
    task_kind TEXT NOT NULL DEFAULT 'analise_local'
        CHECK (task_kind IN ('analise_local', 'comando_local')),
    cron_expression TEXT NOT NULL,
    timezone TEXT NOT NULL DEFAULT 'UTC',
    external_provider TEXT
        CHECK (external_provider IN ('coingecko')),
    external_config JSONB NOT NULL DEFAULT '{}'::jsonb,
    status TEXT NOT NULL DEFAULT 'ATIVO'
        CHECK (status IN ('ATIVO', 'PAUSADO', 'CANCELADO')),
    next_run_at TIMESTAMPTZ,
    last_run_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ
);

CREATE INDEX idx_schedules_due ON schedules (next_run_at)
    WHERE status = 'ATIVO';
CREATE INDEX idx_schedules_user ON schedules (user_id);

CREATE TABLE schedule_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    schedule_id UUID NOT NULL REFERENCES schedules (id) ON DELETE CASCADE,
    scheduled_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDENTE'
        CHECK (status IN ('PENDENTE', 'EM_ANDAMENTO', 'CONCLUIDA',
                           'FALHOU', 'CANCELADA')),
    result JSONB,
    error TEXT,
    activity_id UUID REFERENCES activities (id) ON DELETE SET NULL,
    job_id UUID REFERENCES jobs (id) ON DELETE SET NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ,
    UNIQUE (schedule_id, scheduled_at)
);

CREATE INDEX idx_schedule_runs_schedule ON schedule_runs (schedule_id, created_at DESC);
CREATE INDEX idx_schedule_runs_status ON schedule_runs (status)
    WHERE status = 'PENDENTE';
```

### 3.2 Decisões de modelagem

- **`user_id` NOT NULL FK `users`** nas duas tabelas (RN-014; requisito da
  Analysis para novas entidades). A assimetria com tabelas legadas sem
  `user_id` (registro na Analysis, seção 4) é aceita: as novas FKs não
  dependem de tabelas sem usuário (`activities` e `jobs` são referenciados
  por id sem exigência de ownership).
- **`cron_expression` armazenada como texto** (QO-001); validada na criação e
  na edição por `croniter` + guarda de intervalo mínimo entre ocorrências
  (60 s, constante do plano) para evitar enfileiramento excessivo.
- **`timezone` por agendamento** (IANA), default de configuração; nunca há
  timestamp de negócio sem fuso — tudo materializado em UTC.
- **`external_provider`/`external_config`** — opt-in por agendamento (REQ-018,
  RN-011): `NULL` em `external_provider` significa "nenhum acesso externo"
  (default seguro, AC-029). CHECK restrito a `'coingecko'` fecha o registro de
  provedores (seção 2.2); novas fontes exigem migration + decisão.
- **`next_run_at` materializado em UTC** é o motor da varredura; é atualizado
  na criação/edição e a cada ocorrência enfileirada (mesma transação).
- **Idempotência por ocorrência** — `UNIQUE (schedule_id, scheduled_at)` em
  `schedule_runs` + `idempotency_key` em `jobs` (seção 2.4).
- **`external_config`** é JSONB apenas para parâmetros declarativos do
  provedor (ex.: `{"coin_ids": ["bitcoin"]}`); nada livre vira URL.
- **Estados** (decisão deste plano, seção 2.6): `schedules.status`
  `ATIVO/PAUSADO/CANCELADO` (specification, seção 11 — nomenclatura é do
  plano); `schedule_runs.status` `PENDENTE/EM_ANDAMENTO/CONCLUIDA/FALHOU/
  CANCELADA`. Ocorrências perdidas por catch-up não geram linha de execução
  (auditadas em `audit_logs`, seção 1.3).

---

## 4. Backend

### 4.1 Nova feature `features/schedules` (padrão router → service → repository)

- **`router.py`** — endpoints sob `/api/v1` (montagem em `main.py`):

| Método e caminho | Responsabilidade | Requisitos/AC |
|------------------|------------------|---------------|
| `GET /schedules` | Lista paginada (filtro por `status`) | REQ-016, AC-027 |
| `POST /schedules` | Cria agendamento autenticado; valida cron, calcula `next_run_at`; 201 | REQ-016, REQ-017, RN-012, AC-027 |
| `GET /schedules/{id}` | Detalhe do agendamento (incl. `next_run_at`) | REQ-016 |
| `PATCH /schedules/{id}` | Edição (título, instruções, cron, timezone, config externa, `task_kind`); permitido em `ATIVO` e `PAUSADO` sem alterar `status`; recalcula `next_run_at` quando cron muda | REQ-016 (premissa P5) |
| `POST /schedules/{id}/pause` | ATIVO → PAUSADO; deixa de ser enfileirado | REQ-019, AC-031 |
| `POST /schedules/{id}/cancel` | ATIVO ou PAUSADO → CANCELADO (terminal) | REQ-019, AC-031 |
| `GET /schedules/{id}/runs` | Histórico de execuções paginado (estado, resultado, datas) | REQ-020, AC-032 |
| `GET /schedule-runs/{id}` | Detalhe de uma execução | REQ-020 |
| `POST /schedule-runs/{id}/cancel` | Cancela execução `PENDENTE` (RUNNING não é interrompida — limite seção 8) | REQ-020 |

- **`service.py`** — `ScheduleService` (regras; nunca em router): criação
  (validação de cron via `croniter` + guarda de 60 s mínimo; resolução da
  próxima ocorrência no timezone do agendamento; recusa de `task_kind=
  comando_local` enquanto `HANNA_SCHEDULES_COMMANDS_ENABLED=False`), edição,
  pausa, cancelamento, transições de estado com erro de domínio (409) quando
  inválidas, `cancel_run`, e `sweep` (transação: seleciona devidos, cria
  execuções, `enqueue_in` com `idempotency_key`, avança `next_run_at`, audita
  saltos de catch-up).
- **`repository.py`** — `ScheduleRepository` e `ScheduleRunRepository`
  (asyncpg, SQL parametrizado, sem ORM; paginação padrão do projeto).
- **`runner.py`** — `ScheduleRunRunner.run(job)`: consome o job
  `schedule_run`; revalida estado do agendamento (pausado/cancelado ⇒
  execução `CANCELADA`); `PENDENTE → EM_ANDAMENTO`; executa conforme
  `task_kind` (abaixo); consolida `CONCLUIDA/FALHOU` com `result`/`error`,
  registra atividade, notificação in-app e auditoria.
- **`dto/models.py`** — `ScheduleCreateRequest` (title, instructions,
  task_kind, cron_expression, timezone?, external_provider?,
  external_config?), `ScheduleUpdateRequest`, `ScheduleResponse`,
  `ScheduleRunResponse`, `ScheduleRunListResponse` (Pydantic v2; entidades de
  banco nunca expostas diretamente).

### 4.2 Fluxo de execução do handler `schedule_run`

- `task_kind='analise_local'` (default): monta o prompt a partir das
  `instructions` do usuário (+ dados externos, quando configurados) e gera o
  resultado pela inferência local (`InferenceClient`, loopback — RN-011).
  Nenhum processamento em serviço externo.
- `task_kind='comando_local'`: delega ao `CommandService` existente (permissão
  individual + aprovação por operação + sandbox). Dorme sob default-deny até
  o seed de `comando_local` e a resolução de F-01/F-02 (condição 1 da revisão
  independente do run anterior); o gate `HANNA_SCHEDULES_COMMANDS_ENABLED`
  (default `False`) impede nem que a criação aceite o tipo antes disso.
- Acesso externo (quando `external_provider` não nulo): chamada pelo
  gateway (seção 4.3) **antes** da inferência; falha de consulta marca a
  execução `FALHOU` (premissa P3).
- Efeitos pós-execução (mesma transação quando possível): atualização de
  `schedule_runs`, `activities` + `activity_events` (kind
  `schedule_run`), `notifications` (kind `schedule_run`, mensagem-resumo
  in-app — RN-007/REQ-021), `audit_logs`, `schedules.last_run_at`.

### 4.3 Extensão do `ExternalDataGateway` (integração)

- Novo método de somente-leitura `fetch_json(provider, params)` no gateway
  existente, mantendo `transmit` e o caminho de bloqueio atuais:
  - exige `policy.enabled` (opt-in global) **e** destino declarado (opt-in por
    agendamento passa a ser declarado pelo chamador via provider);
  - resolve o provedor no registro fechado (`integrations/providers/`;
    inicial: `coingecko.py` — base URL
    `HANNA_COINGECKO_BASE_URL`, default `https://api.coingecko.com/api/v3`);
  - aplica timeout (conexão/leitura), teto de resposta (streaming + abort
    acima de `HANNA_EXTERNAL_MAX_RESPONSE_BYTES`), rate limit por host
    (intervalo mínimo) e retry limitado em 429/5xx;
  - grava divulgação **antes** da requisição e resultado **depois** em
    `audit_logs` (`ExternalDataUsed` com destino, params e status; nunca
    segredos) e emite o evento `ExternalDataUsed` no barramento in-process;
  - sem opt-in: falha `ExternalTransmissionBlockedError` sem rede e audita o
    bloqueio (comportamento vigente preservado — AC-029).
- `croniter` é a única dependência nova do backend (avaliação de
  procedência/licença MIT no gate; parser próprio rejeitado como superfície de
  erro). httpx já é dependência do projeto.

### 4.4 Worker (alterações pontuais)

- `worker/scheduler.py`: novo job `schedules_sweep` (intervalo configurável,
  `max_instances=1`, `coalesce=True`, `replace_existing=True`) chamando
  `ScheduleService.sweep`; registrado em `build_scheduler`.
- `worker/__main__.py`: composição dos repositórios/serviços de agendamento,
  registro do handler `SCHEDULE_RUN_JOB = "schedule_run"` no `Poller` e
  extensão de `WorkerComponents`.
- `worker/bootstrap.py`: sem alteração obrigatória — a reconciliação de
  órfãos de jobs existente já cobre jobs `schedule_run`; a retomada de
  varredura é coberta pelo próprio sweep (catch-up, seção 1.3).

### 4.5 Configuração (novas variáveis `HANNA_*`, defaults seguros)

| Variável | Default | Descrição |
|----------|---------|-----------|
| `HANNA_SCHEDULES_ENABLED` | `False` | Habilita varredura e execução de agendamentos no worker (opt-in) |
| `HANNA_SCHEDULES_SWEEP_INTERVAL_SECONDS` | `30` | Intervalo da varredura |
| `HANNA_SCHEDULES_DEFAULT_TIMEZONE` | `UTC` | Timezone padrão dos novos agendamentos (IANA) |
| `HANNA_SCHEDULES_CATCHUP_MAX_OCCURRENCES` | `1` | Máximo de ocorrências perdidas executadas na retomada (0 desliga) |
| `HANNA_SCHEDULES_COMMANDS_ENABLED` | `False` | Libera criação de agendamentos `comando_local` (só após F-01/F-02 e seed — seção 8) |
| `HANNA_EXTERNAL_TIMEOUT_SECONDS` | `10` | Timeout de leitura do fetch externo |
| `HANNA_EXTERNAL_CONNECT_TIMEOUT_SECONDS` | `5` | Timeout de conexão |
| `HANNA_EXTERNAL_MAX_RETRIES` | `2` | Retries limitados (429/5xx) |
| `HANNA_EXTERNAL_MAX_RESPONSE_BYTES` | `1048576` | Teto de resposta (1 MiB) |
| `HANNA_EXTERNAL_MIN_REQUEST_INTERVAL_SECONDS` | `2.0` | Rate limit por host |
| `HANNA_COINGECKO_BASE_URL` | `https://api.coingecko.com/api/v3` | Base URL do provedor CoinGecko |

`HANNA_EXTERNAL_ENABLED` (existente, default `False`) permanece a trava
global; o plano não o altera. Variáveis sensíveis futuras (chaves de API)
seguirão o padrão de `single_user_password` (sem default, via ambiente).

---

## 5. Frontend

### 5.1 Novos arquivos

- `app/front/src/app/(shell)/schedules/page.tsx` — página do painel
  (renderiza `SchedulesView`; sem regra de negócio, padrão das páginas
  existentes do grupo `(shell)`).
- `app/front/src/features/schedules/schedules.api.ts` — contratos Zod
  espelhando `features/schedules/dto/models.py` do backend
  (`scheduleResponseSchema`, `scheduleRunResponseSchema`, enums de status/
  task_kind/provider) e funções de cliente sobre `@/lib/http/client`
  (`listSchedules`, `createSchedule`, `updateSchedule`, `pauseSchedule`,
  `cancelSchedule`, `listScheduleRuns`, `cancelScheduleRun`).
- `app/front/src/features/schedules/schedules-view.tsx` — view client
  (`"use client"`, padrão de `tasks-view.tsx`): listagem com badge de estado,
  formulário de criação/edição com campo cron (validação client-side
  complementar — Zod/regex básica — e validação server-side como fonte
  normativa), seleção opcional de fonte externa (lista fechada: CoinGecko),
  ações pausar/cancelar com confirmação, painel de histórico de execuções
  (estado, resultado resumido, datas), atualização periódica simples
  (polling leve na listagem — decisão da Analysis 6.E).
- `app/front/tests/e2e/schedules/schedule-manage.spec.ts` — e2e Playwright
  (jornada criar → ver histórico → pausar → cancelar, com `storageState`
  autenticado).

### 5.2 Alterados

- `app/front/src/components/shell/app-shell.tsx` — item de navegação
  "Agendamentos".
- `app/front/src/features/dashboard/*` — exibição de notificações de
  `schedule_run` reaproveita o componente existente de notificações (sem
  mudança estrutural prevista; ajuste apenas se o badge de kind exigir).

### 5.3 Canais de apresentação (REQ-021)

Resultados e notificações das execuções aparecem **apenas in-app**:
notificações in-app (tabela `notifications`, painel/dashboard) e histórico no
próprio painel. Nenhum adaptador de canal externo é criado (o serviço
`notifications` existente é exclusivamente in-app por desenho). O chat
permanece superfície de consulta (SSE existente), sem canal novo.

---

## 6. Arquivos e Classes Afetados

### 6.1 Novos — backend (`app/back`)

- `src/hanna/migrations/versions/sql/V011__schedules.sql` +
  `src/hanna/migrations/versions/v011_V011.py` — modelo da seção 3.
- `src/hanna/features/schedules/` — `router.py`, `service.py`,
  `repository.py`, `runner.py`, `dependencies.py`, `dto/models.py`.
- `src/hanna/integrations/providers/__init__.py` (registro fechado),
  `src/hanna/integrations/providers/coingecko.py` — mapeamento de endpoints
  de consulta de mercado.
- `tests/unit/test_schedule_service.py` (estados, validação de cron, cálculo
  de próxima ocorrência, catch-up com relógio controlado).
- `tests/unit/test_external_gateway_fetch.py` (opt-in, limites, divulgação).
- `tests/integration/test_schedules_api.py` (CRUD + pausa/cancelamento +
  401/403/404/409/422).
- `tests/integration/test_schedule_runs_flow.py` (sweep → job → handler →
  estados/atividade/notificação; idempotência; cancelamento de pendente).
- `tests/integration/test_schedule_command_flow.py` (default-deny de
  `comando_local` via agendamento — AC-030).

### 6.2 Alterados — backend

- `src/hanna/config/settings.py` — variáveis da seção 4.5.
- `src/hanna/integrations/external.py` — método `fetch_json` + limites
  (comportamento existente de `transmit`/bloqueio preservado).
- `src/hanna/worker/scheduler.py` — job `schedules_sweep`.
- `src/hanna/worker/__main__.py` — composição e registro do handler
  `schedule_run`.
- `src/hanna/main.py` — montagem do router `schedules`.
- `pyproject.toml` — dependência `croniter`.
- `tests/integration/test_migrations.py` — cobertura da V011.
- `tests/integration/test_worker_composition.py` — novo handler.

### 6.3 Novos/alterados — frontend (`app/front`)

Conforme a seção 5 (novos: página, api, view, e2e; alterados: nav do shell).

---

## 7. Testes Previstos

### 7.1 Estratégia

Mesma base do projeto: pytest + pytest-asyncio + testcontainers
(`pgvector/pgvector`), fakes em memória e relógio controlado
(`tests/fixtures/fakes.py`), integração contra Postgres real; frontend com
Vitest/Testing Library onde aplicável e Playwright para jornadas críticas;
marcadores `SDD: AC-###, REQ-###` em código e testes (marcadores de
rastreabilidade do lifecycle). Consultas externas em teste usam transporte
httpx mockado (nunca serviço externo real — padrão do standard).

### 7.2 Cobertura dos critérios de aceite (AC-027..AC-034)

| Critério | Teste | Tipo |
|----------|-------|------|
| AC-027 | `test_schedule_create_and_list` (API: cria com cron válido, 201, `next_run_at` correto, 422 para cron inválido) + `schedule-manage.spec.ts` (cria pelo painel e vê disponível) | integracao + e2e |
| AC-028 | `test_schedule_external_fetch_with_disclosure` (opt-in global+agendamento: fetch via transporte mockado, `ExternalDataUsed` em `audit_logs`, inferência local para processar, resultado na execução) | integracao |
| AC-029 | `test_schedule_without_external_no_egress` (sem `external_provider`: nenhuma chamada de rede; com opt-in global desligado: bloqueio auditado antes de enviar) | integracao |
| AC-030 | `test_schedule_command_local_default_deny` (agendamento `comando_local`: sem seed/permissão, execução registrada como bloqueada com trilha; aprovação solicitada quando aplicável) | integracao |
| AC-031 | `test_schedule_pause_cancel_stop_execution` (pausado/cancelado deixa de ser enfileirado pelo sweep; execução pendente pode ser cancelada) | unitario (transições) + integracao |
| AC-032 | `test_schedule_run_history` (execução gera `schedule_runs` com estado/resultado/datas + atividade; histórico consultável via API) | integracao |
| AC-033 | `test_schedule_notifications_inapp_only` (notificação persistida em `notifications`, exibida no dashboard; ausência de adaptador externo) | unitario + integracao |
| AC-034 | `test_schedule_no_autonomous_creation` (401 sem sessão; nenhum módulo fora do router chama criação; proatividade não cria) | unitario + integracao |

Testes complementares (mecânica, sem AC próprio): varredura idempotente
(dupla passagem não duplica ocorrência), catch-up (executa a mais recente,
audita saltos), timezone (cron em fuso não-UTC materializa UTC correto),
validação de cron (intervalo mínimo), worker composition (handler
registrado), migrations (V011 aplicada).

**Confirmação: 8/8 AC cobertos**, cada um com ao menos um teste; nenhum teste
valida funcionalidade fora do escopo da Specification.

---

## 8. Riscos, Modos de Falha e Limites

| Risco / modo de falha | Mitigacao/Controle | Responsável |
|-----------------------|--------------------|-------------|
| Execuções com comandos locais (caso GPU e demais) bloqueadas até F-01/F-02; habilitar antes reproduz aprovação não vinculada ao comando (F-01) ou caminho pós-aprovação inalcançável (F-02) | `task_kind=comando_local` dormente por default (`HANNA_SCHEDULES_COMMANDS_ENABLED=False` + default-deny de `comando_local`); AC-030 testado no estado bloqueado; resolução de F-01/F-02 como **condição prévia** de qualquer habilitação | Responsável técnico (resolução F-01/F-02); Product Owner (QO-003) |
| Sandbox atual (busybox, sem rede) pode não comportar check de GPU (`nvidia-smi`) | Não se projeta o caso de uso sobre capacidade inexistente: QO-003 em aberto; revisão do desenho de sandbox seria decisão própria do run anterior | Product Owner + responsável técnico |
| Comportamento em falha indefinido (QO-006): retry padrão (3 tentativas) pode interagir com política de desativação/repetição | Premissa P3: retry estruturado existente, `DEAD` auditado, execução `FALHOU` + notificação in-app, **sem desativação automática**; decisão final com o PO | Product Owner (QO-006) |
| Exposição residual a serviços externos (superfície RNF-004 ampliada pelo fetch real) | Registro fechado de provedores (sem URL arbitrária); somente GET; opt-in duplo; divulgação obrigatória; limites de timeout/tamanho/rate limit; bloqueio default auditado; parâmetros definidos pelo provedor | Responsável técnico; Product Owner para política detalhada |
| Ocorrências perdidas com worker fora do ar (catch-up) | Política explícita (seção 1.3/2.6): no máx. 1 ocorrência retroativa (configurável), demais auditadas; `next_run_at` sempre avançado na transação do enqueue | Responsável técnico |
| Duplo disparo após restart/atraso da varredura | `idempotency_key` única por ocorrência em `jobs` + `UNIQUE (schedule_id, scheduled_at)` + `next_run_at` na mesma transação (seção 2.4); teste de idempotência | Responsável técnico |
| Transições de horário de verão em crons | Cálculo via croniter no fuso do agendamento, materialização em UTC; teste unitário dedicado | Responsável técnico |
| Sobrecarga do worker único (execuções concorrentes com jobs de chat/agentes; batch 5) | Irrelevante em escala single-user; execução agendada passa pelo mesmo poller com retry; monitorável via `jobs`/`audit_logs` | Responsável técnico |
| Cron malicioso/excessivo (granularidade extrema) | Guarda de intervalo mínimo de 60 s na criação/edição (decisão deste plano) | Responsável técnico |
| Notificações in-app não alcançam usuário ausente | Aceite funcional registrado na Specification (seção 17); notificações persistentes visíveis ao retorno | Product Owner (aceite registrado) |
| Divergência RN-014 x schema legado (tabelas centrais sem `user_id`) | Novas entidades com `user_id` desde o início; FKs novas não dependem de tabelas sem usuário; registro mantido como risco baixo | Responsável técnico |

**Limites conhecidos:** precisão de disparo = granularidade da varredura
(default 30 s) + despacho de jobs (~1 s); execuções `EM_ANDAMENTO` não são
interrompidas no meio (cancelamento "quando aplicável" = execuções pendentes
e, em `comando_local`, a expiração/negação da aprovação); um único
provedor externo no escopo (CoinGecko); sem automações além do agendamento
(escopo da feature); sem canais externos de notificação.

---

## 9. Ordem de Implementação

Cada passo declara seu critério de conclusão. Os passos 1–5 preparam a base
segura; nada entra em execução real sem os gates do run aprovados.

1. **Migration V011 e repositórios** — SQL `V011__schedules.sql` + wrapper
   Alembic + `ScheduleRepository`/`ScheduleRunRepository` — verifica com
   `test_migrations.py` (V011 aplicada) e teste de repositório (CRUD/
   unicidade `(schedule_id, scheduled_at)`) (base de AC-027/AC-032).
2. **`ScheduleService` — criação, edição, pausa, cancelamento** — validação
   de cron (croniter + guarda de 60 s), cálculo de `next_run_at` por timezone,
   transições de estado com 409 — verifica com `test_schedule_service.py`
   (estados, timezone, DST, catch-up com relógio controlado) (AC-027, AC-031
   unitário).
3. **API e garantia RN-012** — `router.py` + montagem em `main.py`; criação
   só por endpoint autenticado — verifica com `test_schedules_api.py` (201/
   422/404/409; 401 sem sessão) e `test_schedule_no_autonomous_creation`
   (AC-027, RN-012).
4. **Varredura e job `schedule_run`** — `schedules_sweep` no scheduler,
   handler registrado em `compose_worker`, idempotência por ocorrência,
   catch-up auditado — verifica com `test_schedule_runs_flow.py` (sweep →
   enqueue → execução; dupla passagem não duplica) e
   `test_worker_composition.py` (REQ-017, AC-027).
5. **`ExternalDataGateway.fetch_json` + provedor CoinGecko** — opt-in duplo,
   limites (timeout/tamanho/rate limit/retry), divulgação antes/depois —
   verifica com `test_external_gateway_fetch.py` e
   `test_schedule_external_fetch_with_disclosure`/
   `test_schedule_without_external_no_egress` (AC-028, AC-029, RN-011).
6. **Fluxo de execução completo** — runner `schedule_run` (inferência local,
   estados, `activities`, `notifications`, auditoria, `last_run_at`) —
   verifica com `test_schedule_runs_flow.py`, `test_schedule_run_history`,
   `test_schedule_notifications_inapp_only` (AC-032, AC-033).
7. **Caminho `comando_local` (dormente)** — delegação ao `CommandService`
   sob `HANNA_SCHEDULES_COMMANDS_ENABLED=False` — verifica com
   `test_schedule_command_flow.py` no estado default-deny (AC-030);
   habilitação real permanece **bloqueada** por F-01/F-02 (seção 8).
8. **Frontend** — página `(shell)/schedules`, `features/schedules` (api +
   view), navegação — verifica com `schedule-manage.spec.ts` (criar/
   editar/pausar/cancelar/histórico) (AC-027, AC-031 e2e).
9. **Fechamento** — suíte pytest (cobertura ≥ 80% no código crítico), e2e
   Playwright, ruff/mypy/ESLint limpos, marcadores `SDD:` conferidos por
   `check_traceability.py --allow-missing`, documentação de configuração
   (`.env.example`/README) — verifica com DoD
   (`sdd/standards/quality/definition-of-done.md`).

---

## 10. Questões Pendentes e Premissas

Questões funcionais em aberto (seção 18 da Specification) — **não respondidas
neste plano**; onde o plano depende delas, a premissa está explícita:

| Questão | Responsável | Efeito no plano / premissa |
|---------|-------------|----------------------------|
| QO-002 — formato das análises/alertas de Bitcoin (regras configuráveis + resumo, só resumo periódico, só alertas de threshold) | Product Owner | Premissa P6: o plano entrega resultado genérico (instruções do usuário + dados externos → resumo via inferência local, exibido em `schedule_runs`/notificação). Formato específico entra como incremento após decisão; não bloqueia a base. |
| QO-003 — conteúdo do check de GPU (presença do processo, VRAM, `nvidia-smi`, `docker stats`) e viabilidade no sandbox sem rede | Product Owner + responsável técnico | Premissa P7: `task_kind=comando_local` existe no modelo mas fica dormente; nenhum conteúdo de check é implementado. Bloqueado também por F-01/F-02 e por QO-003. |
| QO-005 — execução gera registro de tarefa (`tasks`) ou apenas atividade/execução | Product Owner | Premissa P4: apenas `schedule_runs` + atividade (recomendação já registrada na Specification); criação de tarefa entra como incremento se o PO decidir assim. |
| QO-006 — comportamento em falha (repetir/desativar/notificar) | Product Owner | Premissa P3: retry estruturado existente + `DEAD` auditado + execução `FALHOU` + notificação in-app; sem desativação automática. Se o PO decidir por desativação/repetição, é incremento isolado no serviço. |
| QO-007 — operações de gerenciamento além de pausar/cancelar (editar, excluir, duplicar, retomar) | Product Owner | **Decidido parcialmente pelo PO em 2026-12-07 (gate `planValidation`): edição incluída nesta entrega** (resolução do achado V-01); retomar, excluir e duplicar **não** são implementados até decisão; retomar seria incremento trivial (endpoint + transição) quando decidido. |

Decisões técnicas deste plano submetidas à aprovação dos gates (sem
responsável externo): política de catch-up (seção 2.6), timezone por
agendamento com materialização UTC, guarda de intervalo mínimo de cron,
estados nomeados (seções 2.6/3.2), registro fechado de provedores externos,
polling simples no painel, dependência `croniter` (MIT; procedência a
confirmar no gate de implementação).

Fato condicionante externo: **F-01/F-02** (revisão independente do run
`hanna-escopo-produto`, condição 1) bloqueiam a habilitação de agendamentos
com `comando_local` na prática — AC-030 é entregue testado no estado
default-deny.

---

## 11. Referências e Histórico

### 11.1 Artefatos vinculados

- Specification: `docs/domains/hanna/agendamentos-tarefas/specification.md`
  (aprovada; gate registrado no run, aprovador Tiago Ventura, 2026-12-07).
- Analysis: `docs/domains/hanna/agendamentos-tarefas/analysis.md` (aprovada;
  mapa de impactos seção 2, alternativas 6.A–6.E, questões técnicas seção 7).
- Fonte bruta: `docs/domains/hanna/agendamentos-tarefas/sources/
  requisito-bruto.md`.
- MVP (stack e padrões): `docs/domains/hanna/mvp/specification.md`,
  `docs/domains/hanna/mvp/implementation-plan.md`,
  `docs/domains/hanna/mvp/independent-review.md` (F-01/F-02).
- Run SDD: `docs/plan/sdd-runs/hanna-agendamentos-tarefas.json`.
- Standards aplicados: `backend/python-api-guidelines.md`,
  `backend/python-coding-standards.md`, `database/python-sql-asyncpg.md`,
  `frontend/nextjs-typescript.md`, `testing/python-pytest.md`,
  `testing/playwright-e2e.md`, `architecture/messaging-patterns.md`,
  `quality/definition-of-done.md`, `quality/code-review.md`.

### 11.2 Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação do Implementation Plan: decisões das alternativas 6.A–6.E, questões técnicas da seção 7 da Analysis resolvidas, modelo de dados (V011), backend (feature `schedules`, handler `schedule_run`, `ExternalDataGateway` estendido), frontend (painel `/schedules`), configuração, testes (8/8 AC), riscos (incl. F-01/F-02 e QO pendentes), ordem de implementação e premissas | SDD Implementation Agent (Etapa 2) |
| 2026-12-07 | Aprovação do gate `implementationPlan` pelo Product Owner (Tiago Ventura), com aprovação explícita na conversa; premissas P3–P7 (QO-002, QO-003, QO-005, QO-006, QO-007) permanecem pendentes de decisão do PO | Tiago Ventura |
| 2026-12-07 | Decisões do Product Owner no gate `planValidation` (achados V-01/V-02/V-05): edição de agendamento confirmada como parte desta entrega (P5 resolvida parcialmente); interpretação de "qualquer tarefa" (V-02) confirmada; limitação de AC-030 em default-deny (V-05) aceita. Recomendações V-03 (exigir `https://` nos provedores) e V-04 (registrar timezone por agendamento) adotadas na implementação | Tiago Ventura |

*Este plano não duplica, não altera e não cria requisitos da Specification;
não responde QO-002, QO-003, QO-005, QO-006 nem QO-007; não implementa código
nem altera testes. A submissão ao gate `implementationPlan`
(awaiting_approval) e a subsequente validação são responsabilidade do
orquestrador/humano.*
