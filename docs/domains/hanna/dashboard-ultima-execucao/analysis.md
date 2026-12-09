# Analysis — Dashboard: última execução dos agendamentos

- **Run:** `dashboard-ultima-execucao`
- **Spec:** `docs/domains/hanna/dashboard-ultima-execucao/specification.md` (aprovada)
- **Data:** 2026-12-09

## 1. Impacto no estado atual

Hoje o dashboard (`GET /api/v1/dashboard`, feature `dashboard`) agrega
cinco elementos do REQ-013 (saudação, atividades em andamento, tarefas
prioritárias, notificações, agentes ativos) e nada sobre execuções de
agendamentos. O resultado de execuções existe em `schedule_runs.result`
(jsonb, campo `summary`) e é consultado apenas pela feature `schedules`
(`GET /schedules/{id}/runs`).

## 2. Opções avaliadas

### Alternativa A — novo campo no `DashboardResponse` (recomendada)

Adicionar `recent_schedule_runs` ao `DashboardResponse`, alimentado por
uma consulta única no `DashboardRepository`
(`schedule_runs` JOIN `schedules` WHERE `status='CONCLUIDA'`,
ORDER BY `finished_at DESC`, LIMIT 5).

- **Prós:** uma única requisição no front; sem N+1 (hoje o front precisaria
  de N+1 chamadas `runs` para montar o card); sem mudança de contrato das
  rotas de agendamentos; degradação isolada (REQ/RNF-007: falha do bloco
  não impede o resto — a consulta pode falhar de forma capturada no
  service, devolvendo lista vazia + sinalização leve).
- **Contras:** estende um contrato existente (compatível — campo novo com
  default vazio não quebra clientes).

### Alternativa B — front agrega via endpoints de `schedules`

O front iteraria agendamentos chamando `GET /schedules/{id}/runs`.

- **Prós:** zero backend.
- **Contras:** N+1 de requisições, ordenação global por conclusão
  impossível sem paginação, custo no cliente. Rejeitada.

### Alternativa C — endpoint dedicado `/dashboard/schedule-runs`

- **Prós:** isola contrato.
- **Contras:** segunda requisição no boot do dashboard; mais superfície de
  teste. Desnecessário para 5 itens. Rejeitada.

## 3. Riscos

| Risco | Mitigação |
|-------|-----------|
| `result` nulo ou sem `summary` em execuções antigas | SQL usa `result->>'summary'` com COALESCE para string vazia; front trata vazio |
| Card atrasar dashboard (RNF-007) | Consulta com LIMIT 5 e índice existente (`idx_schedule_runs_status` parcial não cobre CONCLUIDA; LIKE em `finished_at` — tabela pequena, aceitável; alternativa: índice dedicado se necessário) |
| Quebra de contrato front/back dessincronizado | Campo com default `[]` no DTO Pydantic e no zod do front |

## 4. Questões em aberto respondidas na spec

QO-011/QO-012 seguem com o PO (proposta: mesclado, falhas fora do card).
A implementação respeita a resposta registrada no gate.

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Análise inicial; Alternativa A recomendada | Agente SDD |
