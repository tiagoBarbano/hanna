# Independent Review — `hanna-agendamentos-tarefas`

> **Domínio:** `hanna` • **Feature:** `agendamentos-tarefas`
>
> **Etapa:** Etapa 7 — Revisão independente (`sdd/core/lifecycle.md`;
> papel `sdd/agents/sdd-review.agent.md`)
>
> **Escopo da revisão:** implementação da feature (backend `app/back`,
> frontend `app/front`), testes e evidências das Etapas 4–6 do run
> `hanna-agendamentos-tarefas`, contra a Specification aprovada e o plano
> validado.
>
> **Run SDD:** `docs/plan/sdd-runs/hanna-agendamentos-tarefas.json`
>
> **Data:** 2026-12-07

---

## 0. Limitações do Contexto

- Revisão **somente-leitura**: nenhum código de produção ou teste foi
  alterado; suítes foram apenas executadas. Achados abaixo viram
  recomendações para decisão humana no gate — esta revisão não aprova PR
  nem registra gate.
- Caminho deste artefato: a tarefa exige
  `docs/domains/hanna/agendamentos-tarefas/independent-review.md`
  (precedente do run anterior `hanna-escopo-produto`), enquanto
  `sdd/core/governance.md` e `sdd/agents/sdd-review.agent.md` citam
  `docs/domains/<dominio>/<feature>/reviews/<run-id>-independent-review.md`.
  A limitação é registrada aqui para decisão do orquestrador.
- Questões de produto em aberto na Specification (QO-002, QO-003, QO-005,
  QO-006, QO-007) **não** foram reavaliadas — são decisão do Product
  Owner; a revisão considera apenas que a implementação não as antecipou
  indevidamente (verificado: nenhum formato de alerta/check de GPU foi
  inventado; `comando_local` permanece dormente).
- Decisões do PO registradas em `plan-validation.md` (V-01..V-06) não
  foram reavaliadas; V-05 (AC-030 entregue testado apenas em default-deny)
  foi aceito pelo PO e é tratado como condição herdada.
- Ambiente de verificação: pilha docker compose local ativa (API :8001,
  front :3000, postgres :5433, worker, llama-server) para os e2e; testes
  de backend usam testcontainers (Postgres efêmero por sessão).

## 1. Diagnóstico Geral

A implementação cobre os requisitos REQ-016..REQ-021 com as regras RN-011
a RN-014 e os critérios de aceite AC-027..AC-034, na arquitetura
aprovada: feature `features/schedules` (router → service → repository),
job `schedule_run` e varredura no worker, gateway externo único
(`ExternalDataGateway.fetch_json`) com opt-in duplo, registro fechado de
provedores e divulgação auditada; painel `/schedules` no frontend com
contratos zod.

**Verificações independentes executadas nesta revisão (2026-12-07):**

| Verificação | Resultado |
|------------|-----------|
| `pytest` completo (`app/back`) | **234/234 passou** (31,55 s) |
| `ruff check src tests` / `ruff format --check` | limpo / 175 arquivos formatados |
| `mypy` (`app/back`) | limpo (140 arquivos) |
| `eslint .` / `tsc --noEmit` (`app/front`) | limpo / limpo |
| Reprodução do isolamento (suíte de schedules + `test_worker_composition.py`) | **3 falhas** em `TestPollerDispatch` (achado R-01) |
| E2E `tests/e2e/schedules` (pilha ativa) | **5/5 passou** (2,7 s) |

O código foi lido integralmente nos pontos críticos: `service.py`
(validação de cron/timezone, criação/edição, transições, sweep/catch-up),
`runner.py` (ciclo da execução), `repository.py` + `V011__schedules.sql`
(máquina de estados, unicidade por ocorrência), `external.py`
(opt-in duplo, divulgação, limites de rede), `providers/` (registro
fechado), `worker/__main__.py` + `scheduler.py` (composição opt-in) e o
frontend (`schedules-view.tsx`, `schedules.api.ts`, e2e).

## 2. Problemas Críticos

Nenhum problema crítico (bloqueador) identificado. O achado de severidade
média abaixo compromete a **confiabilidade da suíte de testes**, não o
comportamento em produção.

### R-01 — Isolamento de testes: suítes de schedules deixam jobs residuais que quebram `TestPollerDispatch` (severidade: **média**)

