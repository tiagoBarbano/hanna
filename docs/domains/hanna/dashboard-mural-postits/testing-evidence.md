# Evidências de teste — Dashboard orientado a post-its (mural completo)

- **Run:** `dashboard-mural-postits`
- **Data:** 2026-12-09
- **Escopo:** REQ-033/034/035, RNF-009/010, AC-047..051

## 1. Backend

| Verificação | Resultado |
|-------------|-----------|
| `pytest` (suíte completa) | **316/316** aprovados |
| `ruff check` / `ruff format --check` | limpos |
| `mypy` | `Success: no issues found in 149 source files` |

`TestRecentScheduleRuns` atualizado (V-05): semente com 6 CONCLUIDA + 1
sem result + 1 **FALHOU (mais recente, com `error` persistido)** + 1
**CANCELADA** → resultado: limite 5, ordem decrescente, FALHOU com
`status == "FALHOU"` e motivo, CANCELADA ausente inclusive com limit=10,
COALESCE de summary coberto (2 sem resumo). Contrato estrutural
(`test_dashboard_five_elements`) inalterado nas chaves de topo; campos
aditivos `status`/`error` cobertos pelo teste de repositório.

## 2. Frontend

| Verificação | Resultado |
|-------------|-----------|
| `npm run lint` (eslint) | limpo |
| `npx tsc --noEmit` | limpo |
| `npm run build` | build ok |
| `npm run e2e` (regressão — inclui cinco-elementos) | **21/21 passed** |

Headings por nome e `data-testid="dashboard-greeting"` preservados no
mural (e2e verde — AC-047 sem regressão).

## 3. Verificação manual na stack (AC-047/AC-048/AC-051)

Stack Docker reconstruída (`api` + `front`). Execução FALHOU semeada no
banco local (motivo simulado). `GET /api/v1/dashboard` retornou 5 itens
com FALHOU no topo (`status: FALHOU`, motivo do gateway), seguido das
concluídas — contrato aditivo `status`/`error` confirmado em runtime.

No mural (http://localhost:3000):

- saudação como post-it de destaque no topo; grupos rotulados com
  post-its em grid responsivo (AC-047);
- post-it de falha em `bg-rose-200` com Badge "FALHOU" e motivo
  persistido (V-02; AC-048);
- resumos com quebra de linha (decisão do PO anterior);
- clique em execução → `/schedules` (AC-049, testid preservado);
- grupos vazios mantêm rótulo com estado discreto (REQ-033);
- degradação graciosa (AC-051): coberta por
  `test_service_degrades_gracefully_on_repository_failure` (service →
  `[]` e demais seções intactas — sem mudança de código no service).

## 4. Contraste WCAG (RNF-010/AC-050 — V-07)

Medição independente pós-implementação (texto sobre fundo):

| Fundo | `slate-900` (título) | `slate-700` (resumo) |
|-------|----------------------|----------------------|
| amber-200 | 14,33:1 | 8,31:1 |
| pink-200 | 12,92:1 | 7,49:1 |
| sky-200 | 13,45:1 | 7,80:1 |
| emerald-200 | 13,92:1 | 8,07:1 |
| rose-200 (falha) | 12,66:1 | 7,34:1 |

Todos acima do mínimo AA (4,5:1). Fundos e texto são classes fixas
(independentes do tema) — legibilidade igual em tema claro e escuro.

## 5. Ressalvas da validação do plano — tratamento

| Ressalva | Tratamento |
|----------|------------|
| V-02 | `r.error` incluído no SELECT/DTO/zod; resumo de falha usa o motivo persistido com fallback "Execução não concluída" |
| V-05 | Teste reescrito com semente FALHOU (mais recente) + CANCELADA; asserções ajustadas |
| V-03 | Atividade e notificação exibem horário (`created_at`) |
| V-07 | Medição WCAG acima, incluindo `bg-rose-200` |
| V-09 | Marcadores SDD enumerados no componente (`REQ-033/034/035, RNF-009/010, AC-047..051`) |

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Evidências da entrega (suítes, e2e, manual, WCAG) | Agente SDD |