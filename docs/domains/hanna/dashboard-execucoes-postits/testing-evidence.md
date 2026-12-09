# Evidências de teste — Card "Últimas execuções" no estilo post-it

- **Run:** `dashboard-execucoes-postits`
- **Data:** 2026-12-09
- **Escopo:** REQ-030/031/032, RNF-008, AC-044..046

## 1. Frontend

| Verificação | Resultado |
|-------------|-----------|
| `npm run lint` (eslint) | limpo |
| `npx tsc --noEmit` | limpo |
| `npm run build` | build ok |
| `npm run e2e` (regressão — V-06) | **21/21 passed** |

Backend não alterado (RNF-008) — suítes backend não reexecutadas nesta
entrega (sem mudança de código de produção além de apresentação).

## 2. Verificação manual na stack (evidência V-06)

Stack Docker reconstruída (`front`). Dashboard em
http://localhost:3000:

- cada execução aparece como post-it pastel (amarelo/rosa/azul/verde em
  ciclo `i % 4` — AC-046), com rotação leve determinística (-2°, 1.5°,
  -1°, 2°), sombra suave e fita adesiva translúcida no topo (REQ-030);
- conteúdo preservado: título, resumo truncado (tooltip) e horário em
  pt-BR; clique navega para `/schedules` (REQ-031/AC-045);
- hover endireita o post-it e aumenta a sombra; com
  `prefers-reduced-motion` não há transição nem endireitamento (REQ-032);
- contraste (V-02): texto do corpo usa texto escuro fixo
  (`text-slate-900`/`text-slate-700`) sobre os pastéis — legível em
  **qualquer tema** (correção R-01 da revisão: no tema escuro o texto
  dinâmico `text-foreground` ficava quase branco sobre pastel, contraste
  1,03–1,09:1); ajuste visual do PO (2026-12-09): paleta movida de
  `*-100` para `*-200` (tons anteriores considerados muito claros);
- medição WCAG independente pós-correção (texto sobre fundo):
  título `slate-900`: 14,33 / 12,92 / 13,45 / 13,92:1 (amber/pink/sky/
  emerald 200); resumo `slate-700`: 8,31 / 7,49 / 7,80 / 8,07:1 — todos
  acima do mínimo AA de 4,5:1, em tema claro e escuro (fundos e texto
  são fixos, independentes do tema);
- V-03: pastéis mantidos em qualquer tema (post-it de papel); o PO pode
  pedir variante para tema escuro depois.

## Histórico

| Data | Alteração | Autor |
|------|-----------|-------|
| 2026-12-09 | Evidências da entrega (lint/tsc/build/e2e + verificação manual) | Agente SDD |
