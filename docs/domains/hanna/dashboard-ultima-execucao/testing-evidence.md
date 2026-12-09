# Evidências de teste — Dashboard: última execução dos agendamentos

- **Run:** `dashboard-ultima-execucao`
- **Data:** 2026-12-09
- **Escopo:** REQ-028, REQ-029, RNF-006, RNF-007, AC-041..043

## 1. Backend

| Verificação | Resultado |
|-------------|-----------|
| `pytest` (suíte completa) | **316/316** aprovados |
| `ruff check` / `ruff format --check` | limpos |
| `mypy` | `Success: no issues found in 149 source files` |

Testes novos em `tests/integration/test_dashboard_api.py`:

- `test_recent_schedule_runs_order_limit_and_coalesce` (AC-041/AC-042):
  7 execuções `CONCLUIDA` + 1 sem summary + 1 `FALHOU` → retorna exatamente
  as 5 mais recentes em ordem decrescente de `finished_at`, com resumo
  presente, título correto, FALHOU fora e `COALESCE` para string vazia;
- `test_service_degrades_gracefully_on_repository_failure` (AC-043/RNF-007):
  falha da consulta → `recent_schedule_runs == []` e demais seções intactas;
- `test_dashboard_five_elements` atualizado: contrato estrutural inclui
  `recent_schedule_runs` (default `[]`).

## 2. Frontend

| Verificação | Resultado |
|-------------|-----------|
| `npm run lint` (eslint) | limpo |
| `npx tsc --noEmit` | limpo |
| `npm run build` | build ok |

Schema zod com campo aditivo `recent_schedule_runs` com `default([])`
(tolerante a back sem o campo).

## 3. Verificação manual na stack (evidência V-04)

Stack Docker reconstruída (`api` + `front`). `GET /api/v1/dashboard`
retornou `recent_schedule_runs` com 5 itens, mais recentes primeiro,
incluindo resumos reais das execuções ("Análise BitCoin", "Teste a cada
5 minutos"). O card "Últimas execuções" renderiza título, resumo
(truncado com tooltip) e horário em pt-BR; clique navega para
`/schedules` (REQ-029). Estados vazio e de falha não derrubam as demais
seções (AC-043 — degradação graciosa já testada no backend; o card usa o
mesmo `DashboardSection` dos demais, com estado vazio padrão).

## 4. Observação de implementação

Durante os testes identificou-se que o codec jsonb do asyncpg serializa
`dict` automaticamente — passar string pré-serializada geraria string
JSON dupla (detectado via `jsonb_typeof`). O teste usa o dict diretamente
e a observação está comentada no código.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Evidências da suíte completa + verificação manual | Agente SDD |
