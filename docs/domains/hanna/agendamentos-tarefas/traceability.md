# Traceability — HANNA Agendamentos de Tarefas com APIs Externas

> **Domínio:** `hanna` • **Feature:** `agendamentos-tarefas`
> **Specification:** `docs/domains/hanna/agendamentos-tarefas/specification.md` (aprovada — gate do run, aprovador Tiago Ventura, 2026-12-07)
> **Analysis:** `docs/domains/hanna/agendamentos-tarefas/analysis.md` (aprovada)
> **Implementation Plan:** `docs/domains/hanna/agendamentos-tarefas/implementation-plan.md` (aprovado)
> **Plan Validation:** `docs/domains/hanna/agendamentos-tarefas/plan-validation.md` (aprovado com ressalvas — achados V-01 a V-06; V-01 resolvido na aprovação, V-05 aceito)
> **Run SDD:** `docs/plan/sdd-runs/hanna-agendamentos-tarefas.json`
>
> `traceability.completed` no run exige matriz atualizada e checklist
> preenchido, ou justificativas para itens não aplicáveis.

---

## 0. Fontes originais

Arquivos preservados em `docs/domains/hanna/agendamentos-tarefas/sources/`:

| Fonte | Uso |
|-------|-----|
| `sources/requisito-bruto.md` — conversa do Product Owner (Tiago Ventura) com o assistente SDD em 2026-12-07 | Base de REQ-016 a REQ-021, RN-011 a RN-014 e das decisões humanas (Opção A, APIs externas permitidas, cron por agendamento, CoinGecko). Citação literal do escopo: "Quero permitir a criacao de qualquer agendamento de tarefa com acesso a apis externas." |

Fontes complementares referenciadas pela specification (não recriadas aqui):
`docs/domains/hanna/mvp/specification.md` (MVP vigente),
`docs/domains/hanna/mvp/sources/req.md` (seções 5.9, 5.10, 5.11, 10 e 12) e
`docs/domains/hanna/mvp/independent-review.md` (achados F-01/F-02,
condicionantes do fluxo `comando_local`).

## 1. Método

1. Marcadores `SDD:` no código de implementação e nos testes, conforme
   `sdd/core/lifecycle.md` (seção "Marcadores de Rastreabilidade"): código
   marca `REQ-###`/`RN-###`; testes marcam `AC-###` e o `REQ-###` relacionado.
2. Cruzamento automatizado dos marcadores com a specification:

   ```bash
   python3 sdd/scripts/check_traceability.py \
     docs/domains/hanna/agendamentos-tarefas/specification.md \
     app/back/src app/back/tests app/front/src app/front/tests
   ```

3. Matriz abaixo derivada da semente impressa pelo validador, expandida com
   os arquivos de UI (frontend) e com a classificação unit/integração/e2e.

**Resultado do validador (2026-12-07, execução desta etapa):** o validador
processa **uma specification por vez**. Contra esta specification, os IDs
REQ-016 a REQ-021, RN-011 a RN-014 e AC-027 a AC-034 **todos possuem
marcadores** na semente impressa e **nenhum erro foi reportado para estes
IDs**; o exit code foi 1 exclusivamente por 33 erros
`marcador desconhecido` referentes a IDs da specification do MVP
(AC-001 a AC-026, REQ-003 a REQ-008 e REQ-013) marcados em código pertencente
à feature `mvp` — ruído esperada do cruzamento uma-especie-contra-todo-o-
código, registrado na seção 3. O mesmo comportamento é simétrico: contra a
specification do MVP, os 18 erros são os IDs desta feature. Nenhuma correção
de marcador foi necessária nesta etapa (nenhum marcador faltante ou incorreto
desta feature foi encontrado).

### Divergências encontradas nesta etapa

1. **Validador uma-especie-contra-código compartilhado (observação, não
   defeito desta feature):** como acima, `check_traceability.py` reprova
   marcadores de outra feature ao validar qualquer uma das duas specifications
   (33 erros com a spec desta feature; 18 com a spec do MVP). Não há como
   satisfazer ambas as executions simultaneamente sem alterar marcadores de
   outra feature (fora de escopo). Registre como observado; a cobertura dos
   IDs desta feature está confirmada na semente (seção 3) e na matriz.
