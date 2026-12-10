# Implementation Plan — Dashboard orientado a post-its (mural completo)

- **Run:** `dashboard-mural-postits`
- **Decisão:** Alternativa A (análise §2) — `PostIt` local + grupos rotulados
- **Data:** 2026-12-09

## 1. Backend (`app/back`) — REQ-035

### Passo 1 — `repository.py`

- `recent_schedule_runs`: trocar `WHERE r.status = 'CONCLUIDA'` por
  `WHERE r.status IN ('CONCLUIDA', 'FALHOU')`; adicionar `r.status` e
  `r.error` ao `SELECT`; dataclass `DashboardScheduleRun` ganha
  `status: str` e `error: str | None`.
- Ordenação/limite inalterados (`finished_at DESC, id DESC`, LIMIT 5).
- **Nota pós-validação (V-02):** FALHOU persiste o motivo na coluna
  `error` (`result` fica NULL); incluí-la permite exibir a mensagem
  persistida no post-it de falha, conforme REQ-035, com fallback
  "Execução não concluída" no front.

### Passo 2 — DTO e router

- `dto/models.py`: `DashboardScheduleRunResponse` ganha `status: str` e
  `error: str | None` (aditivos — RNF-009); `dto/__init__.py` se
  necessário;
- `router.py`: mapear `status` e `error` na resposta.

### Passo 3 — testes backend

- `TestRecentScheduleRuns` atualizado (V-05): ajuste das asserções para o
  caso em que FALHOU (0 min) vira a execução mais recente; semente
  CANCELADA garantindo que continua fora; FALHOU entra com `status` e
  `error` corretos; COALESCE e limite seguem cobertos; contrato
  estrutural (`test_dashboard_five_elements`) inclui os campos novos.

## 2. Frontend (`app/front`) — REQ-033/034

### Passo 4 — `dashboard.api.ts`

- `dashboardScheduleRunSchema` ganha `status: z.string()` e
  `error: z.string().nullable()`;
- demais schemas inalterados.

### Passo 5 — `dashboard-view.tsx` (reestruturação do mural)

- componente local `PostIt` (props: `rotate`, `bg`, `className`,
  `onClick?`, `children`, `testId?`): fita adesiva `aria-hidden`,
  `rounded-md shadow-sm`, rotação determinística, hover endireita com
  `motion-reduce:*`;
- saudação: post-it de destaque no topo (maior, `data-testid`
  `dashboard-greeting` preservado);
- cada seção: `<section>` + heading **com o mesmo texto atual**
  ("Atividades em andamento" etc., preservando `id="*-heading"`) + grid
  responsivo de post-its (`grid gap-4 sm:grid-cols-2 xl:grid-cols-3`);
- post-its por tipo conforme REQ-034 (conteúdo já exibido hoje é
  reaproveitado; resumo de execução com `break-words`);
- execução: post-it de `status === "FALHOU"` usa paleta de alerta fixa
  (ex.: `bg-rose-200`) + status visível (Badge/texto); resumo de falha usa
  `error` persistido com fallback "Execução não concluída" (V-02);
  concluídas seguem a paleta cíclica `i % 4`; clique → `/schedules`
  (`data-testid="recent-schedule-run"` preservado);
- atividade e notificação exibem horário (`created_at`, já nos contratos
  — V-03);
- texto escuro fixo (`text-slate-900`/`text-slate-700`) em todos os
  post-its (RNF-010, lição R-01 anterior);
- estados de loading/vazio: grupo permanece com rótulo e mensagem discreta;
- marcadores `SDD:` com IDs enumerados.

## 3. Validação

- Backend: pytest suíte completa + ruff + mypy;
- Frontend: `npm run lint`, `npx tsc --noEmit`, `npm run build`,
  `npm run e2e` (destaque: `dashboard-five-elements`);
- Stack Docker reconstruída; verificação manual (mural completo, falha
  destacada, tema claro e escuro, telas pequenas) registrada na
  testing-evidence.

## 4. Fora do escopo

Abas/colapso (Alternativa B), componente compartilhado novo fora do
feature dir, mudança de autenticação, novas rotas.

## 5. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Plano inicial (5 passos + validação) | Agente SDD |
| 2026-12-09 | Pós-validação: V-02 (SELECT/DTO com `error` — resumo de falha persistido) e V-03 (horário em atividade/notificação) incorporados; V-05 detalhado no Passo 3 | Agente SDD |