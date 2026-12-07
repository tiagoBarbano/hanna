# Traceability — HANNA MVP

> **Domínio:** `hanna` • **Feature:** `mvp`
> **Specification:** `docs/domains/hanna/mvp/specification.md` (aprovada)
> **Implementation Plan:** `docs/domains/hanna/mvp/implementation-plan.md` (aprovado)
> **Implementation Summary:** `docs/domains/hanna/mvp/implementation-summary.md` (fechamento DoD, 2026-12-07)
> **Run SDD:** `docs/plan/sdd-runs/hanna-escopo-produto.json`
>
> `traceability.completed` no run exige matriz atualizada e checklist
> preenchido, ou justificativas para itens não aplicáveis.

---

## 0. Fontes originais

Arquivos preservados em `docs/domains/hanna/mvp/sources/`:

| Fonte | Uso |
|-------|-----|
| `sources/req.md` — "HANNA — Escopo Bruto do Produto", versão 0.2 | Base de todos os REQ/RNF/RN da specification (seções 1–12 do req.md). |
| `sources/benchmark-dev-2026-12-07.md` | Benchmark de inferência na máquina de desenvolvimento (RTX 4060 8 GB); insumo da pendência condicionada de benchmark na máquina-alvo (RN-010, decisão Q1). |

Decisões humanas (Product Owner, 2026-12-06) estão registradas na
specification (seções 6–8, 16, 18) e no histórico do run; não constituem
arquivos fonte adicionais.

## 1. Método

1. Marcadores `SDD:` no código de implementação e nos testes, conforme
   `sdd/core/lifecycle.md` (seção "Marcadores de Rastreabilidade").
2. Cruzamento automatizado dos marcadores com a specification:

   ```bash
   python3 sdd/scripts/check_traceability.py \
     docs/domains/hanna/mvp/specification.md \
     app/back/src app/back/tests app/front/src app/front/tests
   ```

3. Matriz abaixo derivada da semente impressa pelo validador, expandida com
   os arquivos de UI (frontend) e com a classificação unit/integração/e2e.

**Resultado do validador (2026-12-07):** `ok: marcadores consistentes com a
specification` (exit code 0). Nenhum marcador desconhecido; todos os
`REQ-###` e `AC-###` com marcador; `RN-010` sem marcador obrigatório
(informativo — ver seção 4).

### Divergência encontrada e corrigida nesta etapa

- **Problema:** os 7 specs e2e de `app/front/tests/e2e/` citavam IDs
  (REQ/AC/RNF/RN) apenas em comentário descritivo, **sem a tag `SDD:`**;
  REQ-001/AC-001 (interface Web) ficavam sem marcador e o validador
  reprovava (`erro: REQ-001 sem marcador`, `erro: AC-001 sem marcador`).
- **Correção:** adicionada a linha `SDD: ...` ao cabeçalho de comentário de
  cada spec e2e, refletindo os IDs que o teste já validava
  (`login-logout.spec.ts`, `chat-flow.spec.ts`, `memory-control.spec.ts`,
  `unrestricted-command-blocked.spec.ts`, `agents-manage.spec.ts`,
  `tasks-manage.spec.ts`, `dashboard-five-elements.spec.ts`).
  Alteração somente de comentário — nenhum comportamento de teste foi
  alterado; o resultado 11/11 do e2e (implementation-summary §1) antecede a
  edição e permanece válido por não haver mudança de comportamento.
- Após a correção, o validador passa com exit code 0.

## 2. Matriz Requisito → Implementação → Testes

Status: `concluido` = implementado e coberto por teste(s) executado(s)
(evidências na seção 6). Caminhos abreviados: `back/` =
`app/back/src/hanna/`, `front/` = `app/front/src/`,
`bt/` = `app/back/tests/`, `et/` = `app/front/tests/e2e/`.

### 2.1 Requisitos Funcionais

