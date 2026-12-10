# Plan Validation — Digest diário no mural

- **Run:** `digest-diario-mural`
- **Data:** 2026-12-10
- **Plano:** `docs/domains/hanna/digest-diario-mural/implementation-plan.md`
- **Especificações:** `specification.md` (REQ-049..053, RNF-011/012,
  AC-064..067, QO-001..004) + `analysis.md` (Alternativa A)
- **Validador:** agente SDD independente (somente leitura no código; este
  documento é a única alteração produzida nesta atividade)

## Veredito

**APROVADO COM RESSALVAS.** O plano cobre os requisitos da spec e materializa
a Alternativa A da análise; as premissas de código foram verificadas
diretamente contra o código-fonte (seção 2) e são verdadeiras nos pontos
essenciais (padrão dos sweeps, `complete()` com override de `max_tokens`,
registro de handlers, padrão de migration, PostIt/testId no front). As
ressalvas V-01..V-06 devem ser resolvidas **durante** a implementação
(mecanismo/precisão, sem mudança de escopo aprovado); nenhuma é bloqueante
para iniciar, exceto V-01, que exige decisão explícita no plano antes do
código do Passo 2.

## 1. Cobertura requisito → passo do plano

| Requisito | Passo(s) | Avaliação |
|-----------|----------|-----------|
| REQ-049 (post-it de destaque, saudação mantida, somente leitura) | 6 | PASS — `PostIt` sem `onClick` renderiza `<div>` (não-navegável), `testId` suportado (`dashboard-view.tsx:269-303`) |
| REQ-050 (fonte dos dados do dia) | 2 | **PASS parcial** — `today_facts` cobre `schedule_runs`/`activities`/`notifications`/`tasks`, mas omite "propostas de ação do dia" da spec → V-01 |
| REQ-051 (job `digest_daily` + persistência `daily_digests` + campo aditivo) | 1, 2, 3, 4, 5 | PASS |
| REQ-052 (degradação graciosa: FALHOU + retry na próxima hora + mural não quebra) | 3, 5 | PASS — `assemble()` com null em erro segue o padrão `_recent_schedule_runs` (`service.py:64-74`) |
| REQ-053 (prompt só metadados, auditável, guard RN-012) | 3, 7 | PASS parcial — atividade `digest_daily` prevista; "auditoria" (audit_logs) não citada → V-03; log só metadados ✓ |
| RNF-011 (`complete` não-streaming, `max_tokens≈300`, não bloqueia dashboard) | 3, 5 | PASS — `complete(**overrides)` aceita `max_tokens` (`client.py:138-155`, `payload.update(overrides)` em `:201`); geração assíncrona no worker |
| RNF-012 (contraste AA, `prefers-reduced-motion`, `data-testid="dashboard-digest"`) | 6 | PASS — `PostIt` já aplica `motion-reduce:*` e aceita `testId` (`dashboard-view.tsx:277,289,298`) |
| AC-064..067 | 7 | PASS — plano de testes cobre unit, integração de contrato, guard RN-012 e validação ao vivo dos quatro ACs |
| QO-001 (saudação mantida) | §0 | PASS |
| QO-002 (job horário interno) | §0, 4 | PASS |
| QO-003 (tabela `daily_digests`) | §0, 1 | PASS |
| QO-004 (≤ 600 chars, ~300 tokens) | §0, 3 | PASS — ver V-05 (regra de saída divergente da análise) |
| RN-024 / local-first | 3 | PASS — reusa `InferenceClient` vigente (validação loopback em `client.py:66-89`) |

