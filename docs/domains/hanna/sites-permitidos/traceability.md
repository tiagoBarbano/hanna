# Traceability — HANNA Sites Permitidos para Acesso Externo

> **Domínio:** `hanna` • **Feature:** `sites-permitidos`
> **Specification:** `docs/domains/hanna/sites-permitidos/specification.md` (aprovada — gate do run, aprovador Tiago Ventura, 2026-12-07; QO-008/009/010 respondidas pelo PO na mesma conversa)
> **Analysis:** `docs/domains/hanna/sites-permitidos/analysis.md` (aprovada)
> **Implementation Plan:** `docs/domains/hanna/sites-permitidos/implementation-plan.md` (aprovado)
> **Plan Validation:** `docs/domains/hanna/sites-permitidos/plan-validation.md` (aprovado com ressalvas — achados V-01 (baixa) e V-02/V-03/V-04 (informativos); V-01 resolvido na implementação, V-02 tratado na seção 4 desta matriz)
> **Run SDD:** `docs/plan/sdd-runs/sites-permitidos.json`
>
> `traceability.completed` no run exige matriz atualizada e checklist
> preenchido, ou justificativas para itens não aplicáveis.

---

## 0. Fontes originais

Arquivos preservados em `docs/domains/hanna/sites-permitidos/sources/`:

| Fonte | Uso |
|-------|-----|
| `sources/requisito-bruto.md` — conversa do Product Owner (Tiago Ventura) com o assistente SDD em 2026-12-07, após a entrega de `agendamentos-tarefas` | Base de REQ-022 a REQ-027, RN-015 a RN-019 e RNF-005. Citações literais do escopo: "gostaria q esse agendamente pudesse acessar a internet sem selecionar o site." e "Poderia existir um lugar para cadastrar os sites permitidos." |

Fontes complementares referenciadas pela specification (não recriadas aqui):
`docs/domains/hanna/mvp/specification.md` (MVP vigente — RN-006/RN-008/RNF-003/RNF-004 e matriz própria),
`docs/domains/hanna/agendamentos-tarefas/specification.md` (opt-in duplo,
divulgação auditada e gateway externo vigentes) e os artefatos deste run
(analysis, implementation-plan, plan-validation).

## 1. Método

1. Marcadores `SDD:` no código de implementação e nos testes, conforme
   `sdd/core/lifecycle.md` (seção "Marcadores de Rastreabilidade"): código
   marca `REQ-###`/`RN-###`/`RNF-###`; testes marcam `AC-###` e o `REQ-###`
   relacionado.
2. Cruzamento automatizado dos marcadores com a specification:

   ```bash
   python3 sdd/scripts/check_traceability.py \
     docs/domains/hanna/sites-permitidos/specification.md \
     app/back/src app/back/tests app/front/src app/front/tests
   ```

3. Matriz abaixo derivada da semente impressa pelo validador, expandida com
   os arquivos de UI (frontend) e com a classificação unit/integração/e2e.

**Resultado do validador (2026-12-08, execução desta etapa):** o validador
processa **uma specification por vez**. Contra esta specification, os IDs
REQ-022 a REQ-027, RN-015 a RN-019, AC-035 a AC-040 e RNF-005 **todos
possuem marcadores** na semente impressa (18 linhas, seção 3) e **nenhum erro
foi reportado para estes IDs**; o exit code foi 1 exclusivamente por 67 erros
`marcador desconhecido` referentes a IDs das specifications `mvp` e
`agendamentos-tarefas` (AC-001 a AC-034, REQ-001 a REQ-021, RN-001 a RN-013,
RNF-001/RNF-002) marcados em código compartilhado entre features — ruído
esperado do cruzamento uma-especie-contra-todo-o-código, registrado na seção 3
e na divergência 1 abaixo.

### Correções de marcadores aplicadas nesta etapa (apenas comentários, sem mudança de comportamento)