| Requisito | Critério(s) | Código | Testes | Status |
|-----------|-------------|--------|--------|--------|
| REQ-001 (interface Web) | AC-001 | `front/app/` (rotas Next.js: login, dashboard, chat, tarefas, memória, agentes, atividades, aprovações); `front/features/auth/` | e2e: `et/auth/login-logout.spec.ts` | concluido |
| REQ-002 (chat funcional) | AC-002 | `back/features/chat/{router,service,repository}.py`; `back/features/conversations/{router,service,repository}.py`; `back/worker/__main__.py` (turno SSE); `front/features/chat/` | unit: `bt/unit/test_chat_sse_dto.py`; integração: `bt/integration/test_chat_flow.py`, `bt/integration/test_worker_composition.py`; e2e: `et/chat/chat-flow.spec.ts` | concluido |
| REQ-003 (inferência local) | AC-003 | `back/inference/client.py`; `back/features/chat/service.py`; `back/config/settings.py` | unit: `bt/unit/test_inference_client.py`; integração: `bt/integration/test_chat_flow.py` | concluido |
| REQ-004 (histórico de conversas) | AC-004 | `back/features/conversations/{router,service,repository}.py`; `back/features/chat/service.py` | integração: `bt/integration/test_chat_flow.py` | concluido |
| REQ-005 (memória persistente + busca semântica) | AC-005 | `back/features/memory/{router,service,repository}.py`; `back/inference/embeddings.py` | integração: `bt/integration/test_memory_api.py` | concluido |
| REQ-006 (controle total da memória) | AC-006 | `back/features/memory/{router,service,repository}.py` | integração: `bt/integration/test_memory_api.py`; e2e: `et/memory/memory-control.spec.ts` | concluido |
| REQ-007 (cadastro de agentes) | AC-007 | `back/features/agents/{router,service,repository}.py`; `back/main.py` | integração: `bt/integration/test_agents_api.py`, `bt/integration/test_worker_composition.py`; e2e: `et/agents/agents-manage.spec.ts` | concluido |
| REQ-008 (execução individual de agentes) | AC-008 | `back/features/agents/runner.py`; `back/features/jobs/{service,repository}.py`; `back/worker/{poller,bootstrap,__main__}.py` | integração: `bt/integration/test_agents_api.py` | concluido |
| REQ-009 (sistema básico de permissões) | AC-009 | `back/features/permissions/{router,service,repository}.py`; `back/shared/exceptions.py` | unit: `bt/unit/test_permission_guard.py`; integração: `bt/integration/test_tools_api.py`; e2e: `et/commands/unrestricted-command-blocked.spec.ts` | concluido |
| REQ-010 (aprovação explícita de operações protegidas) | AC-010, AC-011, AC-022 | `back/features/approvals/{router,service}.py`; `back/features/commands/service.py`; `back/worker/scheduler.py` | unit: `bt/unit/test_approval_service.py`; integração: `bt/integration/test_approvals_api.py`, `bt/integration/test_worker_composition.py` | concluido |
| REQ-011 (gerenciamento de tarefas) | AC-012 | `back/features/tasks/{router,service,repository}.py`; `back/main.py` | integração: `bt/integration/test_tasks_api.py`; e2e: `et/tasks/tasks-manage.spec.ts` | concluido |
| REQ-012 (tarefas por conversação / agentes autorizados) | AC-013 | `back/features/tasks/runner.py`; `back/features/tasks/{router,service,repository}.py`; `back/worker/__main__.py` | integração: `bt/integration/test_tasks_api.py` | concluido |
| REQ-013 (dashboard inicial) | AC-014 | `back/features/dashboard/{router,service,repository}.py`; `front/features/dashboard/` | integração: `bt/integration/test_dashboard_api.py`; e2e: `et/dashboard/dashboard-five-elements.spec.ts` | concluido |
| REQ-014 (registro de atividades) | AC-013, AC-015, AC-024 | `back/features/activities/{router,service,repository}.py`; `back/features/agents/service.py`; `back/worker/{bootstrap,poller,__main__}.py` | integração: `bt/integration/test_activities_api.py`; unit: `bt/unit/test_permission_guard.py` | concluido |
| REQ-015 (proatividade limitada a sugestões/notificações) | AC-016, AC-023 | `back/features/notifications/{proactivity,service,router,repository}.py`; `back/main.py` | integração: `bt/integration/test_notifications_api.py` | concluido |

### 2.2 Requisitos Não Funcionais