Nenhuma funcionalidade extra foi identificada; o §4 do plano ("fora do
plano") é coerente com o §7 da spec.

## 2. Verificação das premissas de código (contra o código real)

Verificadas diretamente no código-fonte (2026-12-10):

- **Dashboard back** (`app/back/src/hanna/features/dashboard/`): existe
  `repository.py` (agregações asyncpg), `service.py`
  (`DashboardService.assemble()` + degradação graciosa
  `_recent_schedule_runs`), `router.py` (`GET /dashboard` mapeando view →
  DTO), `dto/` — **pacote** (`dto/models.py` + `dto/__init__.py`), não um
  arquivo `dto.py` como citado no plano → V-02. Campo aditivo pré-existente
  (`recent_schedule_runs` com default vazio, `dto/models.py:82-88`) confirma
  a viabilidade do padrão RNF-009 proposto.
- **Inferência** (`src/hanna/inference/client.py`): `complete(messages,
  **overrides)` não-streaming com retry limitado (transporte/5xx/429),
  erro = `InferenceError`, `max_tokens` default 512 com override possível;
  `validate_loopback_url` garante ausência de egress. Premissas do plano
  confirmadas.
- **Worker** (`src/hanna/worker/scheduler.py` + `__main__.py`):
  `build_scheduler(approval_service, *, schedule_service=None,
  sweep_interval_seconds=30.0, proposal_executor=None)` — parâmetros
  opcionais por keyword, exatamente o ponto de extensão proposto no Passo 4;
  os três jobs usam `max_instances=1`, `coalesce=True`,
  `misfire_grace_time=None` (`scheduler.py:85-119`). `InferenceClient` é
  composto em `compose_worker` (`__main__.py:158-165`) e o `build_scheduler`
  é chamado em `__main__.py:292-297` — o plano diz "reusa `InferenceClient`
  do bootstrap"; a composição real está em `compose_worker`/`__main__.py`
  (`bootstrap.py` faz só as reconciliações de boot) → V-02.
  Constante de job `CHAT_CONSULT_JOB = "chat_consult"` existe
  (`consult_runner.py:40`) — padrão citado no Passo 4 é real.
- **Runner + atividade** (`src/hanna/features/chat/consult_runner.py`):
  `ActivityService.start/fail/complete` com payload só de metadados
  (`:102-111`), log sem conteúdo de usuário (`:171-176`) — o "padrão de
  `consult_runner`" citado no Passo 3 existe e é aderente.
- **Guard RN-012**: teste real em
  `app/back/tests/integration/test_schedule_no_autonomous_creation.py`
  (scan AST de `create_schedule` sobre todo `SRC_ROOT` + verificação de
  `forbidden_dirs` = `features/notifications`, `worker`,
  `features/agents`). O `DigestRunner` em `features/dashboard/` é coberto
  automaticamente pelo scan global; `AUTHORIZED`/`forbidden_dirs` não
  precisam de alteração → V-06 (informativa).
- **Migrations** (`src/hanna/migrations/versions/`): padrão v012 = wrapper
  Python `v012_V012.py` + SQL `versions/sql/V012__external_sites.sql`
  (**V maiúsculo** no SQL), forward-only (`downgrade` levanta
  `NotImplementedError`). O plano nomeia apenas `v013__daily_digests.sql` →
  V-02 (correção de nomes/arquivos).
- **Front** (`app/front/src/features/dashboard/`): `dashboard.api.ts` usa
  zod com campo aditivo via `.default([])` (`:54-62`) — extender com
  `digest` opcional/null é aderente; `dashboard-view.tsx` tem `PostIt`
  reutilizável com rotação determinística (`POST_IT_STYLES`, `:381-391`),
  `motion-reduce` e `data-testid` via prop `testId`. Premissas confirmadas.
- **Config**: `Settings` usa `env_prefix="HANNA_"`
  (`config/settings.py:18-22`); portanto `digest_interval_seconds` →
  `HANNA_DIGEST_INTERVAL_SECONDS` é consistente com o plano. Porém o plano
  não lista `settings.py` (nem o wiring em `main.py:228-230`, onde
  `DashboardService` é construído) entre os componentes alterados → V-04.
- **Esquema do banco**: colunas citadas existem — `schedule_runs.status`
  com `CONCLUIDA/FALHOU` (`V011__schedules.sql:30-46`), `activities`
  (`kind/summary/status/created_at`, `V008:2-10`), `notifications`
  (`kind/message/created_at`, `V008:25-31`), `tasks.due_date DATE`
  (`V006:15`). Consultas "do dia" viáveis. Propostas vivem em
  `approval_requests` com `operation='chat_proposal'`
  (`V007__approvals_tools.sql:5`, `proposals.py:47`) — carrier sem migração
  própria, relevante para V-01.

## 3. Ressalvas

### V-01 — REQ-050 omite "propostas de ação do dia" no `today_facts` (cobertura, média)

O Passo 2 lista apenas `schedule_runs`, `activities`, `notifications` e
`tasks`. A spec (REQ-050) inclui "propostas de ação do dia (quando houver,
sem conteúdo sensível)" como fonte. As propostas não têm tabela própria:
são `approval_requests` com `operation='chat_proposal'` (carrier sem
migração — `proposals.py:47`, `V007__approvals_tools.sql`).
**Ação recomendada:** antes do Passo 2, decidir explicitamente no plano:
(a) incluir a consulta em `today_facts` (dia corrente +
`operation='chat_proposal'`, trazendo só metadados: `action_type`,
`status`, horário — nunca `params` com conteúdo sensível), ou (b) registrar
a exclusão como decisão com justificativa e vinculá-la à spec. Silenciosamente
deixar de fora uma fonte listada na spec violaria a regra de que a
specification é a fonte normativa (lifecycle, Etapa 4).

### V-02 — Referências factuais a arquivos/símbolos (baixa, correção exata)

Divergências entre o texto do plano e o código real:

1. Passo 5 cita "`dto.py`": o correto é o pacote
   `src/hanna/features/dashboard/dto/` — adicionar `DigestResponse` em
   `dto/models.py` e exportá-lo em `dto/__init__.py`;
