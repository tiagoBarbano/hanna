# Implementation Plan — Dashboard: última execução dos agendamentos

- **Run:** `dashboard-ultima-execucao`
- **Decisão:** Alternativa A (análise §2) — campo novo no `DashboardResponse`
- **Data:** 2026-12-09

## 1. Backend (`app/back`)

### Passo 1 — Repositório

`DashboardRepository.recent_schedule_runs(limit: int = 5)`:

```sql
SELECT r.id, s.title AS schedule_title, r.scheduled_at, r.finished_at,
       COALESCE(r.result->>'summary', '') AS summary
FROM schedule_runs r
JOIN schedules s ON s.id = r.schedule_id
WHERE r.status = 'CONCLUIDA' AND r.finished_at IS NOT NULL
ORDER BY r.finished_at DESC, r.id DESC
LIMIT $1
```

Dataclass `DashboardScheduleRun` (id, schedule_id, schedule_title,
scheduled_at, finished_at, summary).

### Passo 2 — DTO

`DashboardScheduleRunResponse` + campo
`recent_schedule_runs: list[...] = Field(default_factory=list)` em
`DashboardResponse` (contrato aditivo — clientes antigos não quebram).

### Passo 3 — Service

`DashboardService` chama o repo; em exceção, loga warning e devolve `[]`
(RNF-007 — demais seções não são afetadas).

### Passo 4 — Testes backend

- Teste de repositório/integração: cria execuções CONCLUIDA (incluindo
  FALHOU e sem summary) e verifica ordem, limite 5 e COALESCE.
- Teste de service/router: contrato do campo novo; falha do repo → `[]`.

## 2. Frontend (`app/front`)

### Passo 5 — types/api

Zod: `dashboardScheduleRunSchema`; campo opcional com default `[]` no
schema do dashboard (tolerante a back antigo).

### Passo 6 — Card no dashboard

Novo card "Últimas execuções" (mesma família visual dos demais
`DashboardSection`): lista até 5 itens — título do agendamento, resumo
(truncate + `title` tooltip, padrão já usado em
`schedules-view.tsx`), horário de conclusão (pt-BR). Item linka para
`/schedules` (REQ-029). Estado vazio ("Nenhuma execução concluída ainda")
e erro próprio sem derrubar a página (AC-043).

### Passo 7 — Testes front

Atualizar mocks/stories existentes do dashboard se houver; lint + tsc +
build limpos.

## 3. Validação

- `cd app/back && .venv/bin/python -m pytest` + ruff + mypy.
- `cd app/front && npm run lint && npx tsc --noEmit && npm run build`.
- Verificação manual na stack: dashboard exibe a execução do dólar.

## 4. fora do escopo

Sem migration (usa `schedule_runs` existente). Sem mudança nas rotas de
`schedules`. Sem card de falhas (QO-012, decisão do PO).

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Plano inicial (7 passos) | Agente SDD |