O validador não reportou erro para os IDs desta feature, mas a inspeção
encontrou implementações desta feature sem marcador `SDD:` nos pontos onde os
IDs são citados apenas em prosa. Corrigido (somente comentários; `tsc
--noEmit` e e2e reexecutados após as correções, seção 6):

| Arquivo | Correção |
|---------|----------|
| `app/front/src/features/external-sites/external-sites-view.tsx` | adicionado `SDD: REQ-022, REQ-023, REQ-027, AC-035, AC-036` (implementação da UI — REQ-027 não estava marcada) |
| `app/front/tests/e2e/external-sites/sites-manage.spec.ts` | acrescido `REQ-027` ao marcador (o spec exercita a seção web — REQ-027) |
| `app/front/src/features/schedules/schedules-view.tsx` | adicionado `SDD: REQ-025, REQ-026` no ponto do provider `"site"` |
| `app/front/src/features/schedules/schedules.api.ts` | adicionado `SDD: REQ-025, REQ-026` no cabeçalho (provider `"site"`) |
| `app/front/src/lib/http/client.ts` | adicionado `SDD: REQ-027` no campo `ApiError.code` (código de erro estável para feedback da UI) |
| `app/back/src/hanna/features/schedules/dto/models.py` | marcado `SDD: REQ-025` na adição do `"site"` ao enum |
| `app/back/src/hanna/features/schedules/repository.py` | marcado `SDD: REQ-025` na adição do `"site"` a `EXTERNAL_PROVIDERS` |
| `app/back/src/hanna/features/external_sites/dto/models.py` | adicionado marcador de módulo `SDD: REQ-022, REQ-023` |
| `app/back/src/hanna/features/external_sites/dependencies.py` | adicionado marcador de módulo `SDD: RN-015` (RN-014) |

### Divergências encontradas nesta etapa

1. **Validador uma-especie-contra-código compartilhado (observação, não
   defeito desta feature):** `check_traceability.py` reprova marcadores de
   outra feature ao validar qualquer uma das specifications (67 erros com a
   spec desta feature; comportamento simétrico contra as specs do MVP e de
   `agendamentos-tarefas`). Não há como satisfazer todas as executions
   simultaneamente sem alterar marcadores de outra feature (fora de escopo).
   A cobertura dos IDs desta feature está confirmada na semente (seção 3) e
   na matriz.
2. **Colisão de ID `RNF-005` entre specifications (observação):** `RNF-005`
   existe na specification do MVP (observabilidade/auditoria de operações) e
   nesta specification (bloqueio SSRF pelo IP resolvido no momento da
   requisição — "RNF-005 (novo)"). O código marca `RNF-005` nos dois sentidos
   (`features/activities/*` → auditoria do MVP; `integrations/ssrf.py` e
   `integrations/external.py` → SSRF desta feature). Como o validador
   processa uma specification por vez, nenhum dos sentidos é detectável como
   colisão; registrado como observação de numeração entre features, sem ação
   nesta etapa (a resolução de IDs pertence ao processo documental das
   demais entregas).
3. **`test_schedule_runs_uniqueness_constraint` depende de ordem de execução
   (pré-existente, não causado por esta feature):** executado
   isoladamente (`pytest tests/integration/test_migrations.py
   tests/integration/test_session_required.py`), falha com `TypeError` na
   linha 78 porque o `INSERT ... SELECT id FROM users LIMIT 1` não insere
   nenhuma linha quando o banco session-scoped ainda não tem usuário (a
   fixture não semeia usuários; o teste depende de resíduo de testes
   anteriores). Na suíte completa passa (148 passed, seção 6). A V012 não
   toca `users` nem o insert de `schedules` (a falha é `row is None`, não
   violação de constraint) — mesma classe de higiene de testes já registrada
   na seção 1.2 da matriz de `agendamentos-tarefas` (estado residual no banco
   de sessão). Encaminhado à etapa `codeReview` (seção 5).

## 2. Matriz Requisito → Implementação → Testes