2. **Isolamento de testes de integração (achado de validação, não corrigido
   nesta etapa — correção de testes está fora do escopo da Etapa 6):** os
   testes de integração de agendamentos (`tests/integration/
   test_schedule_runs_flow.py` e correlatos) deixam jobs `schedule_run`
   `PENDING` na tabela `jobs` do banco compartilhado da sessão (testcontainer
   session-scoped sem limpeza por teste). Reprodução determinística:
   `pytest tests/integration/test_schedule_runs_flow.py
   tests/integration/test_worker_composition.py` → 3 falhas em
   `TestPollerDispatch` (`test_poller_dispatches_and_marks_done`,
   `test_poller_failure_retries_then_dead`, `test_poller_unknown_kind_goes_dead`,
   todos testes-base do MVP marcados AC-008/AC-015) porque `poll_once`
   despacha também os jobs residuais. A suíte completa (`pytest
   tests/integration`, 120 passed) passa apenas por efeito incidental:
   `test_tasks_api.py::test_task_created_via_conversation` reclama jobs com
   `limit=100` e consome os residuais. **Nenhum teste dos ACs desta feature
   falha** (todas as evidências da seção 6); a falha é de higiene de testes
   do MVP, causada pela ausência de limpeza nos testes de agendamentos.
   Recomendação para a etapa `codeReview`: limpar `jobs` no fixture dos
   testes de agendamentos (padrão já usado em `test_chat_flow.py::_clean_jobs`)
   ou restringir o claim do teste de composição ao seu próprio kind.

## 2. Matriz Requisito → Implementação → Testes

Status: `concluido` = implementado e coberto por teste(s) (evidências de
execução na seção 6). Caminhos abreviados: `back/` = `app/back/src/hanna/`,
`front/` = `app/front/src/`, `bt/` = `app/back/tests/`, `et/` =
`app/front/tests/e2e/`.

### 2.1 Requisitos Funcionais

| Requisito | Critério(s) | Código | Testes | Status |
|-----------|-------------|--------|--------|--------|
| REQ-016 (criação de qualquer tarefa pela interface Web) | AC-027 | `back/features/schedules/{router,service,repository}.py`; `back/main.py`; `back/worker/{__main__,scheduler}.py`; `back/config/settings.py`; `front/features/schedules/{schedules-view,schedules.api}`; `front/app/(shell)/schedules/page.tsx` | unit: `bt/unit/test_schedule_service.py`; integração: `bt/integration/test_schedules_api.py`, `bt/integration/test_schedule_no_autonomous_creation.py`, `bt/integration/test_migrations.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| REQ-017 (execução em horários/recorrência definidos — cron por agendamento) | AC-027, AC-030 | `back/features/schedules/{service,runner,repository,router}.py`; `back/worker/scheduler.py` (job `schedules_sweep`); `back/worker/__main__.py`; `back/config/settings.py` | unit: `bt/unit/test_schedule_service.py`; integração: `bt/integration/test_schedule_runs_flow.py`, `bt/integration/test_worker_composition.py`, `bt/integration/test_schedule_command_flow.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| REQ-018 (acesso opcional a APIs externas com opt-in e divulgação) | AC-028, AC-029 | `back/integrations/external.py` (`fetch_json`); `back/integrations/providers/{__init__,coingecko}.py`; `back/features/schedules/runner.py`; `back/config/settings.py`; `back/main.py` | unit: `bt/unit/test_external_gateway_fetch.py`; integração: `bt/integration/test_schedule_runs_flow.py`, `bt/integration/test_schedules_api.py` | concluido |
| REQ-019 (pausar e cancelar agendamentos) | AC-031 | `back/features/schedules/{router,service}.py` (transições ATIVO→PAUSADO; ATIVO\|PAUSADO→CANCELADO) | unit: `bt/unit/test_schedule_service.py`; integração: `bt/integration/test_schedules_api.py`, `bt/integration/test_schedule_runs_flow.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| REQ-020 (estado rastreável, histórico, cancelamento quando aplicável, registro como atividade) | AC-032 | `back/features/schedules/{repository,router,runner,service}.py`; `back/main.py` (`GET /schedules/{id}/runs`, `POST /schedule-runs/{id}/cancel`) | integração: `bt/integration/test_schedule_runs_flow.py`, `bt/integration/test_migrations.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| REQ-021 (resultados/notificações apenas in-app) | AC-033 | `back/features/schedules/runner.py` (notificação in-app + atividade; nenhum adaptador de canal externo) | integração: `bt/integration/test_schedule_runs_flow.py` (`test_notification_is_in_app_only`) | concluido |

