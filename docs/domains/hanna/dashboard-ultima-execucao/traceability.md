# Traceability — Dashboard: última execução dos agendamentos

- **Run:** `dashboard-ultima-execucao`
- **Data:** 2026-12-09
- **Spec:** `docs/domains/hanna/dashboard-ultima-execucao/specification.md`

## Matriz requisito → implementação → teste

| Requisito | Implementação | Teste/evidência |
|-----------|---------------|-----------------|
| REQ-028 (últimas execuções no dashboard) | `DashboardRepository.recent_schedule_runs` + campo `recent_schedule_runs` no `DashboardResponse` + card "Últimas execuções" em `dashboard-view.tsx` | `test_recent_schedule_runs_order_limit_and_coalesce`; verificação manual na stack (testing-evidence §3) |
| REQ-029 (link para o detalhe) | Item do card navega para `/schedules` (`router.push`) | Verificação manual (testing-evidence §3); lint/tsc/build |
| RNF-006 (reuso de API, sem novas regras de acesso) | Consulta única no `DashboardResponse` existente; rota `GET /dashboard` sem mudança de autenticação | `test_dashboard_five_elements` (contrato estrutural atualizado) |
| RNF-007 (desempenho e degradação graciosa) | `LIMIT 5`; `DashboardService._recent_schedule_runs` captura falha → `[]` com log | `test_service_degrades_gracefully_on_repository_failure` (AC-043) |
| AC-041 (card lista execução com título/resumo/horário) | Card renderiza `schedule_title`, `summary` (tooltip) e `finished_at` formatado | `test_recent_schedule_runs_order_limit_and_coalesce`; manual |
| AC-042 (limite de 5 mais recentes) | `LIMIT $1` (default 5) + `ORDER BY finished_at DESC, id DESC` | `test_recent_schedule_runs_order_limit_and_coalesce` (7 concluídas → 5 retornadas) |
| AC-043 (falha não quebra a página) | Degradação no service (`[]`) + `DashboardSection` com estados vazio/erro próprios | `test_service_degrades_gracefully_on_repository_failure`; manual |

## Cobertura

- 2/2 requisitos funcionais mapeados;
- 2/2 requisitos não funcionais mapeados;
- 3/3 critérios de aceitação mapeados.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Matriz inicial (Etapa 6) | Agente SDD |