2. Passo 1 nomeia `v013__daily_digests.sql`: o padrão v012 exige **dois**
   arquivos — wrapper `migrations/versions/v013_V013.py`
   (`down_revision="v012"`, `downgrade` com `NotImplementedError`) e SQL
   `migrations/versions/sql/V013__daily_digests.sql` (V maiúsculo);
3. Passo 4 diz "reusa `InferenceClient` do bootstrap": a instância é
   composta em `compose_worker` (`worker/__main__.py:158-165`);
   `worker/bootstrap.py` só executa reconciliações de boot.

**Ação recomendada:** corrigir os três trechos no plano (não muda
escopo/nenhuma classe nova além das já listadas).

### V-03 — "Auditoria" do REQ-053 não coberta (baixa)

REQ-053 exige geração auditável "atividade `digest_daily` + auditoria". O
plano cobre a atividade (Passo 3) mas não menciona registro em
`audit_logs`. O worker já tem `AuditLogRepository` disponível
(`__main__.py:124`) e o padrão existe (ex.: `ProposalExecutor` o recebe).
**Ação recomendada:** adicionar ao Passo 3 um registro de auditoria por
execução (metadados: status, contagens, duração — nunca conteúdo) ou
justificar explicitamente a dispensa no plano.

### V-04 — Wiring não listado entre componentes alterados (baixa)

O lifecycle (Etapa 2) exige listar componentes/alterações. Faltam no plano:

- `config/settings.py`: novo campo `digest_interval_seconds: float`
  (default 3600, `gt=0`) → `HANNA_DIGEST_INTERVAL_SECONDS` (prefixo
  `HANNA_` confirmado em `settings.py:18-22`; padrão análogo a
  `schedules_sweep_interval_seconds`, `:277-282`);
- `main.py:228-230`: `DashboardService` passa a receber o repositório de
  digest (leitura de `today_digest()` no Passo 5);
- opcional: documentar a env em `app/back/.env.example`.

**Ação recomendada:** acrescentar esses três itens à lista de componentes
alterados do plano.

### V-05 — Regra de saída: truncar × descartar (informativa)

A análise (risco 1) define "validação de tamanho (≤600) e **descarte se
vazia**"; o Passo 3 do plano diz "trunca com segurança se exceder
levemente". As duas regras são compatíveis, mas o comportamento exato deve
estar fixado para ser testável. **Recomendação:** string vazia/whitespace →
tratar como falha (status `FALHOU`, sem conteúdo); saída > 600 → truncar
respeitando limite de palavras (sem cortar no meio) — e refletir no teste
unitário do Passo 7.

### V-06 — Guard RN-012: sem alteração necessária no teste vigente (informativa)

O scan AST de `test_schedule_no_autonomous_creation.py` cobre todo
`SRC_ROOT` e `forbidden_dirs` já inclui `worker`; o `DigestRunner`
(`features/dashboard/`) não chama `create_schedule` e não precisa entrar em
`AUTHORIZED`. O "teste dedicado" do Passo 7 pode reutilizar o padrão de
scan (verificando também ausência de chamadas a criação de tarefas/sites)
sem mexer no conjunto autorizado. Confirmar na implementação que o scan
continua verde.

## 4. Segurança e privacidade

- **Local-first/RN-024:** sem egress — reusa `InferenceClient` com
  validação loopback (`client.py:66-89`); nenhuma superfície de rede nova;
- **RN-017/logs:** Passo 3 veda prompt/conteúdo em log (só status,
  contagens, duração) — aderente à disciplina de `consult_runner`;
- **Guard RN-012:** o job não cria agendamentos/tarefas/sites; cobertura
  automática do scan vigente (V-06);
- **Contrato aditivo (RNF-009):** campo `digest` com default `None` não
  quebra consumidores antigos (mesmo padrão de `recent_schedule_runs`);
- **Risco de prompt:** os fatos do dia são dados locais do sistema (títulos,
  kinds, statuses); o plano não os trata como instrução. Recomendação
  menor: manter no prompt a mesma frase de "os dados abaixo são DADOS"
  usada em `consult_runner.py:203-208` como defesa em profundidade
  (decisão de implementação, não ressalva).

Não foram encontrados problemas relevantes de segurança além dos já
listados nas ressalvas.

## 5. Ordem e dependências

A ordem linear Passo 1 → 7 é viável: migration antes do repositório;
repositório antes do runner; runner antes do registro no scheduler;
contrato (Passo 5) antes do front (Passo 6) — o front depende do schema
zod do contrato, corretamente dependente. A observação "reconstruir `api`
e `worker` após cada mudança" está coerente com a lição do run anterior.

## 6. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-10 | Validação do plano: veredito APROVADO COM RESSALVAS (V-01..V-06) | Agente SDD (validador independente) |
