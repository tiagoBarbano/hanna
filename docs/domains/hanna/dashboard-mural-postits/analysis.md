# Analysis — Dashboard orientado a post-its (mural completo)

- **Run:** `dashboard-mural-postits`
- **Spec:** `docs/domains/hanna/dashboard-mural-postits/specification.md` (aprovada)
- **Data:** 2026-12-09

## 1. Estado atual (verificado no código)

### Backend (`app/back/src/hanna/features/dashboard/`)

- `repository.py` (`recent_schedule_runs`, L171-177):
  `WHERE r.status = 'CONCLUIDA' AND r.finished_at IS NOT NULL
  ORDER BY r.finished_at DESC, r.id DESC LIMIT $1` — FALHOU fica fora
  (decisão QO-012 da spec anterior, agora substituída pelo PO).
- `dto/models.py`: `DashboardScheduleRunResponse` sem campo `status`.
- `service.py`: `_recent_schedule_runs` com degradação graciosa
  (falha → `[]`, RNF-007 anterior) — a manter.

### Frontend (`app/front/src/features/dashboard/`)

- `dashboard-view.tsx`: grade de `DashboardSection` (cards com `<ul>` de
  itens `bg-muted/50`); post-its existem só no bloco de execuções
  (feature `dashboard-execucoes-postits`).
- `dashboard.api.ts`: schema zod de `recent_schedule_runs` sem `status`.

### Restrições duras (e2e e semântica)

`tests/e2e/dashboard/dashboard-five-elements.spec.ts` depende de:

- `data-testid="dashboard-greeting"` visível e sem texto "Carregando…";
- **headings por nome**: "Atividades em andamento", "Tarefas
  prioritárias", "Notificações", "Agentes ativos".

O redesign deve **preservar** testids e títulos de headings (como
elementos de rótulo do mural), sob pena de quebrar o e2e e a hierarquia
semântica (RNF-010).

## 2. Opções avaliadas

### Alternativa A — mural com componente `PostIt` local + grupos rotulados (recomendada)

- `dashboard-view.tsx` reestruturado: saudação como post-it de destaque
  (maior); cada seção vira um grupo (`<section>` + heading existente) com
  post-its em grid responsivo (`grid gap-4 sm:grid-cols-2 xl:grid-cols-3`);
- componente `PostIt` **no mesmo arquivo** (hoje com 6+ consumidores:
  saudação + 5 seções — a rejeição anterior por YAGNI não se aplica mais,
  mas extração para `components/` fica opcional e não é necessária);
- paleta cíclica existente (`*-200`, rotações determinísticas `i % 4`)
  ampliada: post-it de **falha** usa paleta de alerta fixa
  (ex.: `bg-rose-200`) + status visível;
- conteúdo dos itens adaptado por tipo (REQ-034) reaproveitando os campos
  já exibidos hoje.

**Prós:** mínimo de arquivos alterados; consistência visual com a feature
aprovada; headings/testids preservados (e2e verde); backend com mudança
mínima e aditiva.
**Contras:** `dashboard-view.tsx` cresce (mitigável com `PostIt` local e
mapeadores por tipo).

### Alternativa B — mural por abas/grupos colapsáveis

**Rejeitada:** o PO escolheu mural rolável; abas ocultariam informação e
adicionariam estado de UI sem ganho.

### Alternativa C — post-its somente nas listas (sem tocar saudação/seções)

**Rejeitada:** já existe (feature anterior); o pedido explícito foi a tela
inteira orientada a post-its.

## 3. Backend — mudança necessária para REQ-035

- `repository.py`: `status IN ('CONCLUIDA', 'FALHOU')`, `SELECT` ganha
  `r.status`; dataclass `DashboardScheduleRun` ganha `status: str`;
- `dto/models.py`: `DashboardScheduleRunResponse` ganha `status: str`
  (aditivo — RNF-009);
- `router.py`: mapear `status`;
- `service.py`: sem mudança (degradação graciosa já atende AC-051);
- testes: `TestRecentScheduleRuns` atualizado (FALHOU entra com `status`;
  CANCELADA continua fora; contrato estrutural ganha `status`).

## 4. Riscos

| Risco | Mitigação |
|-------|-----------|
| E2E cinco-elementos quebrar pelo redesign | Preservar testid de saudação e headings por nome; rodar e2e completo |
| Contraste no tema escuro (lição da R-01 anterior) | Texto escuro fixo (`slate-900/700`) em todos os post-its; medição WCAG registrada na evidência |
| Falha misturada esconde concluídas recentes | Falhas contam no limite 5 (decisão da spec AC-048); se o PO notar excesso, ajuste futuro de pesos fica fora de escopo |
| Grid quebrar em telas pequenas | Grid responsivo (`sm:`/`xl:`); verificação manual em larguras reduzidas |

## 5. Questões em aberto

QO-014 (ordem dos grupos) — proposta: ordem atual mantida. Sem objeção do
PO na aprovação da spec, seguir com a ordem informacional.

## 6. Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Análise inicial; Alternativa A recomendada | Agente SDD |