### 2.2 Regras de Negócio

Nenhum RNF novo foi definido nesta feature (specification, seção 7); os RNF
do MVP permanecem vigentes e são cobertos pela matriz da feature `mvp`
(`docs/domains/hanna/mvp/traceability.md`).

| Regra | Cobertura | Código | Testes | Status |
|-------|-----------|--------|--------|--------|
| RN-011 (externo só para consulta, opt-in explícito, divulgação; inferência 100% local) | AC-028, AC-029 | `back/integrations/external.py`; `back/config/settings.py`; `back/features/schedules/runner.py` | unit: `bt/unit/test_external_gateway_fetch.py`; integração: `bt/integration/test_schedule_runs_flow.py` | concluido |
| RN-012 (criação apenas pelo usuário; sem criação autônoma) | AC-027, AC-034 | `back/features/schedules/{router,service,repository}.py`; `back/worker/__main__.py`; `back/config/settings.py` | integração: `bt/integration/test_schedule_no_autonomous_creation.py`, `bt/integration/test_schedules_api.py` (`test_create_requires_session`); unit: `bt/unit/test_schedule_service.py` | concluido |
| RN-013 (a) externo = autonomia condicionada; (b) comando local = operação protegida default-deny) | AC-030 | `back/features/schedules/runner.py` (classificação de autonomia; delegação a `CommandService` sob `HANNA_SCHEDULES_COMMANDS_ENABLED=False`) | integração: `bt/integration/test_schedule_command_flow.py` | concluido |
| RN-014 (entidades de agendamento/execução nascem com `user_id`) | — (estrutura) | `back/features/schedules/repository.py`; migration `V011__schedules.sql` (`user_id UUID NOT NULL REFERENCES users` nas duas tabelas) | integração: `bt/integration/test_migrations.py` | concluido |

### 2.3 Critérios de Aceite

| Critério | Requisito(s) | Testes | Status |
|----------|--------------|--------|--------|
| AC-027 | REQ-016, REQ-017 | integração: `bt/integration/test_schedules_api.py` (`test_create_requires_session`, `test_create_list_and_detail`, `test_create_validates_cron_and_timezone`, `test_update_recalculates_next_run`, `test_list_filter_by_status`); unit: `bt/unit/test_schedule_service.py`; integração: `bt/integration/test_schedule_no_autonomous_creation.py`, `bt/integration/test_schedule_runs_flow.py`, `bt/integration/test_worker_composition.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| AC-028 | REQ-018, RN-011 | unit: `bt/unit/test_external_gateway_fetch.py` (`test_success_audits_before_and_after`); integração: `bt/integration/test_schedule_runs_flow.py` (`test_external_fetch_with_disclosure`), `bt/integration/test_schedules_api.py` (`test_external_provider_is_opt_in`) | concluido |
| AC-029 | REQ-018, RN-011 | unit: `bt/unit/test_external_gateway_fetch.py` (`test_blocked_without_global_opt_in`, `test_unknown_provider_blocked`); integração: `bt/integration/test_schedule_runs_flow.py` (`test_without_external_config_no_egress`) | concluido |
| AC-030 | REQ-017, REQ-020, RN-013 | integração: `bt/integration/test_schedule_command_flow.py` (`test_creation_gate_blocks_command_kind`, `test_command_kind_run_fails_until_f01_f02`) — **limitação aceita (V-05): testado apenas no estado default-deny até a resolução de F-01/F-02** | concluido (com limitação documentada) |
| AC-031 | REQ-019 | integração: `bt/integration/test_schedules_api.py` (`test_pause_and_cancel_flow`), `bt/integration/test_schedule_runs_flow.py` (`test_paused_schedule_cancels_pending_run`); unit: `bt/unit/test_schedule_service.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| AC-032 | REQ-020 | integração: `bt/integration/test_schedule_runs_flow.py` (`test_run_completes_with_result_and_effects`, `test_history_endpoint`, `test_runner_is_idempotent`); e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| AC-033 | REQ-021 | integração: `bt/integration/test_schedule_runs_flow.py` (`test_notification_is_in_app_only`) | concluido |
| AC-034 | REQ-016, RN-012 | integração: `bt/integration/test_schedule_no_autonomous_creation.py` (`test_create_endpoint_requires_session`, `test_create_schedule_only_called_by_router`, `test_proactivity_and_runners_do_not_reference_creation`) | concluido |