**Fato reproduzido nesta revisão:** ao executar a suíte de schedules
seguida de `test_worker_composition.py`, 3 de 9 testes de composição
falham (`test_poller_dispatches_and_marks_done`,
`test_poller_failure_retries_then_dead`,
`test_poller_unknown_kind_goes_dead`): `3 failed, 29 passed`.

**Mecanismo (evidência):** os testes de integração de schedules deixam
jobs `schedule_run` PENDING no banco compartilhado da sessão (testes de
sweep enfileiram execuções sem drená-las). `Poller.poll_once` reclama um
lote (`batch_size=5` — `worker/poller.py:33`), então os jobs residuais
são despachados junto e a asserção `dispatched == 1`
(`tests/integration/test_worker_composition.py:145`) quebra. A suíte
completa passa hoje (234/234) apenas por efeito incidental: o volume de
jobs pendentes acumulados antes desses testes mantém o lote saturado de
forma estável na ordem atual de execução — ou seja, a verde atual depende
da ordem/volume e não de isolamento real. O próprio encaminhamento da
Etapa 6 já registrava esse risco (`traceability.md`).

**Impacto:** falsas falhas (ou falsos verdes) intermitentes conforme a
ordem de execução, de `pytest -p xdist` ou de execução seletiva; risco de
"masking" de regressões reais no poller.

**Recomendação (não bloqueia comportamento, mas deve ser tratada antes
ou junto do gate `codeReview`):** adotar o padrão já existente em
`tests/integration/test_chat_flow.py:155-158` (`_clean_jobs`:
`DELETE FROM jobs` em fixture) nas suítes de schedules, ou restringir o
claim dos testes de composição a jobs com `kind` próprio (ex.: filtro por
payload/kind no `poll_once` de teste). Decisão de implementação é humana.

> **Status (2026-12-07): CORRIGIDO** — decisão do PO: corrigir agora.
> Fixture `autouse` (`_clean_schedule_jobs`, `DELETE FROM jobs WHERE kind =
> 'schedule_run'` ao final de cada teste) em `test_schedule_runs_flow.py` e
> `test_schedule_command_flow.py`; reprodução original (suítes de schedules
> + `test_worker_composition.py`, nas duas ordens) passa sem falhas; suíte
> completa revalidada 234/234.

## 3. Melhorias Recomendadas

### R-02 — Exceção semanticamente imprópria no caminho `comando_local` (severidade: **baixa**)

`runner.py:125-133`: a indisponibilidade de `comando_local` (dormente até
F-01/F-02) é levantada como `ExternalFetchError` — uma exceção de rede do
gateway. O comportamento é correto (execução `FALHOU`, auditável, sem
desativação — P3), mas o tipo sugere falha de fetch em logs/análise.
Sugestão: exceção dedicada (ex.: `CommandUnavailableError`) quando o
fluxo for destravado. Informativo para o momento da habilitação.

> **Status (2026-12-07): CORRIGIDO** — decisão do PO: corrigir agora.
> Exceção dedicada `SchedulesCommandUnavailableError(RuntimeError)` criada
> em `runner.py` e usada no caminho `comando_local`; `ExternalFetchError`
> removido do runner (comportamento de `FALHOU` auditável inalterado).

### R-03 — Consultas não filtram por `user_id` (severidade: **informativa**)

`ScheduleRepository.list_page/get` e as transições não filtram por
usuário (`repository.py:39-55`); o `user_id` nasce nas entidades e é
obrigatório na criação (`V011__schedules.sql`; `service.py:209-248`),
mas a leitura/gerenciamento é global. Isso é **consistente** com RN-014
(postura single-user; modelo preparado para multiusuário — a RN exige a
entidade de usuário, não isolamento de acesso) e com a Specification
(seção de fora de escopo: "Multiusuário como fluxo de produto"). Registro
como dívida consciente: quando multiusuário virar fluxo de produto,
faltará filtro por usuário nas consultas e autorização por recurso.

> **Status (2026-12-07): ACEITO** como dívida consciente single-user
> (decisão do PO) — consistente com RN-014; registro mantido para o
> fluxo multiusuário futuro.

### R-04 — `external_config` validado apenas no fetch, não na criação (severidade: **informativa**)