Status: `concluido` = implementado e coberto por teste(s) (evidências de
execução na seção 6). Caminhos abreviados: `back/` = `app/back/src/hanna/`,
`front/` = `app/front/src/`, `bt/` = `app/back/tests/`, `et/` =
`app/front/tests/e2e/`.

### 2.1 Requisitos Funcionais

| Requisito | Critério(s) | Código | Testes | Status |
|-----------|-------------|--------|--------|--------|
| REQ-022 (cadastro de site permitido: nome + URL `https://`) | AC-035 | `back/features/external_sites/{router,service,repository,dto/models}.py`; migration `V012__external_sites.sql`; `front/features/external-sites/{external-sites-view,external-sites.api}.ts`; `front/app/(shell)/external-sites/page.tsx`; `front/components/shell/nav-items.ts` | unit: `bt/unit/test_external_sites_service.py`; integração: `bt/integration/test_external_sites_api.py`, `bt/integration/test_migrations.py`, `bt/integration/test_session_required.py`; e2e: `et/external-sites/sites-manage.spec.ts` | concluido |
| REQ-023 (listar, desativar/reativar e remover sites permitidos) | AC-035, AC-036 | `back/features/external_sites/{router,service,repository}.py`; `front/features/external-sites/external-sites-view.tsx` | unit: `bt/unit/test_external_sites_service.py`; integração: `bt/integration/test_external_sites_api.py`; e2e: `et/external-sites/sites-manage.spec.ts` | concluido |
| REQ-024 (recusar 422 cadastro/edição com host restrito ou URL não-`https`) | AC-036 | `back/integrations/ssrf.py` (guarda compartilhada: normalização estrita + resolução DNS injetável + IPs `is_global`); `back/features/external_sites/service.py` (validação no cadastro e revalidação na edição) | unit: `bt/unit/test_ssrf_guard.py`, `bt/unit/test_external_sites_service.py`; integração: `bt/integration/test_external_sites_api.py`; e2e: `et/external-sites/sites-manage.spec.ts` | concluido |
| REQ-025 (agendamento configura acesso externo a site permitido; opt-in duplo + divulgação) | AC-037, AC-038 | `back/integrations/external.py` (provider `site` + `SiteResolver`); `back/features/schedules/{service,repository,dto/models}.py` (validação de `site_id` na allowlist); `back/main.py` e `back/worker/__main__.py` (composição do adapter); migration V012 (enum `site`); `front/features/schedules/{schedules-view,schedules.api}.ts` | unit: `bt/unit/test_external_gateway_fetch.py`; integração: `bt/integration/test_schedule_external_site_flow.py`, `bt/integration/test_migrations.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| REQ-026 (bloquear acesso a site não permitido/desativado/removido — auditado, sem rede) | AC-039 | `back/integrations/external.py` (`_fetch_site`: motivos `site_not_found`, `site_disabled`, `ssrf_blocked`; política antes de qualquer lookup) | unit: `bt/unit/test_external_gateway_fetch.py`; integração: `bt/integration/test_schedule_external_site_flow.py`; e2e: `et/schedules/schedule-manage.spec.ts` | concluido |
| REQ-027 (gerenciamento na interface web — seção própria, feedback de erros) | AC-035, AC-036 | `front/features/external-sites/external-sites-view.tsx` (mensagens amigáveis por code de erro); `front/features/external-sites/external-sites.api.ts`; `front/lib/http/client.ts` (`ApiError.code`); `front/app/(shell)/external-sites/page.tsx`; `front/components/shell/nav-items.ts` | e2e: `et/external-sites/sites-manage.spec.ts` (caminho feliz + erro 422 exibido) | concluido |

### 2.2 Regras de Negócio

| Regra | Cobertura | Código | Testes | Status |
|-------|-----------|--------|--------|--------|
| RN-015 (somente usuário autenticado gerencia a allowlist) | AC-040 | `back/features/external_sites/router.py` (`AuthMiddleware`); `back/features/external_sites/dependencies.py` | integração: `bt/integration/test_external_sites_api.py` (`test_routes_require_session`), `bt/integration/test_session_required.py` | concluido |
| RN-016 (opt-in duplo estendido: `HANNA_EXTERNAL_ENABLED` **e** site ativo na execução) | AC-037 | `back/integrations/external.py` (política avaliada antes de qualquer lookup/rede); `back/main.py` | unit: `bt/unit/test_external_gateway_fetch.py` (`test_site_blocked_without_opt_in`); integração: `bt/integration/test_schedule_external_site_flow.py` | concluido |
| RN-017 (divulgação auditada antes/depois, sem corpo de resposta) | AC-038 | `back/integrations/external.py` (`ExternalDataUsed`/`ExternalDataBlocked` estendidos com `site_id`/host, sem corpo — Q-T07); `back/main.py` | unit: `bt/unit/test_external_gateway_fetch.py` (`test_success_discloses_request_and_response_without_body`); integração: `bt/integration/test_schedule_external_site_flow.py` (`test_run_fetches_allowed_site_with_disclosure`) | concluido |
| RN-018 (allowlist single-user; entidades com `user_id`) | — (estrutura) | `back/features/external_sites/repository.py` (scoping por usuário); migration `V012__external_sites.sql` (`user_id UUID NOT NULL REFERENCES users`); `front/features/external-sites/external-sites.api.ts` | unit: `bt/unit/test_external_sites_service.py` (`test_update_scoped_by_user`, `test_delete_scoped_by_user`); integração: `bt/integration/test_external_sites_api.py`, `bt/integration/test_migrations.py` (`test_external_sites_have_user_id_fk`) | concluido |
| RN-019 (remoção/desativação não apaga histórico; execuções futuras deixam de usar o site) | AC-039 | `back/features/external_sites/{repository,service,router}.py` (remoção física sem FK em `schedules`); migration V012; `back/integrations/external.py` (bloqueio `site_not_found`/`site_disabled` na execução) | unit: `bt/unit/test_external_sites_service.py` (`test_delete_removes_site`); integração: `bt/integration/test_external_sites_api.py` (`test_delete_removes_site`), `bt/integration/test_schedule_external_site_flow.py` (`test_disabled_site_run_fails_without_egress`, `test_deleted_site_run_fails_without_egress`), `bt/integration/test_migrations.py` | concluido |
| RN-006/RN-012/RN-014 (herdadas do MVP/`agendamentos-tarefas`) | — (invariantes) | `user_id NOT NULL` desde o início (V012, mesmo padrão da V011); sem novo ponto de criação de agendamento | integração: `bt/integration/test_migrations.py`; regressão: `bt/integration/test_schedule_no_autonomous_creation.py` (verde na suíte completa, seção 6) | concluido (herdado) |

RN-007 (notificações exclusivamente in-app) e RN-008 (comando local =
operação protegida) são **não aplicáveis/inalterados** nesta feature —
justificativa na seção 4 (achado V-02 da plan-validation).

RNF: `RNF-005` (novo nesta specification — SSRF pelo IP resolvido no momento
da requisição) está coberto por `back/integrations/ssrf.py` +
`back/integrations/external.py` (revalidação pré-GET), com testes em
`bt/unit/test_ssrf_guard.py` e `bt/unit/test_external_gateway_fetch.py`
(`test_ssrf_blocked_before_get`). Os RNFs herdados `RNF-003` (TLS: `https://`
obrigatório na normalização — REQ-024/RNF-005) e `RNF-004` (controle/divulgação
de envio externo — gateway estendido, marcado em `back/integrations/external.py`)
permanecem rastreados nas matrizes das features de origem (`mvp`,
`agendamentos-tarefas`); o comportamento vigente foi verificado e estendido sem
regressão (suíte completa, seção 6).