Cobertura: **6/6 REQ** (REQ-016 a REQ-021), **4/4 RN** (RN-011 a RN-014) e
**8/8 AC** (AC-027 a AC-034) com marcador e com ao menos um teste mapeado.
Todo REQ funcional tem ao menos um teste; todo AC tem teste mapeado.

## 3. Saída do `check_traceability.py` (evidência)

Executado em 2026-12-07. Extraído o trecho da semente correspondente aos IDs
desta feature (o texto completo acrescenta os IDs do MVP, que geram os erros
`marcador desconhecido` observados na seção 1):

```text
$ python3 sdd/scripts/check_traceability.py \
    docs/domains/hanna/agendamentos-tarefas/specification.md \
    app/back/src app/back/tests app/front/src app/front/tests
semente da matriz (traceability.md):
  AC-027: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/repository.py, app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/src/hanna/worker/scheduler.py, app/back/tests/integration/test_schedule_no_autonomous_creation.py, app/back/tests/integration/test_schedule_runs_flow.py, app/back/tests/integration/test_schedules_api.py, app/back/tests/integration/test_worker_composition.py, app/back/tests/unit/test_schedule_service.py, app/front/tests/e2e/schedules/schedule-manage.spec.ts
  AC-028: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/runner.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_schedule_runs_flow.py, app/back/tests/integration/test_schedules_api.py, app/back/tests/unit/test_external_gateway_fetch.py
  AC-029: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/runner.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_schedule_runs_flow.py, app/back/tests/unit/test_external_gateway_fetch.py
  AC-030: app/back/tests/integration/test_schedule_command_flow.py
  AC-031: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/service.py, app/back/tests/integration/test_schedule_runs_flow.py, app/back/tests/integration/test_schedules_api.py, app/back/tests/unit/test_schedule_service.py, app/front/tests/e2e/schedules/schedule-manage.spec.ts
  AC-032: app/back/src/hanna/features/schedules/repository.py, app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/runner.py, app/back/tests/integration/test_schedule_runs_flow.py, app/front/tests/e2e/schedules/schedule-manage.spec.ts
  AC-033: app/back/src/hanna/features/schedules/runner.py, app/back/tests/integration/test_schedule_runs_flow.py
  AC-034: app/back/tests/integration/test_schedule_no_autonomous_creation.py
  REQ-016: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/repository.py, app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_migrations.py, app/back/tests/integration/test_schedule_no_autonomous_creation.py, app/back/tests/integration/test_schedules_api.py, app/back/tests/unit/test_schedule_service.py, app/front/tests/e2e/schedules/schedule-manage.spec.ts
  REQ-017: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/repository.py, app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/runner.py, app/back/src/hanna/features/schedules/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/src/hanna/worker/scheduler.py, app/back/tests/integration/test_schedule_command_flow.py, app/back/tests/integration/test_schedule_runs_flow.py, app/back/tests/integration/test_schedules_api.py, app/back/tests/integration/test_worker_composition.py, app/back/tests/unit/test_schedule_service.py
  REQ-018: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/runner.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_schedule_runs_flow.py, app/back/tests/integration/test_schedules_api.py, app/back/tests/unit/test_external_gateway_fetch.py
  REQ-019: app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/service.py, app/back/tests/integration/test_schedule_runs_flow.py, app/back/tests/integration/test_schedules_api.py, app/front/tests/e2e/schedules/schedule-manage.spec.ts
  REQ-020: app/back/src/hanna/features/schedules/repository.py, app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/runner.py, app/back/src/hanna/features/schedules/service.py, app/back/tests/integration/test_migrations.py, app/back/tests/integration/test_schedule_runs_flow.py, app/front/tests/e2e/schedules/schedule-manage.spec.ts
  REQ-021: app/back/src/hanna/features/schedules/runner.py, app/back/tests/integration/test_schedule_runs_flow.py
  RN-011: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/runner.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/unit/test_external_gateway_fetch.py
  RN-012: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/schedules/repository.py, app/back/src/hanna/features/schedules/router.py, app/back/src/hanna/features/schedules/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_schedule_no_autonomous_creation.py, app/back/tests/integration/test_schedules_api.py, app/back/tests/unit/test_schedule_service.py
  RN-013: app/back/src/hanna/features/schedules/runner.py, app/back/tests/integration/test_schedule_command_flow.py
  RN-014: app/back/src/hanna/features/schedules/repository.py, app/back/tests/integration/test_migrations.py
[... demais linhas da semente: IDs do MVP ...]
erro: marcador desconhecido: AC-001 em app/front/tests/e2e/auth/login-logout.spec.ts
[... 32 erros análogos, todos referentes a IDs AC-001..AC-026 / REQ-003..REQ-008 / REQ-013 da specification do MVP ...]
reprovado: 33 erro(s)   (exit code 1 — somente por IDs de outra feature; nenhum erro nos IDs REQ-016..021, RN-011..014, AC-027..034)
```