A criação aceita `external_config` como JSONB arbitrário
(`dto/models.py`; `service.py:219`); a validação dos parâmetros acontece
no `build_url` do provedor durante o fetch
(`test_external_gateway_fetch.py:194-203` cobre o rejeite). Consequência:
configuração inválida só é detectada na execução (`FALHOU` auditável), não
na criação (422). Comportamento seguro (nada vira URL sem validação —
evidência: `coingecko.py:20-21` restringe `coin_ids`/`vs_currency`), mas a
experiência de erro é tardia. Sugestão futura: validação per-provedor já
na criação/edição.

> **Status (2026-12-07): CORRIGIDO** — decisão do PO: corrigir agora.
> `ScheduleService._validate_external_config` (`service.py`) pré-valida
> `external_config` via `build_url` do provedor registrado na criação e na
> edição (422 `invalid_external_config`); nenhum egress na validação.

## 4. Verificação contra os Standards

- **Python coding / SQL asyncpg:** SQL parametrizado concentrado no
  repository; transações explícitas; enums de domínio fechados com
  espelho em CHECKs da migration (`repository.py:379-395`;
  `V011__schedules.sql`); ruff/mypy limpos (verificados).
- **API guidelines:** router fino (validação de contrato + service),
  DTOs Pydantic v2 com limites (`dto/models.py:19-31`), códigos de erro
  consistentes (401/404/409/422).
- **Next.js/TypeScript:** frontend com schemas zod espelhando o backend
  (`schedules.api.ts:12-95`), erros tratados na view; lint/tsc limpos.
- **pytest/playwright:** testes com marcadores SDD por AC; e2e orientado
  a comportamento com cleanup adequado (CANCELADO é terminal e permanece
  no histórico — decisão registrada no próprio spec do teste).
- **Qualidade/DoD:** gates anteriores do run completos (verificados no
  run JSON); esta revisão não substitui a validação de rastreabilidade da
  Etapa 6.

## 5. Testes

**Cobertura dos critérios de aceite:** AC-027..AC-034 mapeados na
matriz de rastreabilidade (`traceability.md`) e reproduzidos nas suítes
verificadas nesta revisão. AC-030 entregue **apenas em default-deny**
(decisão V-05 aceita pelo PO) — verificado no código:
`runner.py:125-133` (falha clara), `service.py:325-331` (gate
`commands_disabled` na criação).

**Execuções desta revisão:** 234/234 backend; lint/type-check limpos
(front e back); e2e schedules 5/5 contra pilha ativa.

**Lacuna identificada:** isolamento entre suítes (R-01) — a verde da suíte
completa não constitui evidência robusta de estabilidade do poller sob
ordens alternativas.

## 6. Segurança e Operação

Verificações independentes dos pontos críticos de segurança:

- **Opt-in duplo (AC-029):** `fetch_json` falha **sem rede** e audita o
  bloqueio quando `HANNA_EXTERNAL_ENABLED=false` ou o provedor não está
  no registro (`external.py:177-192`; teste
  `test_external_gateway_fetch.py:78-110` com transporte que estoura se
  houver rede). Default `false` (`settings.py:231-237`). **Conforme.**
- **Divulgação (RNF-004/AC-020/AC-028):** registro `ExternalDataUsed`
  com fase `request` **antes** da requisição e `response` depois
  (`external.py:194-231`); evento no barramento in-process; teste de
  ordem das fases (`test_external_gateway_fetch.py:112-147`).
  **Conforme.**
- **SSRF/exfiltração:** registro fechado de provedores com `https://`
  exigido na construção (`providers/__init__.py:26-30`, V-03); parâmetros
  livres nunca viram URL (regex `coingecko.py:20-21`; teste de injeção
  `test_external_gateway_fetch.py:194-203`); base URL só alterável por
  configuração do operador, não por usuário. **Conforme.**
- **Rate limit e limites de rede:** intervalo mínimo por host com lock
  (`external.py:244-251`, default 2 s — `settings.py:258-261`), teto de
  resposta 1 MiB com streaming+abort (`external.py:266-272`), timeout
  connect/read, retry limitado a 429/5xx (`external.py:257-280`).
  **Conforme.**
- **RN-012 (criação não autônoma):** três camadas verificadas
  (`test_schedule_no_autonomous_creation.py`): 401 sem sessão; scan AST
  de que só o router chama `create_schedule`; varredura textual em
  notifications/worker/agents. Nenhuma referência de criação fora do
  router confirmada na leitura. **Conforme.**