### 2.3 Critérios de Aceite

| Critério | Requisito(s) | Testes | Status |
|----------|--------------|--------|--------|
| AC-035 | REQ-022, REQ-023, REQ-027 | integração: `bt/integration/test_external_sites_api.py` (`test_create_persists_and_lists`, `test_create_normalizes_url`), `bt/integration/test_schedule_external_site_flow.py`; unit: `bt/unit/test_external_sites_service.py` (`test_valid_https_url_is_normalized_and_persisted`); e2e: `et/external-sites/sites-manage.spec.ts` | concluido |
| AC-036 | REQ-024 | unit: `bt/unit/test_ssrf_guard.py` (16 testes: normalização, portas, schemes, credenciais, fragmento, IPs não-globais, resolução mista), `bt/unit/test_external_sites_service.py` (`test_http_url_rejected`, `test_non_default_port_rejected`, `test_forbidden_hosts_rejected`, `test_unresolvable_host_rejected`, `test_credentials_and_fragment_rejected`); integração: `bt/integration/test_external_sites_api.py` (`test_create_rejects_http_url`, `test_create_rejects_forbidden_hosts`, `test_update_rename_and_url_revalidation`); e2e: `et/external-sites/sites-manage.spec.ts` (`deve exibir erro de validação para URL http://`) | concluido |
| AC-037 | REQ-025, RN-016 | unit: `bt/unit/test_external_gateway_fetch.py` (`test_site_blocked_without_opt_in`, `test_success_discloses_request_and_response_without_body`); integração: `bt/integration/test_schedule_external_site_flow.py` (`test_create_with_site_from_allowlist_succeeds`, `test_run_fetches_allowed_site_with_disclosure`); e2e: `et/schedules/schedule-manage.spec.ts` (`deve criar agendamento com acesso externo via site permitido`) | concluido |
| AC-038 | REQ-025, RN-017 | unit: `bt/unit/test_external_gateway_fetch.py` (`test_success_discloses_request_and_response_without_body`); integração: `bt/integration/test_schedule_external_site_flow.py` (`test_run_fetches_allowed_site_with_disclosure` — divulgação antes/depois + `external_used=True`) | concluido |
| AC-039 | REQ-026, RN-019 | unit: `bt/unit/test_external_gateway_fetch.py` (`test_site_missing_or_invalid_id_blocked`, `test_site_not_in_allowlist_blocked`, `test_disabled_site_blocked`, `test_ssrf_blocked_before_get`); integração: `bt/integration/test_schedule_external_site_flow.py` (`test_disabled_site_run_fails_without_egress`, `test_deleted_site_run_fails_without_egress`); e2e: `et/schedules/schedule-manage.spec.ts` (remoção do site com agendamento existente) | concluido |
| AC-040 | RN-015 | integração: `bt/integration/test_external_sites_api.py` (`test_routes_require_session`), `bt/integration/test_session_required.py` (`test_session_required_on_all_routes`, `test_expired_session_returns_401`, `test_revoked_session_returns_401`) | concluido |

