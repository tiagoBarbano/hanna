# Traceability — Navegação agrupada e seleção de agente/modelo no chat

> **Domínio:** `hanna` • **Feature:** `ux-navegacao-selecao-modelo`
> **Specification:** `docs/domains/hanna/ux-navegacao-selecao-modelo/specification.md`
> **Implementation Plan:** `docs/domains/hanna/ux-navegacao-selecao-modelo/implementation-plan.md`
> **Run SDD:** `docs/plan/sdd-runs/ux-navegacao-selecao-modelo.json`

---

## 1. Matriz Requisito -> Implementação -> Testes

| Requisito | Critério | Código | Testes | Status |
|-----------|----------|--------|--------|--------|
| REQ-071 (menu em seções) | AC-085 | `app/front/src/components/shell/nav-items.ts` (SHELL_NAV_SECTIONS), `sidebar-content.tsx`, `app-shell.tsx` | `app/front/tests/e2e/models/models-manage.spec.ts` (gating/estrutura) | `concluido` |
| REQ-072 (cadastro de modelo) | AC-086 | `app/back/src/hanna/features/models/` (service, router, dto), migration `V015__models.sql` | `app/back/tests/integration/test_models_api.py` (AC-086) | `concluido` |
| REQ-073 (listar/editar/remover/padrão/contagem) | AC-086, AC-093, AC-094, AC-095 | `app/back/src/hanna/features/models/service.py` (invariantes RN-030/031/032), `router.py` | `app/back/tests/integration/test_models_api.py`; `app/back/tests/unit/test_models_service.py`; e2e `models-manage.spec.ts` | `concluido` |
| RNF-017/RNF-018 (segredo fora de logs/auditoria/UI) | AC-087 | `app/back/src/hanna/shared/vault.py`, `features/models/` (redação), auditoria | `app/back/tests/unit/test_models_vault.py`; `test_models_api.py` (AC-087/095) | `concluido` |
| RN-034 (opt-in não-loopback em cadastro/seleção) | AC-088 | `app/back/src/hanna/features/models/service.py` (reuso `validate_loopback_url`), `inference/` | `app/back/tests/integration/test_models_api.py`; `app/back/tests/unit/test_models_service.py` (AC-088) | `concluido` |
| REQ-074 (seletor de modelo por conversa) | AC-089 | `app/back/src/hanna/features/conversations/` (PATCH seleção), `app/front/src/features/chat/chat-view.tsx` | `app/back/tests/integration/test_chat_model_selection_flow.py`; `app/back/tests/unit/test_inference_factory.py` (AC-089) | `concluido` |
| REQ-075 (fallback p/ padrão; marcação de padrão) | AC-090 | `features/models/service.py` (padrão único), resolver | `test_models_api.py`; `test_models_seed.py`; `test_chat_model_selection_flow.py` (AC-090) | `concluido` |
| REQ-076 (seletor de agente/persona) | AC-091 | `conversations/` (agent_id), `chat/service.py` (persona no TurnContext), front chat | `test_chat_model_selection_flow.py` (AC-091) | `concluido` |
| RN-035 (persona não altera permissões) | AC-092 | `chat/service.py` + fluxo de propostas inalterado | `test_chat_model_selection_flow.py` (AC-092) | `concluido` |
| REQ-078/RN-032 (remoção de modelo em uso → default) | AC-093 | `features/models/service.py` (realocação transacional) | `test_models_api.py`; e2e `models-manage.spec.ts` (AC-093/094) | `concluido` |
| RN-031 (bloquear remoção do padrão) | AC-094 | `features/models/service.py` | `test_models_api.py`; e2e `models-manage.spec.ts` | `concluido` |
| REQ-079 (presets + adaptadores) | AC-096, AC-098 | `features/models/presets.py`; `inference/adapters/` (genérico + Anthropic); `inference/factory.py` | `app/back/tests/unit/test_models_presets.py` (AC-096); `app/back/tests/unit/test_inference_adapter_anthropic.py` (AC-098); `test_inference_factory.py` | `concluido` |
| REQ-080/RNF-019/RN-037 (device flow Copilot; token seguro; reconectar) | AC-097 | `features/models/` (device flow: endpoints, state machine em memória, token por linha de modelo, RN-037 no adaptador genérico) | `app/back/tests/unit/test_models_device_flow.py`; `app/back/tests/integration/test_models_device_flow_api.py`; `test_chat_model_selection_flow.py` (lifecycle de token); e2e `models-manage.spec.ts` (gating AC-097) | `concluido` |
| RN-030 (padrão único) | AC-090 | `features/models/service.py` (índice parcial + `FOR UPDATE`) | `test_models_api.py`; `test_models_service.py` | `concluido` |
| RN-033 (modelo da conversa nas inferências auxiliares) | AC-089 (DERIVED) | `chat/service.py`, `chat/proposals.py`, `chat/consult_runner.py`, `worker/__main__.py` (resolver) | `test_chat_model_selection_flow.py`; `test_worker_composition.py`; `test_chat_proposals_flow.py` | `concluido` |
| RN-036 (adaptadores por contrato) | AC-098 | `inference/adapters/` | `test_inference_adapter_anthropic.py`; `test_inference_factory.py` | `concluido` |
| QO-001 (seed do modelo de ambiente) | AC-090 | `features/models/` (seed idempotente no boot) | `app/back/tests/integration/test_models_seed.py` | `concluido` |
| QO-002 (teste de conexão) | AC-086 | `features/models/service.py` (test_connection) | `test_models_api.py`; `test_models_service.py` | `concluido` |