Observação simétrica (mesmo motivo): contra
`docs/domains/hanna/mvp/specification.md`, o validador reporta 18 erros,
todos referentes aos IDs desta feature (AC-027..AC-034, REQ-016..REQ-021,
RN-011..RN-014). Nenhum dos IDs desta feature é reportado como
`marcador desconhecido` ou `sem marcador`.

## 4. Justificativas de Não Aplicabilidade

| Item | Justificativa |
|------|---------------|
| RNF novos | A specification (seção 7) não identificou RNF novos; RNF-001 a RNF-005 do MVP permanecem vigentes e são rastreados na matriz da feature `mvp`. Esta feature os reutiliza (RNF-001 via `AuthMiddleware`; RNF-004 via `ExternalDataGateway`; RNF-005 via `audit_logs`). |
| Marcador `SDD:` no código frontend (`app/front/src`) | Mesmo padrão da feature `mvp` (traceability §4): o frontend não possui lógica de requisito marcável separada da UI; a camada Web é exercitada pelos specs e2e (`et/schedules/schedule-manage.spec.ts`), que carregam os marcadores. |
| RN-013 sem marcador em `CommandService`/`ApprovalService` | RN-013(b) reutiliza integralmente o fluxo existente `comando_local` (marcado com RN-008/REQ-010 na feature `mvp`); o código novo desta feature (delegação no runner) está marcado. |

## 5. Pendências (não bloqueiam a rastreabilidade)

1. **Isolamento de testes (divergência da seção 1, item 2):** limpar jobs
   residuais nos fixtures dos testes de agendamentos ou restringir o claim do
   teste de composição. Encaminhado à etapa `codeReview`.
2. **AC-030 em default-deny (V-05, aceito pelo PO):** o caminho completo de
   aprovação por operação de `comando_local` via agendamento só será
   exercitado após a resolução de F-01/F-02 (revisão independente do run
   `hanna-escopo-produto`) e do seed de `comando_local`.
3. **Questões em aberto do Product Owner:** QO-002, QO-003, QO-005, QO-006 e
   QO-007 (parcial — retomar/excluir/duplicar) permanecem abertas
   (specification, seção 18); nenhuma delas bloqueia o mapeamento
   requisito→código→teste desta entrega.

## 6. Evidências

Testes **executados** nesta etapa (2026-12-07, não apenas criados):

- Unit: `pytest tests/unit/test_schedule_service.py
  tests/unit/test_external_gateway_fetch.py` (app/back) → **31 passed**.
- Integração (feature): `pytest tests/integration/test_schedules_api.py
  test_schedule_runs_flow.py test_schedule_command_flow.py
  test_schedule_no_autonomous_creation.py test_migrations.py
  test_worker_composition.py` → **34 passed, 3 failed**; as 3 falhas são
  exclusivamente os testes-base do MVP `TestPollerDispatch` contaminados por
  jobs residuais (divergência da seção 1, item 2 — nenhum teste dos ACs desta
  feature falhou).
- Integração (suíte completa): `pytest tests/integration` (app/back) →
  **120 passed** (passagem depende do efeito incidental descrito na seção 1).
- E2E: `npx playwright test tests/e2e/schedules/schedule-manage.spec.ts`
  (app/front, pilha docker compose no ar) → **5 passed** (setup de autenticação
  + criar/pausar/cancelar, editar, cron inválido, acesso externo desligado por
  padrão).
- Fonte original: `docs/domains/hanna/agendamentos-tarefas/sources/requisito-bruto.md`
  existe e é referenciado pela specification e por esta matriz.
- Semente do `check_traceability.py` (seção 3).

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação da matriz de rastreabilidade (6 REQ, 4 RN, 8 AC); verificação dos marcadores `SDD:` (nenhuma correção necessária); execução das evidências de teste (unit 31, integração 120 na suíte completa, e2e 5/5); registro das divergências observadas (validador uma-especie-contra-código; isolamento de testes de integração). | SDD Validation Agent (agente SDD) |