Cobertura: **6/6 REQ** (REQ-022 a REQ-027), **5/5 RN** (RN-015 a RN-019),
**6/6 AC** (AC-035 a AC-040) e **RNF-005** com marcador e com ao menos um
teste mapeado. Todo REQ funcional tem ao menos um teste; todo AC tem teste
mapeado. Nenhuma evidência foi inventada: todos os testes listados existem no
repositório e os executados (ou, para os marcados como regressão, executados
dentro da suíte completa) estão na seção 6.

## 3. Saída do `check_traceability.py` (evidência)

Executado em 2026-12-08 (após as correções de marcadores da seção 1).
Extraído o trecho da semente correspondente aos IDs desta feature (o texto
completo acrescenta os IDs das outras specifications, que geram os erros
`marcador desconhecido` observados na seção 1):

```text
$ python3 sdd/scripts/check_traceability.py \
    docs/domains/hanna/sites-permitidos/specification.md \
    app/back/src app/back/tests app/front/src app/front/tests
semente da matriz (traceability.md):
  AC-035: app/back/src/hanna/features/external_sites/router.py, app/back/src/hanna/features/external_sites/service.py, app/back/tests/integration/test_external_sites_api.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_sites_service.py, app/front/src/features/external-sites/external-sites-view.tsx, app/front/src/features/external-sites/external-sites.api.ts, app/front/tests/e2e/external-sites/sites-manage.spec.ts
  AC-036: app/back/src/hanna/features/external_sites/router.py, app/back/src/hanna/features/external_sites/service.py, app/back/tests/integration/test_external_sites_api.py, app/back/tests/unit/test_external_sites_service.py, app/back/tests/unit/test_ssrf_guard.py, app/front/src/features/external-sites/external-sites-view.tsx, app/front/src/features/external-sites/external-sites.api.ts, app/front/tests/e2e/external-sites/sites-manage.spec.ts
  AC-037: app/back/src/hanna/integrations/external.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py
  AC-038: app/back/src/hanna/integrations/external.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py
  AC-039: app/back/src/hanna/integrations/external.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py
  AC-040: app/back/src/hanna/features/external_sites/router.py, app/back/tests/integration/test_external_sites_api.py, app/back/tests/integration/test_session_required.py, app/front/src/features/external-sites/external-sites.api.ts
  REQ-022: app/back/src/hanna/features/external_sites/dto/models.py, app/back/src/hanna/features/external_sites/repository.py, app/back/src/hanna/features/external_sites/router.py, app/back/src/hanna/features/external_sites/service.py, app/back/src/hanna/migrations/versions/sql/V012__external_sites.sql, app/back/tests/fixtures/fakes.py, app/back/tests/integration/test_external_sites_api.py, app/back/tests/integration/test_migrations.py, app/back/tests/integration/test_session_required.py, app/back/tests/unit/test_external_sites_service.py, app/front/src/components/shell/nav-items.ts, app/front/src/features/external-sites/external-sites-view.tsx, app/front/src/features/external-sites/external-sites.api.ts, app/front/tests/e2e/external-sites/sites-manage.spec.ts
  REQ-023: app/back/src/hanna/features/external_sites/dto/models.py, app/back/src/hanna/features/external_sites/repository.py, app/back/src/hanna/features/external_sites/router.py, app/back/src/hanna/features/external_sites/service.py, app/back/src/hanna/migrations/versions/sql/V012__external_sites.sql, app/back/tests/integration/test_external_sites_api.py, app/back/tests/unit/test_external_sites_service.py, app/front/src/features/external-sites/external-sites-view.tsx, app/front/src/features/external-sites/external-sites.api.ts, app/front/tests/e2e/external-sites/sites-manage.spec.ts
  REQ-024: app/back/src/hanna/features/external_sites/router.py, app/back/src/hanna/features/external_sites/service.py, app/back/src/hanna/integrations/ssrf.py, app/back/tests/fixtures/fakes.py, app/back/tests/integration/test_external_sites_api.py, app/back/tests/unit/test_external_sites_service.py, app/back/tests/unit/test_ssrf_guard.py, app/front/src/features/external-sites/external-sites.api.ts, app/front/tests/e2e/external-sites/sites-manage.spec.ts
  REQ-025: app/back/src/hanna/features/schedules/dto/models.py, app/back/src/hanna/features/schedules/repository.py, app/back/src/hanna/features/schedules/service.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/src/hanna/migrations/versions/sql/V012__external_sites.sql, app/back/src/hanna/worker/__main__.py, app/back/tests/integration/test_migrations.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py, app/front/src/features/schedules/schedules-view.tsx, app/front/src/features/schedules/schedules.api.ts
  REQ-026: app/back/src/hanna/integrations/external.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py, app/front/src/features/schedules/schedules-view.tsx, app/front/src/features/schedules/schedules.api.ts
  REQ-027: app/back/src/hanna/integrations/external.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py, app/front/src/features/external-sites/external-sites-view.tsx, app/front/src/lib/http/client.ts, app/front/tests/e2e/external-sites/sites-manage.spec.ts
  RN-015: app/back/src/hanna/features/external_sites/dependencies.py, app/back/src/hanna/features/external_sites/router.py, app/back/tests/integration/test_external_sites_api.py
  RN-016: app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py
  RN-017: app/back/src/hanna/integrations/external.py, app/back/src/hanna/main.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py
  RN-018: app/back/src/hanna/features/external_sites/repository.py, app/back/src/hanna/migrations/versions/sql/V012__external_sites.sql, app/back/tests/integration/test_external_sites_api.py, app/back/tests/integration/test_migrations.py, app/back/tests/unit/test_external_sites_service.py, app/front/src/features/external-sites/external-sites.api.ts
  RN-019: app/back/src/hanna/features/external_sites/repository.py, app/back/src/hanna/features/external_sites/router.py, app/back/src/hanna/features/external_sites/service.py, app/back/src/hanna/migrations/versions/sql/V012__external_sites.sql, app/back/tests/integration/test_external_sites_api.py, app/back/tests/integration/test_migrations.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_sites_service.py
  RNF-005: app/back/src/hanna/features/activities/repository.py, app/back/src/hanna/features/activities/router.py, app/back/src/hanna/features/activities/service.py, app/back/src/hanna/integrations/external.py, app/back/src/hanna/integrations/ssrf.py, app/back/src/hanna/main.py, app/back/tests/fixtures/fakes.py, app/back/tests/integration/test_activities_api.py, app/back/tests/integration/test_schedule_external_site_flow.py, app/back/tests/unit/test_external_gateway_fetch.py, app/back/tests/unit/test_ssrf_guard.py
[... demais linhas da semente: IDs das specifications mvp/agendamentos-tarefas ...]
erro: marcador desconhecido: AC-001 em app/front/tests/e2e/auth/login-logout.spec.ts
[... 66 erros análogos, todos referentes a IDs AC-001..AC-034 / REQ-001..REQ-021 / RN-001..RN-013 / RNF-001..RNF-002 das specifications mvp/agendamentos-tarefas ...]
reprovado: 67 erro(s)   (exit code 1 — somente por IDs de outras features; nenhum erro nos IDs REQ-022..027, RN-015..019, AC-035..040, RNF-005)
```