| Requisito | Critério(s) | Código | Testes | Status |
|-----------|-------------|--------|--------|--------|
| RNF-001 (autenticação e sessões) | AC-017 | `back/features/auth/` (serviço de auth/sessões); `back/main.py` (middleware) | unit: `bt/unit/test_auth_service.py`, `bt/unit/test_security.py`; integração: `bt/integration/test_auth_flow.py`, `bt/integration/test_session_required.py`, `bt/integration/test_migrations.py`; e2e: `et/auth/login-logout.spec.ts` | concluido |
| RNF-002 (credenciais protegidas + isolamento de comandos) | AC-018 | `back/worker/sandbox.py`; `back/features/commands/{router,service}.py`; `back/config/settings.py` | integração: `bt/integration/test_sandbox_commands.py`; e2e: `et/commands/unrestricted-command-blocked.spec.ts` | concluido |
| RNF-003 (criptografia em trânsito + backups protegidos) | AC-019 | `back/config/settings.py`; `back/serve.py`; `app/back/scripts/backup.sh`; `app/back/deploy/Caddyfile` | unit: `bt/unit/test_transport_encryption_and_backup.py` (22 testes, incl. round-trip gpg real) | concluido |
| RNF-004 (controle de dados enviados a serviços externos) | AC-020, AC-026 | `back/integrations/external.py`; `back/config/settings.py`; `back/main.py` | integração: `bt/integration/test_dashboard_api.py` | concluido |
| RNF-005 (observabilidade e auditoria) | AC-015, AC-021 | `back/features/activities/{router,service,repository}.py` (registro + `audit_logs`); `back/shared/{logging,request_context}.py` (logs estruturados JSON com `request_id`); `GET /api/v1/health` em `back/main.py` | integração: `bt/integration/test_activities_api.py` | concluido |

### 2.3 Regras de Negócio

| Regra | Cobertura | Código | Testes | Status |
|-------|-----------|--------|--------|--------|
| RN-001 (autonomia condicionada: registro, reversibilidade/auditabilidade, revogação) | AC-024 | `back/features/permissions/{service,router,repository}.py`; `back/features/activities/service.py` | unit: `bt/unit/test_permission_guard.py`; integração: `bt/integration/test_tools_api.py` | concluido |
| RN-002 (operação protegida exige autorização explícita) | AC-010 | `back/features/approvals/{repository,router,service}.py` | unit: `bt/unit/test_approval_service.py`; integração: `bt/integration/test_approvals_api.py` | concluido |
| RN-003 (autorização por operação, expiração 15 min) | AC-011, AC-022 | `back/features/approvals/service.py`; `back/worker/scheduler.py`; `back/worker/bootstrap.py`; `back/config/settings.py` | unit: `bt/unit/test_approval_service.py`; integração: `bt/integration/test_approvals_api.py`, `bt/integration/test_worker_composition.py` | concluido |
| RN-004 (pendência expirada vira falha no histórico) | AC-022 | `back/features/approvals/service.py`; `back/features/activities/service.py`; `back/worker/{scheduler,bootstrap}.py` | unit: `bt/unit/test_approval_service.py`; integração: `bt/integration/test_approvals_api.py`, `bt/integration/test_worker_composition.py` | concluido |
| RN-005 (sem ações autônomas; apenas sugerir/notificar) | AC-016 | `back/features/notifications/proactivity.py` | integração: `bt/integration/test_notifications_api.py` | concluido |
| RN-006 (single-user, sem registro/convites; modelo preparado para multiusuário) | — | `back/features/auth/`; migrations V001+ (entidade `users`) | unit: `bt/unit/test_auth_service.py`, `bt/unit/test_security.py`; integração: `bt/integration/test_auth_flow.py`, `bt/integration/test_migrations.py`; e2e: `et/auth/login-logout.spec.ts` | concluido |
| RN-007 (notificações exclusivamente in-app) | AC-023 | `back/features/notifications/{service,router,repository}.py`; `back/features/dashboard/service.py` | integração: `bt/integration/test_notifications_api.py` | concluido |
| RN-008 (comando local = operação protegida; permissão individual por ferramenta) | AC-025 | `back/features/commands/{router,service}.py`; `back/features/permissions/*`; `back/worker/sandbox.py` | unit: `bt/unit/test_permission_guard.py`; integração: `bt/integration/test_sandbox_commands.py`, `bt/integration/test_tools_api.py`, `bt/integration/test_migrations.py`; e2e: `et/commands/unrestricted-command-blocked.spec.ts` | concluido |
| RN-009 (nenhum dado a serviços externos por padrão; opt-in com divulgação) | AC-026 | `back/integrations/external.py`; `back/config/settings.py`; `back/features/chat/service.py`; `back/features/memory/service.py`; `back/inference/{client,embeddings}.py` | unit: `bt/unit/test_inference_client.py`; integração: `bt/integration/test_dashboard_api.py` | concluido |
| RN-010 (sem meta de latência mensurável no MVP) | — | — (decisão de ausência de meta; meta fica no Implementation Plan, condicionada a benchmark) | — (ver justificativa na seção 4) | nao aplicavel |

### 2.4 Critérios de Aceite