## 2. Checklist da Entrega

- [x] Escopo implementado conforme specification aprovada (marcos 1–11 do plano §7; commits `9b4f323..fd08732`)
- [x] Critérios de aceite cobertos por testes (matriz acima; AC-085..098)
- [x] Standards aplicáveis verificados (backend: ruff/mypy limpos; front: tsc/eslint limpos; migrations seguem V0xx; testes na pirâmide do repo)
- [x] Segurança, observabilidade e operação consideradas (vault dedicado `HANNA_MODELS_CREDENTIAL_KEY`; auditoria sem segredos RNF-017..019; opt-ins fail-closed `HANNA_COPILOT_DEVICE_FLOW_ENABLED`/RN-034; health checks)
- [x] Documentação atualizada (spec §19, este arquivo, plano §9, `.env.example`)
- [ ] Revisão independente pré-PR realizada em contexto novo (etapa `codeReview`)

## 3. Justificativas de Não Aplicabilidade

| Item | Justificativa |
|------|---------------|
| Teste de concorrência RN-030/AC-094 (testcontainers) | Não implementado (achado R-1 da revisão independente): o invariante de padrão único é coberto por índice único parcial + `FOR UPDATE` com testes unit/integração em `test_models_api.py`/`test_models_service.py`; teste de concorrência real fica como evolução registrada. |
| Remoção do último modelo (achado R-2) | `resolvida` no gate `codeReview`: decisão do dono = bloquear remoção do último modelo (`last_model_in_use`, RN-031); implementado em `features/models/service.py` com teste `test_delete_last_model_blocked`. |

## 4. Evidências

- Backend: `app/back/.venv/bin/python -m pytest -q` → **707 passed** (confirmado pelo orquestrador em `fd08732`); `ruff check .` e `mypy` limpos.
- Front: `tsc --noEmit`, `eslint` limpos; Playwright `--workers=1` → **37 passed** (36 baseline + gating AC-097).
- Docker: `api` healthy, `worker`/`front` up; `GET /api/v1/health` → `{"status":"ok"}`; `/models` HTTP 200 (confirmado pelo orquestrador).
- Commits por marco: `9b4f323`, `cdb40c3`, `92a8bd3`, `a0d932e`, `508b735`, `004d9e8`, `a414ab9`, `b736dfe`, `fd08732`.
- Relatorio de validação do plano: `reviews/ux-navegacao-selecao-modelo-plan-validation.md`.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-12 | Matriz inicial a partir dos marcadores SDD: do código e das suítes executadas em `fd08732` | Agente SDD (Traceability) |