Observação: o marcador `RNF-005` em `features/activities/*` referencia o
`RNF-005` da specification do MVP (observabilidade/auditoria); nesta
especification `RNF-005` é o requisito SSRF. Como o validador processa uma
specification por vez, o ID é aceito em ambos os contextos (divergência 2 da
seção 1).

## 4. Justificativas de Não Aplicabilidade

| Item | Justificativa |
|------|---------------|
| RN-007 (notificações exclusivamente in-app) — **não aplicável/inalterado** (achado V-02 da plan-validation) | A feature não altera notificações: nenhum adaptador de canal novo, nenhum endpoint/evento novo além de `/api/v1/external-sites` e do fluxo do gateway (plano §1.4 declara "notificações: inalterados"; §6 não lista arquivos de notificações). O comportamento permanece coberto pelos testes do MVP marcados RN-007/AC-023 (`bt/integration/test_notifications_api.py`), verdes na suíte completa (seção 6). O plano não citava o ID por escrito; esta matriz registra o ID como exigido pelo V-02. |
| RN-008 (comando local = operação protegida) — **não aplicável/inalterado** (achado V-02 da plan-validation) | A feature não toca o fluxo `comando_local`: `CommandService`/approvals permanecem inalterados (plano §1.4/§6). Os testes do MVP marcados RN-008 (`bt/integration/test_sandbox_commands.py`, `bt/integration/test_tools_api.py`, `bt/unit/test_permission_guard.py`, `et/commands/unrestricted-command-blocked.spec.ts`) permanecem verdes na suíte completa (seção 6). |
| RNFs novos além de RNF-005 | A specification (seção 7) define um único RNF novo (RNF-005, coberto na seção 2.2); RNF-003/RNF-004 são herdados e permanecem rastreados nas matrizes de origem. |
| Marcador `SDD:` em `front/app/(shell)/external-sites/page.tsx` | Página do grupo `(shell)` sem regra de negócio (mesmo padrão da seção 4 das matrizes de `mvp` e `agendamentos-tarefas`); a camada Web é exercitada por `et/external-sites/sites-manage.spec.ts`, que carrega os marcadores. |