| Critério | Requisito(s) | Testes | Status |
|----------|--------------|--------|--------|
| AC-001 | REQ-001 | e2e: `et/auth/login-logout.spec.ts` | concluido |
| AC-002 | REQ-002 | unit: `bt/unit/test_chat_sse_dto.py`; integração: `bt/integration/test_chat_flow.py`; e2e: `et/chat/chat-flow.spec.ts` | concluido |
| AC-003 | REQ-003 | unit: `bt/unit/test_inference_client.py`; integração: `bt/integration/test_chat_flow.py` | concluido |
| AC-004 | REQ-004 | integração: `bt/integration/test_chat_flow.py` | concluido |
| AC-005 | REQ-005 | integração: `bt/integration/test_memory_api.py` | concluido |
| AC-006 | REQ-006 | integração: `bt/integration/test_memory_api.py`; e2e: `et/memory/memory-control.spec.ts` | concluido |
| AC-007 | REQ-007 | integração: `bt/integration/test_agents_api.py`; e2e: `et/agents/agents-manage.spec.ts` | concluido |
| AC-008 | REQ-008 | integração: `bt/integration/test_agents_api.py`, `bt/integration/test_jobs_integration.py`, `bt/integration/test_worker_composition.py` | concluido |
| AC-009 | REQ-009 | unit: `bt/unit/test_permission_guard.py`; integração: `bt/integration/test_tools_api.py`; e2e: `et/commands/unrestricted-command-blocked.spec.ts` | concluido |
| AC-010 | REQ-010, RN-002 | unit: `bt/unit/test_approval_service.py`; integração: `bt/integration/test_approvals_api.py` | concluido |
| AC-011 | REQ-010, RN-003 | unit: `bt/unit/test_approval_service.py`; integração: `bt/integration/test_approvals_api.py` | concluido |
| AC-012 | REQ-011 | integração: `bt/integration/test_tasks_api.py`; e2e: `et/tasks/tasks-manage.spec.ts` | concluido |
| AC-013 | REQ-012, REQ-014 | integração: `bt/integration/test_tasks_api.py` | concluido |
| AC-014 | REQ-013 | integração: `bt/integration/test_dashboard_api.py`; e2e: `et/dashboard/dashboard-five-elements.spec.ts` | concluido |
| AC-015 | REQ-014, RNF-005 | integração: `bt/integration/test_activities_api.py`, `bt/integration/test_agents_api.py`, `bt/integration/test_jobs_integration.py`, `bt/integration/test_worker_composition.py` | concluido |
| AC-016 | REQ-015, RN-005 | integração: `bt/integration/test_notifications_api.py` | concluido |
| AC-017 | RNF-001 | unit: `bt/unit/test_auth_service.py`; integração: `bt/integration/test_auth_flow.py`, `bt/integration/test_session_required.py`; e2e: `et/auth/login-logout.spec.ts` | concluido |
| AC-018 | RNF-002 | integração: `bt/integration/test_sandbox_commands.py`; e2e: `et/commands/unrestricted-command-blocked.spec.ts` | concluido |
| AC-019 | RNF-003 | unit: `bt/unit/test_transport_encryption_and_backup.py` | concluido |
| AC-020 | RNF-004 | integração: `bt/integration/test_dashboard_api.py` | concluido |
| AC-021 | RNF-005 | integração: `bt/integration/test_activities_api.py` | concluido |
| AC-022 | REQ-010, RN-003, RN-004 | unit: `bt/unit/test_approval_service.py`; integração: `bt/integration/test_approvals_api.py`, `bt/integration/test_worker_composition.py` | concluido |
| AC-023 | REQ-015, RN-007 | integração: `bt/integration/test_notifications_api.py` | concluido |
| AC-024 | REQ-014, RN-001 | unit: `bt/unit/test_permission_guard.py`; integração: `bt/integration/test_tools_api.py` | concluido |
| AC-025 | REQ-010, RN-008 | unit: `bt/unit/test_permission_guard.py`; integração: `bt/integration/test_sandbox_commands.py`, `bt/integration/test_tools_api.py`; e2e: `et/commands/unrestricted-command-blocked.spec.ts` | concluido |
| AC-026 | RNF-004, RN-009 | unit: `bt/unit/test_inference_client.py`; integração: `bt/integration/test_dashboard_api.py` | concluido |

Cobertura: 15/15 REQ, 5/5 RNF, 9/10 RN com marcador (RN-010 não aplicável —
seção 4), 26/26 AC. Todos os IDs da specification estão mapeados.

## 3. Saída do `check_traceability.py` (evidência)

Executado em 2026-12-07, exit code 0:

```text
$ python3 sdd/scripts/check_traceability.py \
    docs/domains/hanna/mvp/specification.md \
    app/back/src app/back/tests app/front/src app/front/tests
semente da matriz (traceability.md):
  AC-001: app/front/tests/e2e/auth/login-logout.spec.ts
  AC-002: app/back/src/hanna/features/chat/repository.py, app/back/src/hanna/features/chat/router.py, app/back/src/hanna/features/chat/service.py, app/back/src/hanna/features/conversations/repository.py, app/back/src/hanna/features/conversations/router.py, app/back/src/hanna/features/conversations/service.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_chat_flow.py, app/back/tests/unit/test_chat_sse_dto.py, app/front/tests/e2e/chat/chat-flow.spec.ts
  AC-003: app/back/src/hanna/features/chat/service.py, app/back/src/hanna/inference/client.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_chat_flow.py, app/back/tests/unit/test_inference_client.py
  AC-004: app/back/src/hanna/features/chat/service.py, app/back/src/hanna/features/conversations/repository.py, app/back/src/hanna/features/conversations/router.py, app/back/src/hanna/features/conversations/service.py, app/back/tests/integration/test_chat_flow.py
  AC-005: app/back/src/hanna/features/memory/repository.py, app/back/src/hanna/features/memory/router.py, app/back/src/hanna/features/memory/service.py, app/back/src/hanna/inference/embeddings.py, app/back/tests/integration/test_memory_api.py
  AC-006: app/back/src/hanna/features/memory/repository.py, app/back/src/hanna/features/memory/router.py, app/back/src/hanna/features/memory/service.py, app/back/tests/integration/test_memory_api.py, app/front/tests/e2e/memory/memory-control.spec.ts
  AC-007: app/back/src/hanna/features/agents/repository.py, app/back/src/hanna/features/agents/router.py, app/back/src/hanna/features/agents/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_agents_api.py, app/front/tests/e2e/agents/agents-manage.spec.ts
  AC-008: app/back/src/hanna/features/agents/repository.py, app/back/src/hanna/features/agents/router.py, app/back/src/hanna/features/agents/runner.py, app/back/src/hanna/features/agents/service.py, app/back/src/hanna/features/jobs/repository.py, app/back/src/hanna/features/jobs/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/src/hanna/worker/bootstrap.py, app/back/src/hanna/worker/poller.py, app/back/tests/integration/test_agents_api.py, app/back/tests/integration/test_jobs_integration.py, app/back/tests/integration/test_worker_composition.py
  AC-009: app/back/src/hanna/features/permissions/router.py, app/back/src/hanna/features/permissions/service.py, app/back/src/hanna/shared/exceptions.py, app/back/tests/integration/test_tools_api.py, app/back/tests/unit/test_permission_guard.py, app/front/tests/e2e/commands/unrestricted-command-blocked.spec.ts
  AC-010: app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/approvals/service.py, app/back/src/hanna/features/permissions/service.py, app/back/src/hanna/shared/exceptions.py, app/back/tests/integration/test_approvals_api.py, app/back/tests/unit/test_approval_service.py
  AC-011: app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/approvals/service.py, app/back/src/hanna/features/tasks/repository.py, app/back/src/hanna/features/tasks/router.py, app/back/src/hanna/features/tasks/service.py, app/back/src/hanna/main.py, app/back/src/hanna/shared/exceptions.py, app/back/tests/integration/test_approvals_api.py, app/back/tests/unit/test_approval_service.py
  AC-012: app/back/src/hanna/features/tasks/repository.py, app/back/src/hanna/features/tasks/router.py, app/back/src/hanna/features/tasks/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_tasks_api.py, app/front/tests/e2e/tasks/tasks-manage.spec.ts
  AC-013: app/back/src/hanna/features/tasks/repository.py, app/back/src/hanna/features/tasks/router.py, app/back/src/hanna/features/tasks/runner.py, app/back/src/hanna/features/tasks/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_tasks_api.py
  AC-014: app/back/src/hanna/features/dashboard/repository.py, app/back/src/hanna/features/dashboard/router.py, app/back/src/hanna/features/dashboard/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_dashboard_api.py, app/front/tests/e2e/dashboard/dashboard-five-elements.spec.ts
  AC-015: app/back/src/hanna/features/activities/repository.py, app/back/src/hanna/features/activities/router.py, app/back/src/hanna/features/activities/service.py, app/back/src/hanna/features/agents/repository.py, app/back/src/hanna/features/agents/router.py, app/back/src/hanna/features/agents/service.py, app/back/src/hanna/features/jobs/repository.py, app/back/src/hanna/features/jobs/service.py, app/back/src/hanna/worker/__main__.py, app/back/src/hanna/worker/bootstrap.py, app/back/src/hanna/worker/poller.py, app/back/tests/integration/test_activities_api.py, app/back/tests/integration/test_agents_api.py, app/back/tests/integration/test_jobs_integration.py, app/back/tests/integration/test_worker_composition.py
  AC-016: app/back/src/hanna/features/notifications/proactivity.py, app/back/src/hanna/main.py, app/back/tests/integration/test_notifications_api.py
  AC-017: app/back/tests/integration/test_auth_flow.py, app/back/tests/integration/test_session_required.py, app/back/tests/unit/test_auth_service.py, app/front/tests/e2e/auth/login-logout.spec.ts
  AC-018: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/commands/router.py, app/back/src/hanna/features/commands/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/sandbox.py, app/back/tests/integration/test_sandbox_commands.py, app/front/tests/e2e/commands/unrestricted-command-blocked.spec.ts
  AC-019: app/back/src/hanna/config/settings.py, app/back/src/hanna/serve.py, app/back/tests/unit/test_transport_encryption_and_backup.py
  AC-020: app/back/src/hanna/config/settings.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_dashboard_api.py
  AC-021: app/back/src/hanna/features/activities/repository.py, app/back/src/hanna/features/activities/router.py, app/back/src/hanna/features/activities/service.py, app/back/tests/integration/test_activities_api.py
  AC-022: app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/approvals/service.py, app/back/src/hanna/shared/exceptions.py, app/back/src/hanna/worker/scheduler.py, app/back/tests/integration/test_approvals_api.py, app/back/tests/integration/test_worker_composition.py, app/back/tests/unit/test_approval_service.py
  AC-023: app/back/src/hanna/features/notifications/repository.py, app/back/src/hanna/features/notifications/router.py, app/back/src/hanna/features/notifications/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_notifications_api.py
  AC-024: app/back/src/hanna/features/activities/router.py, app/back/src/hanna/features/permissions/router.py, app/back/src/hanna/features/permissions/service.py, app/back/tests/integration/test_tools_api.py, app/back/tests/unit/test_permission_guard.py
  AC-025: app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/commands/router.py, app/back/src/hanna/features/commands/service.py, app/back/src/hanna/features/permissions/router.py, app/back/src/hanna/features/permissions/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_sandbox_commands.py, app/back/tests/integration/test_tools_api.py, app/front/tests/e2e/commands/unrestricted-command-blocked.spec.ts
  AC-026: app/back/src/hanna/config/settings.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_dashboard_api.py, app/back/tests/unit/test_inference_client.py
  REQ-001: app/front/tests/e2e/auth/login-logout.spec.ts
  REQ-002: app/back/src/hanna/features/chat/repository.py, app/back/src/hanna/features/chat/router.py, app/back/src/hanna/features/chat/service.py, app/back/src/hanna/features/conversations/repository.py, app/back/src/hanna/features/conversations/router.py, app/back/src/hanna/features/conversations/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_chat_flow.py, app/back/tests/integration/test_worker_composition.py, app/back/tests/unit/test_chat_sse_dto.py, app/front/tests/e2e/chat/chat-flow.spec.ts
  REQ-003: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/chat/service.py, app/back/src/hanna/inference/client.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_chat_flow.py, app/back/tests/unit/test_inference_client.py
  REQ-004: app/back/src/hanna/features/chat/service.py, app/back/src/hanna/features/conversations/repository.py, app/back/src/hanna/features/conversations/router.py, app/back/src/hanna/features/conversations/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_chat_flow.py
  REQ-005: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/memory/repository.py, app/back/src/hanna/features/memory/router.py, app/back/src/hanna/features/memory/service.py, app/back/src/hanna/inference/embeddings.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_memory_api.py
  REQ-006: app/back/src/hanna/features/memory/repository.py, app/back/src/hanna/features/memory/router.py, app/back/src/hanna/features/memory/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_memory_api.py, app/front/tests/e2e/memory/memory-control.spec.ts
  REQ-007: app/back/src/hanna/features/agents/repository.py, app/back/src/hanna/features/agents/router.py, app/back/src/hanna/features/agents/runner.py, app/back/src/hanna/features/agents/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_agents_api.py, app/back/tests/integration/test_worker_composition.py, app/front/tests/e2e/agents/agents-manage.spec.ts
  REQ-008: app/back/src/hanna/features/agents/repository.py, app/back/src/hanna/features/agents/router.py, app/back/src/hanna/features/agents/runner.py, app/back/src/hanna/features/agents/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_agents_api.py
  REQ-009: app/back/src/hanna/features/permissions/repository.py, app/back/src/hanna/features/permissions/router.py, app/back/src/hanna/features/permissions/service.py, app/back/tests/integration/test_tools_api.py, app/back/tests/unit/test_permission_guard.py, app/front/tests/e2e/commands/unrestricted-command-blocked.spec.ts
  REQ-010: app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/approvals/service.py, app/back/src/hanna/features/commands/service.py, app/back/tests/integration/test_approvals_api.py, app/back/tests/unit/test_approval_service.py
  REQ-011: app/back/src/hanna/features/tasks/repository.py, app/back/src/hanna/features/tasks/router.py, app/back/src/hanna/features/tasks/runner.py, app/back/src/hanna/features/tasks/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_tasks_api.py, app/back/tests/integration/test_worker_composition.py, app/front/tests/e2e/tasks/tasks-manage.spec.ts
  REQ-012: app/back/src/hanna/features/tasks/repository.py, app/back/src/hanna/features/tasks/router.py, app/back/src/hanna/features/tasks/runner.py, app/back/src/hanna/features/tasks/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_tasks_api.py
  REQ-013: app/back/src/hanna/features/dashboard/repository.py, app/back/src/hanna/features/dashboard/router.py, app/back/src/hanna/features/dashboard/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_dashboard_api.py, app/front/tests/e2e/dashboard/dashboard-five-elements.spec.ts
  REQ-014: app/back/src/hanna/features/activities/repository.py, app/back/src/hanna/features/activities/router.py, app/back/src/hanna/features/activities/service.py, app/back/tests/integration/test_activities_api.py, app/back/tests/unit/test_permission_guard.py
  REQ-015: app/back/src/hanna/features/notifications/proactivity.py, app/back/src/hanna/features/notifications/repository.py, app/back/src/hanna/features/notifications/router.py, app/back/src/hanna/features/notifications/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_notifications_api.py
  RN-001: app/back/src/hanna/features/activities/service.py, app/back/src/hanna/features/permissions/repository.py, app/back/src/hanna/features/permissions/router.py, app/back/src/hanna/features/permissions/service.py, app/back/src/hanna/shared/exceptions.py, app/back/tests/integration/test_tools_api.py, app/back/tests/unit/test_permission_guard.py
  RN-002: app/back/src/hanna/features/approvals/repository.py, app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/approvals/service.py, app/back/src/hanna/shared/exceptions.py, app/back/tests/integration/test_approvals_api.py, app/back/tests/unit/test_approval_service.py
  RN-003: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/approvals/service.py, app/back/src/hanna/shared/exceptions.py, app/back/src/hanna/worker/bootstrap.py, app/back/src/hanna/worker/scheduler.py, app/back/tests/integration/test_approvals_api.py, app/back/tests/integration/test_worker_composition.py, app/back/tests/unit/test_approval_service.py
  RN-004: app/back/src/hanna/features/activities/repository.py, app/back/src/hanna/features/activities/service.py, app/back/src/hanna/features/approvals/router.py, app/back/src/hanna/features/approvals/service.py, app/back/src/hanna/worker/bootstrap.py, app/back/src/hanna/worker/scheduler.py, app/back/tests/integration/test_approvals_api.py, app/back/tests/integration/test_worker_composition.py, app/back/tests/unit/test_approval_service.py
  RN-005: app/back/src/hanna/features/notifications/proactivity.py, app/back/tests/integration/test_notifications_api.py
  RN-006: app/back/tests/integration/test_auth_flow.py, app/back/tests/integration/test_migrations.py, app/back/tests/unit/test_auth_service.py, app/back/tests/unit/test_security.py, app/front/tests/e2e/auth/login-logout.spec.ts
  RN-007: app/back/src/hanna/features/dashboard/service.py, app/back/src/hanna/features/notifications/repository.py, app/back/src/hanna/features/notifications/router.py, app/back/src/hanna/features/notifications/service.py, app/back/src/hanna/main.py, app/back/tests/integration/test_notifications_api.py
  RN-008: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/commands/router.py, app/back/src/hanna/features/commands/service.py, app/back/src/hanna/features/permissions/repository.py, app/back/src/hanna/features/permissions/router.py, app/back/src/hanna/features/permissions/service.py, app/back/src/hanna/main.py, app/back/src/hanna/shared/exceptions.py, app/back/src/hanna/worker/sandbox.py, app/back/tests/integration/test_migrations.py, app/back/tests/integration/test_sandbox_commands.py, app/back/tests/integration/test_tools_api.py, app/back/tests/unit/test_permission_guard.py, app/front/tests/e2e/commands/unrestricted-command-blocked.spec.ts
  RN-009: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/chat/service.py, app/back/src/hanna/features/memory/service.py, app/back/src/hanna/inference/client.py, app/back/src/hanna/inference/embeddings.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_dashboard_api.py, app/back/tests/unit/test_inference_client.py
  RNF-001: app/back/tests/integration/test_auth_flow.py, app/back/tests/integration/test_migrations.py, app/back/tests/integration/test_session_required.py, app/back/tests/unit/test_auth_service.py, app/back/tests/unit/test_security.py, app/front/tests/e2e/auth/login-logout.spec.ts
  RNF-002: app/back/src/hanna/config/settings.py, app/back/src/hanna/features/commands/router.py, app/back/src/hanna/features/commands/service.py, app/back/src/hanna/main.py, app/back/src/hanna/worker/sandbox.py, app/back/tests/integration/test_sandbox_commands.py, app/front/tests/e2e/commands/unrestricted-command-blocked.spec.ts
  RNF-003: app/back/src/hanna/config/settings.py, app/back/src/hanna/serve.py, app/back/tests/unit/test_transport_encryption_and_backup.py
  RNF-004: app/back/src/hanna/config/settings.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_dashboard_api.py
  RNF-005: app/back/src/hanna/features/activities/repository.py, app/back/src/hanna/features/activities/router.py, app/back/src/hanna/features/activities/service.py, app/back/tests/integration/test_activities_api.py
informativo (sem marcador obrigatorio):
  RN-010
ok: marcadores consistentes com a specification
```