- **`comando_local` dormente (F-01/F-02):** gate default-deny na criação
  (`service.py:325-331`, `HANNA_SCHEDULES_COMMANDS_ENABLED=false` —
  `settings.py:296`) e falha explícita na execução
  (`runner.py:125-133`). **Conforme** (condição herdada do MVP).
- **Idempotência/duplicidade:** `idempotency_key` por ocorrência
  (`service.py:446-448`) + `ON CONFLICT DO NOTHING` no enfileiramento
  (`jobs/repository.py:72`) + `UNIQUE (schedule_id, scheduled_at)`
  (`V011__schedules.sql`); runner pula statuses finais e revalida o
  agendamento antes de iniciar (`runner.py:64-77`, `service.py:460-478`).
  **Conforme.**
- **Catch-up controlado:** no máximo `schedules_catchup_max_occurrences`
  ocorrências perdidas (default 1; `settings.py:287-294`), saltos
  auditados como `schedule_occurrences_skipped` (`service.py:375-389`);
  varredura opt-in (`HANNA_SCHEDULES_ENABLED=false` por padrão).
  **Conforme.**
- **Notificações:** exclusivamento in-app (`runner.py:171-175`,
  RN-007 herdado). **Conforme.**

## 7. Conclusão

**Resultado da revisão independente: APROVADO COM RESSALVAS.**

A implementação entrega REQ-016..REQ-021 conforme a Specification
aprovada e o plano validado, com os controles de segurança verificados
independentemente nesta revisão (opt-in duplo, divulgação, registro
fechado de provedores, RN-012 default-deny, idempotência por ocorrência).
As resalvas concentram-se em higiene de testes (R-01) e melhorias não
bloqueantes (R-02..R-04).

**Condições (para decisão humana no gate `codeReview`):**

1. **R-01** — corrigir o isolamento das suítes de schedules (limpeza de
   jobs em fixture ou claim restrito no teste de composição) **ou**
   registrar aceite explícito do risco de intermitência; a verde da suíte
   completa não deve ser tratada como evidência estável de estabilidade do
   poller enquanto não resolvido.
2. Manter `comando_local` dormente (default-deny) até a resolução de
   F-01/F-02 da revisão do MVP (condição herdada; V-05 aceita pelo PO).
3. QO-002/QO-003/QO-005/QO-006/QO-007 permanecem decisões de produto em
   aberto — não bloqueiam este gate, mas a habilitação de alertas/GPU/comandos
   depende delas.

**Itens verificados sem achado:** opt-in duplo e divulgação externa
(§6); RN-012 em três camadas; máquina de estados de agendamento e execução
(409 em transições inválidas; cancelamento de execução apenas `PENDENTE`;
revalidação no início); varredura transacional com idempotência e catch-up
auditado; RN-014 (entidades com `user_id`, FK e índice); frontend com
validação zod e opt-in externo desligado por padrão (e2e dedicado,
`schedule-manage.spec.ts:103-110`); ruff/mypy/eslint/tsc limpos; 234/234
backend e 5/5 e2e reproduzidos nesta revisão.

### Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Revisão independente da implementação (Etapa 7): veredito APROVADO COM RESSALVAS; achados R-01..R-04 | SDD Review Agent (revisão independente) |
| 2026-12-07 | Resolução dos achados por decisão do Product Owner (Tiago Ventura, na conversa): **R-01 corrigido** — fixture `autouse` de limpeza de jobs `schedule_run` em `test_schedule_runs_flow.py` e `test_schedule_command_flow.py`; reprodução original (suítes + `test_worker_composition.py`, ambas as ordens) passa sem falhas; **R-02 corrigido** — exceção dedicada `SchedulesCommandUnavailableError` no runner (`runner.py`); **R-04 corrigido** — `_validate_external_config` pré-valida `external_config` via `build_url` do provedor na criação e edição (422 `invalid_external_config`); **R-03 aceito** como dívida consciente single-user (RN-014). Suíte backend revalidada: 234/234; ruff/mypy limpos | Product Owner (decisão) + agente SDD (correções) |
| 2026-12-07 | Gate `codeReview` aprovado pelo Product Owner (Tiago Ventura) com aprovação explícita na conversa ("aprovo o CodeReview dos dois runs"); evidência: este relatório + commit `3a22fa5` (https://github.com/tiagoBarbano/hanna). `comando_local` permanece dormente até F-01/F-02; QO-002/003/005/006/007 seguem abertas. | Tiago Ventura |