## 5. Pendências (não bloqueiam a rastreabilidade)

1. **Higiene de testes (divergência 3 da seção 1):** remover a dependência de
   ordem de `test_schedule_runs_uniqueness_constraint` (semear usuário no
   fixture ou tornar o insert independente de resíduo). Encaminhado à etapa
   `codeReview`; é pré-existente (herdado de `agendamentos-tarefas`/MVP), não
   causado por esta feature.
2. **Janela de DNS rebinding (V-03, aceito como limitação conhecida):** a
   revalidação SSRF pré-GET não elimina a janela entre a resolução validada e
   o connect (o httpx resolve novamente). O plano registra o pin por
   transporte como evolução futura condicionada à revisão independente
   (Etapa 7). Sem ação nesta etapa.
3. **Questões herdadas de outras entregas:** QO-002/003/005/006/007 e
   F-01/F-02 (runs `hanna-escopo-produto`/`hanna-agendamentos-tarefas`)
   seguem abertas e fora do escopo desta feature; nenhuma bloqueia o
   mapeamento desta matriz. As QOs desta feature (QO-008/009/010) foram
   respondidas pelo PO em 2026-12-07 (specification, seção 18).

## 6. Evidências

Testes **executados** nesta etapa (2026-12-08, não apenas criados; backend em
`app/back` com `.venv` + testcontainers Docker; frontend em `app/front` com a
pilha docker compose no ar):