## 4. Justificativas de Não Aplicabilidade

| Item | Justificativa |
|------|---------------|
| RN-010 (sem marcador `SDD:` em código/teste) | A regra **decide pela ausência** de meta de latência mensurável no MVP (specification, decisão do Product Owner em 2026-12-06). Não há comportamento de código a testar; a meta será definida no Implementation Plan junto com a fixação do modelo no hardware de produção. Pendência condicionada registrada: benchmark na máquina-alvo (minipc) — ver `implementation-summary.md` §5.1 e `sources/benchmark-dev-2026-12-07.md` (desenvolvimento). |
| Marcador de UI no código frontend (`app/front/src`) | O frontend não possui lógica de requisito marcável separada da UI; a rastreabilidade da camada Web (REQ-001, AC-001, AC-014 etc.) é feita pelos specs e2e, que exercitam as rotas reais. Os specs e2e carregam os marcadores `SDD:` (ver seção 1). |

## 5. Pendências condicionais (não bloqueiam a rastreabilidade)

Registradas em `implementation-summary.md` §5; nenhuma impede o mapeamento
requisito→código→teste:

1. Benchmark na máquina-alvo (minipc) — RN-010/Q1 (TTFT ≤ 5 s, ≥ 10 tokens/s).
2. Seed da ferramenta `comando_local` na allowlist (fase de comandos reais).
3. Validação de segurança do desenho de sandbox (§8 do plano; bloqueia habilitar comando real, não a base).
4. E2E de turno real com llama-server (GGUFs em `./models`; hoje o e2e de chat usa SSE determinístico e o turno real é coberto por integração).
5. Tune HNSW (`m`, `ef_search`) — baixo impacto no MVP.

## 6. Evidências

- `docs/domains/hanna/mvp/implementation-summary.md` §1: gates executados em
  2026-12-07 — backend pytest **164/164 verdes** (unit + integração com
  testcontainers), cobertura **93%** (nenhum módulo < 80%), ruff/mypy
  strict/ESLint/tsc/next build limpos, Playwright e2e **11/11 verdes**,
  compose healthy com `GET /api/v1/health` ok.
- Saída completa do `check_traceability.py` (seção 3), exit code 0.
- Testes **executados** (não apenas criados): resultados acima vêm de execuções
  registradas no implementation-summary; a única alteração posterior é
  comentário em specs e2e (seção 1), sem impacto de comportamento.
- Checklist da entrega: `docs/domains/hanna/mvp/checklist.md`.

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-07 | Criação da matriz de rastreabilidade (15 REQ, 5 RNF, 10 RN, 26 AC); correção dos marcadores `SDD:` dos specs e2e; validador `check_traceability.py` consistente (exit 0). | SDD Validation Agent |