- Unit (feature): `pytest tests/unit/test_ssrf_guard.py
  tests/unit/test_external_sites_service.py
  tests/unit/test_external_gateway_fetch.py` → **61 passed**.
- Unit (suíte completa): `pytest tests/unit` → **166 passed**.
- Integração (feature): `pytest tests/integration/test_external_sites_api.py
  tests/integration/test_schedule_external_site_flow.py` → **25 passed**.
- Integração (feature + migrations/sessão): `pytest
  tests/integration/test_migrations.py tests/integration/test_session_required.py`
  → **21 passed, 1 failed** — a falha é `test_schedule_runs_uniqueness_constraint`
  (divergência 3 da seção 1: dependência de ordem, pré-existente; nenhum teste
  dos ACs desta feature falhou).
- Integração (suíte completa): `pytest tests/integration` → **148 passed**
  (inclui as regressões RN-007/RN-008/RN-012 citadas na seção 4 e o teste da
  divergência 3, que passa neste contexto).
- E2E: `npx playwright test tests/e2e/external-sites/sites-manage.spec.ts
  tests/e2e/schedules/schedule-manage.spec.ts` → **8 passed** (setup de
  autenticação + 2 specs de sites-permitidos + 5 specs de agendamentos,
  incluindo "criar agendamento com acesso externo via site permitido" e "deve
  exibir erro de validação para URL http://").
- Typecheck frontend: `npm run typecheck` (`tsc --noEmit`) → sem erros (após
  as correções de marcadores da seção 1).
- Fonte original: `docs/domains/hanna/sites-permitidos/sources/requisito-bruto.md`
  existe e é referenciado pela specification e por esta matriz.
- Semente do `check_traceability.py` (seção 3).

## 7. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-08 | Criação da matriz de rastreabilidade (6 REQ, 5 RN + herdadas, 6 AC, RNF-005); correções de marcadores `SDD:` (apenas comentários, 9 arquivos — seção 1); execução das evidências de teste (unit 61/166, integração 25/148, e2e 8); registro das divergências observadas (validador uma-especie-contra-código; colisão de ID RNF-005; dependência de ordem em teste pré-existente) e do RN-007/RN-008 como não aplicáveis (V-02). | SDD Validation Agent (agente SDD) |